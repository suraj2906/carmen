"""HTTP surface. Run: uvicorn carmen.api:app --host 0.0.0.0 --port 8000"""
from __future__ import annotations

import hmac
import json
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response
from pydantic import BaseModel

from .brain import make_brain
from .channels import WhatsAppClient, parse_whatsapp_webhook, verify_signature
from .config import Settings
from .intake import parse_form, parse_portal_email
from .report import render_report, weekly_report
from .service import Service
from .store import Store


class EmailIn(BaseModel):
    subject: str = ""
    body: str
    sender: str = ""


def build_app(settings: Settings | None = None, service: Service | None = None) -> FastAPI:
    s = settings or Settings.from_env()
    svc = service or Service(Store(s.db_path), s, make_brain(s.anthropic_api_key, s.model), WhatsAppClient(s.whatsapp_token, s.whatsapp_phone_number_id))
    app = FastAPI(title="Carmen: AI lead responder for Dubai property", version="0.1.0")
    app.state.service = svc

    def require_key(x_carmen_key: str | None = Header(default=None)) -> None:
        if not x_carmen_key or not hmac.compare_digest(x_carmen_key, s.intake_key):
            raise HTTPException(401, "bad or missing X-Carmen-Key")

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {"ok": True, "whatsapp_dry_run": getattr(svc.wa, "dry_run", True), "voice_enabled": s.voice_enabled}

    @app.post("/intake/email", dependencies=[Depends(require_key)])
    def intake_email(body: EmailIn) -> dict[str, Any]:
        lead = parse_portal_email(body.subject, body.body, body.sender, s.default_cc)
        if lead is None:
            raise HTTPException(422, "no usable phone number in enquiry; route to a human")
        lead = svc.handle_new_lead(lead)
        return {"lead_id": lead.id, "status": lead.status.value, "source": lead.source}

    @app.post("/intake/form", dependencies=[Depends(require_key)])
    def intake_form(payload: dict[str, Any]) -> dict[str, Any]:
        lead = parse_form(payload, s.default_cc)
        if lead is None:
            raise HTTPException(422, "no usable phone number")
        lead = svc.handle_new_lead(lead)
        return {"lead_id": lead.id, "status": lead.status.value}

    @app.get("/webhooks/whatsapp")
    def wa_verify(mode: str = Query("", alias="hub.mode"), token: str = Query("", alias="hub.verify_token"), challenge: str = Query("", alias="hub.challenge")) -> Response:
        if mode == "subscribe" and hmac.compare_digest(token, s.whatsapp_verify_token):
            return Response(challenge, media_type="text/plain")
        raise HTTPException(403, "verify token mismatch")

    @app.post("/webhooks/whatsapp")
    async def wa_inbound(request: Request, x_hub_signature_256: str | None = Header(default=None)) -> dict[str, Any]:
        raw = await request.body()
        if s.whatsapp_app_secret and not verify_signature(s.whatsapp_app_secret, raw, x_hub_signature_256):
            raise HTTPException(401, "bad signature")
        handled = 0
        for m in parse_whatsapp_webhook(json.loads(raw or b"{}")):
            svc.handle_inbound(m["from"], m["text"], m["id"], m.get("name", ""), m.get("media", ""))
            handled += 1
        return {"handled": handled}

    @app.post("/jobs/followups", dependencies=[Depends(require_key)])
    def followups() -> dict[str, int]:
        return {"sent": svc.run_followups()}

    @app.get("/leads", dependencies=[Depends(require_key)])
    def leads() -> list[dict[str, Any]]:
        return [{"id": l.id, "name": l.name, "phone": l.phone, "source": l.source, "status": l.status.value,
                 "intent": l.intent.value, "qualification": l.qualification, "agent": l.assigned_agent} for l in svc.store.all_leads()]

    @app.get("/leads/{lead_id}/transcript", dependencies=[Depends(require_key)])
    def transcript(lead_id: int) -> dict[str, Any]:
        if not svc.store.get_lead(lead_id):
            raise HTTPException(404)
        return {"messages": [{"dir": m.direction, "body": m.body, "ts": m.ts.isoformat()} for m in svc.store.history(lead_id)],
                "audit": svc.store.audit_log(lead_id)}

    @app.get("/report/weekly", dependencies=[Depends(require_key)])
    def report(text: bool = False) -> Any:
        r = weekly_report(svc.store, s, svc.clock())
        return Response(render_report(r, s.agency_name), media_type="text/plain") if text else r

    return app


def __getattr__(name: str):  # lazy: `uvicorn carmen.api:app` builds the app from env on first access
    if name == "app":
        global app
        app = build_app()
        return app
    raise AttributeError(name)
