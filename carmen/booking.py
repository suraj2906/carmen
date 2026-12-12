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
