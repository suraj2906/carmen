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

from .brain import MARKET, missing_fields, tr
from .models import Intent, Lead, Status
from .phone import is_stand_in, normalize_phone
from .service import Service

_DAYS = {"Mon": "Monday", "Tue": "Tuesday", "Wed": "Wednesday", "Thu": "Thursday", "Fri": "Friday", "Sat": "Saturday", "Sun": "Sunday"}
_MONTHS = {"Jan": "January", "Feb": "February", "Mar": "March", "Apr": "April", "May": "May", "Jun": "June",
           "Jul": "July", "Aug": "August", "Sep": "September", "Oct": "October", "Nov": "November", "Dec": "December"}
log = logging.getLogger("carmen.voice.core")
_ENDING = {Status.BOOKED, Status.HANDOFF, Status.OPTED_OUT}

# {rec} is the recording notice: present only when recording is really switched on (CARMEN_RECORD_CALLS)
GREETING = {
    "en": "Hello, this is {persona}, the virtual assistant for {agency}.{rec} {q}",
    "ar": "مرحباً، معك {persona}، المساعد الافتراضي لـ {agency}.{rec} {q}",
    "hi": "नमस्ते, मैं {persona} बोल रही हूँ, {agency} की virtual assistant।{rec} {q}",
}
RECORD_NOTICE = {"en": " This call may be recorded.", "ar": " قد يتم تسجيل هذه المكالمة.", "hi": " यह call record की जा सकती है।"}


def estimate_cost(seconds: float, chars: int, turns: int) -> float:
    """Rough USD for one call from list prices (hearing per minute, speaking per character, brain per turn). An estimate, not an invoice."""
    import os
    stt = float(os.environ.get("CARMEN_COST_STT_PER_MIN", "0.0058"))
    tts = float(os.environ.get("CARMEN_COST_TTS_PER_1K_CHARS", "0.05"))
    brain = float(os.environ.get("CARMEN_COST_BRAIN_PER_TURN", "0.0004"))
    return seconds / 60 * stt + chars / 1000 * tts + turns * brain


@dataclass
class VoiceTurn:
    speech: str
    end_call: bool = False
    transfer_to: str = ""            # a broker's number to ring through the SIP trunk (CARMEN_LIVE_TRANSFER)


def _say_amount(n: int, cur: str) -> str:
    """85 lakh / 1.2 crore for rupees, 1.5 million for dirhams: how a person says a price."""
    if cur in ("INR", "Rs", "₹"):
        if n >= 10_000_000: return f"{round(n / 10_000_000, 2):g} crore rupees"
        if n >= 100_000: return f"{round(n / 100_000, 2):g} lakh rupees"
        return f"{n} rupees"
    if n >= 1_000_000: return f"{round(n / 1_000_000, 2):g} million dirhams"
    if n >= 1_000: return f"{round(n / 1_000, 1):g} thousand dirhams"
    return f"{n} dirhams"


_AMOUNT = re.compile(r"(?:\b(?:AED|INR|Rs\.?|Dhs?)\s*|₹\s*)?\b(\d{1,3}(?:,\d{2,3})+|\d{6,})\b(?:\s*(?:AED|INR|rupees|dirhams?))?", re.I)


def speak_money(text: str) -> str:
    """Rewrite big numbers in a reply as lakh/crore (rupees) or million (dirhams) so the voice does not read digits out."""
    def one(m: re.Match) -> str:
        n = int(m.group(1).replace(",", ""))
        return _say_amount(n, MARKET["cur"]) if n >= 100_000 else m.group(0)
    return _AMOUNT.sub(one, text)


_NAME_INTRO = re.compile(r"(?:my name is|my name's|this is|i am|i'm|it's|its|mera naam|मेरा नाम|naam)\s+([A-Za-z\u0900-\u097F][\w\u0900-\u097F'\-]*(?:\s+[A-Za-z\u0900-\u097F][\w\u0900-\u097F'\-]*)?)", re.I)
_NOT_NAME = {"buy", "rent", "flat", "apartment", "house", "bhk", "bedroom", "yes", "no", "hello", "hi", "hey", "haan", "nahi", "ok", "okay", "kharidna", "kiraye",
             "looking", "want", "need", "property", "villa", "studio", "interested", "enquiry", "inquiry", "sorry", "what", "who", "why", "how", "wait", "hold"}


def extract_name(text: str) -> str | None:
    """A caller's name from 'my name is Rohan', 'Rohan here' or just 'Rohan Mehta'; None when the reply is about something else."""
    t = text.strip(" .,!?")
    m = _NAME_INTRO.search(t)
    cand = m.group(1) if m else None
    if cand is None:
        words = t.split()
        m2 = re.fullmatch(r"([A-Za-z\u0900-\u097F][\w\u0900-\u097F'\-]*(?:\s+[A-Za-z\u0900-\u097F][\w\u0900-\u097F'\-]*)?)\s+(?:here|bol raha hoon|bol raha hun|bol rahi hoon|speaking)", t, re.I)
        if m2:
            cand = m2.group(1)
        elif 1 <= len(words) <= 3 and all(re.fullmatch(r"[A-Za-z\u0900-\u097F'\-]+", w) for w in words):
            cand = t
    if not cand:
        return None
    parts = [w for w in cand.split() if w.lower() not in _NOT_NAME]
    if not parts or len(parts) != len(cand.split()) or len(parts) > 3:
        return None
    return " ".join(w[:1].upper() + w[1:] for w in parts)[:40]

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
        # a test call's stand-in number (all zeros) is kept as given; a real caller's number must be valid
        self.phone = normalize_phone(caller, svc.s.default_cc) or (caller if is_stand_in(caller) else "")
        self.called = called
        self.lead: Lead | None = None
        self._ended = False
        self.call_id: int | None = None
        self.turns = 0
        self.misheard = 0
        self.chars = 0
        self.latencies_ms: list[int] = []
        self._awaiting_name = False
        self._started = None
        self.sent_whatsapp = False

    # --------------------------------------------------------------- lifecycle
    def start(self) -> VoiceTurn:
        s, now = self.svc.s, self.svc.clock()
        self._started = now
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
        self.call_id = self.svc.store.start_call(lead.id, "in", self.phone, now)
        self.svc.store.add_touch(lead.id, "call_in", now, answered=True)   # inbound calls never count toward outbound caps
        self.svc.store.audit(lead.id, "inbound_call", f"to={self.called}", now)
        lang = lead.language if lead.language in GREETING else "en"
        self._awaiting_name = s.ask_name and lead.name in ("", "Test caller")
        q = tr(lang, "ask_name") if self._awaiting_name else self._next_question(lead)
        rec = RECORD_NOTICE.get(lang, RECORD_NOTICE["en"]) if s.record_calls else ""
        text = GREETING[lang].format(persona=s.persona, agency=s.agency_name, rec=rec, q=q)
        self._say(text)
        return VoiceTurn(text)

    def _next_question(self, lead: Lead) -> str:
        miss = missing_fields(lead)
        if lead.intent == Intent.UNKNOWN:
            return "Are you looking to buy or to rent?" if lead.language != "hi" else "आप buy करना चाहते हैं या rent पर लेना चाहते हैं?"
        if miss:
            return tr(lead.language, f"q_{miss[0]}")
        return "How can I help?"

    def note_latency(self, ms: int) -> None:
        """Milliseconds from the caller stopping to Carmen's first sound (measured by the voice worker)."""
        self.latencies_ms.append(int(ms))

    def hear(self, transcript: str, emit=None) -> VoiceTurn:
        """One caller turn. emit(text), if given, receives the first sentences while the rest is still being written
        (called from this thread); the returned VoiceTurn then holds only what is left to say."""
        if self.lead is None:
            return VoiceTurn("", True)
        text = normalize_transcript(transcript)
        lang = self.lead.language
        if not text:
            self.misheard += 1
            return VoiceTurn(tr(lang, "didnt_catch"))
        self.turns += 1
        s = self.svc.s
        if self.turns > s.max_call_turns:                          # a call that never finishes is handed to a person
            self.svc._handoff(self.lead, "call_too_long", "")
            speech = tr(lang, "call_long")
            self._say(speech)
            return VoiceTurn(speech, True, self._transfer_target(Status.QUALIFYING))
        if self._awaiting_name:                                    # the greeting asked for a name
            self._awaiting_name = False
            nm = extract_name(text)
            if nm:
                self.lead.name = nm
                self.svc.store.save_lead(self.lead)
                speech = tr(lang, "thanks_name", name=nm.split(" ")[0]) + " " + self._next_question(self.lead)
                self._say(speech)
                return VoiceTurn(speech)
        before = self.lead.status
        spoken: list[str] = []
        cb = None
        if emit is not None:
            def cb(sentence: str) -> None:
                part = speak_money(speakable(sentence))
                spoken.append(part)
                emit(part)
        self.svc._voice = True
        try:
            reply = self.svc.handle_inbound(self.phone, text, channel="voice", on_sentence=cb)
        finally:
            self.svc._voice = False
        lead = self.svc.store.get_lead(self.lead.id)
        self.lead = lead
        lang = lead.language
        if lead.status == Status.BOOKED and before != Status.BOOKED:
            slot = self.svc.store.viewings(lead.assigned_agent)[-1]["start"]
            from datetime import datetime
            from .booking import fmt_slot
            self.sent_whatsapp = self.svc.confirm_booking_whatsapp(lead, fmt_slot(datetime.fromisoformat(slot), tz=self.svc.s.tz))
        path = getattr(self.svc, "last_path", "?")
        if reply:
            speech = speak_money(speakable(reply))
        elif lead.status in _ENDING:
            speech = tr(lang, "handoff")
        else:
            speech = tr(lang, "didnt_catch")
        if "unclear" in path or speech == tr(lang, "didnt_catch"):
            self.misheard += 1
        log.info("voice turn: path=%s status=%s->%s said=%r reply=%r", path, before.value, lead.status.value, text[:80], speech[:80])
        if lead.status == Status.BOOKED and before != Status.BOOKED and self.sent_whatsapp:
            speech += tr(lang, "wa_promise")                       # only promise what was really sent
        transfer = ""
        if lead.status == Status.HANDOFF and before != Status.HANDOFF:
            transfer = self._transfer_target(lead.status)
            if transfer:
                speech = tr(lang, "transfer_now", agent=lead.assigned_agent or "an agent")
        if spoken:                                                 # the first sentences were already spoken: say only the rest
            early = " ".join(spoken)
            speech = speech[len(early):].strip() if speech.startswith(early) else ""
        self.chars += len(" ".join(spoken)) + len(speech)
        return VoiceTurn(speech, lead.status in _ENDING, transfer)

    def _transfer_target(self, status) -> str:
        """The broker's number when live transfer is switched on, else ''."""
        if not self.svc.s.live_transfer or self.lead is None:
            return ""
        return self.svc.broker_phone(self.lead)

    def backend_trouble(self) -> VoiceTurn:
        """The brain or a service failed or took too long: tell the caller honestly, hand to a person and end the call."""
        lang = self.lead.language if self.lead else "en"
        if self.lead is not None:
            try:
                self.svc._handoff(self.lead, "voice_backend_trouble", "")
            except Exception:
                log.exception("handoff after a backend failure also failed")
        speech = tr(lang, "backend_trouble")
        if self.lead is not None:
            self._say(speech)
        return VoiceTurn(speech, True)

    def start_outbound(self, lead_id: int) -> VoiceTurn:
        """Opening for a call Carmen places (callback to a new lead or a missed call). Re-checks the calling rules first;
        discloses that it is an AI assistant, and says how to stop the calls."""
        s, now = self.svc.s, self.svc.clock()
        lead = self.svc.store.get_lead(lead_id)
        if lead is None:
            return VoiceTurn("", True)
        self.lead, self.phone = lead, lead.phone
        self._started = now
        dec = self.svc.compliance.check_voice(lead, now)
        if not dec.allowed and dec.reason != "daily_cap":          # the attempt itself was already counted when it was placed
            self.svc.store.audit(lead.id, "outbound_call_refused", dec.reason, now)
            return VoiceTurn("", True)
        self.call_id = self.svc.store.start_call(lead.id, "out", lead.phone, now)
        self.svc.store.audit(lead.id, "outbound_call", "answered", now)
        lang = lead.language if lead.language in GREETING else "en"
        rec = RECORD_NOTICE.get(lang, RECORD_NOTICE["en"]) if s.record_calls else ""
        first = lead.name.split(" ")[0] if lead.name and lead.name != "Test caller" else ""
        ref = f" about {lead.listing_ref}" if lead.listing_ref else ""
        stop = "If you would rather not get calls from us, just say stop." if lang == "en" else "अगर आप call नहीं चाहते, तो बस stop बोल दीजिए।"
        intro = (f"Hello {first}, this is {s.persona}, the virtual assistant for {s.agency_name}.{rec} You recently enquired{ref}. {stop} {self._next_question(lead)}"
                 if lang == "en" else
                 f"नमस्ते {first}, मैं {s.persona} बोल रही हूँ, {s.agency_name} की virtual assistant।{rec} आपने हाल ही में enquiry की थी। {stop} {self._next_question(lead)}")
        text = " ".join(intro.split())
        self._say(text)
        return VoiceTurn(text)

    def silence(self, n: int) -> VoiceTurn:
        """The caller has said nothing for a while: first ask if they are there, then say goodbye."""
        lang = self.lead.language if self.lead else "en"
        if n <= 1:
            return VoiceTurn(tr(lang, "still_there"))
        if self.lead is not None:
            self.svc.store.audit(self.lead.id, "call_silent", "ended after two silences", self.svc.clock())
        return VoiceTurn(tr(lang, "goodbye_silence"), True)

    def end(self, reason: str = "hangup") -> None:
        if self._ended or self.lead is None:
            return
        self._ended = True
        now = self.svc.clock()
        self.svc.store.audit(self.lead.id, "call_ended", reason, now)
        lead = self.svc.store.get_lead(self.lead.id) or self.lead
        if self.call_id is not None:
            secs = max(0.0, (now - self._started).total_seconds()) if self._started else 0.0
            self.svc.store.update_call(self.call_id, ended_at=now, end_reason=reason, turns=self.turns, misheard=self.misheard,
                                       first_sound_ms=self.latencies_ms, chars_spoken=self.chars, outcome=lead.status.value,
                                       cost_est=round(estimate_cost(secs, self.chars, self.turns), 4))
        if self.turns and lead.status != Status.BOOKED:
            try:
                self.svc.send_call_summary(lead)
            except Exception:
                log.exception("call summary failed for lead %s", lead.id)
        elif self.turns == 0:                                      # rang, said nothing: worth a call back in the next legal window
            try:
                self.svc.queue_callback(lead, "missed_call")
            except Exception:
                log.exception("could not queue a callback for lead %s", lead.id)

    def _say(self, text: str) -> None:
        from .models import Message
        lead, now = self.lead, self.svc.clock()
        self.svc.store.add_message(Message(lead.id, "out", "voice", text, now))
        lead.last_outbound_at = now
        if lead.first_response_at is None:
            lead.first_response_at = now
        self.svc.store.save_lead(lead)
