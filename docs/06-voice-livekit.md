# Voice on LiveKit (inbound calls)

Built: `carmen/voice_core.py` (call logic, fully tested offline) and `carmen/voice_agent.py` (LiveKit worker). Written against `livekit-agents` 1.9.x. **Not yet exercised against a live LiveKit server, SIP trunk or STT/TTS vendor**: the build environment could not reach them. The first real call is the first real test.

## How a call flows

```
caller -> carrier number -> SIP trunk -> LiveKit room
   -> VAD (Silero) -> STT (Deepgram) -> CarmenAgent.llm_node -> VoiceCall.hear
   -> Service (rules or Claude, compliance, booking, audit) -> TTS (Cartesia | ElevenLabs) -> caller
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

Voice choice: **Cartesia** (default, low latency, cheaper) or **ElevenLabs** (often more natural). Set `CARMEN_TTS` and `CARMEN_TTS_VOICE`; listen to 3 voices on your own phone before choosing.

## Mumbai test line: setup

Prerequisites you must do yourself (accounts, ID, payment):

1. **LiveKit Cloud project** (or a self-hosted server) and its URL, API key and secret.
2. **An Indian phone number that can send calls to LiveKit over SIP.** Pick a provider that offers SIP trunking and Indian numbers and complete its business KYC (this can take days). Confirm with the provider that SIP trunking to LiveKit is supported.
3. **API keys** for Deepgram (STT) and Cartesia or ElevenLabs (TTS). Optionally Anthropic.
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

## Test script (you or your mother as the buyer)

1. Tell the caller the call is recorded and it is an AI assistant. Call the Mumbai number.
2. Say: "I want to buy a flat." Answer the questions: "around one point five crore", "Bandra", "two bedroom", "next month".
3. When it reads the options, say "option two".
4. Check, in order: your phone gets the broker WhatsApp alert with the summary; the caller's WhatsApp gets the confirmation; `GET /leads/{id}/transcript` shows voice and WhatsApp messages and the audit log.
5. Call again and say "please stop calling me": the call ends and the number is blocked from future contact.
6. Call with your number withheld: it ends politely.

Record per call: time to first word, number of misheard turns, whether the voice sounded natural. Those three decide the STT/TTS choices.

## Known limits and next steps

- Arabic and Hindi on voice depend on the STT and TTS vendors' language support: verify before promising it. The research doc lists Maqsam and CNTXT Munsit as Arabic speech options.
- The rule brain understands digits, "k/m/lakh/crore" and Dubai and Mumbai area names, and takes short free-text answers for the area. Spoken number words ("one point five crore") need the Claude brain.
- Handoff ends the call with "an agent will contact you". Live call transfer to the broker is not built.
- Outbound calls: needs the legal answers in `docs/03-compliance.md` first.
- Dubai go-live needs a UAE number from a licensed carrier (open question in the research doc) and a UAE-region LiveKit deployment if data location matters.
