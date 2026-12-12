# Voice improvements (the 15-item list)

Built offline and covered by tests (`pytest -q`, plus `python scripts/voice_eval.py`). **Nothing here has been run on a live call yet.** Treat the first real calls as the test, and read the "Unconfirmed" list at the bottom.

## Item by item

| # | What | Where | State |
|---|------|-------|-------|
| 1 | Reply in about a second: Haiku 5.5 as the default brain, no forced tool choice after a refusal, the reply streams so the first sentence is spoken while the rest is still being written, prompt caching, a soft keyboard sound while thinking, "one moment" after 5 s, a latency log per call | `brain.py` (`ClaudeBrain`, `_ReplyStream`), `voice_agent.py`, `voice_core.py` | on |
| 2 | Hinglish: prompt and fixed lines in Hindi/Hinglish, Mumbai and Dubai area lists, money spoken in lakh and crore, the caller's name, language detection for romanised Hindi, Sarvam voices selectable | `brain.py`, `phone.py`, `booking.py`, `voice_core.py` | on (Sarvam: off until you add keys) |
| 3 | Turn-taking: LiveKit multilingual turn detector, adaptive interruptions (ignores "haan"/"hmm"), phone-line noise filter, a longer wait when a number was just asked for, "are you still there?" prompts | `voice_agent.py` | on, with graceful fallback to silence timing |
| 4 | Fewer false handoffs: only clear requests hand off at once; ambiguous ones ("are you a person?") get "shall I connect you?" first | `service.py` | on |
| 5 | WhatsApp is promised only when it will really send (not on dry run) | `service.py`, `voice_core.py` | on |
| 6 | Testing before every change: 24 Hinglish and English caller scripts, a pytest wrapper, and `scripts/voice_eval.py` (`--llm` swaps in the real model and a model-as-judge) | `tests/voice_scripts.json`, `scripts/voice_eval.py` | on |
| 7 | Call log and scores: every call stores turns, first-sound times, not-understood turns, outcome and estimated cost; **Calls** screen in the dashboard | `store.py`, `dashboard.py`, `web/app.js` | on |
| 8 | Live transfer to a broker through the SIP trunk | `voice_agent.py` | **off** `CARMEN_LIVE_TRANSFER` |
| 9 | Basic listing questions answered from a sheet (`CARMEN_LISTINGS_FILE`, sample in `data/listings.sample.csv`); Carmen is told to say "I will check" for anything not on the sheet | `listings.py`, `brain.py` | on if a file is set |
| 10 | WhatsApp summary to the broker after every call | `service.py` | **off** `CARMEN_CALL_SUMMARY` |
| 11 | Recording with a spoken notice, stored in your S3 bucket, deleted after N days | `voice_agent.py` | **off** `CARMEN_RECORD_CALLS` |
| 12 | Backups when a service fails: second STT and TTS provider, brain timeout then a human handoff | `voice_agent.py` | on once `CARMEN_STT_FALLBACK` / `CARMEN_TTS_FALLBACK` are set |
| 13 | Call a new lead back within a minute | `service.py`, `dialer.py` | **off** `CARMEN_CALLBACK_NEW_LEADS` |
| 14 | Return missed and after-hours calls in the next legal window | `service.py`, `store.py` | **off** `CARMEN_CALLBACK_QUEUE` |
| 15 | Hosting that keeps up: see below | `render.yaml` | n/a |

## What is off, and why

All of these also respect the compliance gate (`compliance.check_voice`): no outbound call outside the legal window, to an opted-out number, or on a DND-registered number.

- **Outbound calling (13, 14)** needs `CARMEN_VOICE_ENABLED=true`, an Exotel SIP trunk in LiveKit (`CARMEN_SIP_OUTBOUND_TRUNK_ID`), and a lawyer's view on AI calls and DND/consent. Until then leads are only queued.
- **Recording (11)** needs consent wording a lawyer has read (the spoken notice is in `voice_core.RECORD_NOTICE`), an S3-compatible bucket and the five `CARMEN_RECORDING_S3_*` values entered on the host. With the flag off the greeting does not mention recording.
- **Live transfer (8)** rings a person's phone from your trunk; costs carrier minutes and needs the same trunk.
- **Call summary (10)** sends a WhatsApp message outside the 24-hour window, which needs a second approved template named in `WHATSAPP_SUMMARY_TEMPLATE`.
- **Sarvam** needs its own account. Default stays LiveKit Inference. To switch: `CARMEN_STT=sarvam`, `CARMEN_TTS=sarvam`, `SARVAM_API_KEY` on the host.

## Item 15: hosting

Render's Standard plan (about $25/month) is already set in `render.yaml`; the voice worker, turn-detector model and noise filter do not fit comfortably on smaller plans. Cheaper alternative while testing: run on your laptop (`docs/06-voice-livekit.md`), which is free but stops when the laptop sleeps. The first call after a deploy is slow if `download-files` has not run; `scripts/start_all.sh` runs it on every start.

## Pull and run

```bash
git fetch origin claude/funny-hawking-uwd69c && git checkout claude/funny-hawking-uwd69c && git pull
pip install -e ".[llm,voice]"
python -m carmen.voice_agent download-files      # turn-detector and noise-filter models
python -m pytest -q && python scripts/voice_eval.py
python -m carmen.voice_agent dev                 # worker; the API runs as before (uvicorn carmen.api:app)
```

## Unconfirmed (check on the first live calls)

Haiku 5.5 refusing a forced tool choice (handled by a fallback either way); Sarvam `bulbul:v4-flash` speaker names; Deepgram keyterms on LiveKit Inference in multi mode; the turn-detector model download; availability and price of the noise filter and adaptive interruptions; LiveKit SIP attribute names for transfer; egress S3 parameters; that streamed tool-JSON deltas arrive as coded. If a feature misbehaves, its env switch above turns it off.
