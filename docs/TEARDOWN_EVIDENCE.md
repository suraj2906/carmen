# TEARDOWN_EVIDENCE.md

Competitor evidence: AI lead responders for Dubai property brokerages
Prepared: 2026-12-12 (Asia/Kolkata). Every page was opened on 2026-12-12 unless a line says otherwise.

## How to read this file

- Quotes in "double quotes" are taken from the page. Most pages were read with a fetch tool that returns extracted text. Pages read through a live browser are marked [browser]. Pages read from the Wayback Machine are marked [wayback] with the snapshot timestamp.
- **Cache caveat.** For some pages the fetch tool served a stored copy and reported an earlier retrieval time. Where it did, the line shows it, for example "(tool cache: retrieved 2026-12-08)". Re-check those pages before relying on exact wording.
- [n] refers to the numbered list under Sources at the end.
- FACT = stated on a page. INFERENCE = my reading, with its basis given. NOT FOUND = I looked on the pages listed and it was not there.

### Headline finding

Of the three, only Neyox.ai publicly targets Dubai real estate. **Fastyr is not a real-estate lead responder.** Its current site sells general "fully managed AI workers" for four verticals: environmental inspection, marketing agencies, consultancies and loan origination. Dubai, real estate, voice calling and WhatsApp do not appear on it. **CallSphere** is a US (San Diego) horizontal voice/chat receptionist. It reaches the UAE only through SEO blog posts. **Neyox.ai's live site did not load on 2026-12-12.** Its last Wayback capture is 2026-08-14.

---

## 1. Fastyr (https://fastyr.ai)

Access route: the fetch tool errored twice on fastyr.ai. I read the site in a live browser [browser] on 2026-12-12 [1][2][3][4][5][6].

### 1.1 Positioning
| Field | Evidence |
|---|---|
| One-line pitch | "Fully managed AI workers. Give the work an owner." [1] |
| Target customer | Teams with recurring work; FAQ framing "Built for teams that run on agents." [2] |
| Verticals | Industry links: "Environmental inspection", "Marketing agencies", "Consultancies", "Loan origination" [1][6]. Real estate: NOT FOUND |
| Countries | NOT FOUND on site. Demo worker shows "+1 (415)" number (illustrative) [1] |
| Languages | NOT FOUND |
| Channels | Worker gets "a work email, a phone number and access to the tools your team already uses" [1]. Voice calling, WhatsApp: NOT FOUND. SMS: only Fastyr's own account-notification SMS programme [5] |

Secondary sources describe an older or different product:
- ARR Club (2026-11-11) calls the product AI "employees" for sales and customer success. It names customer types as "mortgage brokers… marketing agencies, consultancies, and environmental inspection firms" [7]. (tool cache: retrieved 2026-12-11)
- StartupSeeker calls Fastyr an "AI-driven outbound sales platform" with "voice calls, email, and SMS". The page states the profile is AI-generated and may contain inaccuracies [8]. (tool cache: retrieved 2026-10-26)
- INFERENCE: the voice-outbound positioning in [8] does not match the current site [1]. Either the company pivoted or the profile is wrong.

### 1.2 Pricing [2]
| Plan | Price | Included | Overage |
|---|---|---|---|
| Scale ("Most popular") | "$2,000 /month" (USD) | "$1,200 monthly credit allowance included", "Covers 5 hired workers · 2 TB Drive", "Priority support" | "Opt-in overage via credit packs"; "By default we pause usage when you reach your monthly allowance" |
| Enterprise | "Custom" | "Unlimited hired agents & storage", "SSO/SAML" | "Usage-based pricing (base fee + metered usage)" |

- Contract: "Cancel in a couple of clicks — your plan stays active through the end of the billing period." [2]
- Free trial: NOT FOUND.
- Per-minute, per-lead and per-seat pricing: NOT FOUND.

### 1.3 Product loop
- The homepage demo shows an SDR worker: "Researched 38 fintech prospects", "Sent 24 personalized emails", "Booked Ledgerline for Thu 2pm", "Logged it all in Salesforce" [1]. These are illustrative UI copy, not customer data.
- Behaviour is governed by an editable "working agreement": "What the worker owns, which tools it uses, what authority it has and when it should involve you." [1]
- Human handoff: "A gated call freezes exactly where it is, waits for your decision, then resumes from that exact call." (governance section, fetched via the site's HTML) [1]
- Lead capture from portals or forms, time to first contact, qualification questions, viewing booking and follow-up cadence: NOT FOUND.

### 1.4 Integrations
- Named: Salesforce, Gmail, LinkedIn, Apollo (homepage UI) [1]; HubSpot, Slack (governance example) [1]; Google Workspace mailbox and calendar [5]; Twilio, for Fastyr's own SMS programme only [5].
- Not named: Property Finder, Bayut, Dubizzle, Bitrix24, Zoho, Google Calendar as a booking target, WhatsApp Business API, any voice-telephony provider.

### 1.5 Voice and compliance
- Outbound calls: NOT FOUND on the current site.
- TDRA, DNC, calling hours, PDPL, AI disclosure: NOT FOUND.
- Data location: "Your information may be transferred to and processed in countries other than your country of residence", with SCCs [5].
- Security claims: "TLS 1.3", "AES-256", "Hosted on enterprise cloud infrastructure with SOC 2 certified providers". On its own certification: "actively working toward SOC 2 Type II certification" [4].
- Training: "No training on customer data — ever" [4]. The privacy policy instead says "unless you explicitly opt in" for non-Google data [5]. INFERENCE: the two pages are inconsistent.

### 1.6 Proof
- Named customers on site: NOT FOUND.
- ARR: "$10M", grown 10x from $1M "in three months" (ARR Club, 2026-11-11) [7]. Self-reported: ARR Club's source is a LinkedIn post, and the page does not describe independent verification [7].
- Founded 2024; Berkeley SkyDeck Batch 19 [7].
- Funding: NOT FOUND [7][8].
- Team size: "employing 3 people" per StartupSeeker meta description [8]. Low reliability (AI-generated profile).

### 1.7 Onboarding
- Pricing CTA "Get Started", which suggests self-serve sign-up [2].
- "Interview a worker" flow: choose industry, then meet workers [6].
- Setup time: NOT FOUND.
- What the customer provides: "a work email, a phone number and access to the tools" [1].

### 1.8 Weaknesses and gaps
- FACT: no real-estate vertical, no UAE presence, no Arabic, no WhatsApp on the current site [1][6].
- FACT: entry price is $2,000/month [2].
- INFERENCE (based on [1][2]): Fastyr is not a direct competitor for a Dubai lead responder. It is relevant only as a horizontal "AI worker" alternative.
- FACT: SOC 2 Type II is not yet held [4].

### 1.9 Tech stack clues
- "Daytona sandbox environment" for agent execution [4].
- OAuth 2.0 connections [4].
- Twilio for SMS [5].
- LLM, STT and TTS vendors: NOT FOUND.
- Careers page or job posts: NOT FOUND in site navigation [1].

**Confidence: medium.** The live site was read directly. Product scope has shifted relative to secondary sources, and the ARR and team figures are self-reported or AI-generated.

---

## 2. Neyox.ai (https://neyox.ai)

Access route: the live site failed on 2026-12-12 through both routes. The fetch tool reported "robots.txt could not be read". The browser reported "ended without loading a page" (also for www.neyox.ai). Wayback via the fetch tool was "SITE_BLOCKED". I used the Wayback Machine in a live browser instead [wayback]:
- homepage snapshot 2026-08-14 08:45:45 [9]
- Dubai page snapshot 2026-08-14 [10]
- pricing snapshot 2025-11-13 (latest capture) [11]
- integrations snapshot 2026-08-14 [12]
- privacy policy snapshot 2026-08-14 [13]
- terms snapshot 2026-07-22 [14]
- about snapshot 2026-05-17 [15]
- capture index [16]

### 2.1 Positioning
| Field | Evidence |
|---|---|
| One-line pitch | "Neyox.ai is a Voice AI platform that automates calls—qualifying leads, booking appointments, and supporting customers 24/7." [9] |
| Target customer | Multi-vertical SMBs; homepage list: "Insurance Services, Real Estate Firms, Lending Services, Recruitment Firms, Travel…, Medical…, Legal Firms, Telecom" [9] |
| Countries | Pricing: "Countries Covered: US, UK, AU, Ca, UAE" [11]. Gulf News: "expanding across the GCC… Abu Dhabi, Sharjah, and Riyadh" [17] |
| Languages | Homepage: "Choose from 30+ languages and accents" [9]. Dubai page list: "English Arabic Russian Hindi Urdu French Chinese" [10] |
| Channels | Voice inbound and outbound (core) [9]. WhatsApp described in the Dubai blog flow ("AI sends instant WhatsApp reply… If no response → Voice AI calls the lead") [10], but not on the integrations page [12]. SMS and email as product channels: NOT FOUND |

### 2.2 Pricing [11] (snapshot 2025-11-13; current pricing NOT FOUND because the live site is down)
| Plan | Price (USD) | Minutes | Notes |
|---|---|---|---|
| Lite | "$ 99 /Mo" | "Up To 250 Min/Mo" | "No Setup Fee", "Onboarding Support", "Private Number", "Call Recording, Transcripts & Analysis" |
| Boost | "$ 299 /Mo" | "Up To 1000 Min/Mo" | same inclusions |
| Edge | "$ 1199 /Mo" | "Up To 4800 Min/Mo" | same |
| Titan | "$ 3999 /Mo" | "Up To 20000 Min/Mo" | same |

- Overage, free trial and contract terms: NOT FOUND.
- INFERENCE: the effective rate is about $0.20–0.40 per included minute (price ÷ minutes).

### 2.3 Product loop
Source: the Dubai blog post, dated "November 29, 2025" [10]. It describes capability, not verified workflow.
- Capture: the agent "can automatically call potential buyers the moment they submit an enquiry on: Property Finder Bayut Dubizzle Website forms Google or Facebook ads WhatsApp lead ads" [10]. The mechanism (API, email parse) is NOT FOUND.
- Time to first contact: Gulf News reports a "40% reduction in lead response times" (self-reported) [17]. An absolute time is NOT FOUND.
- Qualification questions: "Cash or mortgage buyer", "Budget", "Location preference", "Purchase timeline", "Whether the client is in Dubai or abroad" [10].
- Booking: "AI books a viewing and sends a WhatsApp confirmation" [10]. Calendar systems named: NOT FOUND.
- Follow-up: "Follow up daily", "Send viewing reminders", "Re-engage inactive leads", "Request feedback after viewings" [10]. Cadence spacing is NOT FOUND.
- Handoff: "Only qualified leads are passed to agents" [10]. Gulf News reports Merlin's "60% increase in qualified lead handoffs" [17].
- CRM write-back: "Data entry into CRM (PropSpace, HubSpot, Yzer, Salesforce)" [10]. Homepage: "Upload the leads or connect tools like HubSpot" [9].
- Cold calling: "AI can call thousands of contacts daily from: Old databases Investor lists CRM archives Portal scraped data Expired listings" [10].

### 2.4 Integrations
- Integrations page [12] lists Zendesk Chat, Zendesk Support, LiveChat, Zoho Desk, Zapier, Webhook, Sprig, Qualtrics, SurveyMonkey, Typeform, Salesforce, CSV Upload, Intercom, FreshChat, Front and Slack, among others.
- Absent from the integrations page [12]: Property Finder, Bayut, Dubizzle, Bitrix24, HubSpot, Zoho CRM, Google Calendar, Calendly, Twilio and other telephony providers. "WhatsApp" appears only as a site "WhatsApp Chat" widget link.
- HubSpot is named on the homepage [9]. PropSpace, Yzer, HubSpot and Salesforce are named in the blog [10].
- Portal names appear only in blog copy [10], never as a listed integration.

### 2.5 Voice and compliance
- Outbound calls: yes. "Automate outbound calls… 24/7, at scale" [9]; cold calling described [10].
- TDRA, DNC/DNCR, calling hours, number registration, PDPL, AI disclosure: NOT FOUND on [9][10][13].
- Call recording: included in every plan ("Call Recording, Transcripts & Analysis") [11]. A consent or notification mechanism is NOT FOUND.
- Data location: NOT FOUND.
- Legal entity: "Neyox Outsourcing Pvt Ltd" [13]; footer address "99 Wall Street #612 New York, NY 10005" [14]. Terms: "governed by… the laws of India" [14].
- Voice cloning: "clone your own voice for a personal touch" [9].

### 2.6 Proof
- Gulf News, "A GN Focus Report", last updated 2025-07-04 [17]:
  - Neyox claims "40% reduction in lead response times" and a "50% rise in engagement".
  - Named customer Merlin Real Estate (Dubai), integrated "early 2025". Reported over six months: 40% cut in response time, "60% increase in qualified lead handoffs", "30% drop in missed after-hours inquiries".
  - All figures are self-reported. The piece is in the Corporate News section and reads as company-supplied content. INFERENCE, based on the "GN Focus Report" label and the absence of independent data.
- Homepage testimonials name non-UAE businesses only: a PR agency in New York, an insurance broker in Calgary, a realtor in Ontario, and others [9].
- Funding, team size, ARR: NOT FOUND.

### 2.7 Onboarding
- "no-code setup" [9]; "Easy Prompt Builder… simple setup wizard" [9]; "Add PDFs, images, or link your website" to the knowledge base [9].
- Every plan includes "No Setup Fee" and "Onboarding Support" [11].
- Setup time: NOT FOUND.

### 2.8 Weaknesses and gaps
- FACT: the live site was unreachable on 2026-12-12 through two routes. The last Wayback capture is 2026-08-14 [16].
- FACT: portal integrations are claimed in blog copy only [10] and are absent from the integrations page [12].
- FACT: the Dubai page promotes cold-calling "Portal scraped data" and "Expired listings" [10]. No mention of DNCR or calling hours. INFERENCE: this conflicts with Cabinet Resolution 56/2024 Art. 4(5) and 5(3) (see the UAE rules section).
- FACT: recording is on by default [11]. Art. 4(7) requires informing the consumer at call start, and no disclosure step is documented.
- FACT: the Wayback capture index lists URLs under categories such as "/category/casino/", "/category/forex-trading/" and Russian-language posts, plus about 40 "gohighlevel-*" pages [16]. INFERENCE: either SEO spam injected into the WordPress site, or the business also operates as a GoHighLevel agency. Both lower credibility.
- INFERENCE (based on the Indian entity and governing law [13][14] and the agency-style SEO pages [16]): Neyox looks like an outsourced/agency operation more than a product company with local UAE infrastructure.

### 2.9 Tech stack clues
- WordPress + Elementor (1,060 "elementor" references in the homepage HTML; "wp-content/plugins/wp-whatsapp-chat" in the capture index) [9][16].
- Homepage copy says "Autocalls supports over 30 languages" [9]. INFERENCE: the voice layer may be a white-labelled "Autocalls" product; the text is the only basis.
- Searched in the homepage HTML and found zero references to: Retell, Vapi, LiveKit, Twilio, ElevenLabs, Deepgram, OpenAI, Anthropic, Bland, Synthflow, Plivo, Telnyx [9].
- "Technology Partners & Integrations" logos are images named only by number, so they can't be identified from page source [9].
- Job posts: NOT FOUND.

**Confidence: low.** The live site is down, pricing is from Nov 2025, the Dubai workflow comes from a blog post, and the only metrics are self-reported press.

---

## 3. CallSphere (https://callsphere.ai)

Access route: the fetch tool [18]–[25].

### 3.1 Positioning
| Field | Evidence |
|---|---|
| One-line pitch | "AI Voice & Chat Agents for Customer Support"; "You don't build it. We deploy it." [18] |
| Target customer | SMBs; "Built for 50+ business types" [18] |
| Verticals | Healthcare/behavioral health, HVAC, IT/MSP, logistics, real estate, restaurants, dental, legal, insurance, automotive, financial services, hotels, printing [18] |
| Countries | "Live in 50 US states"; HQ "421 E St #29, San Diego, CA 92101" [18][24]. UAE appears only in blog posts [19][25][26] |
| Languages | Homepage: "57+ languages", none named [18]. UAE blog: "Arabic, English, Hindi, Urdu and 57+ languages, switching mid-call" [19] |
| Channels | Voice and web chat [18]; real-estate page adds text messages [20]. WhatsApp: "Voice + Chat + SMS + WhatsApp" in the Abu Dhabi blog, with WhatsApp placed in the Custom Build tier [26]. Not on the homepage [18], the UAE real-estate blog [19] or the About page [24] |

### 3.2 Pricing [21]
| Plan | Price (USD, "Billed monthly") | Notes |
|---|---|---|
| Answer | "$19/mo" | |
| Act | "$49/mo" | "Standard integrations; one system updated per workflow" |
| Orchestrate | "$99/mo" | "Connected workflows across multiple systems". UAE blog: "around AED 363 a month" [19] |
| Custom Build | "$149/mo" | "Custom AI agents & bespoke integrations"; WhatsApp and SSO per [26] |
| Enterprise | "Custom pricing" | |

- Usage: "Unlimited AI calls & conversations", but "AI & telephony usage at cost, no markup". "Voice estimates: ~$0.15/min inbound, ~$0.17/min outbound." [21]
- Trial: "7-day free trial on every plan for new customers"; "$1 card check, refunded right away" [21].
- Contract: "Cancel anytime"; annual billing "Save 20%" [21].
- No UAE/AED on the pricing page [21].

### 3.3 Product loop
Sources: UAE real-estate blog [19] (dated "Jun 17, 2026", updated "Sep 20, 2026"; tool cache: retrieved 2026-12-08) and US real-estate page [20].
- Capture: "Every enquiry is logged with contact details, requirements and consent." [19] The UAE blog names Property Finder and Bayut only as places buyers browse; it claims no integration [19]. The US page lists Zillow, Realtor.com and "portal inquiries" [20].
- Time to first contact: "< 1 min" speed-to-lead, which the page says "is not guaranteed" [20].
- Qualification (UAE): "buy or rent, budget, community, handover timeline, cash or mortgage"; leads scored "hot, warm or cold" [19].
- Booking: "books a viewing into Google Calendar or Outlook while the buyer is still on the line" [19].
- Follow-up: UAE blog mentions only "sends the confirmation" [19]. The US page describes a cadence with timed escalation of unclaimed leads [20].
- Handoff: "with a human handoff whenever you want one" [19]. US page: a caller asking for a person is transferred with no retention script [20].
- CRM write-back: "integrates with your calendar, with HubSpot and Salesforce, and with property CRMs through webhooks" [19].

### 3.4 Integrations
- Named: Twilio, Stripe, Square, Salesforce, HubSpot, Zendesk, Freshdesk, Slack, Google Calendar, Microsoft Teams, Shopify, Calendly, and industry systems. Caveat on the site: "logos do not imply endorsement or a one-click connector" [18]. Outlook [19]; Follow Up Boss, kvCORE, AppFolio, Buildium, Yardi [20].
- Not named: Property Finder or Bayut as integrations [19], Dubizzle, Bitrix24, Zoho [19]. The WhatsApp Business API appears only in blog copy [25][26].

### 3.5 Voice and compliance
- Outbound: return calls only on the real-estate page [20]; "Batch concurrent calling" for Sales & BDR on the technology page [23].
- UAE blog: "Keep a clean, PDPL-aware record". It does not mention TDRA, DNC, calling hours, recording or AI disclosure [19].
- US real-estate page: TCPA calling hours; DNC obligations "stay yours"; recording "with the disclosure your state requires"; AI disclosure: "says it is an AI assistant whenever it is asked" [20].
- Data location: all 11 subprocessors list "United States", including "OpenAI… AI language models for voice and chat agents" and "Twilio… Telephony and voice communication services" (page updated "November 18, 2026") [22].
- Conflicting UAE claims in blogs:
  - VoIP blog: "Infrastructure is deployed in UAE-based data centers (e.g., Khazna, Gulf Data Hub, or Moro Hub)", framed under a private-cloud model [25].
  - Abu Dhabi blog: "region-pinned storage" [26].
  - INFERENCE: neither is backed by a non-US subprocessor in [22].
- Homepage: "HIPAA compliant, BAA on every plan"; "GDPR/CPRA rights requests supported" [18].

### 3.6 Proof
- Named customers: SuperFulfill, SOS Wellness, Form + Function Dental Aesthetics, Life Thrive Solutions, Brighter Tomorrow Therapy, Neuropsychological Associates [18]; Playfunia [24]; Ehsan Associates (real estate, Karachi) [20]. UAE customers: NOT FOUND.
- Metrics: "24/7 inquiry coverage", "Setup from 24 hours" [18]. The UAE blog cites "Studies" with no source for five-minute versus one-hour response [19]. All self-reported.
- Founded 2024; funding and team size NOT FOUND [24].

### 3.7 Onboarding
- Done-for-you: "You don't build it. We deploy it." [18][23]
- Steps: "Configure" → "Understand & Act" → "Monitor & Refine" [23].
- Setup time: "Most businesses go live in 24 hours"; complex rollouts "1-2 weeks" [23]. The Abu Dhabi blog says "Live in 3–5 business days" and "1–3 weeks" [26]. INFERENCE: the claims are internally inconsistent.
- Customer provides: knowledge base, phone numbers, CRM/calendar/payments access [23]. Number porting or forwarding: NOT FOUND [23].

### 3.8 Weaknesses and gaps
- FACT: no Property Finder, Bayut or Dubizzle integration claimed [19].
- FACT: data is processed in the US per subprocessors [22]. Blog claims of UAE hosting are unsupported there [25].
- FACT: UAE telemarketing rules (Res. 56/2024) are not addressed on the UAE real-estate page [19]. The US page addresses TCPA [20].
- FACT: WhatsApp is not on core product pages [18][24]; it appears in the $149 Custom Build tier per one blog [26].
- INFERENCE (based on many city- and vertical-specific blog posts by the founder, e.g. [19][25][26]): UAE presence is SEO content, not a localised product.

### 3.9 Tech stack clues
- Subprocessors: AWS, OVHcloud, Cloudflare, OpenAI, Twilio, Stripe, Amazon SES [22].
- "It runs on the OpenAI Realtime API with sub-second latency" [19].
- Abu Dhabi blog lists "FastAPI, OpenAI Realtime, Agents SDK, NestJS, Supabase, ChromaDB, Twilio, WebRTC, PostgreSQL" [26].
- Technology page: "Kubernetes", "PostgreSQL" [23].
- Retell and Vapi appear only as comparison pages ("vs Retell AI", "vs Vapi") [18].

**Confidence: medium-high** for the product and pricing facts, which are consistent across the pages read. **Low** for UAE-specific claims, which come from blogs only and contradict each other.

---

## 4. Comparison table

| Field | Fastyr | Neyox.ai | CallSphere |
|---|---|---|---|
| Pitch | "Fully managed AI workers" [1] | Voice AI that "automates calls" [9] | "AI Voice & Chat Agents for Customer Support" [18] |
| Real-estate vertical | NOT FOUND | Yes [9][10] | Yes (US page; UAE blog) [19][20] |
| UAE named | NOT FOUND | Yes, "UAE" in coverage [11] | Blog only [19] |
| Languages (exact) | NOT FOUND | "30+"; Dubai list: English, Arabic, Russian, Hindi, Urdu, French, Chinese [9][10] | "57+"; UAE blog: Arabic, English, Hindi, Urdu [18][19] |
| Voice | NOT FOUND (worker gets "a phone number") [1] | Yes, inbound and outbound [9] | Yes, inbound; return calls; batch outbound [20][23] |
| WhatsApp | NOT FOUND | Blog flow only [10] | Blog only; Custom Build tier [26] |
| SMS | Own notifications only [5] | NOT FOUND | Yes [20] |
| Email | Yes (worker email) [1] | NOT FOUND | NOT FOUND as agent channel |
| Entry price | $2,000/mo [2] | $99/mo, 250 min (Nov 2025) [11] | $19/mo + usage at cost [21] |
| Usage basis | Credits [2] | Minutes [11] | Unlimited + ~$0.15–0.17/min [21] |
| Free trial | NOT FOUND | NOT FOUND | 7 days [21] |
| Contract | Cancel anytime [2] | NOT FOUND | Cancel anytime [21] |
| Portal capture (PF/Bayut/Dubizzle) | NOT FOUND | Claimed in blog [10]; not in integrations [12] | Not claimed [19] |
| Qualification questions | NOT FOUND | Cash/mortgage, budget, location, timeline, in Dubai/abroad [10] | Buy/rent, budget, community, handover, cash/mortgage [19] |
| Calendar | Google Calendar (mailbox automation) [5] | NOT FOUND | Google Calendar, Outlook [19] |
| CRM | Salesforce, HubSpot [1] | HubSpot, Salesforce; blog: PropSpace, Yzer [9][10] | HubSpot, Salesforce, webhooks [19] |
| Bitrix24 / Zoho CRM | NOT FOUND | NOT FOUND (Zoho Desk only) [12] | NOT FOUND |
| Telephony vendor | Twilio (SMS) [5] | NOT FOUND | Twilio [22] |
| TDRA / Res. 56 / DNCR | NOT FOUND | NOT FOUND | NOT FOUND (UAE pages) |
| Calling hours | NOT FOUND | NOT FOUND | TCPA only (US) [20] |
| Recording disclosure | NOT FOUND | NOT FOUND (recording included) [11] | US state-law disclosure [20] |
| AI disclosure | NOT FOUND | NOT FOUND | "whenever it is asked" (US) [20] |
| PDPL | NOT FOUND | NOT FOUND | "PDPL-aware record" [19] |
| Data location | International transfers, SCCs [5] | NOT FOUND | US (all subprocessors) [22] |
| Named UAE customer | NOT FOUND | Merlin Real Estate (press) [17] | NOT FOUND |
| Metrics | $10M ARR, self-reported [7] | 40% faster response, self-reported [17] | "Setup from 24 hours" [18] |
| Funding | NOT FOUND | NOT FOUND | NOT FOUND |
| Team size | "3" (AI-generated profile) [8] | NOT FOUND | NOT FOUND |
| Onboarding | Self-serve "Get Started" [2] | No-code wizard + onboarding support [9][11] | Done-for-you, "24 hours" [23] |
| LLM / voice stack | Daytona sandboxes [4] | "Autocalls" mention (inference) [9] | OpenAI Realtime, Twilio [19][22] |

---

## 5. Property portal facts: how leads reach agencies

### Property Finder
- Official API: "Enterprise API 2.0 is Property Finder's most advanced integration solution for real estate agencies using external CRMs." It covers "Listings, Leads, Users and SuperAgent status data"; "Receive and process leads directly in your CRM" [27]. (tool cache: retrieval date unknown)
- Access:
  - Keys are generated under "Developer Resources > API Credentials > New API Key" and require a Decision Maker account.
  - Up to 3 active API keys and 2 sandboxes per account.
  - The FAQ says access is free [27].
- Webhooks (PF Expert documentation): "The web hooks will allow third party application to get notified from several events". Lead events include "lead.new, lead.assigned, lead.status, lead.updated, lead.deleted". Hook creation takes "target" (endpoint URI) and "event" [28].
  - The generic payload has "event", "client", "concept" (id, namespace, sub_namespace). No lead field list is shown [28].
  - The page does not say whether this is the legacy or the 2.0 API [28]. (tool cache: retrieval date unknown)
- Developer network: PFDN "connects CRMs, lead management platforms, and custom software developers with Property Finder"; partner requirements NOT FOUND [29].
- Lead email field layout: NOT FOUND on any official Property Finder page opened.

### Bayut (also covers dubizzle leads in Profolio)
- Official: Profolio Leads log tabs "Phone, WhatsApp, Chat, Email, and SMS". "WhatsApp Leads are only available for Bayut." Email notifications, CRM export, API and lead fields: NOT FOUND on that page [30]. (tool cache: retrieval date unknown)
- Third-party, not official:
  - LeadSquared's connector "periodically captures leads from your Bayut account", default "15-minute frequency to pull data", using a Bayut API key. The Bayut field names are not listed [31].
  - INFERENCE: Bayut lead access for third parties is an API-key pull, not a push webhook. The basis is [31] plus third-party marketplace listings seen in search results, which I did not open and do not cite.
- Lead email field layout: NOT FOUND on any official Bayut page opened.

---

## 6. UAE rules: Cabinet Resolution No. 56 of 2024 (Telemarketing)

Official text: UAE Legislation portal [32] (tool cache: retrieved 2026-12-11). Law-firm summary: Clyde & Co [33].

| Topic | Text |
|---|---|
| Definition | Telemarketing: "Phone Calls made by a company or a natural person to a Consumer for marketing, advertising or promoting" (Art. 1) [32] |
| Scope | "all companies licensed in the State, including those located in free zones" (Art. 3(1)) [32] |
| Licence | "Obtain prior approval to practice Phone Marketing activity from the Competent Authority." (Art. 4(1)) [32] |
| Numbers | "Use local Phone numbers issued by telecommunications companies licensed in the State" (Art. 4(3)); no unregistered numbers (Art. 4(13)) [32] |
| DNCR | "Do not call for marketing products or services to Consumers whose numbers are listed on the DNCR." (Art. 4(5)) [32] |
| Records and recording | "Maintain a record of all Marketing Phone Calls made" (4(6)); "Record Marketing Phone Calls, with the necessity of informing the Consumer of this recording when the call begins." (4(7)) [32] |
| Identification | "Identify the Company and the purpose of the call at the beginning" (4(11)) [32] |
| Hours | "Make Marketing Phone Calls only during the period from 9:00 am to 6:00 pm." (Art. 5(3)) [32] |
| Retries | No callback after rejection (5(4)); unanswered calls retried no "more than once a day" and "a maximum of twice a week" (5(5)) [32] |
| Automation | "Automated communication systems may be used for marketing" (5(6)) [32] |
| Opt-in check | "Ask the Consumer whether he wants to continue the Phone Call or not before starting to market" (5(7)) [32] |
| Effective | 60 days after publication (Art. 11) [32]; Clyde & Co: "Effective from 27 August 2024" [33] |
| Penalties (Res. 57) | Calling a DNCR-listed consumer: "AED 50,000" first, "AED 75,000" second, "AED 150,000" third and later [33] |

**Customer-submitted enquiries.**
- FACT: Art. 1 says unwanted marketing calls "do not include Marketing Phone Calls made at the request of the Consumer" [32].
- FACT: Art. 4(4) requires a channel for consumers interested in marketing information, and says "marketing communication is only made with these Consumers" [32].
- FACT: there is no separate existing-customer exemption [32].
- INFERENCE (not legal advice):
  - A call responding to a portal enquiry the consumer submitted plausibly counts as "at the request of the Consumer". That would take it outside the "unwanted call" category, and arguably reduces the DNCR concern.
  - The text does not expressly exempt such calls from the other Art. 4 and 5 obligations (licence, local numbers, recording notice, hours, identification).
  - Whether a listing enquiry counts as a request for a call should be confirmed with UAE counsel.

---

## 7. Meta WhatsApp Business Platform

Official pricing page "Updated: Sep 30, 2026" [34] (tool cache: retrieval date unknown). I downloaded the official rate cards from that page's links in a browser on 2026-12-12 [35].

**Messaging rules [34]**
- Customer service window: "When a WhatsApp user messages you or calls you, a 24-hour timer called a customer service window starts."
- Outside it: "If it is not open, businesses can only send template messages to reach out to users."
- Templates are categorised "Marketing", "Utility" and "Authentication". Service messages are "Any non-template message not powered by the Meta Business Agent Platform".
- Free entry point window: "may remain open for up to 7 days."

**Pricing model [34]**
- "Effective July 1, 2025 – Meta charges on a per-message basis". Charges apply only when a message is delivered.
- From Oct 1, 2026: "Meta resumed charging, on a per-message basis, for messages that were previously free". This covers service messages beyond "1,000 free service messages per month" per business number, and utility messages sent in an open window.
- AED billing currency launched "April 1, 2026".

**UAE list rates, effective October 1, 2026 [35]** (rate-card title: "Cost per message… effective October 1, 2026")

| Currency | Marketing | Utility | Authentication | Auth-International | Service |
|---|---|---|---|---|---|
| USD | 0.0576 | 0.0157 | 0.0157 | 0.051 | 0.0157 |
| AED | 0.2115 | 0.0576 | 0.0576 | 0.1872 | 0.0576 |

- Note: Meta no longer uses per-conversation pricing. The rate is per delivered message [34].
- AI Providers policy: covers "Providers and developers of artificial intelligence or machine learning technologies" such as general-purpose AI assistants. The policy says it does not change charging for other businesses [36]. The UAE is not mentioned [36].
- INFERENCE: a brokerage-specific lead bot is a business using AI, not an "AI Provider". Confirm with Meta or a BSP.

---

## 8. Open questions

1. Neyox: is the company still operating? The site was unreachable on 2026-12-12. Current pricing, actual portal integration method, telephony vendor and Res. 56 compliance are all unknown.
2. Neyox: does "Autocalls" refer to a white-label vendor, and which voice stack sits under it?
3. Fastyr: does it place voice calls at all today? The site gives a worker "a phone number" but shows no calling. Which LLM vendors does it use?
4. Fastyr: is the $10M ARR verifiable, and what is the team size? Only self-reported and AI-generated sources exist.
5. CallSphere: is any UAE number (local DID), UAE data residency or WhatsApp actually live? Subprocessors are US-only.
6. Property Finder: exact lead payload fields for Enterprise API 2.0 lead webhooks. Is there an official lead-notification email format?
7. Bayut: official Leads API documentation, push versus pull, and the lead field list.
8. Res. 56/2024: does responding to a portal enquiry require a telemarketing licence and the 9:00–18:00 window? This needs counsel.
9. Funding for all three: NOT FOUND.

---

## Sources

All accessed 2026-12-12 unless noted. "Tool cache" means the fetch tool served a stored copy with the date shown.

1. https://fastyr.ai/ [browser]
2. https://fastyr.ai/pricing [browser]
3. https://fastyr.ai/about [browser]
4. https://fastyr.ai/security [browser]
5. https://fastyr.ai/privacy [browser] ("Last updated: September 12, 2026")
6. https://fastyr.ai/interview [browser]
7. https://www.arr.club/fastyr/fastyr-grew-arr-10x-to-10m-in-three-months (tool cache: 2026-12-11)
8. https://startup-seeker.com/company/fastyr~ai (tool cache: 2026-10-26)
9. https://web.archive.org/web/20260814084545/https://neyox.ai/ [wayback, browser]
10. https://web.archive.org/web/20260814091136/https://neyox.ai/dubai-real-estate-voice-ai-lead-generation/ [wayback]
11. https://web.archive.org/web/20251113082730/https://neyox.ai/pricing/ [wayback]
12. https://web.archive.org/web/20260814094551/https://neyox.ai/integrations/ [wayback]
13. https://web.archive.org/web/20260814093908/https://neyox.ai/privacy-policy/ [wayback]
14. https://web.archive.org/web/20260722052034/https://neyox.ai/terms-conditions/ [wayback]
15. https://web.archive.org/web/20260517031455/https://neyox.ai/about-us/ [wayback]
16. https://web.archive.org/cdx/search/cdx?url=neyox.ai/*&collapse=urlkey&filter=statuscode:200&fl=original,timestamp [wayback capture index]
17. https://gulfnews.com/business/corporate-news/neyoxai-reports-40-faster-lead-response-times-with-voice-ai-agents-in-dubai-property-market-1.500187234
18. https://callsphere.ai/
19. https://callsphere.ai/blog/smb-uae-real-estate-ai-voice-agent (tool cache: 2026-12-08)
20. https://callsphere.ai/industries/real-estate
21. https://callsphere.ai/pricing
22. https://callsphere.ai/subprocessors
23. https://callsphere.ai/how-it-works and https://callsphere.ai/technology
24. https://callsphere.ai/about
25. https://www.callsphere.ai/blog/voip-calling-solutions-dubai-uae-businesses (tool cache: date unknown)
26. https://callsphere.ai/blog/ai-receptionist-abu-dhabi-it-msp-implementation-guide
27. https://support.propertyfinder.ae/hc/en-us/articles/28266806720914 (tool cache: date unknown)
28. https://expert.propertyfinder.ae/documentation/hook (tool cache: date unknown)
29. https://pfdn.propertyfinder.com/
30. https://bayut.com/agentportal/?p=2814 (tool cache: date unknown)
31. https://help.leadsquared.com/integrate-bayut-with-leadsquared/ (third-party)
32. https://uaelegislation.gov.ae/en/legislations/2519/download (official; tool cache: 2026-12-11)
33. https://www.clydeco.com/en/insights/2024/07/uae-tightens-telemarketing-regulations-what-you-ne
34. https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing (tool cache: date unknown; also opened in browser)
35. Meta rate cards (USD and AED list rates), linked as "USD list rates" and "AED list rates" from [34]. Downloaded in a browser from signed fbcdn.net links, which expire; re-download from [34].
36. https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing/ai-providers (tool cache: 2026-10-27)

Opened but unusable:
- https://fastyr.ai (fetch tool error, so read via browser instead)
- https://neyox.ai and https://www.neyox.ai (robots.txt unreachable in the fetch tool; page failed to load in the browser)
- https://web.archive.org/web/2026/https://neyox.ai/ (fetch tool: "SITE_BLOCKED")
