"""Follow-up cadence. Pure functions: given a lead and 'now', is a nudge due, and which?

Schedule is anchored on lead.created_at (Dubai local calendar days):
  step 0  +3h           first nudge (same day)
  step 1  day 1, 10:00
  step 2  day 3, 10:00
  step 3  day 7, 11:00
  step 4  day 14, 11:00  -> then mark cold
Stops permanently on: reply that completes qualification, booking, handoff, opt-out.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from .config import DUBAI, Settings
from .models import TERMINAL, Lead

MIN_SILENCE = timedelta(hours=3)
STEPS: list[tuple[str, int, int]] = [("hours", 3, 0), ("day", 1, 10), ("day", 3, 10), ("day", 7, 11), ("day", 14, 11)]

NUDGES = {
    "en": [
        "Hi{n}, just checking in on your enquiry{ref}. Are you still looking? I can share options or book a viewing.",
        "Hi{n}, following up on your property search. Would you like me to send a few options that match your needs?",
        "Hi{n}, new listings come up daily in Dubai. Want me to line up a viewing this week?",
        "Hi{n}, I haven't heard back, so I'll assume plans changed. Reply anytime if you'd like help, or STOP to opt out.",
        "Hi{n}, last note from me. If you're still searching, just reply and we'll pick up where we left off. STOP to opt out.",
    ],
    "ar": [
        "مرحباً{n}، أتابع معك بخصوص استفسارك{ref}. هل ما زلت تبحث؟ يمكنني إرسال خيارات أو ترتيب معاينة.",
        "مرحباً{n}، أتابع بحثك عن عقار. هل تريد أن أرسل لك بعض الخيارات المناسبة؟",
        "مرحباً{n}، تظهر عقارات جديدة يومياً في دبي. هل أرتب لك معاينة هذا الأسبوع؟",
        "مرحباً{n}، لم أتلق رداً، لذا سأفترض أن خططك تغيرت. راسلنا متى شئت، أو أرسل STOP لإيقاف الرسائل.",
        "مرحباً{n}، رسالتي الأخيرة. إذا كنت ما زلت تبحث فقط رد علينا. أرسل STOP لإيقاف الرسائل.",
    ],
}


def due_time(lead: Lead, step: int, tz=DUBAI) -> datetime | None:
    if lead.created_at is None or step >= len(STEPS):
        return None
    unit, n, hour = STEPS[step]
    base = lead.created_at.astimezone(tz)
    if unit == "hours":
        return base + timedelta(hours=n)
    return (base + timedelta(days=n)).replace(hour=hour, minute=0, second=0, microsecond=0)


def is_due(lead: Lead, now: datetime, tz=DUBAI) -> bool:
    if lead.status in TERMINAL or lead.id is None:
        return False
    d = due_time(lead, lead.followup_step, tz)
    if d is None:
        return False
    # A reply after our last outbound means the lead owes us nothing and we owe them a reply: don't nudge.
    if lead.last_inbound_at and lead.last_outbound_at and lead.last_inbound_at > lead.last_outbound_at:
        return False
    # Never nudge into a live conversation: require MIN_SILENCE since the last message either way.
    last = max([t for t in (lead.last_inbound_at, lead.last_outbound_at) if t], default=None)
    if last and now - last < MIN_SILENCE:
        return False
    return now >= d


def nudge_text(lead: Lead) -> str:
    lang = lead.language if lead.language in NUDGES else "en"
    first = lead.name.split(" ")[0] if lead.name else ""
    n = f" {first}" if first else ""
    ref = (" about " + lead.listing_ref if lang == "en" else " بخصوص " + lead.listing_ref) if lead.listing_ref else ""
    return NUDGES[lang][min(lead.followup_step, 4)].format(n=n if lang == "en" else (" " + first if first else ""), ref=ref)
