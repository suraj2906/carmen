"""SQLite persistence. One file, no server, easy to back up."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any, Iterable

from .models import Intent, Lead, Message, Status

SCHEMA = """
CREATE TABLE IF NOT EXISTS leads(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  phone TEXT NOT NULL, name TEXT, email TEXT, source TEXT, listing_ref TEXT, listing_note TEXT,
  intent TEXT, language TEXT, status TEXT, qualification TEXT, offered_slots TEXT,
  followup_step INTEGER DEFAULT 0, assigned_agent TEXT,
  created_at TEXT, first_response_at TEXT, last_inbound_at TEXT, last_outbound_at TEXT
);
CREATE INDEX IF NOT EXISTS leads_phone ON leads(phone);
CREATE TABLE IF NOT EXISTS messages(
  id INTEGER PRIMARY KEY AUTOINCREMENT, lead_id INTEGER, direction TEXT, channel TEXT,
  body TEXT, ts TEXT, wa_id TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS messages_wa ON messages(wa_id) WHERE wa_id != '';
CREATE TABLE IF NOT EXISTS touches(          -- every call attempt, for frequency caps
  id INTEGER PRIMARY KEY AUTOINCREMENT, lead_id INTEGER, kind TEXT, ts TEXT, answered INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS viewings(
  id INTEGER PRIMARY KEY AUTOINCREMENT, lead_id INTEGER, agent TEXT, start TEXT, end TEXT, status TEXT
);
CREATE TABLE IF NOT EXISTS dnc(phone TEXT PRIMARY KEY, reason TEXT, ts TEXT);
CREATE TABLE IF NOT EXISTS calls(            -- one row per phone call: what happened, how fast, what it cost
  id INTEGER PRIMARY KEY AUTOINCREMENT, lead_id INTEGER, direction TEXT, phone TEXT, started_at TEXT, ended_at TEXT,
  end_reason TEXT, turns INTEGER DEFAULT 0, misheard INTEGER DEFAULT 0, first_sound_ms TEXT DEFAULT '[]',
  chars_spoken INTEGER DEFAULT 0, outcome TEXT, cost_est REAL DEFAULT 0, recording TEXT, recording_expires TEXT
);
CREATE TABLE IF NOT EXISTS callbacks(          -- calls Carmen should place later (new leads, missed or after-hours calls)
  id INTEGER PRIMARY KEY AUTOINCREMENT, lead_id INTEGER, reason TEXT, due_at TEXT, status TEXT DEFAULT 'pending', created_at TEXT, attempts INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT, lead_id INTEGER, event TEXT, detail TEXT, ts TEXT);
"""

_DT = ("created_at", "first_response_at", "last_inbound_at", "last_outbound_at")


def _iso(d: datetime | None) -> str | None:
    return d.astimezone(timezone.utc).isoformat() if d else None


def _dt(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s) if s else None


class Store:
    def __init__(self, path: str = ":memory:"):
        if path != ":memory:":
            import os
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        if path != ":memory:":
            self.db.execute("PRAGMA journal_mode=WAL")      # API process and voice worker share the file
        self.db.executescript(SCHEMA)

    # ---- leads
    def save_lead(self, lead: Lead) -> Lead:
        vals = dict(
            phone=lead.phone, name=lead.name, email=lead.email, source=lead.source,
            listing_ref=lead.listing_ref, listing_note=lead.listing_note,
            intent=lead.intent.value, language=lead.language, status=lead.status.value,
            qualification=json.dumps(lead.qualification), offered_slots=json.dumps(lead.offered_slots),
            followup_step=lead.followup_step, assigned_agent=lead.assigned_agent,
            **{k: _iso(getattr(lead, k)) for k in _DT},
        )
        if lead.id is None:
            cols = ",".join(vals)
            cur = self.db.execute(f"INSERT INTO leads({cols}) VALUES({','.join('?'*len(vals))})", list(vals.values()))
            lead.id = cur.lastrowid
        else:
            sets = ",".join(f"{k}=?" for k in vals)
            self.db.execute(f"UPDATE leads SET {sets} WHERE id=?", [*vals.values(), lead.id])
        self.db.commit()
        return lead

    def _row_to_lead(self, r: sqlite3.Row) -> Lead:
        return Lead(
            id=r["id"], phone=r["phone"], name=r["name"] or "", email=r["email"] or "",
            source=r["source"] or "", listing_ref=r["listing_ref"] or "", listing_note=r["listing_note"] or "",
            intent=Intent(r["intent"] or "unknown"), language=r["language"] or "en",
            status=Status(r["status"] or "new"), qualification=json.loads(r["qualification"] or "{}"),
            offered_slots=json.loads(r["offered_slots"] or "[]"), followup_step=r["followup_step"] or 0,
            assigned_agent=r["assigned_agent"] or "",
            **{k: _dt(r[k]) for k in _DT},
        )

    def get_lead(self, lead_id: int) -> Lead | None:
        r = self.db.execute("SELECT * FROM leads WHERE id=?", (lead_id,)).fetchone()
        return self._row_to_lead(r) if r else None

    def latest_lead_by_phone(self, phone: str) -> Lead | None:
        r = self.db.execute("SELECT * FROM leads WHERE phone=? ORDER BY id DESC LIMIT 1", (phone,)).fetchone()
        return self._row_to_lead(r) if r else None

    def all_leads(self) -> list[Lead]:
        return [self._row_to_lead(r) for r in self.db.execute("SELECT * FROM leads ORDER BY id")]

    # ---- messages
    def add_message(self, m: Message) -> bool:
        """Returns False if a message with the same wa_id was already stored (webhook retry)."""
        try:
            self.db.execute(
                "INSERT INTO messages(lead_id,direction,channel,body,ts,wa_id) VALUES(?,?,?,?,?,?)",
                (m.lead_id, m.direction, m.channel, m.body, _iso(m.ts), m.wa_id),
            )
            self.db.commit()
            return True
        except sqlite3.IntegrityError:
            return False

    def history(self, lead_id: int) -> list[Message]:
        rows = self.db.execute("SELECT * FROM messages WHERE lead_id=? ORDER BY id", (lead_id,))
        return [Message(r["lead_id"], r["direction"], r["channel"], r["body"], _dt(r["ts"]), r["wa_id"] or "") for r in rows]

    # ---- call attempts (for frequency caps)
    def add_touch(self, lead_id: int, kind: str, ts: datetime, answered: bool = False) -> None:
        self.db.execute("INSERT INTO touches(lead_id,kind,ts,answered) VALUES(?,?,?,?)", (lead_id, kind, _iso(ts), int(answered)))
        self.db.commit()

    def touches(self, lead_id: int, kind: str = "call") -> list[tuple[datetime, bool]]:
        rows = self.db.execute("SELECT ts, answered FROM touches WHERE lead_id=? AND kind=? ORDER BY ts", (lead_id, kind))
        return [(_dt(r["ts"]), bool(r["answered"])) for r in rows]

    # ---- DNC / opt-out
    def add_dnc(self, phone: str, reason: str, ts: datetime) -> None:
        self.db.execute("INSERT OR REPLACE INTO dnc(phone,reason,ts) VALUES(?,?,?)", (phone, reason, _iso(ts)))
        self.db.commit()

    def in_dnc(self, phone: str) -> bool:
        return self.db.execute("SELECT 1 FROM dnc WHERE phone=?", (phone,)).fetchone() is not None

    # ---- viewings
    def add_viewing(self, lead_id: int, agent: str, start: datetime, end: datetime) -> None:
        self.db.execute("INSERT INTO viewings(lead_id,agent,start,end,status) VALUES(?,?,?,?,'booked')", (lead_id, agent, _iso(start), _iso(end)))
        self.db.commit()

    def viewings(self, agent: str | None = None) -> list[dict[str, Any]]:
        q, a = "SELECT * FROM viewings WHERE status='booked'", []
        if agent is not None:
            q += " AND agent=?"; a.append(agent)
        return [dict(r) for r in self.db.execute(q, a)]

    def viewings_all(self) -> list[dict[str, Any]]:
        return [dict(r) for r in self.db.execute("SELECT * FROM viewings ORDER BY start")]

    # ---- call log
    def start_call(self, lead_id: int | None, direction: str, phone: str, ts: datetime) -> int:
        cur = self.db.execute("INSERT INTO calls(lead_id,direction,phone,started_at) VALUES(?,?,?,?)", (lead_id, direction, phone, _iso(ts)))
        self.db.commit()
        return cur.lastrowid

    def update_call(self, call_id: int, **fields: Any) -> None:
        if "first_sound_ms" in fields and not isinstance(fields["first_sound_ms"], str):
            fields["first_sound_ms"] = json.dumps(fields["first_sound_ms"])
        for k in ("ended_at", "recording_expires"):
            if isinstance(fields.get(k), datetime):
                fields[k] = _iso(fields[k])
        sets = ",".join(f"{k}=?" for k in fields)
        self.db.execute(f"UPDATE calls SET {sets} WHERE id=?", [*fields.values(), call_id])
        self.db.commit()

    def calls(self, limit: int = 100) -> list[dict[str, Any]]:
        rows = self.db.execute("""SELECT c.*, l.name AS lead_name, l.status AS lead_status FROM calls c
                                  LEFT JOIN leads l ON l.id = c.lead_id ORDER BY c.id DESC LIMIT ?""", (limit,))
        out = []
        for r in rows:
            d = dict(r)
            d["first_sound_ms"] = json.loads(d.get("first_sound_ms") or "[]")
            out.append(d)
        return out

    # ---- callbacks (outbound calls waiting for a legal window)
    def add_callback(self, lead_id: int, reason: str, due_at: datetime, created_at: datetime) -> int:
        cur = self.db.execute("INSERT INTO callbacks(lead_id,reason,due_at,created_at) VALUES(?,?,?,?)", (lead_id, reason, _iso(due_at), _iso(created_at)))
        self.db.commit()
        return cur.lastrowid

    def due_callbacks(self, now: datetime) -> list[dict[str, Any]]:
        rows = self.db.execute("SELECT * FROM callbacks WHERE status='pending' ORDER BY due_at")
        return [dict(r) for r in rows if _dt(r["due_at"]) <= now]

    def set_callback(self, cb_id: int, status: str, due_at: datetime | None = None) -> None:
        if due_at is not None:
            self.db.execute("UPDATE callbacks SET status=?, due_at=?, attempts=attempts+1 WHERE id=?", (status, _iso(due_at), cb_id))
        else:
            self.db.execute("UPDATE callbacks SET status=?, attempts=attempts+1 WHERE id=?", (status, cb_id))
        self.db.commit()

    def callbacks(self) -> list[dict[str, Any]]:
        return [dict(r) for r in self.db.execute("SELECT * FROM callbacks ORDER BY id DESC LIMIT 100")]

    # ---- audit trail (every automated decision is explainable)
    def audit(self, lead_id: int | None, event: str, detail: str, ts: datetime) -> None:
        self.db.execute("INSERT INTO audit(lead_id,event,detail,ts) VALUES(?,?,?,?)", (lead_id, event, detail, _iso(ts)))
        self.db.commit()

    def audit_log(self, lead_id: int) -> list[dict[str, Any]]:
        return [dict(r) for r in self.db.execute("SELECT * FROM audit WHERE lead_id=? ORDER BY id", (lead_id,))]
