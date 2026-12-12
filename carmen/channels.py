"""WhatsApp Business Cloud API client + webhook helpers, and a voice-dialer interface.

Without WHATSAPP_TOKEN the client is in dry-run mode: it records what it would send,
so the whole product can be demoed and tested offline.
"""
from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

GRAPH = "https://graph.facebook.com/v21.0"


@dataclass
class Outbound:
    to: str
    kind: str               # text | template
    body: str
    template: str = ""
    params: list[str] = field(default_factory=list)


class Channel(Protocol):
    def send(self, msg: Outbound) -> str: ...


class WhatsAppClient:
    def __init__(self, token: str = "", phone_number_id: str = ""):
        self.token, self.pnid = token, phone_number_id
        self.sent: list[Outbound] = []          # always kept; handy for tests and dry run

    @property
    def dry_run(self) -> bool:
        return not (self.token and self.pnid)

    def send(self, msg: Outbound) -> str:
        self.sent.append(msg)
        if self.dry_run:
            return "dryrun"
        to = msg.to.lstrip("+")
        if msg.kind == "template":
            payload: dict[str, Any] = {
                "messaging_product": "whatsapp", "to": to, "type": "template",
                "template": {"name": msg.template, "language": {"code": "en"},
                             "components": [{"type": "body", "parameters": [{"type": "text", "text": p} for p in msg.params]}]},
            }
        else:
            payload = {"messaging_product": "whatsapp", "to": to, "type": "text", "text": {"body": msg.body}}
        r = httpx.post(f"{GRAPH}/{self.pnid}/messages", json=payload, headers={"Authorization": f"Bearer {self.token}"}, timeout=15)
        r.raise_for_status()
        return r.json().get("messages", [{}])[0].get("id", "")


def verify_signature(app_secret: str, raw_body: bytes, header: str | None) -> bool:
    """Meta signs webhooks: X-Hub-Signature-256 = 'sha256=' + HMAC_SHA256(app_secret, body)."""
    if not app_secret or not header or not header.startswith("sha256="):
        return False
    mac = hmac.new(app_secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(mac, header[7:])


def parse_whatsapp_webhook(payload: dict[str, Any]) -> list[dict[str, str]]:
    """Extract inbound text messages. Ignores delivery statuses and non-text types."""
    out: list[dict[str, str]] = []
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            v = change.get("value", {})
            names = {c.get("wa_id"): c.get("profile", {}).get("name", "") for c in v.get("contacts", [])}
            for m in v.get("messages", []):
                if m.get("type") == "text":
                    out.append({"from": "+" + m["from"], "id": m.get("id", ""), "text": m["text"]["body"], "name": names.get(m["from"], "")})
                elif m.get("type") in {"audio", "voice", "image", "document", "video"}:
                    out.append({"from": "+" + m["from"], "id": m.get("id", ""), "text": "", "name": names.get(m["from"], ""), "media": m["type"]})
    return out


class VoiceDialer(Protocol):
    def call(self, phone: str, script_context: dict[str, Any]) -> bool: ...


class NullDialer:
    """Voice is intentionally unimplemented until the legal position is settled.
    Plug in Retell / Vapi / LiveKit here (docs/02-product-spec.md, 'Voice')."""
    def call(self, phone: str, script_context: dict[str, Any]) -> bool:
        return False
