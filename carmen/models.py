from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any


class Intent(str, Enum):
    BUY = "buy"
    RENT = "rent"
    UNKNOWN = "unknown"


class Status(str, Enum):
    NEW = "new"
    CONTACTED = "contacted"
    QUALIFYING = "qualifying"
    AWAITING_SLOT = "awaiting_slot"
    BOOKED = "booked"
    HANDOFF = "handoff"          # a human must take over
    COLD = "cold"                # follow-up cadence exhausted
    OPTED_OUT = "opted_out"


TERMINAL = {Status.BOOKED, Status.HANDOFF, Status.COLD, Status.OPTED_OUT}


class Action(str, Enum):
    CONTINUE = "continue"
    OFFER_SLOTS = "offer_slots"
    HANDOFF = "handoff"
    STOP = "stop"


QUAL_FIELDS = ("budget_aed", "bedrooms", "area", "timeline", "financing")


@dataclass
class Lead:
    id: int | None
    phone: str                      # E.164, e.g. +971501234567
    name: str = ""
    email: str = ""
    source: str = "unknown"         # propertyfinder | bayut | website | whatsapp | ...
    listing_ref: str = ""
    listing_note: str = ""          # free text from the enquiry
    intent: Intent = Intent.UNKNOWN
    language: str = "en"
    status: Status = Status.NEW
    qualification: dict[str, Any] = field(default_factory=dict)
    offered_slots: list[str] = field(default_factory=list)   # ISO strings
    followup_step: int = 0
    assigned_agent: str = ""
    created_at: datetime | None = None
    first_response_at: datetime | None = None
    last_inbound_at: datetime | None = None
    last_outbound_at: datetime | None = None


@dataclass
class Message:
    lead_id: int
    direction: str                  # in | out
    channel: str                    # whatsapp | voice | email
    body: str
    ts: datetime
    wa_id: str = ""


@dataclass
class AgentTurn:
    reply: str
    updates: dict[str, Any] = field(default_factory=dict)
    action: Action = Action.CONTINUE
    intent: Intent | None = None
    language: str | None = None
