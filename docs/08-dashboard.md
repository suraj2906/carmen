# Broker dashboard (first version)

Built from the front-end plan (steps 1 to 5). Served by the existing FastAPI app at `/app`, so it needs no new service, build step or Node.

## Open and log in
- URL: `https://<your-service>.onrender.com/app` .
- Set `CARMEN_ADMIN_PASSWORD` on the host (a secret you choose; optionally `CARMEN_ADMIN_USER`, default `owner`). The owner account is created from it on every start, so changing the variable changes the password. Without it nobody can log in (the API key still works for scripts).
- `CARMEN_SESSION_SECRET` signs the 7-day cookie (generated in `render.yaml`).
- Agent accounts: `users` table rows with role `agent` and `agent_name` equal to a broker name see only their leads. There is no screen to add them yet.

## Screens
- **Login**: dark Carmen card with glow (Fastyr style).
- **Dashboard**: "Waiting on you" card (leads handed to a broker) on top; headline speed to lead (median first reply, share under 60 s) and buyer quality (cash, mortgage, renters, not asked yet); new leads, viewings, handoffs; leads per day; sources; activity feed. Range chips Today, 7, 30 days.
- **Leads**: search, status chips with counts ("Needs broker" first), table; click opens the drawer: contact timeline tiles, handoff or running brief, WhatsApp and voice thread (calls collapse to an expandable transcript), qualification, viewings, offered slots, audit trail.
- **Viewings**: week grid, agent filter chips, "today" list; click opens the lead drawer.
- Phones: one column, drawer full width. Dark Carmen profile card in the sidebar footer. Calls, Settings, Compliance show as "soon".

## Endpoints added (cookie or `X-Carmen-Key`)
`POST /auth/login`, `POST /auth/logout`, `GET /me`, `GET /leads` (filters `status`, `q`, `agent`, paging; adds timestamps, listing, first reply), `GET /leads/counts`, `GET /leads/{id}`, `GET /leads/{id}/transcript` (adds `channel`), `GET /viewings?frm&to&agent`, `GET /stats?range=today|7d|30d`.

## Deliberate differences from the plan
- Plain HTML, CSS and JavaScript in `carmen/web/`, no React, Tailwind or charts library: Render's Python runtime has no Node build, and this keeps one deploy. Move to React later if the UI grows.
- Buyer quality uses what Carmen collects today: financing is only `cash` or `mortgage` (no "loan approved" state).
- Read-only: assign, take over, reply, reschedule, Settings, Calls, Compliance and live updates (SSE) are not built.
- Charts are hand-drawn bars.

## Not verified
Run locally with seeded data in headless Chromium (login, all three screens, drawer, phone width); 55 tests pass. Not yet deployed. On Render's free plan the disk is not available, so `CARMEN_DB` data is lost on each restart and login rows are rebuilt from env on start.

## Landing page
The root `/` is a public single-page landing (`carmen/web/landing.html`, no login): speed to lead headline, how it works, safeguards, Carmen's dark employee card. No customer names, logos or statistics; illustrative figures are labelled as examples.
