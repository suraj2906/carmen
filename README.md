# Carmen: AI lead responder for Dubai property agencies

Answers and follows up on buyer and tenant enquiries in place of a junior telesales agent: replies on WhatsApp in under a minute, qualifies, books viewings with the broker, nudges non-responders, writes back to the CRM, and hands off to a human when it should.

Products studied: Fastyr (a pattern reference, not a competitor), Neyox.ai and CallSphere. See `docs/01-teardown.md`; sourced evidence in `docs/TEARDOWN_EVIDENCE.md`.

## Live demo
Open `demo/index.html` in a browser (or the published page): a browser-only simulation of the same rules, with a simulated clock. No server needed.

## Try it (no keys needed)
```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev,llm]"
python -m carmen.cli demo      # portal email -> WhatsApp chat -> viewing booked
python -m pytest -q            # 47 tests
```

## Run the service
```bash
cp .env.example .env           # fill in; leave tokens empty for dry run
set -a; . ./.env; set +a
uvicorn carmen.api:app --port 8000
```
| Endpoint | Purpose |
|---|---|
| `POST /intake/email` | `{subject, body, sender}` from forwarded portal lead emails (header `X-Carmen-Key`) |
| `POST /intake/form` | website form / CRM JSON |
| `GET/POST /webhooks/whatsapp` | Meta verification and inbound messages (HMAC-checked) |
| `POST /jobs/followups` | call every ~5 minutes from cron |
| `GET /leads`, `/leads/{id}/transcript`, `/report/weekly?text=true` | broker and owner views |

## Dashboard
Broker web app at `/app` (login, Dashboard, Leads with conversation drawer, Calls log, Viewings calendar), served by the same FastAPI process. Details: `docs/08-dashboard.md`.

## Voice (inbound, LiveKit)
`carmen/voice_core.py` + `carmen/voice_agent.py`: callers talk to the same service over LiveKit SIP with STT and TTS through LiveKit Inference by default (Cartesia models, billed via LiveKit; Sarvam, Deepgram, direct Cartesia and ElevenLabs selectable). Runbook and Mumbai test script: `docs/06-voice-livekit.md`. Not yet run against live vendors.

Speed, Hinglish, turn-taking, call log, transfer, summaries, recording and callbacks: `docs/09-voice-improvements.md` (the risky ones are off by default).

## Lead Resurrection
New listings are matched against cold and quiet leads; the **Revive** screen shows who fits and why. Sending is off until consent and a WhatsApp marketing template are settled: `docs/10-lead-resurrection.md`.

## Deploy
`render.yaml` + `docs/07-deploy-render.md`: one Render web service (singapore) running the API and the voice worker on a shared disk.

## Layout
`carmen/` code (intake, brain, compliance, booking, followup, channels, crm, service, api) · `tests/` · `docs/` teardown, spec, compliance, GTM, 30-day plan.

## Status
Working, tested MVP of the loop. **Not built:** outbound voice calling (deliberately off pending legal review), dashboard UI, multi-tenant billing, real portal email formats (verify in week 1). Nothing here is legal advice.
