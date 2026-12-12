# Deploy on Render

`render.yaml` defines one web service, `carmen`, region **singapore**, Python runtime, branch `claude/funny-hawking-uwd69c`. No secret values are in the file: variables marked `sync: false` are entered by hand in the Render dashboard when the blueprint is applied; `generateValue: true` makes Render create a random value you can then read in the dashboard.

## Why one service, not two

The API (WhatsApp and CRM webhooks) and the LiveKit voice worker both read and write the same SQLite file: leads, opt-outs, bookings. A Render persistent disk attaches to one service, so a separate worker service would see its own empty database. WhatsApp opt-outs would not reach voice, and the two could double-book a broker. One service runs both processes (`scripts/start_all.sh`). Splitting them needs a shared database (Postgres) first; the store has not been ported.

Consequences: a disk means one instance (no horizontal scaling) and a short outage on each deploy.

## Processes

| Process | Build | Start | Port |
|---|---|---|---|
| Web app (FastAPI) | `pip install --upgrade pip && pip install ".[llm,voice]"` (shared) | `uvicorn carmen.api:app --host 0.0.0.0 --port $PORT` | `$PORT` set by Render |
| Voice worker (LiveKit) | same build | `python -m carmen.voice_agent start` (restarted every 10 s if it exits) | outbound only; no public port |
| Service start command | | `bash scripts/start_all.sh` | |

`scripts/start_all.sh` starts the worker only if `LIVEKIT_URL`, `LIVEKIT_API_KEY` and `LIVEKIT_API_SECRET` are all set, so you can deploy the API first and add voice later. If the API dies the container exits and Render restarts it.

Health check: `GET /health` returns `{"ok": true, "whatsapp_dry_run": ..., "voice_enabled": ...}`.

## Webhook URLs (after deploy)

- WhatsApp: `https://<service>.onrender.com/webhooks/whatsapp` (verify token = `WHATSAPP_VERIFY_TOKEN`)
- Portal or website leads: `POST /intake/email` and `POST /intake/form` with header `X-Carmen-Key: <CARMEN_INTAKE_KEY>`
- Follow-ups: `POST /jobs/followups` every 5 minutes with the same header (add a Render cron job or an external scheduler; not in the blueprint)

## Environment variables

Secret = enter by hand (or generated), never commit.

| Name | Needed by | Secret | Value or note |
|---|---|---|---|
| `PYTHON_VERSION` | build | no | `3.12.8` |
| `CARMEN_DB` | both | no | `/data/carmen.db` (on the disk) |
| `CARMEN_TZ` | both | no | `Asia/Kolkata` for the Mumbai test |
| `CARMEN_DEFAULT_CC` | both | no | `91` |
| `CARMEN_CURRENCY` | both | no | `INR` |
| `CARMEN_RENT_PERIOD` | both | no | `monthly` |
| `CARMEN_AGENCY_NAME`, `CARMEN_BRAND_PERSONA` | both | no | names spoken and sent to customers |
| `CARMEN_VOICE_ENABLED` | both | no | `false`: keeps outbound AI calling off |
| `CARMEN_MODEL` | both | no | `claude-haiku-5-5` |
| `ANTHROPIC_API_KEY` | both | **yes** | without it the English-only rule brain answers |
| `CARMEN_BROKERS` | both | **yes** | `Name:+91XXXXXXXXXX`, the agent phone for alerts (personal data) |
| `CARMEN_CRM_WEBHOOK_URL` | both | **yes** | optional |
| `CARMEN_INTAKE_KEY` | web | **yes, generated** | read it in the dashboard for your intake callers |
| `WHATSAPP_TOKEN` | both | **yes** | Meta access token |
| `WHATSAPP_PHONE_NUMBER_ID` | both | **yes** (entered by hand) | an identifier, not a credential, but kept out of git |
| `WHATSAPP_APP_SECRET` | web | **yes** | webhook signature check |
| `WHATSAPP_VERIFY_TOKEN` | web | **yes, generated** | type the same value into Meta |
| `WHATSAPP_FIRST_TOUCH_TEMPLATE`, `WHATSAPP_NUDGE_TEMPLATE`, `WHATSAPP_CONFIRM_TEMPLATE` | both | no | `lead_first_touch`, `lead_nudge`, `viewing_confirmation` |
| `LIVEKIT_URL` | voice | **yes** (entered by hand) | `wss://<project>.livekit.cloud` |
| `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET` | voice | **yes** | |
| `CARMEN_VOICE_AGENT_NAME` | voice | no | `carmen-voice`, must match the SIP dispatch rule |
| `CARMEN_VOICE_IDLE_PROCS` | voice | no | `1`, fewer warm processes means less RAM |
| `CARMEN_STT`, `CARMEN_STT_MODEL`, `CARMEN_STT_LANG` | voice | no | `inference`, `deepgram/nova-3`, `multi` |
| `CARMEN_TTS`, `CARMEN_TTS_MODEL`, `CARMEN_TTS_LANG` | voice | no | `inference`, `cartesia/sonic-3`, `hi` |
| `CARMEN_TTS_VOICE` | voice | no (hand-entered) | optional Cartesia voice id; empty = model default |
| `CARMEN_TEST_CALLER` | voice | no | stand-in caller for browser tests |

Optional, not in the blueprint: `CARMEN_STT_MODE`, `CARMEN_STT_KEYTERMS`. Only if switching providers: `SARVAM_API_KEY` (`CARMEN_STT=sarvam`), `DEEPGRAM_API_KEY` (`CARMEN_STT=deepgram`), `CARTESIA_API_KEY` (`CARMEN_TTS=cartesia`), `ELEVEN_API_KEY` (`CARMEN_TTS=elevenlabs`). The default needs only the three LIVEKIT_* vars plus `ANTHROPIC_API_KEY`.

## Not verified

The blueprint parses as YAML and `start_all.sh` was run locally (API healthy with and without LiveKit variables). It was **not** validated against Render's schema or deployed. Check in Render: the `standard` plan size is enough for the voice worker, `PYTHON_VERSION` 3.12.8 is accepted, and persistent disks are available on your plan.

New optional settings (Sarvam, recording, SIP trunk) are listed in `.env.example` and `09-voice-improvements.md`; secrets go in the Render dashboard only.
