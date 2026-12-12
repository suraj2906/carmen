"""Turn raw enquiries (portal lead emails, website forms, CRM JSON) into Lead objects.

NOTE: real Property Finder / Bayut email layouts must be verified against sample
emails from the pilot agency's own inbox (docs/05-30-day-plan.md, week 1). The
parser is label-driven and tolerant, and falls back to scanning for a phone number.
"""
from __future__ import annotations

import re
from typing import Any

from .models import Intent, Lead
from .phone import detect_language, normalize_phone

_LABELS = {
    "name": ("name", "full name", "customer name", "lead name", "client name"),
    "phone": ("phone", "mobile", "telephone", "tel", "contact number", "phone number", "mobile number"),
    "email": ("email", "e-mail", "email address"),
    "ref": ("reference", "ref", "property reference", "listing reference", "ref no", "reference number"),
    "message": ("message", "comments", "comment", "enquiry", "inquiry", "notes", "requirement"),
}
_LABEL_TO_KEY = {alias: k for k, aliases in _LABELS.items() for alias in aliases}
_PHONE_IN_TEXT = re.compile(r"(?:\+|00)?\d[\d\s\-().]{7,17}\d")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_REF = re.compile(r"\b([A-Z]{2,6}[-_]?[A-Z]{0,3}[-_]?\d{3,8})\b")


def detect_source(subject: str, sender: str, body: str) -> str:
    hay = f"{subject} {sender} {body[:400]}".lower()
    if "propertyfinder" in hay or "property finder" in hay:
        return "propertyfinder"
    if "bayut" in hay or "dubizzle" in hay:
        return "bayut"
    return "email"


def detect_intent(text: str, subject: str = "") -> Intent:
    t = f"{subject} {text}".lower()
    rent = bool(re.search(r"\b(for rent|to rent|rent|rental|lease|tenant|yearly|per year|cheques?)\b", t))
    buy = bool(re.search(r"\b(for sale|to buy|buy|purchase|off[- ]?plan|investment|mortgage|ready to move)\b", t))
    if rent and not buy:
        return Intent.RENT
    if buy and not rent:
        return Intent.BUY
    return Intent.UNKNOWN


def parse_portal_email(subject: str, body: str, sender: str = "", default_cc: str = "971") -> Lead | None:
    fields: dict[str, str] = {}
    for line in body.splitlines():
        m = re.match(r"\s*([A-Za-z][A-Za-z \-]{1,30})\s*[:\-–]\s*(.+?)\s*$", line)
        if m:
            key = _LABEL_TO_KEY.get(m.group(1).strip().lower())
            if key and key not in fields:
                fields[key] = m.group(2)
    phone = normalize_phone(fields.get("phone", ""), default_cc)
    if not phone:
        for cand in _PHONE_IN_TEXT.findall(body):
            phone = normalize_phone(cand, default_cc)
            if phone:
                break
    if not phone:
        return None  # nothing to respond to; caller should surface this for a human
    email = fields.get("email") or (_EMAIL.search(body).group(0) if _EMAIL.search(body) else "")
    ref = fields.get("ref") or (_REF.search(subject + " " + body).group(1) if _REF.search(subject + " " + body) else "")
    msg = fields.get("message", "")
    return Lead(
        id=None, phone=phone, name=fields.get("name", "").title(), email=email,
        source=detect_source(subject, sender, body), listing_ref=ref, listing_note=msg,
        intent=detect_intent(msg + " " + body, subject), language=detect_language(msg),
    )


def parse_form(payload: dict[str, Any], default_cc: str = "971") -> Lead | None:
    """Website / CRM JSON. Accepts common key spellings."""
    def pick(*keys: str) -> str:
        for k in keys:
            for kk, v in payload.items():
                if kk.lower().replace("-", "_") == k and v:
                    return str(v)
        return ""
    phone = normalize_phone(pick("phone", "mobile", "phone_number", "tel"), default_cc)
    if not phone:
        return None
    msg = pick("message", "comments", "notes", "enquiry")
    raw_intent = pick("intent", "purpose", "type").lower()
    intent = Intent.BUY if raw_intent in {"buy", "sale", "purchase"} else Intent.RENT if raw_intent in {"rent", "lease"} else detect_intent(msg)
    return Lead(
        id=None, phone=phone, name=pick("name", "full_name"), email=pick("email"),
        source=pick("source") or "website", listing_ref=pick("reference", "ref", "listing"),
        listing_note=msg, intent=intent, language=detect_language(msg) if msg else (pick("language", "lang") or "en"),
    )
