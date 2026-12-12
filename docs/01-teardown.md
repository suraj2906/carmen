# Teardown: Fastyr, Neyox, CallSphere

**Evidence base.** Only facts from the research doc plus the linked write-ups it cites. fastyr.ai, callsphere.ai, arr.club and gulfnews.com were unreachable from the build environment, so nothing here comes from the products themselves. Every line marked **(inference)** is a reasoned guess to be verified in week 1 by booking demos, signing up for CallSphere's cheapest tier and reading each product's public pages.

## 1. What each one sells

| | Fastyr | Neyox.ai | CallSphere |
|---|---|---|---|
| Pitch | "AI employees" for sales and customer-success roles; outbound by voice, email, SMS | Voice-AI lead calling for Dubai property (also insurance, health) | Answer, qualify and book viewings for real-estate SMBs |
| Buyer | SMB / mid-market: mortgage brokers, agencies, consultancies, inspection firms | Brokerages; named customer Merlin Real Estate | UAE real-estate SMBs |
| Price | Not public | Not public (**unknown**) | $19 to $149 / month tiers |
| Languages | Not stated | 30+ | Arabic, English, Hindi, Urdu |
| Proof | ARR $1M to $10M in 3 months (Nov 2026); Berkeley SkyDeck B19 | Claims 40% faster lead response (Gulf News) | Self-serve blog content |
| Geography | Not Gulf-specific | Dubai | UAE |

## 2. The shared product loop (what they all do)

1. **Capture** a lead the moment it arrives (portal, form, CRM).
2. **Contact** it in under a minute, on the channel the vendor is strongest in.
3. **Qualify**: budget, area, bedrooms, timeline, financing.
4. **Book** a viewing / meeting on a human's calendar.
5. **Nurture** non-responders with scheduled follow-ups.
6. **Write back** notes and status to the CRM; hand hot leads to a human.

Carmen implements exactly this loop (`carmen/service.py`). It is the commodity part; it is table stakes, not the moat.

## 3. Reverse-engineered stack (inference)

| Layer | Likely implementation | Carmen choice |
|---|---|---|
| Intake | Webhooks / email parsing / CRM connectors | Email + form + JSON intake (`intake.py`); week-1 task: verify real portal email formats |
| Voice | Realtime STT, LLM, TTS on a telephony provider (Retell, Vapi, LiveKit style) | Not built; `VoiceDialer` interface, off by default (see compliance) |
| Messaging | WhatsApp Business API with approved templates | Implemented (`channels.py`), dry-run without a token |
| Brain | LLM with tools and a qualification script | `ClaudeBrain` with rule-based fallback; whitelist of fields; guardrails |
| State | Lead record + transcript + CRM sync | SQLite, audit log of every automated decision |
| Ops | Dashboard, recordings, "AI employee" framing sold as a monthly hire | Weekly owner report (`report.py`); broker alerts on WhatsApp |

## 4. Where each is weak (the openings)

- **Fastyr** is horizontal and outbound-first. In the UAE, outbound AI calling falls under Cabinet Resolution 56/2024 (TDRA approval, 9am to 6pm, call caps, DNC, registered local numbers, AED 50k to 150k fines per violation). A US-built outbound product is exposed here. **(inference: they have not localised for UAE rules, Gulf Arabic or WhatsApp-first behaviour.)**
- **Neyox** is voice-first. That is exactly the channel with the heaviest regulation and the "AI cold-calls me" trust problem. It has the named local reference (Merlin) and 30+ languages, so it is the one to beat on credibility.
- **CallSphere** is the cheap, generic, self-serve option. Price anchor: even the top tier ($149) is about AED 550. Expect small agencies to compare against it. Carmen cannot win on price; it must win on outcomes and done-for-you onboarding.
- **All three**: no evidence of (a) native Property Finder / Bayut intake, (b) broker-facing handoff with transcript, (c) a compliance audit trail an owner can show a regulator. **(inference, verify.)**

## 5. Carmen's wedge

1. **WhatsApp-first speed-to-lead** for portal enquiries. The customer asked to be contacted, the reply lands in under 60 seconds at any hour, in their language.
2. **Compliance by design**: opt-out is global and instant, voice is off until counsel signs off, quiet hours for nudges, an audit row for every automated decision.
3. **Broker-friendly**: bot never invents listing facts, hands off on request or doubt, broker gets the summary and the booked slot.
4. **Small agencies (5 to 30 brokers)** with no call team, sold done-for-you with a first-week pilot on after-hours leads.

**Honest read:** this market is crowded and the engine is a commodity. The defensible parts are distribution (agency relationships through Devang), integrations with the portals and CRMs agencies actually use, and trust (the audit trail and handoff behaviour). Idea 1 in the research doc has less competition; this build is the faster, bigger-market option.
