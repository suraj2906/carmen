"""Voice call logic with no LiveKit dependency, so it is fully unit-testable.

A VoiceCall wraps the same Service that handles WhatsApp. The caller's speech (already
transcribed) goes in, the words to speak come out. Everything else (qualification,
booking, opt-out, handoff, audit, broker alerts) is the shared code path.

Scope: INBOUND calls only. Outbound dialling stays behind compliance.check_voice and is
not wired here.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from .brain import missing_fields, tr
from .models import Intent, Lead, Status
from .phone import normalize_phone
from .service import Service

_DAYS = {"Mon": "Monday", "Tue": "Tuesday", "Wed": "Wednesday", "Thu": "Thursday", "Fri": "Friday", "Sat": "Saturday", "Sun": "Sunday"}
_MONTHS = {"Jan": "January", "Feb": "February", "Mar": "March", "Apr": "April", "May": "May", "Jun": "June",
           "Jul": "July", "Aug": "August", "Sep": "September", "Oct": "October", "Nov": "November", "Dec": "December"}
log = logging.getLogger("carmen.voice.core")
_ENDING = {Status.BOOKED, Status.HANDOFF, Status.OPTED_OUT}

GREETING = {
    "en": "Hello, this is {persona}, the virtual assistant for {agency}. This call may be recorded. {q}",
    "ar": "مرحباً، معك {persona}، المساعد الافتراضي لـ {agency}. قد يتم تسجيل هذه المكالمة. {q}",
}


@dataclass
class VoiceTurn:
    speech: str
    end_call: bool = False


def speakable(text: str) -> str:
    """Rewrite chat text so a TTS voice reads it naturally."""
    t = re.sub(r"^\s*(\d)\.\s*", r"Option \1: ", text, flags=re.M)
    t = t.replace("Reply with 1, 2 or 3, or suggest another time.", "Say one, two or three, or suggest another time.")
    t = t.replace("Please reply 1, 2 or 3.", "Please say one, two or three.")
    t = re.sub(r"\b(Mon|Tue|Wed|Thu|Fri|Sat|Sun)\b", lambda m: _DAYS[m.group(1)], t)
    t = re.sub(r"\b(Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\b", lambda m: _MONTHS[m.group(1)], t)
    t = re.sub(r"\b(\d{1,2}):00 (AM|PM)\b", r"\1 \2", t)
    return re.sub(r"\s*\n+\s*", " ", t).strip()


def normalize_transcript(text: str) -> str:
    """STT quirks: 'a.m.' -> 'am', stray fillers and trailing punctuation."""
    t = re.sub(r"\b([ap])\.\s?m\.?", r"\1m", text, flags=re.I)
    return re.sub(r"\b(um+|uh+|erm)\b[,.]?\s*", "", t, flags=re.I).strip()


class VoiceCall:
    def __init__(self, svc: Service, caller: str, called: str = "", fresh: bool = False):
        self.fresh = fresh                                         # test calls: every call is a brand-new lead
        self.svc = svc
        self.phone = normalize_phone(caller, svc.s.default_cc) or ""
        self.called = called
        self.lead: Lead | None = None
        self._ended = False

    # --------------------------------------------------------------- lifecycle
    def start(self) -> VoiceTurn:
        s, now = self.svc.s, self.svc.clock()
        if not self.phone:                                         # withheld caller ID: nothing to follow up on
            self.svc.store.audit(None, "anonymous_call", self.called, now)
            return VoiceTurn("Hello, this is the virtual assistant for " + s.agency_name +
                             ". I can't see your number, so please message us on WhatsApp or call back with your number visible. Goodbye.", True)
        lead = None if self.fresh else self.svc.store.latest_lead_by_phone(self.phone)
        if lead is None or lead.status in (Status.OPTED_OUT,):
            if lead is not None:                                   # opted out earlier: do not engage
                self.lead = lead
                self.svc.store.audit(lead.id, "call_from_opted_out", "ended politely", now)
                return VoiceTurn("Thanks for calling. Our team will be in touch if needed. Goodbye.", True)
            lead = Lead(id=None, phone=self.phone, source="voice", created_at=now, language="en", name="Test caller" if self.fresh else "")
            lead.assigned_agent = self.svc._assign()
            self.svc.store.save_lead(lead)
            self.svc.crm.push({"event": "lead_created", "lead_id": lead.id, "phone": lead.phone, "source": "voice"})
        self.lead = lead
        if lead.status == Status.HANDOFF:                          # a broker already owns this enquiry: say so, tell them, hang up
            log.info("voice start: lead %s already in handoff; telling the caller and notifying the broker", lead.id)
            self.svc.store.audit(lead.id, "call_from_handoff_lead", "caller told a broker has it", now)
            self.svc._notify_broker(lead, f"{lead.name or lead.phone} called again while waiting for you.")
            text = "Hello, this is " + s.persona + ", the virtual assistant for " + s.agency_name + ". One of our agents already has your enquiry and will contact you shortly. I've let them know you called. Goodbye."
            self._say(text)
            return VoiceTurn(text, True)
        self.svc.store.add_touch(lead.id, "call_in", now, answered=True)   # inbound calls never count toward outbound caps
        self.svc.store.audit(lead.id, "inbound_call", f"to={self.called}", now)
        miss = missing_fields(lead)
        if lead.intent == Intent.UNKNOWN:
            q = "Are you looking to buy or to rent?"
        elif miss:
            q = tr(lead.language, f"q_{miss[0]}")
        else:
            q = "How can I help?"
        text = GREETING.get(lead.language, GREETING["en"]).format(persona=s.persona, agency=s.agency_name, q=q)
        self._say(text)
        return VoiceTurn(text)

    def hear(self, transcript: str) -> VoiceTurn:
        if self.lead is None:
            return VoiceTurn("", True)
        text = normalize_transcript(transcript)
        if not text:
            return VoiceTurn("Sorry, I didn't catch that. Could you say it again?")
        before = self.lead.status
        self.svc._voice = True
        try:
            reply = self.svc.handle_inbound(self.phone, text, channel="voice")
        finally:
            self.svc._voice = False
        lead = self.svc.store.get_lead(self.lead.id)
        self.lead = lead
        if lead.status == Status.BOOKED and before != Status.BOOKED:
            slot = self.svc.store.viewings(lead.assigned_agent)[-1]["start"]
            from datetime import datetime
            from .booking import fmt_slot
            self.svc.confirm_booking_whatsapp(lead, fmt_slot(datetime.fromisoformat(slot), tz=self.svc.s.tz))
        path = getattr(self.svc, "last_path", "?")
        if reply:
            speech = speakable(reply)
        elif lead.status in _ENDING:
            speech = tr(lead.language, "handoff")
        else:
            speech = "Sorry, I didn't catch that. Could you say it again?"
        log.info("voice turn: path=%s status=%s->%s said=%r reply=%r", path, before.value, lead.status.value, text[:80], speech[:80])
        if lead.status == Status.BOOKED and before != Status.BOOKED:
            speech += " I'm also sending the details to your WhatsApp."
        return VoiceTurn(speech, lead.status in _ENDING)

    def end(self, reason: str = "hangup") -> None:
        if self._ended or self.lead is None:
            return
        self._ended = True
        self.svc.store.audit(self.lead.id, "call_ended", reason, self.svc.clock())

    def _say(self, text: str) -> None:
        from .models import Message
        lead, now = self.lead, self.svc.clock()
        self.svc.store.add_message(Message(lead.id, "out", "voice", text, now))
        lead.last_outbound_at = now
        if lead.first_response_at is None:
            lead.first_response_at = now
        self.svc.store.save_lead(lead)
