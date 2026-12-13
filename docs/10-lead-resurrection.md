# Lead Resurrection (Revive)

Agencies sit on thousands of leads that went quiet because nothing fitted at the time. When a listing appears in the listings sheet, Carmen finds the old leads it fits and, if sending is switched on, sends each one a single WhatsApp invitation. A reply goes into the normal qualify-and-book flow, with the listing attached to the lead.

Code: `carmen/revive.py`. Screen: **Revive** in the dashboard. Tests: `tests/test_revive.py`.

## How matching works

A listing fits a lead when all of these hold:
- **Deal:** sale listings go to buyers and rent listings to renters. Leads whose intent is unknown are skipped.
- **Area:** the lead's area and the listing's area overlap ("Bandra" fits "Bandra West").
- **Bedrooms:** an exact match, or one bedroom more than asked for.
- **Budget:** the price is at most 10% over the lead's budget.
- **Enough is known:** at least one of bedrooms or budget must be known. An area alone is not enough to message someone.

Each match gets a fit score out of 100, and the screen shows it with the reasons.

## Who is never invited
- Opted-out leads, numbers on the do-not-contact list, leads with a broker (handoff) and leads with a booked viewing.
- Leads still in a conversation: a lead that is not cold counts as quiet only after `CARMEN_REVIVE_STALE_DAYS` (14).
- A lead already invited to this listing.
- A lead invited in the last `CARMEN_REVIVE_GAP_DAYS` (14) days.
- A lead after `CARMEN_REVIVE_MAX` (3) invitations without a reply.
- Anyone beyond the first `CARMEN_REVIVE_PER_LISTING` (25) leads for one listing.

Every send also goes through the WhatsApp compliance gate. During quiet hours an invitation is held and retried by the job the next morning.

## Sending is OFF by default

`CARMEN_REVIVE=off` shows the matches and sends nothing. Two things need deciding first:
1. **Consent.** An old enquiry about one flat may not count as consent to hear about other listings under the UAE PDPL or India's DPDP Act. Ask counsel. One option is a consent line on intake forms and the first WhatsApp message.
2. **Template.** Messages outside the 24-hour window need an approved WhatsApp template in Meta's MARKETING category. Name it in `WHATSAPP_REVIVE_TEMPLATE` (default `new_listing_match`). It takes four parameters: first name, listing title, area and price. The template should include an opt-out line ("Reply STOP ...").

Once both are settled:
- `CARMEN_REVIVE=manual`: the owner presses **Invite** per listing. Agents can see their own leads' matches but cannot send.
- `CARMEN_REVIVE=auto`: the follow-up job (`POST /jobs/followups`) invites matches for listings that appear in the sheet after the first run. The first run only records the existing sheet as the baseline, so current stock is not sent to everyone at once.

## Listings sheet

`CARMEN_LISTINGS_FILE` points to a CSV with the columns ref, title, area, bedrooms, price, deal (sale or rent), status, notes. Only rows whose status is empty or "available" are matched. See `data/listings.sample.csv`. The same sheet is what Carmen answers listing questions from.

## Results

The Revive screen and `GET /revive` show, for the last 30 days, the number of leads invited, how many replied, and how many booked a viewing after their invitation.
