# 30-day plan

Assumes Suraj builds alongside a day job and Devang opens doors. Dates are relative to Day 1.

## Week 1: validate and unblock
- [ ] Devang intros to 5 agency owners; run 20-minute calls about portal lead handling today (who replies, how fast, after hours).
- [ ] Collect 20 real sample portal enquiry emails from one agency; adapt `intake.py` to the real layouts and add them as test fixtures.
- [ ] Get Property Finder Enterprise API credentials (needs the agency's Decision Maker) and capture a real `lead.new` webhook payload; ask Bayut for API docs. Build `/intake/propertyfinder` from the real payload.
- [ ] Check whether Neyox is still operating and test a CallSphere $19 trial (7 days) with a fake Dubai enquiry; note reply time, language, and whether either discloses it is an AI. Fill the "Still unknown" list in `01-teardown.md`.
- [ ] Meta Business verification, WhatsApp number, submit templates `lead_first_touch` and `lead_nudge`.
- [ ] Ask a UAE lawyer the five questions in `03-compliance.md`.
- [ ] Decide legal entity and who sells in Dubai.

## Week 2: make it run for a real agency
- [ ] Deploy on a small VM with HTTPS; set env vars; point the agency's portal lead email forwarding at `/intake/email`.
- [ ] Load broker list and viewing hours; connect CRM webhook (or a Google Sheet via Apps Script).
- [ ] Turn on Claude brain; review 30 simulated conversations in English and Arabic; tune prompts and phrasing with a native Arabic speaker.
- [ ] Add Hindi, Urdu and Russian phrase tables to the rule fallback if pilots need them.

## Week 3: pilot
- [ ] Go live for 1 to 2 agencies on **after-hours enquiries only**.
- [ ] Read every transcript daily; fix wrong extractions and awkward replies; track handoff reasons.
- [ ] Send the owner the weekly report at the end of the week.

## Week 4: prove and price
- [ ] Compute: median reply time, after-hours leads captured, qualified, viewings booked, cost per lead.
- [ ] Ask each pilot agency to commit to a paid month (AED 3,000 flat or per seat) and one referral.
- [ ] Decide: widen to day-time leads, add voice (only if legal says yes), or switch to Idea 1 if pilots stall.

## Go / no-go at Day 30
Go if at least one pilot agency pays and booked viewings exceed what after-hours staffing would have produced. No-go signals: portal terms block access, agencies will not pay above CallSphere's price, or conversations need handoff on more than about half of leads.
