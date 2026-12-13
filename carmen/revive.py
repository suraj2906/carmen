"""Lead Resurrection: when a listing comes up, find the old leads it fits and invite them to see it.

Agencies sit on thousands of leads that went quiet because nothing matched at the time. When the
listings sheet (CARMEN_LISTINGS_FILE) gains a listing, Carmen matches it against every cold or stale
lead (deal type, area, bedrooms, budget), and sends each match one WhatsApp invitation. A reply goes
into the normal qualify-and-book flow, with the listing attached to the lead.

CARMEN_REVIVE controls sending:
  off     (default) matches are shown in the dashboard, nothing is sent
  manual  the owner presses "Send" per listing in the dashboard
  auto    the follow-up job sends to matches of every listing that appears after the first run

Why off by default: inviting an old lead to a different property is a marketing message. Meta needs an
approved MARKETING template for it, and whether old enquiries count as consent for new listings is a
legal question (UAE PDPL, India DPDP), not a technical one. See docs/10-lead-resurrection.md.

Guard rails, whatever the mode: the WhatsApp compliance gate (opt-outs, DNC list, quiet hours), one
invitation per lead per listing, at least CARMEN_REVIVE_GAP_DAYS between invitations to the same lead,
no more after CARMEN_REVIVE_MAX unanswered invitations, at most CARMEN_REVIVE_PER_LISTING per listing,
and never to leads that are booked, handed to a broker, or in an active conversation.
"""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .brain import parse_budget, tr
from .models import Intent, Lead, Status

SCHEMA = """
CREATE TABLE IF NOT EXISTS revivals(
  id INTEGER PRIMARY KEY AUTOINCREMENT, lead_id INTEGER, listing_ref TEXT, score INTEGER, status TEXT, reason TEXT, ts TEXT
);
CREATE INDEX IF NOT EXISTS revivals_lead ON revivals(lead_id);
CREATE TABLE IF NOT EXISTS listings_seen(ref TEXT PRIMARY KEY, first_seen TEXT);
"""

AVAILABLE = {"", "available", "new", "ready", "active", "live"}
NEVER = {Status.OPTED_OUT, Status.HANDOFF, Status.BOOKED}
MIN_SCORE = 60


@dataclass
class Listing:
    ref: str
    title: str = ""
    area: str = ""
    bedrooms: str = ""
    price: int | None = None
    price_text: str = ""
    deal: str = "sale"              # sale | rent
    status: str = ""
    notes: str = ""

    @property
    def available(self) -> bool:
        return self.status.lower() in AVAILABLE


@dataclass
class Match:
    lead: Lead
    score: int
    reasons: list[str] = field(default_factory=list)


def _price(text: str) -> int | None:
    t = (text or "").strip()
    plain = re.sub(r"[,\s]", "", re.sub(r"(?i)\b(aed|inr|rs\.?|dhs?)\b|₹", "", t))
    if plain.isdigit():
        return int(plain)
    return parse_budget(t)


def load_listings(path: str) -> list[Listing]:
    if not path:
        return []
    p = Path(path).expanduser()
    if not p.exists():
        return []
    out = []
    with p.open(newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            r = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
            ref = r.get("ref") or r.get("id") or r.get("title", "")
            if not ref:
                continue
            deal = (r.get("deal") or r.get("for") or r.get("type") or "sale").lower()
            deal = "rent" if deal.startswith(("rent", "lease", "let")) else "sale"
            beds = r.get("bedrooms", "")
            beds = "studio" if beds.lower().startswith("studio") else (re.search(r"\d+", beds).group(0) if re.search(r"\d+", beds) else "")
            out.append(Listing(ref=ref, title=r.get("title") or ref, area=r.get("area", ""), bedrooms=beds, price=_price(r.get("price", "")),
                               price_text=r.get("price", ""), deal=deal, status=r.get("status", ""), notes=r.get("notes", "")))
    return out


def _area_match(a: str, b: str) -> bool:
    a, b = " ".join(re.findall(r"[a-z0-9]+", (a or "").lower())), " ".join(re.findall(r"[a-z0-9]+", (b or "").lower()))
    return bool(a and b) and (a in b or b in a)


def _aware(d: datetime | None) -> datetime | None:
    return d.replace(tzinfo=timezone.utc) if d and d.tzinfo is None else d


def last_activity(lead: Lead) -> datetime | None:
    ds = [_aware(d) for d in (lead.created_at, lead.last_inbound_at, lead.last_outbound_at) if d]
    return max(ds) if ds else None


def score(lead: Lead, listing: Listing) -> Match | None:
    """How well a listing fits what a lead asked for. None = does not fit."""
    q = lead.qualification or {}
    want = Intent.RENT if listing.deal == "rent" else Intent.BUY
    if lead.intent != want:
        return None
    if not _area_match(str(q.get("area", "")), listing.area):
        return None
    pts, why = 40, []
    beds = str(q.get("bedrooms", "") or "")
    if beds and listing.bedrooms:
        if beds == listing.bedrooms:
            pts += 25; why.append(f"{beds} bedroom" if beds != "studio" else "studio")
        elif beds.isdigit() and listing.bedrooms.isdigit() and int(listing.bedrooms) - int(beds) == 1:
            pts += 10; why.append("one bedroom more than asked")
        else:
            return None
    else:
        pts += 5; why.append("bedrooms not known")
    budget = q.get("budget_aed")
    try:
        budget = float(budget) if budget not in (None, "") else None
    except (TypeError, ValueError):
        budget = None
    if budget and listing.price:
        r = listing.price / budget
        if r > 1.10:
            return None
        if r > 1.0:
            pts += 20; why.append(f"{round((r - 1) * 100)}% over budget")
        elif r >= 0.6:
            pts += 30; why.append("within budget")
        else:
            pts += 10; why.append("well under budget")
    else:
        pts += 5; why.append("budget not known")
    return Match(lead, min(pts, 100), why) if pts >= MIN_SCORE else None


class Reviver:
    def __init__(self, svc) -> None:
        self.svc, self.store, self.s = svc, svc.store, svc.s
        self.store.db.executescript(SCHEMA)

    # ---- helpers
    def listings(self) -> list[Listing]:
        return load_listings(self.s.listings_file)

    def _rows(self, lead_id: int) -> list[dict[str, Any]]:
        return [dict(r) for r in self.store.db.execute("SELECT * FROM revivals WHERE lead_id=? ORDER BY id", (lead_id,))]

    def _record(self, lead_id: int, ref: str, sc: int, status: str, reason: str, now: datetime) -> None:
        self.store.db.execute("DELETE FROM revivals WHERE lead_id=? AND listing_ref=? AND status='deferred'", (lead_id, ref))
        self.store.db.execute("INSERT INTO revivals(lead_id,listing_ref,score,status,reason,ts) VALUES(?,?,?,?,?,?)",
                              (lead_id, ref, sc, status, reason, now.astimezone(timezone.utc).isoformat()))
        self.store.db.commit()

    def _replied_since(self, lead: Lead, ts: datetime) -> bool:
        li = _aware(lead.last_inbound_at)
        return bool(li and li > ts)

    def held_reason(self, lead: Lead, ref: str, now: datetime) -> str:
        """Why a lead that fits must not be invited now ('' = free to invite)."""
        if lead.status in NEVER or self.store.in_dnc(lead.phone):
            return {Status.OPTED_OUT: "opted out", Status.HANDOFF: "with a broker", Status.BOOKED: "viewing booked"}.get(lead.status, "opted out")
        if not lead.phone.startswith("+"):
            return "no full phone number"
        if lead.status != Status.COLD:
            la = last_activity(lead)
            if la and now - la < timedelta(days=self.s.revive_stale_days):
                return "conversation still active"
        sent = [r for r in self._rows(lead.id) if r["status"] == "sent"]
        if any(r["listing_ref"] == ref for r in sent):
            return "already invited to this listing"
        if sent:
            last = datetime.fromisoformat(sent[-1]["ts"])
            if now - last < timedelta(days=self.s.revive_gap_days):
                return f"invited in the last {self.s.revive_gap_days} days"
            unanswered = 0
            for r in reversed(sent):
                if self._replied_since(lead, datetime.fromisoformat(r["ts"])):
                    break
                unanswered += 1
            if unanswered >= self.s.revive_max:
                return f"{unanswered} invitations without a reply"
        return ""

    def matches(self, listing: Listing, leads: list[Lead] | None = None, now: datetime | None = None) -> tuple[list[Match], list[tuple[Match, str]]]:
        """(ready to invite, best first) and (fits but held back, with the reason)."""
        now = now or self.svc.clock()
        ready, held = [], []
        for lead in leads if leads is not None else self.store.all_leads():
            m = score(lead, listing)
            if not m:
                continue
            why = self.held_reason(lead, listing.ref, now)
            (held.append((m, why)) if why else ready.append(m))
        ready.sort(key=lambda m: (-m.score, -(last_activity(m.lead) or datetime.min.replace(tzinfo=timezone.utc)).timestamp()))
        return ready[: self.s.revive_per_listing], held

    # ---- sending
    def invite(self, listing: Listing, lead_ids: list[int] | None = None) -> dict[str, int]:
        now = self.svc.clock()
        if not listing.available:
            return {"sent": 0, "deferred": 0, "skipped": 0}
        ready, _ = self.matches(listing, now=now)
        if lead_ids is not None:
            ready = [m for m in ready if m.lead.id in set(lead_ids)]
        sent = deferred = 0
        for m in ready:
            lead = m.lead
            dec = self.svc.compliance.check_whatsapp(lead, now)
            if not dec.allowed:
                self._record(lead.id, listing.ref, m.score, "deferred", dec.reason, now)
                deferred += 1
                continue
            first = lead.name.split(" ")[0] if lead.name else "there"
            price = listing.price_text or "a good price"
            text = tr(lead.language, "revive", first=first, persona=self.s.persona, agency=self.s.agency_name,
                      title=listing.title, area=listing.area, price=price)
            lead.listing_ref, lead.listing_note = listing.ref, f"Invited to {listing.title}, {listing.area}, {price}"
            self.svc._send(lead, text, template=self.s.revive_template, params=[first, listing.title, listing.area, price], mode=dec.mode)
            self.store.audit(lead.id, "revived", f"{listing.ref} (fit {m.score}: {', '.join(m.reasons)})", now)
            self._record(lead.id, listing.ref, m.score, "sent", "", now)
            sent += 1
        return {"sent": sent, "deferred": deferred}

    def run(self) -> dict[str, int]:
        """Job step (runs with the follow-ups). Notes new listings; in auto mode invites their matches,
        and retries invitations that were held for quiet hours."""
        now = self.svc.clock()
        listings = [l for l in self.listings() if l.available]
        seen = {r["ref"] for r in self.store.db.execute("SELECT ref FROM listings_seen")}
        first_run = not seen
        new = [l for l in listings if l.ref not in seen]
        for l in new:
            self.store.db.execute("INSERT OR IGNORE INTO listings_seen VALUES(?,?)", (l.ref, now.astimezone(timezone.utc).isoformat()))
        self.store.db.commit()
        out = {"new_listings": len(new), "sent": 0, "deferred": 0}
        if self.s.revive_mode != "auto":
            return out
        if first_run:                                      # the whole sheet is "new" the first time: take it as the baseline
            self.store.audit(None, "revive_baseline", f"{len(new)} listings", now)
            new = []
        todo = {l.ref: l for l in new}
        for (ref,) in self.store.db.execute("SELECT DISTINCT listing_ref FROM revivals WHERE status='deferred' AND reason='quiet_hours'").fetchall():
            l = next((x for x in listings if x.ref == ref), None)
            if l:
                todo[ref] = l
        for l in todo.values():
            r = self.invite(l)
            out["sent"] += r["sent"]; out["deferred"] += r["deferred"]
        return out

    # ---- results
    def stats(self, lead_ids: set[int] | None = None, days: int = 30) -> dict[str, Any]:
        now = self.svc.clock()
        since = (now - timedelta(days=days)).astimezone(timezone.utc).isoformat()
        rows = [dict(r) for r in self.store.db.execute("SELECT * FROM revivals WHERE status='sent' AND ts>=? ORDER BY ts", (since,))]
        if lead_ids is not None:
            rows = [r for r in rows if r["lead_id"] in lead_ids]
        first: dict[int, datetime] = {}
        for r in rows:
            first.setdefault(r["lead_id"], datetime.fromisoformat(r["ts"]))
        replied = booked = 0
        for lid, ts in first.items():
            lead = self.store.get_lead(lid)
            if lead and self._replied_since(lead, ts):
                replied += 1
            if self.store.db.execute("SELECT 1 FROM audit WHERE lead_id=? AND event='booked' AND ts>?", (lid, ts.isoformat())).fetchone():
                booked += 1
        return {"days": days, "invited": len(first), "messages": len(rows), "replied": replied, "booked": booked}
