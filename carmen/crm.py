"""CRM write-back and broker notification. Generic webhook so any CRM (Bitrix24, HubSpot,
Zoho, a Google Sheet via Apps Script) can receive the same JSON."""
from __future__ import annotations

from typing import Any, Protocol

import httpx

from .models import Lead


def lead_summary(lead: Lead, event: str, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "event": event, "lead_id": lead.id, "name": lead.name, "phone": lead.phone, "email": lead.email,
        "source": lead.source, "listing_ref": lead.listing_ref, "intent": lead.intent.value, "language": lead.language,
        "status": lead.status.value, "qualification": lead.qualification, "assigned_agent": lead.assigned_agent, **(extra or {}),
    }


class CRM(Protocol):
    def push(self, payload: dict[str, Any]) -> None: ...


class WebhookCRM:
    def __init__(self, url: str = ""):
        self.url = url
        self.pushed: list[dict[str, Any]] = []

    def push(self, payload: dict[str, Any]) -> None:
        self.pushed.append(payload)
        if self.url:
            try:
                httpx.post(self.url, json=payload, timeout=10).raise_for_status()
            except httpx.HTTPError:
                pass  # CRM down must never break the conversation; the audit log still has it
