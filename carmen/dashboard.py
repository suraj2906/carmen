"""Broker dashboard backend: login, read endpoints for the UI, and the static app at /app.

Auth: a signed cookie (HMAC, 7 days). Users live in the `users` table; the owner account is
created from CARMEN_ADMIN_USER / CARMEN_ADMIN_PASSWORD on start. Agents see only their own leads.
The older X-Carmen-Key header still works on every route, as a service credential (role owner).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median
from typing import Any

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .brain import missing_fields
from .models import Lead, Status

COOKIE = "carmen_session"
TTL = 7 * 86400
WEB_DIR = Path(__file__).parent / "web"
USERS_SCHEMA = "CREATE TABLE IF NOT EXISTS users(username TEXT PRIMARY KEY, pw_hash TEXT, role TEXT, agent_name TEXT)"


def hash_pw(pw: str, salt: bytes | None = None) -> str:
    salt = salt or os.urandom(16)
    h = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, 200_000)
    return f"{salt.hex()}${h.hex()}"


def check_pw(pw: str, stored: str) -> bool:
    try:
        salt, h = stored.split("$")
        return hmac.compare_digest(hash_pw(pw, bytes.fromhex(salt)).split("$")[1], h)
    except ValueError:
        return False


class Login(BaseModel):
    username: str
    password: str


HANDOFF_WHY = {
    "customer_asked_for_human": "The lead asked to speak to a person.",
    "brain_requested": "Carmen judged this conversation needs a broker.",
    "qualified_no_slots": "The lead is fully qualified, but no viewing slots were free.",
    "customer_wants_other_time": "The lead wants a viewing time that was not on offer.",
    "slot_unclear_after_retries": "Carmen could not make out which viewing time the lead wanted.",
    "message_after_booking": "The lead wrote again after booking, probably to change or cancel.",
}


def handoff_why(code: str) -> str:
    return HANDOFF_WHY.get(code, code.replace("_", " ").capitalize() + "." if code else "")


def _aware(d: datetime | None) -> datetime | None:
    return d.replace(tzinfo=timezone.utc) if d and d.tzinfo is None else d


def install(app: FastAPI, svc, s) -> None:
    store = svc.store
    store.db.execute(USERS_SCHEMA)
    store.db.commit()
    admin, admin_pw = os.environ.get("CARMEN_ADMIN_USER", "owner"), os.environ.get("CARMEN_ADMIN_PASSWORD", "")
    if admin_pw:                                           # (re)set the owner from env on every start
        store.db.execute("INSERT OR REPLACE INTO users VALUES(?,?,?,?)", (admin, hash_pw(admin_pw), "owner", ""))
        store.db.commit()
    secret = (os.environ.get("CARMEN_SESSION_SECRET") or s.intake_key).encode()

    def sign(payload: dict) -> str:
        raw = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode()
        return raw + "." + hmac.new(secret, raw.encode(), hashlib.sha256).hexdigest()

    def unsign(tok: str) -> dict | None:
        raw, _, sig = tok.partition(".")
        if not hmac.compare_digest(sig, hmac.new(secret, raw.encode(), hashlib.sha256).hexdigest()):
            return None
        d = json.loads(base64.urlsafe_b64decode(raw))
        return d if d.get("exp", 0) > time.time() else None

    def current(request: Request, x_carmen_key: str | None = Header(default=None)) -> dict:
        if x_carmen_key and hmac.compare_digest(x_carmen_key, s.intake_key):
            return {"u": "service", "role": "owner", "agent": ""}
        tok = request.cookies.get(COOKIE)
        d = unsign(tok) if tok else None
        if not d:
            raise HTTPException(401, "not signed in")
        return d

    # ---- auth
    r = APIRouter()

    @r.post("/auth/login")
    def login(body: Login, response: Response) -> dict[str, Any]:
        row = store.db.execute("SELECT * FROM users WHERE username=?", (body.username.strip(),)).fetchone()
        if not row or not check_pw(body.password, row["pw_hash"]):
            raise HTTPException(401, "wrong username or password")
        tok = sign({"u": row["username"], "role": row["role"], "agent": row["agent_name"], "exp": time.time() + TTL})
        response.set_cookie(COOKIE, tok, max_age=TTL, httponly=True, samesite="lax", secure=bool(os.environ.get('RENDER')))
        return {"username": row["username"], "role": row["role"]}

    @r.post("/auth/logout")
    def logout(response: Response) -> dict[str, bool]:
        response.delete_cookie(COOKIE)
        return {"ok": True}

    @r.get("/me")
    def me(u: dict = Depends(current)) -> dict[str, Any]:
        return {"username": u["u"], "role": u["role"], "agent": u.get("agent", ""), "agency": s.agency_name, "persona": s.persona,
                "currency": s.currency, "rent_period": s.rent_period, "tz": s.timezone,
                "whatsapp_live": not getattr(svc.wa, "dry_run", True), "brokers": [n for n, _ in svc.brokers]}

    # ---- helpers
    def visible(u: dict) -> list[Lead]:
        ls = store.all_leads()
        return [l for l in ls if l.assigned_agent == u["agent"]] if u["role"] == "agent" and u.get("agent") else ls

    def reply_secs(l: Lead) -> int | None:
        return round((_aware(l.first_response_at) - _aware(l.created_at)).total_seconds()) if l.first_response_at and l.created_at else None

    def last_activity(l: Lead) -> str | None:
        ds = [_aware(d) for d in (l.created_at, l.last_inbound_at, l.last_outbound_at) if d]
        return max(ds).isoformat() if ds else None

    def money(n: float) -> str:
        n = int(n)
        if s.currency == "INR":
            return f"Rs {round(n / 1e7, 2):g} Cr" if n >= 10_000_000 else f"Rs {round(n / 1e5, 1):g} L" if n >= 100_000 else f"Rs {n:,}"
        return f"{s.currency} {n:,}"

    def display_name(l: Lead) -> str:
        if l.name:
            return l.name
        return "Test caller" if re.fullmatch(r"\+?(91|971)?0{6,}", l.phone or "") else ""

    def row(l: Lead) -> dict[str, Any]:
        q = l.qualification
        return {"id": l.id, "name": display_name(l), "phone": l.phone, "source": l.source, "listing": l.listing_ref, "status": l.status.value,
                "intent": l.intent.value, "language": l.language, "agent": l.assigned_agent, "qualification": q,
                "missing": missing_fields(l), "created_at": _aware(l.created_at).isoformat() if l.created_at else None,
                "first_reply_seconds": reply_secs(l), "last_activity": last_activity(l)}

    # ---- leads
    @r.get("/leads")
    def leads(status: str = "", q: str = "", agent: str = "", limit: int = 100, offset: int = 0, u: dict = Depends(current)) -> list[dict[str, Any]]:
        out = visible(u)
        if status:
            out = [l for l in out if l.status.value == status]
        if agent:
            out = [l for l in out if l.assigned_agent == agent]
        if q:
            ql = q.lower()
            out = [l for l in out if ql in (l.name or "").lower() or ql in l.phone or ql in (l.listing_ref or "").lower() or ql in json.dumps(l.qualification).lower()]
        out.sort(key=lambda l: (l.status != Status.HANDOFF, -(datetime.fromisoformat(last_activity(l) or "1970-01-01T00:00:00+00:00").timestamp())))
        return [row(l) for l in out[offset:offset + max(1, min(limit, 500))]]

    @r.get("/leads/counts")
    def counts(u: dict = Depends(current)) -> dict[str, int]:
        c = Counter(l.status.value for l in visible(u))
        return {"all": sum(c.values()), **dict(c)}

    def own(lead_id: int, u: dict) -> Lead:
        l = store.get_lead(lead_id)
        if not l or (u["role"] == "agent" and u.get("agent") and l.assigned_agent != u["agent"]):
            raise HTTPException(404)
        return l

    @r.get("/leads/{lead_id}")
    def lead_detail(lead_id: int, u: dict = Depends(current)) -> dict[str, Any]:
        l = own(lead_id, u)
        audit = store.audit_log(lead_id)
        handoff = next((a for a in reversed(audit) if a["event"] == "handoff"), None)
        vw = [v for v in store.viewings_all() if v["lead_id"] == lead_id]
        d = row(l)
        d.update(email=l.email, listing_note=l.listing_note, offered_slots=l.offered_slots, viewings=vw, audit=audit,
                 brief=brief(l, handoff["detail"] if handoff else ""), handoff_code=handoff["detail"] if handoff else "")
        return d

    def brief(l: Lead, code: str) -> dict[str, Any]:
        q = l.qualification
        who = display_name(l) or l.phone
        bits = [f"{who} wants to {l.intent.value}" if l.intent.value != "unknown" else f"{who} enquired"]
        if q.get("bedrooms"): bits.append(f"{q['bedrooms']} bedroom")
        if q.get("area"): bits.append(f"in {q['area']}")
        if q.get("budget_aed"): bits.append(f"budget {money(q['budget_aed'])}")
        if q.get("timeline"): bits.append(f"timeline {q['timeline']}")
        if q.get("financing"): bits.append(q["financing"])
        return {"summary": ", ".join(bits) + ".", "handoff_reason": handoff_why(code), "listing": l.listing_ref, "missing": missing_fields(l)}

    @r.get("/leads/{lead_id}/transcript")
    def transcript(lead_id: int, u: dict = Depends(current)) -> dict[str, Any]:
        own(lead_id, u)
        return {"messages": [{"dir": m.direction, "channel": m.channel, "body": m.body, "ts": m.ts.isoformat()} for m in store.history(lead_id)],
                "audit": store.audit_log(lead_id)}

    # ---- calls (the voice call log: how fast, how clear, what it cost)
    def my_calls(u: dict) -> list[dict[str, Any]]:
        ids = {l.id: l for l in visible(u)}
        out = []
        for c in store.calls(200):
            l = ids.get(c["lead_id"])
            if l is None:
                continue
            ms = c["first_sound_ms"]
            out.append({"id": c["id"], "lead_id": c["lead_id"], "lead_name": display_name(l) or l.phone, "direction": c["direction"], "started_at": c["started_at"],
                        "ended_at": c["ended_at"], "end_reason": c["end_reason"] or "", "turns": c["turns"] or 0, "misheard": c["misheard"] or 0,
                        "first_sound_ms": ms, "median_first_sound_ms": sorted(ms)[len(ms) // 2] if ms else None,
                        "outcome": c["outcome"] or "", "cost_est": c["cost_est"] or 0, "recorded": bool(c["recording"])})
        return out

    @r.get("/calls")
    def calls(u: dict = Depends(current)) -> list[dict[str, Any]]:
        return my_calls(u)

    @r.get("/calls/summary")
    def calls_summary(u: dict = Depends(current)) -> dict[str, Any]:
        cs = my_calls(u)
        allms = sorted(m for c in cs for m in c["first_sound_ms"])
        turns = sum(c["turns"] for c in cs)
        return {"calls": len(cs), "median_first_sound_ms": allms[len(allms) // 2] if allms else None,
                "p90_first_sound_ms": allms[int(len(allms) * 0.9)] if allms else None,
                "misheard_pct": round(100 * sum(c["misheard"] for c in cs) / turns) if turns else None,
                "booked": sum(1 for c in cs if c["outcome"] == "booked"), "handoff": sum(1 for c in cs if c["outcome"] == "handoff"),
                "cost_est": round(sum(c["cost_est"] for c in cs), 2)}

    # ---- revive (Lead Resurrection: new listings matched against old leads)
    @r.get("/revive")
    def revive(u: dict = Depends(current)) -> dict[str, Any]:
        rv, now = svc.reviver, svc.clock()
        leads = visible(u)
        seen = {row["ref"]: row["first_seen"] for row in store.db.execute("SELECT * FROM listings_seen")}
        sent = Counter(row["listing_ref"] for row in store.db.execute("SELECT listing_ref FROM revivals WHERE status='sent'"))
        out = []
        for l in rv.listings():
            ready, held = rv.matches(l, leads, now) if l.available else ([], [])
            fs = seen.get(l.ref)
            out.append({"ref": l.ref, "title": l.title, "area": l.area, "bedrooms": l.bedrooms, "price": l.price_text, "deal": l.deal,
                        "status": l.status or "available", "available": l.available, "first_seen": fs,
                        "is_new": bool(fs and now - datetime.fromisoformat(fs) < timedelta(days=7)), "invited": sent.get(l.ref, 0),
                        "matches": [{"lead_id": m.lead.id, "name": display_name(m.lead) or m.lead.phone, "score": m.score, "why": m.reasons,
                                     "status": m.lead.status.value, "last_activity": last_activity(m.lead)} for m in ready],
                        "held": [{"lead_id": m.lead.id, "name": display_name(m.lead) or m.lead.phone, "why": why} for m, why in held]})
        out.sort(key=lambda x: (not x["available"], -len(x["matches"])))
        return {"mode": s.revive_mode, "can_send": s.revive_mode != "off" and u["role"] == "owner", "listings_file": bool(s.listings_file),
                "whatsapp_live": not getattr(svc.wa, "dry_run", True), "listings": out,
                "stats": rv.stats({l.id for l in leads})}

    @r.post("/revive/{ref}/send")
    def revive_send(ref: str, body: dict[str, Any] | None = None, u: dict = Depends(current)) -> dict[str, Any]:
        if u["role"] != "owner":
            raise HTTPException(403, "only the owner can send invitations")
        if s.revive_mode == "off":
            raise HTTPException(409, "sending is off (CARMEN_REVIVE=off); see docs/10-lead-resurrection.md")
        l = next((x for x in svc.reviver.listings() if x.ref == ref), None)
        if l is None:
            raise HTTPException(404, "no such listing")
        ids = (body or {}).get("lead_ids")
        return svc.reviver.invite(l, [int(i) for i in ids] if isinstance(ids, list) else None)

    # ---- viewings
    @r.get("/viewings")
    def viewings(frm: str = "", to: str = "", agent: str = "", u: dict = Depends(current)) -> list[dict[str, Any]]:
        ids = {l.id: l for l in visible(u)}
        out = []
        for v in store.viewings_all():
            if v["lead_id"] not in ids or (agent and v["agent"] != agent):
                continue
            if (frm and v["start"] < frm) or (to and v["start"] > to):
                continue
            l = ids[v["lead_id"]]
            out.append({**v, "lead_name": l.name or l.phone, "listing": l.listing_ref})
        return sorted(out, key=lambda v: v["start"])

    # ---- stats
    @r.get("/stats")
    def stats(range_: str = Query("7d", alias="range"), u: dict = Depends(current)) -> dict[str, Any]:
        days = {"today": 1, "7d": 7, "30d": 30}.get(range_, 7)
        now = svc.clock()
        tz = s.tz
        since = now - timedelta(days=days)
        prev = since - timedelta(days=days)
        allv = visible(u)
        cur = [l for l in allv if l.created_at and _aware(l.created_at) >= since]
        old = [l for l in allv if l.created_at and prev <= _aware(l.created_at) < since]
        resp = [x for x in map(reply_secs, cur) if x is not None]
        start, end = s.voice_window
        after = sum(1 for l in cur if not (start <= _aware(l.created_at).astimezone(tz).time() < end))
        fin = Counter()
        for l in cur:
            if l.intent.value == "rent": fin["renter"] += 1
            else: fin[l.qualification.get("financing", "unknown")] += 1
        per_day: dict[str, int] = {}
        for i in range(days):
            per_day[(now - timedelta(days=days - 1 - i)).astimezone(tz).date().isoformat()] = 0
        for l in cur:
            k = _aware(l.created_at).astimezone(tz).date().isoformat()
            if k in per_day: per_day[k] += 1
        ids = {l.id for l in allv}
        vcount = sum(1 for v in store.viewings_all() if v["lead_id"] in ids and v["start"] >= since.isoformat())
        feed = []
        for l in sorted(allv, key=lambda l: last_activity(l) or "", reverse=True)[:12]:
            feed.append({"lead_id": l.id, "name": l.name or l.phone, "status": l.status.value, "source": l.source, "ts": last_activity(l),
                         "what": (f"{l.intent.value} enquiry" if l.intent.value != "unknown" else f"New enquiry via {l.source}") + (f" · {l.listing_ref}" if l.listing_ref else "")})
        waiting = [{"id": l.id, "name": l.name or l.phone, "agent": l.assigned_agent, "since": last_activity(l),
                    "why": handoff_why(next((a["detail"] for a in reversed(store.audit_log(l.id)) if a["event"] == "handoff"), ""))}
                   for l in allv if l.status == Status.HANDOFF]
        rate = lambda xs: round(100 * sum(1 for x in xs if x <= 60) / len(xs)) if xs else None
        return {
            "range": range_, "days": days, "new_leads": len(cur), "new_leads_prev": len(old),
            "median_first_reply_seconds": round(median(resp)) if resp else None, "answered_within_60s_pct": rate(resp),
            "viewings_booked": vcount, "handed_to_broker": sum(1 for l in cur if l.status == Status.HANDOFF),
            "after_hours_leads": after, "after_hours_pct": round(100 * after / len(cur)) if cur else None,
            "buyer_quality": dict(fin), "per_day": per_day, "sources": dict(Counter(l.source for l in cur)),
            "statuses": dict(Counter(l.status.value for l in cur)), "activity": feed, "waiting_on_you": waiting,
        }

    app.include_router(r)

    # ---- static app
    if WEB_DIR.exists():
        app.mount("/app/static", StaticFiles(directory=WEB_DIR), name="web")

        @app.get("/app", include_in_schema=False)
        @app.get("/app/", include_in_schema=False)
        def spa() -> FileResponse:
            return FileResponse(WEB_DIR / "index.html")

        @app.get("/", include_in_schema=False)
        def root() -> FileResponse:
            return FileResponse(WEB_DIR / "landing.html")
