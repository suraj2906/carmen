# Compliance notes for UAE lead response

**This is an engineering summary of the research doc, not legal advice.** Get a UAE lawyer's written view before any voice calling or marketing use. The code fails closed: where a rule is unclear, the gate denies and logs why.

## Rules found in research (doc, with sources there)

| Rule | Source in doc | How Carmen handles it |
|---|---|---|
| Telemarketing (Cabinet Res. 56/2024): prior TDRA approval; calls 9am to 6pm only; 1 call/day and 2/week if unanswered; no Do Not Call numbers; only local numbers registered to the company's licence; fines AED 50,000 to 150,000 per violation | Clyde & Co; Khaleej Times (TDRA enforcement) | `check_voice`: disabled by default; window, daily cap, weekly cap, DNC all enforced and unit-tested |
| PDPL limits transfers abroad; no general localisation rule | DLA Piper | Documented in deploy notes; confirm with counsel |
| Health data must stay in the UAE | DLA Piper | Not applicable to property leads; do not collect health information |

## Open legal questions (blockers for voice)

1. Is calling a person who **just submitted an enquiry on a portal asking to be contacted** outside "telemarketing"? The research doc says it may be treated differently but needs a lawyer. Until answered, `CARMEN_VOICE_ENABLED=false`.
2. Does the brokerage need TDRA approval for AI-placed calls, and does the AI caller count as the registered caller?
3. How to obtain UAE numbers for an AI agent through a licensed carrier (VoIP is restricted; the research doc could not confirm this).
4. Does the portal's terms of service allow the agency to forward enquiry data to a third-party processor (Carmen)? Check Property Finder and Bayut agreements.
5. Consent wording for WhatsApp: does a portal enquiry count as consent to be messaged about **that** enquiry only? Carmen treats it that way and stops at 5 nudges.

## WhatsApp platform rules (Meta, not UAE law)
- Business-initiated first messages need an approved **template**; free-form replies are allowed within 24h of the customer's last message. Carmen picks `template` vs `free_form` automatically (`check_whatsapp`).
- Submit templates `lead_first_touch` (params: name, agency, reference) and `lead_nudge` (param: name) for approval in week 1; approval takes time.
- Check Meta's current conversation pricing before quoting margins.

## Built-in safeguards
- **Opt-out is global and permanent**: keywords in English, Arabic, Hindi and Russian; adds the number to `dnc`; blocks future enquiries from the same number.
- **Quiet hours** for nudges 21:00 to 08:00 Dubai (house policy; replies to the customer's own message are always allowed).
- **Audit log** (`audit` table, `/leads/{id}/transcript`): intake, every send, handoffs, guardrail blocks, opt-outs, bookings.
- **AI disclosure**: the persona is the agency's "virtual assistant"; the prompt forbids claiming to be human. Confirm wording with counsel.
- **No invented facts**: bot cannot state prices or availability; hands off.
- **Webhook security**: HMAC signature check on WhatsApp, shared-key header on intake endpoints.
