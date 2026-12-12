# Teardown: Fastyr, Neyox, CallSphere

Built from `docs/TEARDOWN_EVIDENCE.md` (sourced, opened 2026-12-12). Bracketed numbers like [17] point to its Sources list. **FACT** = stated on a page, **INFERENCE** = our reading. This replaces an earlier draft that was written without access to the sites and got Fastyr wrong.

## Headline

1. **Fastyr is not a competitor.** Its live site sells general "fully managed AI workers" for four verticals (environmental inspection, marketing agencies, consultancies, loan origination). No real estate, no Dubai, no WhatsApp, no voice calling [1][6]. The research doc's reading of Fastyr as a voice and SMS outbound product came from a secondary profile that its own page calls AI-generated [8]. Use Fastyr as a **pattern reference** only: an editable "working agreement" for each worker, and gated actions that pause for human approval [1].
2. **Neyox.ai is the one real Dubai competitor, and it is fragile.** Its site was down on 2026-12-12; last archive capture 2026-08-14 [16]. Voice-first, cold-calls "portal scraped data" and "expired listings", with no mention of the DNC registry, calling hours or recording notice [10]. Legal entity is Indian, terms governed by Indian law [13][14].
3. **CallSphere is a US receptionist with UAE SEO blogs.** All 11 subprocessors list the United States, including OpenAI and Twilio [22]. It claims no Property Finder or Bayut integration [19].
4. **Nobody has a documented, compliant, WhatsApp-first, portal-native lead responder for Dubai.** That gap is real but unproven as a buying reason. It has to be shown in pilot numbers.

## Side by side

| | Fastyr [1][2] | Neyox.ai [9]-[11] | CallSphere [18]-[22] |
|---|---|---|---|
| What it is | Managed AI workers, 4 verticals | Voice AI platform, 8+ verticals incl. real estate | Voice and chat receptionist, 50+ business types |
| Dubai real estate | No | Yes (Dubai page, Merlin Real Estate) | Blog only; Karachi real-estate customer |
| Entry price | $2,000/mo (about AED 7,345), credits | $99/mo for 250 min (about AED 364), Nov 2025 | $19/mo (about AED 70) + usage at cost, about $0.15 to $0.17/min |
| Top public tier | Enterprise custom | $3,999/mo, 20,000 min | $149/mo, Enterprise custom |
| Trial | Not found | Not found | 7 days |
| Channels | Email, phone number given to worker | Voice in and out; WhatsApp only in a blog flow | Voice, chat, SMS; WhatsApp in a blog and the $149 tier |
| Portal capture (PF/Bayut/Dubizzle) | No | Blog claim, absent from integrations page | Not claimed |
| Qualifying questions | n/a | Cash/mortgage, budget, location, timeline, in Dubai or abroad | Buy/rent, budget, community, handover, cash/mortgage; hot/warm/cold score |
| Booking | n/a | Viewing + WhatsApp confirmation (calendar not named) | Google Calendar or Outlook |
| CRM | Salesforce, HubSpot | HubSpot, Salesforce; blog: PropSpace, Yzer | HubSpot, Salesforce, webhooks |
| UAE rule coverage (Res. 56, DNC, hours) | None | None | None on UAE pages |
| Data location | International transfers with SCCs | Not found | US only |
| Proof | $10M ARR, self-reported | 40% faster response, Merlin, self-reported press | "Setup from 24 hours" |

## What the three do that Carmen must match (table stakes)

- Under-a-minute first contact; qualification on budget, area, timeline, cash or mortgage; viewing booked on a real calendar; follow-up; CRM write-back; human handoff. All implemented (`carmen/service.py`).
- Neyox also asks **whether the client is in Dubai or abroad** [10]. Cheap to add; in the backlog.
- CallSphere scores leads **hot / warm / cold** [19]. Carmen has `is_hot`; surface it in broker alerts (backlog).

## Where Carmen can be better (and how we will prove it)

| Gap in the market | Evidence | Carmen's answer | Proof needed in pilot |
|---|---|---|---|
| Cold-calls scraped data with no stated DNC or hours handling | [10] | No outbound cold contact at all. Only enquiries the customer submitted; global opt-out; audit log | Zero complaints; show the audit log to the owner |
| US data processing, UAE hosting claims unsupported | [22][25][26] | Host in the UAE if the agency asks; keep PDPL transfer questions in the contract | Agency security questionnaire passes |
| Portal capture claimed in blogs, not shown as integrations | [10][12][19] | Property Finder Enterprise API lead webhooks and Bayut API pull as first-class intake (see below) | Leads arrive without email forwarding |
| Voice-first | [9][10] | WhatsApp-first (customers already prefer it per the research doc); voice later and gated | Reply rate and viewings per lead |
| Price | Neyox $99 to $3,999; CallSphere $19 to $149 + usage | Flat AED 3,000 per agency or AED 250 to 400 per broker, done-for-you onboarding | Pilot converts at that price |

**Price position.** AED 3,000 is about $817, above CallSphere's top tier ($149) and Neyox's Boost ($299), below Neyox Edge ($1,199) and Fastyr ($2,000 entry). Carmen cannot win on sticker price against self-serve tools. The case is "viewings booked", plus onboarding and compliance. If pilots show agencies compare it to a $19 tool, consider a lower AED 1,200 to 1,500 starter plan.

## Property portal intake (from the evidence)

- **Property Finder**: official Enterprise API 2.0 delivers leads to external CRMs; keys need a Decision Maker account [27]. A webhook doc lists `lead.new`, `lead.assigned`, `lead.status`, `lead.updated`, `lead.deleted`, but no lead field list and no statement of which API version [28]. **Not built yet** because the payload fields are unknown. Week 1: get API credentials from the pilot agency and capture a real `lead.new` payload.
- **Bayut**: a third-party connector pulls leads from an API key every 15 minutes [31], so assume pull, not push. Field names unknown. Week 1: ask Bayut or the agency for API docs.
- **Email parsing** (built) stays as the fallback, but there is no official email layout anywhere in the evidence. Keep the tolerant parser and collect real samples.

## Still unknown

Neyox's current status and stack; whether Fastyr places calls at all; Property Finder and Bayut lead field lists; funding and team size for all three. Treat any statement about these as unverified.
