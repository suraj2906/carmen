"""Orchestrator: the one place where intake, compliance, brain, booking, channels and CRM meet."""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Callable

from . import ayni
from .booking import Calendar, fmt_slot, parse_slot_choice, parse_voice_slot_choice, parse_yes_no, speak_offer, speak_slot
from .brain import Brain, Context, RuleBrain, is_hot, missing_fields, opening_message, set_market, tr
from .channels import Channel, NullDialer, Outbound, VoiceDialer
from .compliance import Compliance, is_opt_out
from .config import Settings
from .crm import CRM, WebhookCRM, lead_summary
from .followup import is_due, nudge_text
from .models import TERMINAL, Action, Intent, Lead, Message, Status
from .phone import detect_language, is_stand_in
from .store import Store

# A clear ask for a person hands off at once. Words that only sometimes mean that ("agent", "call me") are checked first:
# "call me back tomorrow" or "your agent told me" must not end the bot conversation.
HUMAN_REQUEST = re.compile(r"\b(human|real person|someone real|(?:speak|talk) to (?:someone|a person|an? (?:agent|human|broker))|connect me|transfer me|"
                           r"manager|supervisor|complain\w*|insaan|insan|agent se (?:baat|bat)|aadmi se)\b|موظف|شخص حقيقي|इंसान|मैनेजर|एजेंट से बात", re.I)
HUMAN_MAYBE = re.compile(r"\b(agent|broker|call me|call back|callback)\b|اتصل", re.I)
NOT_A_REQUEST = re.compile(r"\bcall (?:me )?back (?:tomorrow|later|at|in|after|on|next|tonight|this)\b|\bcall me (?:tomorrow|later|at|in|after|on|next|tonight|this)\b|"
                           r"\b(?:your|the|an|my) (?:agent|broker)\b.{0,30}\b(?:told|said|showed|called|sent|mentioned|spoke)|\b(?:agent|broker)\b.{0,12}\b(?:told|said|showed)\b|"
                           r"\b(?:real estate|estate|property) (?:agent|broker)s?\b", re.I)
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
        self._confirm_handoff: set[int] = set()   # leads we asked "shall I connect you to someone?" and are waiting on
        self.compliance = Compliance(store, settings)
        self.calendar = Calendar(store, settings)
        from .revive import Reviver
        self.reviver = Reviver(self)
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
        ayni.notify(self.s, "lead.handoff", lead, reason=reason)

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
        ayni.notify(self.s, "lead.new", lead)
        if self.s.callback_new_leads:
            self.call_back(lead, "new_lead")
        return lead

    # ------------------------------------------------------------------ outbound calls (all off unless configured)
    def call_back(self, lead: Lead, reason: str) -> str:
        """Ring a lead now if the calling rules allow it, otherwise queue the call for the next legal window.
        Returns 'dialed', 'queued', 'dial_failed' or 'blocked'. Always goes through compliance.check_voice
        (which refuses everything while CARMEN_VOICE_ENABLED is false)."""
        now = self.clock()
        dec = self.compliance.check_voice(lead, now)
        if not dec.allowed:
            self.store.audit(lead.id, "callback_blocked", dec.reason, now)
            if dec.retry_at and self.s.callback_queue:
                self.store.add_callback(lead.id, reason, dec.retry_at, now)
                return "queued"
            return "blocked"
        self.store.add_touch(lead.id, "call", now, answered=False)                  # outbound attempts count toward the frequency caps
        ok = self.dialer.call(lead.phone, {"lead_id": lead.id, "reason": reason, "language": lead.language})
        self.store.audit(lead.id, "callback_dialed" if ok else "callback_failed", reason, now)
        return "dialed" if ok else "dial_failed"

    def queue_callback(self, lead: Lead, reason: str) -> bool:
        """A missed or after-hours call: remember to ring back in the next legal window. No-op unless CARMEN_CALLBACK_QUEUE=true."""
        if not self.s.callback_queue or lead.status in (Status.OPTED_OUT,) or self.store.in_dnc(lead.phone) or not lead.phone:
            return False
        now = self.clock()
        due = self.compliance.check_voice(lead, now)
        when = now if due.allowed else (due.retry_at or now)
        self.store.add_callback(lead.id, reason, when, now)
        self.store.audit(lead.id, "callback_queued", f"{reason} due {when.isoformat()}", now)
        return True

    def run_callbacks(self) -> int:
        """Place the queued calls that are due. Call from the same scheduler as run_followups."""
        placed, now = 0, self.clock()
        for cb in self.store.due_callbacks(now):
            lead = self.store.get_lead(cb["lead_id"])
            if lead is None or lead.status in (Status.OPTED_OUT, Status.BOOKED, Status.HANDOFF):
                self.store.set_callback(cb["id"], "cancelled")
                continue
            dec = self.compliance.check_voice(lead, now)
            if not dec.allowed:
                if dec.retry_at and cb["attempts"] < 3:
                    self.store.set_callback(cb["id"], "pending", dec.retry_at)
                else:
                    self.store.set_callback(cb["id"], "cancelled")
                continue
            self.store.add_touch(lead.id, "call", now, answered=False)
            ok = self.dialer.call(lead.phone, {"lead_id": lead.id, "reason": cb["reason"], "language": lead.language})
            self.store.audit(lead.id, "callback_dialed" if ok else "callback_failed", cb["reason"], now)
            self.store.set_callback(cb["id"], "done" if ok else "pending", None if ok else now + timedelta(minutes=30))
            placed += ok
        return placed

    # ------------------------------------------------------------------ inbound message
    def handle_inbound(self, phone: str, text: str, wa_id: str = "", name: str = "", media: str = "", channel: str = "whatsapp",
                       on_sentence=None) -> str | None:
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
        if lead.id in self._confirm_handoff:                       # answer to "shall I connect you?"
            self._confirm_handoff.discard(lead.id)
            if parse_yes_no(text) is True:
                self.last_path = "handoff_confirmed"
                reply = tr(lead.language, "handoff")
                self._handoff(lead, "customer_asked_for_human", reply)
                return reply
        elif HUMAN_REQUEST.search(text):
            self.last_path = "handoff_human_keyword"
            reply = tr(lead.language, "handoff")
            self._handoff(lead, "customer_asked_for_human", reply)
            return reply
        elif HUMAN_MAYBE.search(text) and not NOT_A_REQUEST.search(text) and lead.status != Status.AWAITING_SLOT:
            self.last_path = "handoff_confirm_asked"
            self._confirm_handoff.add(lead.id)
            reply = tr(lead.language, "confirm_handoff")
            self._send(lead, reply)
            return reply
        if lead.status == Status.AWAITING_SLOT:
            self.last_path = "slot_reply"
            return self._slot_reply(lead, text)

        turn = self.brain.respond(Context(lead, self.store.history(lead.id), text, self.s.agency_name, self.s.persona, channel, on_sentence))
        self.last_path = f"brain:{getattr(self.brain, 'last_used', type(self.brain).__name__)}"
        if turn.intent and turn.intent != lead.intent:              # first answer, or the caller switched buy <-> rent
            if lead.intent != Intent.UNKNOWN:
                self.store.audit(lead.id, "intent_changed", f"{lead.intent.value} -> {turn.intent.value}", now)
                lead.qualification.pop("budget_aed", None)             # a purchase budget is not a monthly rent; this turn's own figure is kept below
            lead.intent = turn.intent
            if lead.intent == Intent.RENT:
                lead.qualification.pop("financing", None)          # cash or mortgage only matters for buyers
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
        if self._voice and lead.language in ("en", "hi"):          # spoken: day and time, no "reply 1, 2 or 3"
            reply = speak_offer(slots, self.s.tz, now, lead.language)
        else:
            listing = "\n".join(f"{i}. {fmt_slot(s, tz=self.s.tz)}" for i, s in enumerate(slots, 1))
            reply = tr(lead.language, "offer", slots=listing)
        self._send(lead, reply)
        self.crm.push(lead_summary(lead, "lead_qualified", {"hot": is_hot(lead)}))
        return reply

    def _slot_reply(self, lead: Lead, text: str) -> str:
        now = self.clock()
        slots = [datetime.fromisoformat(s) for s in lead.offered_slots]
        if self._voice:
            return self._voice_slot_reply(lead, text, slots, now)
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
        return self._book_slot(lead, chosen, now)

    def _book_slot(self, lead: Lead, chosen: datetime, now: datetime) -> str:
        if not self.calendar.book(lead.id, lead.assigned_agent, chosen):
            return self._offer_slots(lead)                         # slot got taken meanwhile
        lead.status = Status.BOOKED
        for k in ("_slot_misses", "_slot_confirm"):
            lead.qualification.pop(k, None)
        self.store.save_lead(lead)
        when = fmt_slot(chosen, tz=self.s.tz)
        if self._voice:                                            # said aloud: "tomorrow, Monday, at 12 noon"
            reply = tr(lead.language, "booked_voice", when=speak_slot(chosen, self.s.tz, now, lead.language, weekday=True),
                       agent=lead.assigned_agent or "our agent")
        else:
            reply = tr(lead.language, "booked", when=when, agent=lead.assigned_agent or "our agent")
        self._send(lead, reply)
        self.store.audit(lead.id, "booked", chosen.isoformat(), now)
        self._notify_broker(lead, f"Viewing booked: {lead.name or lead.phone}, {when}. Needs: {lead.qualification}. Listing: {lead.listing_ref or '-'}")
        self.crm.push(lead_summary(lead, "viewing_booked", {"start": chosen.isoformat()}))
        ayni.notify(self.s, "lead.booked", lead, when=when, start=chosen.isoformat())
        return reply

    def _voice_slot_reply(self, lead: Lead, text: str, slots: list[datetime], now: datetime) -> str:
        """Voice: match by day/time/option; never hand off just because the answer was unclear.
        Order: rules -> Claude reads the answer against the slots -> rephrase -> yes/no on the first slot."""
        tz, q = self.s.tz, lead.qualification
        if q.get("_slot_confirm"):                                 # we asked "would <slot> work? yes or no"
            yn = parse_yes_no(text)
            if yn is True:
                self.last_path = "slot_voice:yes_no:yes"
                return self._book_slot(lead, slots[0], now)
            if yn is False:
                q.pop("_slot_confirm", None); q["_slot_misses"] = 0
                self.last_path = "slot_voice:yes_no:no"
                return self._offer_slots(lead)
        chosen, how = parse_voice_slot_choice(text, slots, tz, now), "rules"
        if chosen is None:
            pick = getattr(self.brain, "pick_slot", None)
            if pick:
                idx = pick(text, [speak_slot(s, tz, now) for s in slots])                 # labels stay English: they are for the model
                if idx and 1 <= idx <= len(slots):
                    chosen, how = slots[idx - 1], "claude"
        if chosen is not None:
            self.last_path = f"slot_voice:{how}"
            return self._book_slot(lead, chosen, now)
        misses = int(q.get("_slot_misses", 0)) + 1
        q["_slot_misses"] = misses
        self.last_path = f"slot_voice:unclear:{misses}"
        log.info("slot answer not understood (miss %s): %r", misses, text[:80])
        if misses >= 6:                                            # safety valve so a call cannot loop forever
            reply = tr(lead.language, "slot_trouble")
            self._handoff(lead, "slot_unclear_after_retries", reply)
            return reply
        if misses >= 2:
            q["_slot_confirm"] = 1
            reply = tr(lead.language, "slot_confirm", slot=speak_slot(slots[0], tz, now, lead.language))
        else:
            pair = f" {tr(lead.language, 'or')} ".join(speak_slot(s, tz, now, lead.language) for s in slots[:2])
            reply = tr(lead.language, "slot_retry", pair=pair)
        self.store.save_lead(lead)
        self._send(lead, reply)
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
    def whatsapp_live(self) -> bool:
        """True when a WhatsApp message would really be delivered (a token is set), not just recorded in dry-run."""
        return bool(self.wa) and not getattr(self.wa, "dry_run", False)

    def confirm_booking_whatsapp(self, lead: Lead, when: str) -> bool:
        """After a booking made on a call, send the confirmation to the caller's WhatsApp.
        A call does not open the 24h window, so this goes out as an approved template. Returns True only if it really went out."""
        if is_stand_in(lead.phone):                      # playground test call: nobody to message
            return False
        dec = self.compliance.check_whatsapp(lead, self.clock(), reply_to_inbound=True)
        if not dec.allowed:
            return False
        first = lead.name.split(" ")[0] if lead.name else "there"
        text = tr(lead.language, "booked", when=when, agent=lead.assigned_agent or "our agent")
        was, self._voice = self._voice, False
        try:
            self._send(lead, text, template=self.s.confirm_template, params=[first, when, lead.assigned_agent or "our agent"], mode=dec.mode)
        finally:
            self._voice = was
        return self.whatsapp_live()

    def broker_phone(self, lead: Lead) -> str:
        return next((p for n, p in self.brokers if n == lead.assigned_agent and p), "")

    def send_call_summary(self, lead: Lead) -> bool:
        """WhatsApp recap after a call that did not end in a booking. Off unless CARMEN_CALL_SUMMARY=true; needs its own approved template."""
        if is_stand_in(lead.phone):                      # playground test call: nobody to message
            return False
        if not self.s.call_summary or lead.status in (Status.OPTED_OUT, Status.BOOKED):
            return False
        dec = self.compliance.check_whatsapp(lead, self.clock(), reply_to_inbound=True)
        if not dec.allowed:
            return False
        q = lead.qualification
        bits = [b for b in (lead.intent.value if lead.intent != Intent.UNKNOWN else "", q.get("bedrooms") and f"{q['bedrooms']} bed",
                            q.get("area"), q.get("budget_aed") and f"{self.s.currency} {int(q['budget_aed']):,}") if b]
        need = ", ".join(bits) or "your property search"
        nxt = "One of our agents will contact you shortly." if lead.status == Status.HANDOFF else "Reply here any time and we will pick up where we left off."
        first = lead.name.split(" ")[0] if lead.name else "there"
        text = f"Hi {first}, thanks for calling {self.s.agency_name}. Here is what we noted: {need}. {nxt}"
        was, self._voice = self._voice, False
        try:
            self._send(lead, text, template=self.s.summary_template, params=[first, need, nxt], mode=dec.mode)
        finally:
            self._voice = was
        self.store.audit(lead.id, "call_summary_sent", need[:120], self.clock())
        return True
