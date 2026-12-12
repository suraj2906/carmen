# Go-to-market and pricing

## Who to sell to first
Agencies of **5 to 30 brokers** with no in-house call team, running Property Finder / Bayut listings. There are 7,900+ agencies and about 39,776 licensed brokers in Dubai (research doc), so even 50 agencies is under 1% of the market. Start with agencies in Devang's network.

## Pricing (from the research doc, to test in pilots)
| Plan | Price | Notes |
|---|---|---|
| Per seat | AED 250 to 400 per broker per month | Easiest to explain; 10 brokers = AED 2,500 to 4,000 |
| Per agency | AED 3,000+ per month | Flat; include a lead-volume cap and overage |
| Pilot | Free for 30 days on after-hours enquiries only | Measure viewings booked; convert on results |

Price anchors (USD at 3.6725 AED):

| Product | Public price | In AED |
|---|---|---|
| CallSphere | $19 to $149 a month + usage at cost, about $0.15 to $0.17/min | about 70 to 547 + usage |
| Neyox (Nov 2025 snapshot) | $99 (250 min), $299 (1,000), $1,199 (4,800), $3,999 (20,000) | about 364, 1,098, 4,403, 14,686 |
| Fastyr | $2,000 a month entry | about 7,345 |
| Carmen target | AED 3,000 flat per agency | about $817 |

A Dubai customer-service rep averages about AED 3,322 a month before visa and housing. Position at "less than one junior telesales hire, covers nights and weekends". Expect agencies to compare against the $19 tool; the answer is booked viewings, WhatsApp-native follow-up, compliance and done-for-you setup. Fallback: an AED 1,200 to 1,500 starter plan.

## Unit economics (to measure, not assume)
- Messaging cost per lead, worst case (both templates billed as Marketing at AED 0.2115, every bot reply billed as Service at AED 0.0576, nothing free):
  - engaged lead (1 template + 8 replies): about AED 0.67
  - non-responder (1 template + 5 nudges): about AED 1.27
  - 300 leads a month, 60% engaged: about AED 300 a month, or 10% of a AED 3,000 plan. Real cost is lower because the first 1,000 service messages per number are free. Source: Meta rates in `docs/TEARDOWN_EVIDENCE.md` section 7.
- Model cost per lead: roughly 6 to 10 short turns; measure from real transcripts in the pilot.
- Voice (if ever enabled): about $0.125 a minute on Retell per the research doc (about AED 0.46), so a 3-minute call is about AED 1.4.
- Target gross margin above 80% on a AED 3,000 agency plan; verify with pilot data.

## Pitch (30 seconds)
"Every Property Finder lead that waits until morning is a lead a faster agency answers first. Carmen replies on WhatsApp within a minute, in the customer's language, asks the five questions your telesales would ask, and books the viewing in your broker's calendar. You only talk to people who want to see a property. Free for 30 days on after-hours leads."

## Metrics that sell it (all in the weekly report)
Median first-response time; share answered under 60 seconds; after-hours leads captured; qualified leads; viewings booked; handed to broker.

## Outreach
1. Warm intro through Devang to 10 agency owners.
2. Offer: "Send me your last 50 portal enquiries. I'll show how many arrived after hours and how long they waited." (Uses their own data, no integration needed.)
3. Pilot on after-hours only so nothing changes for day staff.
4. Convert on booked viewings; ask for one named referral per pilot.

## Risks to the plan
- Crowded: Neyox and CallSphere already sell here. Differentiation has to show in pilot numbers, not slides.
- Portal / CRM terms may restrict third-party access to enquiry data.
- Brokers resist being replaced: sell as an assistant that books their viewings.
