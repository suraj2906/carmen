"""Viewing slots. The agent only ever offers slots that are free for the assigned broker."""
from __future__ import annotations

import re
from datetime import datetime, timedelta

from .config import DUBAI, Settings
from .store import Store


class Calendar:
    def __init__(self, store: Store, settings: Settings):
        self.store, self.s = store, settings

    def _busy(self, agent: str) -> list[tuple[datetime, datetime]]:
        return [(datetime.fromisoformat(v["start"]), datetime.fromisoformat(v["end"])) for v in self.store.viewings(agent)]

    def free_slots(self, agent: str, now: datetime, n: int = 3) -> list[datetime]:
        """Up to n slots, at most 2 per day, starting at least min_lead_hours from now."""
        busy = self._busy(agent)
        step = timedelta(minutes=self.s.viewing_minutes)
        earliest = now.astimezone(self.s.tz) + timedelta(hours=self.s.min_lead_hours)
        out: list[datetime] = []
        day = earliest.replace(hour=0, minute=0, second=0, microsecond=0)
        for _ in range(14):
            if day.weekday() in self.s.viewing_days:
                per_day = 0
                t = day.replace(hour=self.s.viewing_hours[0])
                close = day.replace(hour=self.s.viewing_hours[1])
                while t + step <= close and per_day < 2:
                    if t >= earliest and not any(t < be and bs < t + step for bs, be in busy):
                        out.append(t); per_day += 1
                        t += step * 2          # spread offered slots through the day
                        if len(out) == n:
                            return out
                        continue
                    t += step
            day += timedelta(days=1)
        return out

    def book(self, lead_id: int, agent: str, start: datetime) -> bool:
        step = timedelta(minutes=self.s.viewing_minutes)
        if any(start < be and bs < start + step for bs, be in self._busy(agent)):
            return False
        self.store.add_viewing(lead_id, agent, start, start + step)
        return True


def fmt_slot(dt: datetime, lang: str = "en", tz=DUBAI) -> str:
    d = dt.astimezone(tz)
    return d.strftime("%a %d %b, %I:%M %p").replace(" 0", " ")


_ORD = {"one": 1, "first": 1, "1st": 1, "two": 2, "second": 2, "2nd": 2, "three": 3, "third": 3, "3rd": 3}


def parse_slot_choice(text: str, slots: list[datetime], tz=DUBAI) -> datetime | None:
    """'1'/'2'/'3', 'option 2', or a time like '4pm' that matches exactly one slot."""
    t = text.strip().lower()
    m = re.fullmatch(r"(?:option\s*|slot\s*|number\s*|no\.?\s*)?([1-9])[.)]?", t)
    if m and int(m.group(1)) <= len(slots):
        return slots[int(m.group(1)) - 1]
    # spoken: "option two", "the second one", "number three please"
    m = re.fullmatch(r"(?:(?:the|option|slot|number)\s+)*(one|two|three|first|second|third|1st|2nd|3rd)(?:\s+one|\s+please|\s+is fine|\s+works)*[.!]?", t)
    if m and _ORD[m.group(1)] <= len(slots):
        return slots[_ORD[m.group(1)] - 1]
    m = re.search(r"\b(1[0-2]|[1-9])(?::([0-5]\d))?\s*(am|pm)\b", t)
    if m:
        h = int(m.group(1)) % 12 + (12 if m.group(3) == "pm" else 0)
        mi = int(m.group(2) or 0)
        hits = [s for s in slots if s.astimezone(tz).hour == h and s.astimezone(tz).minute == mi]
        if len(hits) == 1:
            return hits[0]
    return None


# ---------------------------------------------------------------- voice: speak slots by day and time, match spoken answers
_WEEKDAYS = {"monday": 0, "mon": 0, "tuesday": 1, "tue": 1, "tues": 1, "wednesday": 2, "wed": 2, "thursday": 3, "thu": 3, "thur": 3, "thurs": 3,
             "friday": 4, "fri": 4, "saturday": 5, "sat": 5, "sunday": 6, "sun": 6}
_NUMW = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12}
_ORD_TOKENS = {1: {"1", "one", "won", "wan", "first", "1st"}, 2: {"2", "two", "too", "to", "tu", "second", "2nd"},
               3: {"3", "three", "tree", "free", "thee", "third", "3rd", "z", "zee", "zed"}}
_FILLER = {"the", "option", "options", "slot", "number", "no", "it", "is", "fine", "works", "work", "i", "ill", "i'll", "said", "say", "take", "want",
           "choose", "go", "with", "that", "this", "me", "for", "would", "like", "prefer", "please", "ok", "okay", "um", "uh", "so", "then", "yes", "yeah", "id", "i'd", "pick", "let's", "lets"}


def _day_part(h: int) -> str:
    return "morning" if h < 12 else "afternoon" if h < 17 else "evening"


_PART_HI = {"morning": "सुबह", "afternoon": "दोपहर", "evening": "शाम"}


def speak_slot(dt: datetime, tz, now: datetime | None = None, lang: str = "en", weekday: bool = False) -> str:
    """'Saturday at 6 in the evening' (or 'tomorrow at ...'); how a person would say it. lang 'hi': 'Saturday शाम 6 बजे'.
    weekday=True adds the day name after today/tomorrow ('tomorrow, Monday, at 12 noon'), for a booking confirmation."""
    d = dt.astimezone(tz)
    h12 = d.hour % 12 or 12
    clock = f"{h12}" if d.minute == 0 else f"{h12}:{d.minute:02d}"
    name = d.strftime("%A")
    day, rel = name, ""
    if now is not None:
        delta = (d.date() - now.astimezone(tz).date()).days
        rel = "today" if delta == 0 else "tomorrow" if delta == 1 else ""
        day = rel or (name if delta < 7 else d.strftime("%A the ") + str(d.day))
    if lang == "hi":
        day_hi = {"today": "आज", "tomorrow": "कल"}.get(day, day)
        if weekday and rel:
            day_hi += f", {name},"
        return f"{day_hi} {_PART_HI[_day_part(d.hour)]} {clock} बजे"
    if weekday and rel:
        day = f"{rel}, {name},"
    if d.hour == 12 and d.minute == 0:
        return f"{day} at 12 noon"
    return f"{day} at {clock} in the {_day_part(d.hour)}"


def speak_offer(slots: list[datetime], tz, now: datetime | None = None, lang: str = "en") -> str:
    parts = [speak_slot(s, tz, now, lang) for s in slots]
    if lang == "hi":
        joined = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " या " + parts[-1]
        return f"मैं आपको {joined} दे सकती हूँ। इनमें से कौन सा ठीक रहेगा?"
    joined = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + ", or " + parts[-1]
    return f"I can offer you {joined}. Which one works best for you?"


def parse_yes_no(text: str) -> bool | None:
    t = re.sub(r"[^\w\s\u0900-\u097F]", " ", text.lower()).split()
    if any(w in t for w in ("no", "nope", "nahi", "nahin", "na", "different", "another", "other", "नहीं", "नही", "ना", "mat", "dusra", "doosra")):
        return False
    if any(w in t for w in ("yes", "yeah", "yep", "ok", "okay", "sure", "fine", "haan", "han", "ha", "ji", "theek", "thik", "bilkul", "correct", "works", "good",
                            "हाँ", "हां", "जी", "ठीक", "बिल्कुल", "सही")):
        return True
    return None


def parse_voice_slot_choice(text: str, slots: list[datetime], tz=DUBAI, now: datetime | None = None) -> datetime | None:
    """Match a spoken answer by day, time, part of day, or option number (digits, words, ordinals, common mishearings)."""
    t = " ".join(re.sub(r"[^\w\s:']", " ", text.lower()).split())
    if not t or not slots:
        return None
    local = [s.astimezone(tz) for s in slots]
    toks = t.split()

    # --- day / time / part of day
    day = next((_WEEKDAYS[w] for w in toks if w in _WEEKDAYS), None)
    rel = 0 if "today" in toks else 1 if "tomorrow" in toks else None
    part = next((p for p in ("morning", "afternoon", "evening") if p in toks), None) or ("evening" if "night" in toks else None)
    ampm = None
    hour = None
    m = re.search(r"\b(\d{1,2})(?::([0-5]\d))?\s*(a\.?\s?m|p\.?\s?m)?\b(?!\s*(?:st|nd|rd|th)\b)", t)
    if m:
        hour = int(m.group(1)); ampm = "pm" if m.group(3) and m.group(3).startswith("p") else "am" if m.group(3) else None
        if not 0 <= hour <= 23:
            hour = None
    if hour is None:
        m = re.search(r"\b(?:at\s+)?(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\b(?=\s+(?:in the|o'?clock|am|pm|a m|p m)|\s*$)", t)
        if m and (re.search(r"\bat\s+" + m.group(1), t) or re.search(m.group(1) + r"\s+(?:in the|o'?clock|am|pm|a m|p m)", t)):
            hour = _NUMW[m.group(1)]
    cand = list(range(len(local)))
    narrowed = False
    if day is not None:
        cand = [i for i in cand if local[i].weekday() == day]; narrowed = True
    if rel is not None and now is not None:
        base = now.astimezone(tz).date()
        cand = [i for i in cand if (local[i].date() - base).days == rel]; narrowed = True
    if part:
        cand = [i for i in cand if _day_part(local[i].hour) == part]; narrowed = True
    if hour is not None:
        def hit(i: int) -> bool:
            h = local[i].hour
            if ampm == "pm": return h == (hour % 12) + 12 or (hour >= 12 and h == hour)
            if ampm == "am": return h == hour % 12
            return h % 12 == hour % 12
        bare = len(toks) == 1                                      # "3" alone could be option 3 rather than 3 o'clock
        sub = [i for i in cand if hit(i)]
        if sub or not bare:
            cand = sub; narrowed = True
    if narrowed and len(cand) == 1:
        return slots[cand[0]]
    # ambiguous or no match: fall through to option numbers

    # --- option numbers: digits, words, ordinals, mishearings
    rest = toks[:]
    if len(rest) > 1 and rest[-1] in ("one", "ones"):
        rest = rest[:-1]
    if "last" in rest and len(slots) >= 1:
        return slots[-1]
    content = [w for w in rest if w not in _FILLER]
    pick = None
    if len(content) == 1:
        pick = next((n for n, names in _ORD_TOKENS.items() if content[0] in names), None)
    elif not content and "please" in rest and len(rest) == 1 and len(slots) >= 3:
        pick = 3                                                   # "please" is a common mishearing of "three"
    if pick and pick <= len(slots):
        return slots[pick - 1]
    return None
