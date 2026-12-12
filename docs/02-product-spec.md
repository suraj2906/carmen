# Product spec: Carmen v0.1

## Job to be done
Replace the junior telesales / lead coordinator who works portal leads: reply to every enquiry within a minute, qualify it, book a viewing, keep following up, and tell the broker only when it matters.

## Users
- **Owner / sales manager** (buyer): wants more viewings from the same lead spend and proof that leads are not wasted.
- **Broker** (daily user): wants hot leads with context, booked into their calendar.
- **Lead** (buyer or tenant): wants a fast, natural, in-language answer, and a way to stop messages.

## Lead lifecycle

```
new -> contacted -> qualifying -> awaiting_slot -> booked
                        |              |
                        +--> handoff   +--> handoff (asks other time twice / no slots)
        contacted/qualifying --(5 nudges, no reply)--> cold --(replies)--> qualifying
        any state --(STOP / opt-out)--> opted_out (permanent, number added to DNC list)
```

## Behaviour requirements (all covered by tests)

| # | Requirement | Where |
|---|---|---|
| 1 | First reply within 60s of intake, any hour (a fresh enquiry is a customer request) | `service.handle_new_lead` |
| 2 | First touch uses an approved WhatsApp template (no 24h window yet); later replies are free-form inside the window | `compliance.check_whatsapp` |
| 3 | Duplicate enquiries from the same phone within 24h merge into one conversation | `handle_new_lead` |
| 4 | Qualify budget (AED), bedrooms, area, timeline, financing (buyers only), one question at a time | `brain.py` |
| 5 | Offer 3 free slots from the assigned broker's calendar; book on "1/2/3" or "4pm"; re-offer if taken | `booking.py` |
| 6 | Two failed slot answers, or "speak to a person", or any guardrail hit, hands off to a broker | `service.py` |
| 7 | Reply language follows the customer (English and Arabic phrasing built in; model handles Hindi, Urdu, Russian) | `phone.detect_language`, `brain.py` |
| 8 | Webhook retries never double-reply (message id dedupe); signatures verified | `store.add_message`, `channels.verify_signature` |
| 9 | Follow-ups: +3h, day 1, 3, 7, 14, then cold; never in quiet hours (21:00 to 08:00), never into a live chat (3h silence), stops on booking, handoff, opt-out | `followup.py` |
| 10 | Weekly owner report: leads, median reply time, after-hours leads, qualified, booked | `report.py` |
| 11 | Voice calls only if explicitly enabled and the gate passes | `compliance.check_voice` |

## Guardrails on the model
- Output is JSON; update fields are whitelisted and type-checked (`_clean_updates`).
- Replies containing guarantees, "risk-free", return promises etc. are never sent; the lead is handed to a broker and the event is logged.
- Bot never states prices, availability or legal / mortgage advice (prompt rule plus handoff).
- Any model or API failure falls back to the deterministic `RuleBrain`, so a lead is never left unanswered.

## Architecture

```
Property Finder / Bayut email  --\
Website form / CRM webhook      ---+--> /intake/*  --> Service --> Compliance gate --> WhatsApp Cloud API
WhatsApp inbound webhook        --/                      |  \--> Brain (Claude | rules)
                                                         |  \--> Calendar (slots, booking)
                                                         +----> SQLite (leads, messages, audit, DNC)
                                                         +----> CRM webhook + broker WhatsApp alert
cron every 5 min --> /jobs/followups
```

## Voice
**Inbound calls are built** on LiveKit (`docs/06-voice-livekit.md`). **Outbound is not, by design.** `VoiceDialer` is an interface with a `NullDialer`. When counsel confirms the position on calling people who just submitted an enquiry, add a Retell / Vapi / LiveKit adapter that (1) calls only after `check_voice` allows it, (2) uses a number registered to the agency's licence, (3) writes every attempt to `touches`. Arabic speech candidates from the research doc: Maqsam, CNTXT Munsit.

## Backlog from the competitor evidence
- Ask whether the buyer is in Dubai or abroad (Neyox asks it) and store it.
- Hot / warm / cold label in broker alerts (CallSphere has it).
- Property Finder `lead.new` webhook intake once real payloads are captured.
- Per-agency "working agreement" file (what the bot may and may not do), the one idea worth borrowing from Fastyr.
- Voice adapter requirements from Res. 56: recording notice at call start (4(7)), identify company and purpose (4(11)), ask whether to continue (5(7)), local registered number (4(3)).

## Out of scope for v0.1
Dashboard UI, multi-tenant billing, listing search / matching, portal API polling, call recordings, payments. Each is a v0.2 candidate once a pilot agency asks for it.

## Deploy
Any small VM or container (`uvicorn carmen.api:app`), a cron hitting `/jobs/followups` every 5 minutes, HTTPS in front for the WhatsApp webhook. Set env vars from `.env.example`. SQLite file on a persistent disk, backed up nightly. Real-estate (non-health) data has no UAE localisation rule per the research doc, but check the PDPL transfer limits with counsel before hosting abroad.
