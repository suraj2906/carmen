"""Orchestrator: the one place where intake, compliance, brain, booking, channels and CRM meet."""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Callable

from .booking import Calendar, fmt_slot, parse_slot_choice
from .brain import Brain, Context, RuleBrain, is_hot, missing_fields, opening_message, set_market, tr
from .channels import Channel, NullDialer, Outbound, VoiceDialer
from .compliance import Compliance, is_opt_out
from .config import Settings
from .crm import CRM, WebhookCRM, lead_summary
from .followup import is_due, nudge_text
from .models import TERMINAL, Action, Intent, Lead, Message, Status
from .phone import detect_language
from .store import Store

HUMAN_REQUEST = re.compile(r"\b(human|real person|agent|manager|call me|speak to (?:someone|a person)|complain\w*)\b|موظف|شخص حقيقي|اتصل", re.I)
# Things the bot must never assert. If the model's reply contains one, we hand off instead of sending.
FORBIDDEN = re.compile(r"\b(guarantee\w*|100\s?%|risk[- ]free|no risk|assured returns?|will (?:double|appreciate)|best price ever)\b", re.I)

log = logging.getLogger("carmen.service")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Service:
    def __init__(self, store: Store, settings: Settings, brain: Brain | None = None, whatsapp: Channel | None = None,
                 crm: CRM | None = None, dialer: VoiceDialer | None = None, clock: Callable[[], datetime] = _utcnow):
        self.store, self.s = store, settings
        self.brain = brain or RuleBrain()
        self.wa = whatsapp
        self.crm = crm or WebhookCRM(settings.crm_webhook_url)
        self.dialer = dialer or NullDialer()
        self.clock = clock
        set_market(settings.currency, settings.rent_period)
        self._voice = False                       # True while handling a phone call turn
        self.last_path = ""                       # which branch produced the last reply (logged per voice turn)
        self.compliance = Compliance(store, settings)
        self.calendar = Calendar(store, settings)
        self.brokers: list[tuple[str, str]] = []
        for part in filter(None, (settings.brokers or "").split(",")):
            name, _, ph = part.partition(":")
            self.brokers.append((name.strip(), ph.strip()))

    # ------------------------------------------------------------------ helpers
    def _assign(self) -> str:
        if not self.brokers:
            return ""
        counts = {n: 0 for n, _ in self.brokers}
        for l in self.store.all_leads():
            if l.assigned_agent in counts:
                counts[l.assigned_agent] += 1
        return min(counts, key=counts.get)

    def _send(self, lead: Lead, text: str, *, template: str = "", params: list[str] | None = None, mode: str = "free_form") -> None:
        now = self.clock()
        out = (Outbound(lead.phone, "template", text, template, params or []) if mode == "template" and template
               else Outbound(lead.phone, "text", text))
        if self._voice:                                            # spoken, not sent
            wa_id = "voice"
        else:
            wa_id = self.wa.send(out) if self.wa else "nochannel"
        self.store.add_message(Message(lead.id, "out", "voice" if self._voice else "whatsapp", text, now))
        lead.last_outbound_at = now
        if lead.first_response_at is None:
            lead.first_response_at = now
        self.store.save_lead(lead)
        self.store.audit(lead.id, "sent", f"{out.kind}:{wa_id}", now)

    def _notify_broker(self, lead: Lead, text: str) -> None:
        self.crm.push(lead_summary(lead, "broker_alert", {"text": text}))
        phone = next((p for n, p in self.brokers if n == lead.assigned_agent and p), "")
        if phone and self.wa:
            self.wa.send(Outbound(phone, "text", text))

    def _handoff(self, lead: Lead, reason: str, reply: str = "") -> None:
        lead.status = Status.HANDOFF
        self.store.save_lead(lead)
        self.store.audit(lead.id, "handoff", reason, self.clock())
        if reply:
            self._send(lead, reply, mode="free_form")
        self._notify_broker(lead, f"Lead needs you: {lead.name or lead.phone} ({reason}). Details: {lead.qualification}")

    # ------------------------------------------------------------------ new lead
    def handle_new_lead(self, lead: Lead) -> Lead:
        now = self.clock()
        # Portals often fire duplicates (email + API + form). One live lead per phone per 24h.
        prev = self.store.latest_lead_by_phone(lead.phone)
        if prev and prev.status not in TERMINAL and prev.created_at and now - prev.created_at < timedelta(hours=24):
            self.store.audit(prev.id, "duplicate_enquiry", lead.listing_ref or lead.source, now)
            return prev
        lead.created_at = lead.created_at or now
        lead.assigned_agent = self._assign()
        self.store.save_lead(lead)
        self.store.audit(lead.id, "intake", f"{lead.source} intent={lead.intent.value} lang={lead.language}", now)
        if self.store.in_dnc(lead.phone):
            lead.status = Status.OPTED_OUT
            self.store.save_lead(lead)
            self.store.audit(lead.id, "blocked", "dnc_on_intake", now)
            self._notify_broker(lead, f"New lead {lead.phone} is on the opt-out list; not contacted.")
            return lead
        # A fresh enquiry is a customer request: respond immediately, any hour (quiet hours apply to nudges only).
        dec = self.compliance.check_whatsapp(lead, now, reply_to_inbound=True)
        text = opening_message(lead, self.s.agency_name, self.s.persona)
        first = lead.name.split(" ")[0] if lead.name else "there"
        self._send(lead, text, template=self.s.first_touch_template, params=[first, self.s.agency_name, lead.listing_ref or "your enquiry"], mode=dec.mode)
        lead.status = Status.CONTACTED
        self.store.save_lead(lead)
        self.crm.push(lead_summary(lead, "lead_created"))
        return lead

    # ------------------------------------------------------------------ inbound message
    def handle_inbound(self, phone: str, text: str, wa_id: str = "", name: str = "", media: str = "", channel: str = "whatsapp") -> str | None:
        """Returns the reply text sent (or None). Safe to call twice with the same wa_id."""
        now = self.clock()
        self.last_path = "unset"
        lead = self.store.latest_lead_by_phone(phone)
        if lead is None:
            lead = Lead(id=None, phone=phone, name=name, source="whatsapp", language=detect_language(text), created_at=now)
            self.store.save_lead(lead)
            self.crm.push(lead_summary(lead, "lead_created"))
        if not self.store.add_message(Message(lead.id, "in", channel, text or f"[{media}]", now, wa_id)):
            self.last_path = "duplicate_message"
            return None                                            # webhook retry
        if channel != "voice":                                     # a phone call does not open the WhatsApp 24h window
            lead.last_inbound_at = now
        if text and len(text) > 3:
            lead.language = detect_language(text)
        self.store.save_lead(lead)

        if media and not text:
            reply = "Thanks! I can't open voice notes or attachments yet. Could you type your message?" if lead.language == "en" else "شكراً! لا أستطيع فتح الرسائل الصوتية حالياً. هل يمكنك كتابة رسالتك؟"
            self.last_path = "media_notice"
            self._send(lead, reply)
            return reply
        if is_opt_out(text, strict=(channel == "voice")):
            self.last_path = "optout_keyword"
            self.compliance.record_opt_out(lead, now, "keyword")
            reply = tr(lead.language, "optout")
            self._send(lead, reply)
            return reply
        if lead.status == Status.OPTED_OUT:
            self.last_path = "silent_opted_out_lead"
            return None
        if lead.status == Status.HANDOFF:
            self.last_path = "silent_lead_already_in_handoff"
            self._notify_broker(lead, f"{lead.name or lead.phone} replied: {text[:200]}")
            return None
        if lead.status in (Status.COLD, Status.BOOKED):
            if lead.status == Status.BOOKED:                       # change/cancel requests belong to a human
                self.last_path = "handoff_after_booking"
                self._handoff(lead, "message_after_booking", tr(lead.language, "handoff"))
                return tr(lead.language, "handoff")
            lead.status, lead.followup_step = Status.QUALIFYING, 0   # re-engaged after going cold
            lead.created_at = now
        if HUMAN_REQUEST.search(text):
            self.last_path = "handoff_human_keyword"
            reply = tr(lead.language, "handoff")
            self._handoff(lead, "customer_asked_for_human", reply)
            return reply
        if lead.status == Status.AWAITING_SLOT:
            self.last_path = "slot_reply"
            return self._slot_reply(lead, text)

        turn = self.brain.respond(Context(lead, self.store.history(lead.id), text, self.s.agency_name, self.s.persona, channel))
        self.last_path = f"brain:{getattr(self.brain, 'last_used', type(self.brain).__name__)}"
        if turn.intent and lead.intent == Intent.UNKNOWN:
            lead.intent = turn.intent
        if turn.language:
            lead.language = turn.language
        lead.qualification.update(turn.updates)
        action, reply = turn.action, turn.reply
        self.last_path += f":{action.value}"
        if action == Action.HANDOFF and not lead.qualification and len(self.store.history(lead.id)) <= 3:
            # a brain handoff on a first turn with nothing known is almost always a misjudged greeting: stay in the conversation
            log.warning("brain asked for handoff on first turn (%r); continuing with the rule brain instead", text[:80])
            fb = RuleBrain().respond(Context(lead, self.store.history(lead.id), text, self.s.agency_name, self.s.persona, channel))
            turn = fb; action, reply = fb.action, fb.reply
            lead.qualification.update(fb.updates)
        if action == Action.HANDOFF:
            log.info("handoff requested by brain for lead %s: %r", lead.id, reply[:120])
        if reply and FORBIDDEN.search(reply):
            self.store.audit(lead.id, "guardrail_blocked", reply[:200], now)
            self.last_path += ":guardrail_blocked"
            action, reply = Action.HANDOFF, tr(lead.language, "handoff")
        if action == Action.STOP:
            self.compliance.record_opt_out(lead, now, "brain")
            reply = reply or tr(lead.language, "optout")
            self._send(lead, reply)
            return reply
        if action == Action.HANDOFF:
            reply = reply or tr(lead.language, "handoff")
            self._handoff(lead, "brain_requested", reply)
            return reply
        if action == Action.OFFER_SLOTS or (not missing_fields(lead) and lead.intent != Intent.UNKNOWN):
            return self._offer_slots(lead)
        lead.status = Status.QUALIFYING
        self.store.save_lead(lead)
        self.crm.push(lead_summary(lead, "lead_updated"))
        self._send(lead, reply)
        return reply

    def _offer_slots(self, lead: Lead) -> str:
        now = self.clock()
        slots = self.calendar.free_slots(lead.assigned_agent, now)
        if not slots:
            reply = tr(lead.language, "no_slots")
            self._handoff(lead, "qualified_no_slots", reply)
            return reply
        lead.offered_slots = [s.isoformat() for s in slots]
        lead.status = Status.AWAITING_SLOT
        self.store.save_lead(lead)
        listing = "\n".join(f"{i}. {fmt_slot(s, tz=self.s.tz)}" for i, s in enumerate(slots, 1))
        reply = tr(lead.language, "offer", slots=listing)
        self._send(lead, reply)
        self.crm.push(lead_summary(lead, "lead_qualified", {"hot": is_hot(lead)}))
        return reply

    def _slot_reply(self, lead: Lead, text: str) -> str:
        now = self.clock()
        slots = [datetime.fromisoformat(s) for s in lead.offered_slots]
        chosen = parse_slot_choice(text, slots, self.s.tz)
        if chosen is None:
            misses = int(lead.qualification.get("_slot_misses", 0)) + 1
            lead.qualification["_slot_misses"] = misses
            if misses >= 2:
                reply = tr(lead.language, "handoff")
                self._handoff(lead, "customer_wants_other_time", reply)
                return reply
            self.store.save_lead(lead)
            reply = tr(lead.language, "bad_slot")
            self._send(lead, reply)
            return reply
        if not self.calendar.book(lead.id, lead.assigned_agent, chosen):
            return self._offer_slots(lead)                         # slot got taken meanwhile
        lead.status = Status.BOOKED
        lead.qualification.pop("_slot_misses", None)
        self.store.save_lead(lead)
        when = fmt_slot(chosen, tz=self.s.tz)
        reply = tr(lead.language, "booked", when=when, agent=lead.assigned_agent or "our agent")
        self._send(lead, reply)
        self.store.audit(lead.id, "booked", chosen.isoformat(), now)
        self._notify_broker(lead, f"Viewing booked: {lead.name or lead.phone}, {when}. Needs: {lead.qualification}. Listing: {lead.listing_ref or '-'}")
        self.crm.push(lead_summary(lead, "viewing_booked", {"start": chosen.isoformat()}))
        return reply

    # ------------------------------------------------------------------ follow-ups (run every ~5 min)
    def run_followups(self) -> int:
        now, sent = self.clock(), 0
        for lead in self.store.all_leads():
            if not lead.phone.startswith("+") or not is_due(lead, now, self.s.tz):
                continue
            dec = self.compliance.check_whatsapp(lead, now)
            if not dec.allowed:
                self.store.audit(lead.id, "nudge_deferred", dec.reason, now)
                continue
            first = lead.name.split(" ")[0] if lead.name else "there"
            self._send(lead, nudge_text(lead), template=self.s.nudge_template, params=[first], mode=dec.mode)
            if lead.followup_step == 1 and self.s.voice_enabled:      # one voice attempt, only if the gate allows it
                vd = self.compliance.check_voice(lead, now)
                if vd.allowed and self.dialer.call(lead.phone, {"lead": lead_summary(lead, "call")}):
                    self.store.add_touch(lead.id, "call", now)
            lead.followup_step += 1
            if lead.followup_step >= self.s.max_followups:
                lead.status = Status.COLD
                self.crm.push(lead_summary(lead, "lead_cold"))
            self.store.save_lead(lead)
            sent += 1
        return sent

    # ------------------------------------------------------------------ voice helpers
    def confirm_booking_whatsapp(self, lead: Lead, when: str) -> None:
        """After a booking made on a call, send the confirmation to the caller's WhatsApp.
        A call does not open the 24h window, so this goes out as an approved template."""
        dec = self.compliance.check_whatsapp(lead, self.clock(), reply_to_inbound=True)
        if not dec.allowed:
            return
        first = lead.name.split(" ")[0] if lead.name else "there"
        text = tr(lead.language, "booked", when=when, agent=lead.assigned_agent or "our agent")
        was, self._voice = self._voice, False
        try:
            self._send(lead, text, template=self.s.confirm_template, params=[first, when, lead.assigned_agent or "our agent"], mode=dec.mode)
        finally:
            self._voice = was
