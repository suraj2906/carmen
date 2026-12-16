"""Keeps Ayni posted. When CARMEN_AYNI_WEBHOOK is set, Carmen sends Ayni a short signed note when a lead arrives,
a viewing is booked, a lead is handed to the team, or a call ends. Signed with CARMEN_INTAKE_KEY (HMAC-SHA256 of the
body, header X-Ayni-Signature: sha256=...), the same key Ayni uses to call Carmen. Sent in the background: Ayni being
slow or down never holds up a conversation."""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import threading
import uuid
from typing import Any

import httpx

from .models import Lead
from .phone import is_stand_in

log = logging.getLogger("carmen.ayni")
EVENTS = ("lead.new", "lead.booked", "lead.handoff", "call.ended")


def enabled(settings) -> bool:
    return bool(getattr(settings, "ayni_webhook", "")) and settings.intake_key not in ("", "change-me")


def payload(event: str, lead: Lead, **extra: Any) -> dict[str, Any]:
    return {"id": uuid.uuid4().hex, "event": event,
            "lead": {"id": lead.id, "name": lead.name, "phone": lead.phone, "listing": lead.listing_ref,
                     "intent": lead.intent.value, "status": lead.status.value},
            **{k: v for k, v in extra.items() if v not in (None, "")}}


def sign(key: str, body: bytes) -> str:
    return "sha256=" + hmac.new(key.encode(), body, hashlib.sha256).hexdigest()


def _post(url: str, key: str, body: bytes) -> None:
    try:
        httpx.post(url, content=body, timeout=15,
                   headers={"Content-Type": "application/json", "X-Ayni-Signature": sign(key, body)}).raise_for_status()
    except httpx.HTTPError as e:
        log.warning("couldn't tell Ayni: %s", e)


def notify(settings, event: str, lead: Lead, **extra: Any) -> threading.Thread | None:
    """Never raises. Returns the sending thread (tests join it), or None when nothing is sent."""
    try:
        if not enabled(settings) or event not in EVENTS or lead is None or is_stand_in(lead.phone):
            return None
        body = json.dumps(payload(event, lead, **extra)).encode()
        t = threading.Thread(target=_post, args=(settings.ayni_webhook, settings.intake_key, body), daemon=True)
        t.start()
        return t
    except Exception:
        log.exception("Ayni notify failed")
        return None
