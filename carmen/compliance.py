"""Compliance gate. Every outbound touch goes through here first.

Rules encoded (from the research doc; NOT legal advice, see docs/03-compliance.md):
- Voice: only if enabled, inside 09:00-18:00 Dubai time, <=1 attempt/day,
  <=2 attempts/week while unanswered, never to DNC/opted-out numbers.
- WhatsApp: never to opted-out numbers; free-form text only inside Meta's 24h
  customer-service window, otherwise an approved template; house quiet hours.
Fail closed: if unsure, the decision is "deny" with a reason that is logged.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, time, timedelta

from .config import Settings
from .models import Lead, Status
from .store import Store

OPT_OUT_PATTERNS = [
    r"\bstop\b", r"\bunsubscribe\b", r"\bopt[\s-]?out\b", r"do not (contact|message|call)", r"don'?t (contact|message|call)",
    r"remove me", r"leave me alone", r"not interested", r"إلغاء", r"ايقاف", r"إيقاف", r"توقف", r"لا تتصل", r"لا ترسل", r"बंद", r"रुकिए",
    r"\bстоп\b", r"не беспокойте",
]
_OPT = re.compile("|".join(OPT_OUT_PATTERNS), re.I)


# Voice: speech recognition is noisy and spoken "stop"/"wait" are common mid-conversation, so only an
# explicit request not to be contacted counts as a hard opt-out. Anything vaguer is left to the Claude
# brain, whose prompt returns action "stop" for a clear request.
VOICE_OPT_OUT_PATTERNS = [
    r"\bstop (calling|contacting|messaging|texting|ringing)\b", r"\bunsubscribe\b", r"\bopt[\s-]?out\b",
    r"\b(do not|don'?t|dont) (contact|message|text|call|ring)( me| us)?\b", r"\bremove (me|my number)\b", r"\bleave me alone\b",
    r"\bput me on (the )?(do not call|dnc)\b", r"^\W*(please\s+)?stop(\s+(it|now|this))?\W*$",     # the bare word, said alone
    r"लाइन से हटा", r"(कॉल|फोन|फ़ोन|मैसेज|संपर्क)\s*(मत|ना|नहीं)\s*(करो|करें|कीजिए|कीजिये)", r"\b(call|phone|message|contact)\s+(mat|na|nahi|nahin)\s+(karo|karna|kijiye|kijiy[ea]|karein)\b",
    r"لا تتصل", r"لا ترسل", r"\bне звоните\b", r"не беспокойте",
]
_VOICE_OPT = re.compile("|".join(VOICE_OPT_OUT_PATTERNS), re.I)


def is_opt_out(text: str, strict: bool = False) -> bool:
    """strict=True is for voice transcripts (explicit requests only)."""
    return bool((_VOICE_OPT if strict else _OPT).search(text or ""))


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str
    mode: str = ""              # for WhatsApp: "free_form" | "template"
    retry_at: datetime | None = None


def _in_window(t: time, start: time, end: time) -> bool:
    if start <= end:
        return start <= t < end
    return t >= start or t < end            # window wraps midnight (quiet hours)


def next_voice_window(now: datetime, s: Settings) -> datetime:
    n = now.astimezone(s.tz)
    start, end = s.voice_window
    if n.time() < start:
        return n.replace(hour=start.hour, minute=start.minute, second=0, microsecond=0)
    if n.time() >= end:
        n = n + timedelta(days=1)
    return n.replace(hour=start.hour, minute=start.minute, second=0, microsecond=0)


def next_messaging_time(now: datetime, s: Settings) -> datetime:
    q_start, q_end = s.messaging_quiet
    n = now.astimezone(s.tz)
    if not _in_window(n.time(), q_start, q_end):
        return n
    nxt = n.replace(hour=q_end.hour, minute=q_end.minute, second=0, microsecond=0)
    if nxt <= n:
        nxt += timedelta(days=1)
    return nxt


class Compliance:
    def __init__(self, store: Store, settings: Settings):
        self.store, self.s = store, settings

    def check_whatsapp(self, lead: Lead, now: datetime, *, reply_to_inbound: bool = False) -> Decision:
        """reply_to_inbound=True: the lead just wrote to us, so a prompt reply is always fine
        (except opt-out) and does not respect quiet hours."""
        if lead.status == Status.OPTED_OUT or self.store.in_dnc(lead.phone):
            return Decision(False, "opted_out")
        in_window = bool(lead.last_inbound_at and now - lead.last_inbound_at < timedelta(hours=24))
        mode = "free_form" if in_window else "template"
        if reply_to_inbound:
            return Decision(True, "reply_to_inbound", mode)
        nxt = next_messaging_time(now, self.s)
        if nxt > now.astimezone(self.s.tz) + timedelta(seconds=1):
            return Decision(False, "quiet_hours", mode, retry_at=nxt)
        return Decision(True, "ok", mode)

    def check_voice(self, lead: Lead, now: datetime) -> Decision:
        if not self.s.voice_enabled:
            return Decision(False, "voice_disabled_pending_legal_review")
        if lead.status == Status.OPTED_OUT or self.store.in_dnc(lead.phone):
            return Decision(False, "opted_out")
        local = now.astimezone(self.s.tz)
        start, end = self.s.voice_window
        if not (start <= local.time() < end):
            return Decision(False, "outside_09_18_dubai", retry_at=next_voice_window(now, self.s))
        calls = self.store.touches(lead.id, "call")
        today = [t for t, _ in calls if t.astimezone(self.s.tz).date() == local.date()]
        if len(today) >= self.s.voice_max_per_day:
            return Decision(False, "daily_cap", retry_at=next_voice_window(now + timedelta(days=1), self.s))
        week = [(t, a) for t, a in calls if now - t < timedelta(days=7)]
        if len(week) >= self.s.voice_max_per_week_unanswered and not any(a for _, a in week):
            return Decision(False, "weekly_unanswered_cap")
        return Decision(True, "ok")

    def record_opt_out(self, lead: Lead, now: datetime, via: str) -> None:
        lead.status = Status.OPTED_OUT
        self.store.add_dnc(lead.phone, via, now)
        self.store.save_lead(lead)
        self.store.audit(lead.id, "opt_out", via, now)
