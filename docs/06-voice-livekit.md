# Voice on LiveKit (inbound calls)

Built: `carmen/voice_core.py` (call logic, fully tested offline) and `carmen/voice_agent.py` (LiveKit worker). Written against `livekit-agents` 1.9.x. **Not yet exercised against a live LiveKit server, SIP trunk or STT/TTS vendor**: the build environment could not reach them. The first real call is the first real test.

## How a call flows

```
caller -> carrier number -> SIP trunk -> LiveKit room
   -> VAD (Silero) -> STT (LiveKit Inference | Sarvam | Deepgram) -> CarmenAgent.llm_node -> VoiceCall.hear
   -> Service (rules or Claude, compliance, booking, audit) -> TTS (LiveKit Inference | Cartesia | ElevenLabs) -> caller
```

- LiveKit's "LLM" step is replaced by Carmen's own service (`llm_node` override). Qualification, guardrails, slot booking, opt-out, handoff, audit log and broker WhatsApp alerts are the same code as WhatsApp.
- Opening line always says it is a virtual assistant and that the call may be recorded (Res. 56 art. 4(7) asks for the recording notice; AI disclosure is our policy).
- Spoken replies are rewritten for TTS (`speakable`): "Option 1: Tuesday 15 December, 10 AM"; the caller can say "option two", "the second one" or "10 am".
- When a viewing is booked on the call, the confirmation also goes to the caller's WhatsApp as an approved template (`viewing_confirmation`), because a phone call does not open WhatsApp's 24-hour window.
- Booked, handed-off and opted-out calls end after the last sentence is spoken.
- Withheld caller ID: the agent says it cannot see the number and ends the call (no lead, nothing to follow up).
- A returning caller who opted out is not engaged.
- **Outbound calling is not wired.** `compliance.check_voice` still gates it and stays off.

## Why this can be cheaper than Retell, and how to check

Retell bundles everything into one per-minute price (the research doc quotes from $0.07, about $0.125 all-in). On LiveKit you pay the parts separately:

`cost per minute = LiveKit (or self-host) + SIP/carrier + STT + TTS + LLM`

The savings are not guaranteed: voice quality choice (ElevenLabs costs more than Cartesia per character), carrier rates, and the extra ops work you take on all count. Put current prices from each vendor's page into:

```bash
python scripts/voice_cost.py --stt-min <price> --tts-1k-chars <price> [--livekit-min ..] [--sip-min ..] \
    [--llm-in-1m ..] [--llm-out-1m ..] --compare-per-min <retell all-in price>
```

Because the call logic is rules-first, the LLM cost can be near zero when the rule brain handles the turn. With `ANTHROPIC_API_KEY` set, free-form speech (for example "one point five crore") is handled by Claude and costs tokens.

Default voice path: **LiveKit Inference** (Cartesia `sonic-3` for TTS, Deepgram `nova-3` for STT), billed through the LiveKit Cloud account, so no separate Cartesia or Sarvam account is needed. Inference pricing is not verified here: check LiveKit's pricing page. Optional: direct Cartesia, ElevenLabs (often more natural), Sarvam, Deepgram. Set `CARMEN_TTS` and `CARMEN_TTS_VOICE`; listen to 3 voices on your own phone before choosing.

## Mumbai test line: setup

Prerequisites you must do yourself (accounts, ID, payment):

1. **LiveKit Cloud project** (or a self-hosted server) and its URL, API key and secret.
2. **An Indian phone number that can send calls to LiveKit over SIP.** Pick a provider that offers SIP trunking and Indian numbers and complete its business KYC (this can take days). Confirm with the provider that SIP trunking to LiveKit is supported.
3. **API keys**: only Anthropic, on top of LiveKit. STT and TTS go through LiveKit Inference. Sarvam, Cartesia, ElevenLabs or Deepgram keys are needed only if you switch to those providers.
4. **WhatsApp Business**: for the agent alerts and the booking confirmation. Meta's test number can message up to 5 verified phones, which covers you and your mother. Create the templates `lead_first_touch`, `lead_nudge`, `viewing_confirmation`.
5. **A small host** with HTTPS (the WhatsApp webhook needs it) running two processes from the same image: `carmen api` and `carmen voice`, sharing a `/data` volume. Put keys in the host's secret store, never in git or chat.

Then:

```bash
# .env (see .env.example): Mumbai market
CARMEN_TZ=Asia/Kolkata  CARMEN_DEFAULT_CC=91  CARMEN_CURRENCY=INR  CARMEN_RENT_PERIOD=monthly
CARMEN_BROKERS=Owner:+91XXXXXXXXXX          # your number: gets the WhatsApp alerts
CARMEN_VOICE_AGENT_NAME=carmen-voice

python -m carmen.voice_agent dev            # local dev worker against your LiveKit project
```

Inbound SIP, in LiveKit (check field names against LiveKit's current SIP docs; they are written from memory here):

```jsonc
// inbound-trunk.json         ->  lk sip inbound create inbound-trunk.json
{ "trunk": { "name": "Carmen Mumbai", "numbers": ["+91XXXXXXXXXX"] } }

// dispatch-rule.json         ->  lk sip dispatch create dispatch-rule.json
{ "dispatch_rule": { "name": "Carmen",
    "rule": { "dispatchRuleIndividual": { "roomPrefix": "call-" } },
    "roomConfig": { "agents": [ { "agentName": "carmen-voice" } ] } } }
```

The worker reads the caller's number from the SIP participant attribute `sip.phoneNumber` and the dialled number from `sip.trunkPhoneNumber`. If those names differ in your LiveKit version, the lead will be created with no phone and the call ends as an anonymous caller: that is the signal to fix the attribute name in `voice_agent.entrypoint`.

## Speech and voice providers

`CARMEN_STT` = `inference` (default) | `sarvam` | `deepgram`. `CARMEN_TTS` = `inference` (default) | `cartesia` | `elevenlabs`. Inference needs only `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`; the worker fails to build the STT/TTS without them.

| Setting | Default | Notes |
|---|---|---|
| `CARMEN_STT_MODEL` | `deepgram/nova-3` | Inference STT model id |
| `CARMEN_STT_LANG` | `multi` | Deepgram multilingual mode handles Hindi/English code-switching (worked in a live test with Hinglish). Sarvam path uses `unknown` |
| `CARMEN_STT_KEYTERMS` | off | Opt-in for Inference (support unconfirmed). On the Sarvam path defaults to Mumbai and Dubai area names, max 50, `saaras:v4` only |
| `CARMEN_TTS_MODEL` | `cartesia/sonic-3` | Inference TTS model id |
| `CARMEN_TTS_LANG` | `hi` | Set once per call |
| `CARMEN_TTS_VOICE` | empty (model default) | A Cartesia voice id; none are known to me, pick one by listening |
| `CARMEN_TEST_CALLER` | empty | Stand-in caller number for browser/playground tests, which have no SIP caller ID |

Sarvam's language list has no Arabic, and Arabic support on Inference or Deepgram is unconfirmed, so Dubai STT is still open.

Things this changes downstream, which the next round of work has to cover:

- **Hindi arrives as text in Devanagari or romanised form, depending on mode.** The rule brain only understands English, so a Hindi caller gets English replies from the fallback. For Hindi and Hinglish the Claude brain must be on (`ANTHROPIC_API_KEY`; the plan uses `CARMEN_MODEL=claude-haiku-5-5`). Its prompt is still the short WhatsApp one; the plan's spoken-style voice prompt is not written yet.
- **TTS language must follow the caller.** `CARMEN_TTS_LANG=hi` with a Hindi-capable Cartesia voice (set `CARMEN_TTS_VOICE` to the voice id you pick) for the Mumbai test. It is set once per call, not per turn.
- **Turn detector, adaptive interruptions, Krisp and the background sound from the plan are not wired yet.** The worker uses Silero VAD and LiveKit's defaults.

## Test script (you or your mother as the buyer)

1. Tell the caller the call is recorded and it is an AI assistant. Call the Mumbai number.
2. Say: "I want to buy a flat." Answer the questions: "around one point five crore", "Bandra", "two bedroom", "next month".
3. When it reads the options, say "option two".
4. Check, in order: your phone gets the broker WhatsApp alert with the summary; the caller's WhatsApp gets the confirmation; `GET /leads/{id}/transcript` shows voice and WhatsApp messages and the audit log.
5. Call again and say "please stop calling me": the call ends and the number is blocked from future contact.
6. Call with your number withheld: it ends politely.

Record per call: time to first word, number of misheard turns, whether the voice sounded natural. Those three decide the STT/TTS choices.

## Known limits and next steps

- Arabic is unconfirmed on every provider here (Sarvam has none): check Inference and Deepgram, or the research doc's Maqsam / CNTXT Munsit. Hindi and Hinglish depend on the Claude brain being on (see above).
- The rule brain understands digits, "k/m/lakh/crore" and Dubai and Mumbai area names, and takes short free-text answers for the area. Spoken number words ("one point five crore") need the Claude brain.
- Handoff ends the call with "an agent will contact you". Live call transfer to the broker is not built.
- Outbound calls: needs the legal answers in `docs/03-compliance.md` first.
- Dubai go-live needs a UAE number from a licensed carrier (open question in the research doc) and a UAE-region LiveKit deployment if data location matters.

## Browser voice test (no phone number needed)

Env vars: `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`, `ANTHROPIC_API_KEY`, `CARMEN_TEST_CALLER` (e.g. a stand-in number). Open the LiveKit Cloud agents playground and dispatch the agent by name `carmen-voice` (`CARMEN_VOICE_AGENT_NAME`). `CARMEN_BROKERS` and `WHATSAPP_*` only add alerts and confirmations; without them Carmen runs in dry-run.

## Voice tuning (from the first live calls)

- **Opt-out on voice is strict.** Only explicit requests count ("stop calling me", "don't contact me", "remove me", Hindi "फोन मत करो", "call mat karo", or the bare word "stop" said alone). "Wait a minute" / "एक minute रुकिए" is not an opt-out. Vaguer cases go to Claude, which returns action `stop` for a clear request. WhatsApp keeps the broader keyword list.
- **Claude reply format.** The brain asks Claude for its reply through a forced tool call (structured), falls back to plain JSON, parses only the first JSON object, and logs the raw text on failure. The per-turn log says `path=brain:ClaudeBrain:...` or `path=brain:RuleBrain(fallback):...`.
- **Mishearing short words** (ten/then, buy/bye): default STT is `deepgram/nova-3` + `multi` with built-in property keyterms (buy, rent, bedroom, numbers, AED, area names) and numerals on. Not confirmed: whether nova-3 keyterms apply in `multi` mode on LiveKit Inference. Things to try, one at a time, via env vars: `CARMEN_STT_LANG=en` (English-only callers), `CARMEN_STT_LANG_HINT=en,hi`, `CARMEN_STT_KEYTERMS=` (off) or your own list, and other Inference models (`assemblyai/universal-streaming-multilingual`, `deepgram/flux-general-multi`, `speechmatics/enhanced`, `google/gemini-3.5-transcribe-live`). Which is best for Indian-English accents is not known; compare on the same sentences.
- **Turn-taking.** `CARMEN_ENDPOINT_MIN` (default 0.9 s, was 0.3) and `CARMEN_ENDPOINT_MAX` (4.0 s); `CARMEN_INTERRUPT_MIN_WORDS`; `CARMEN_TURN_DETECTOR=multilingual` adds LiveKit's semantic end-of-turn model (install `livekit-plugins-turn-detector`, run its `download-files` once). Not run live.

## Run both on one Windows laptop (calls visible in the dashboard)

The voice worker and the web server are two processes that share one SQLite file. Both now load `.env` from the folder they are started in, and `CARMEN_DB` is turned into an absolute path, so they open the same file. Put the file **outside OneDrive** (OneDrive can lock or sync SQLite's `-wal` files mid-write).

`.env` (in the carmen folder), entries you set yourself:
```
CARMEN_DB=C:\carmen-data\carmen.db
CARMEN_ADMIN_PASSWORD=<choose one>
CARMEN_SESSION_SECRET=<generate: python -c "import secrets; print(secrets.token_urlsafe(32))">
CARMEN_INTAKE_KEY=<generate the same way; the default "change-me" is a known key>
```
Two PowerShell windows, both in the carmen folder:
```
.\.venv\Scripts\Activate.ps1
python -m carmen.voice_agent dev        # window 1
uvicorn carmen.api:app --port 8000      # window 2
```
Open http://localhost:8000/app and sign in as `owner` with `CARMEN_ADMIN_PASSWORD`. Each browser/console test call creates a new lead (source `voice`); open it in Leads to see the transcript. Both processes log `database: <path>` at start; the paths must match.

Update: speed, Hinglish, turn-taking, call log and the off-by-default outbound features are described in `09-voice-improvements.md`. Outbound calling is wired but off.
