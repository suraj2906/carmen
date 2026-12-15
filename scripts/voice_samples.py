"""Record the same Carmen lines with each LiveKit Inference voice, so the voices can be compared by ear.

    python scripts/voice_samples.py                       # every model below, English and Hindi
    python scripts/voice_samples.py cartesia/sonic-3:<voice-id> rime/coda:<voice>   # only these, add your own voice ids

Needs LIVEKIT_URL, LIVEKIT_API_KEY and LIVEKIT_API_SECRET (read from .env, like the voice worker). Uses a little LiveKit
Inference credit. Files go to voice_samples/<model>_<lang>.wav. A model that cannot speak a language is skipped and named.
"""
from __future__ import annotations

import asyncio
import logging
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from carmen.envfile import load_dotenv_file  # noqa: E402

LINES = {
    "en": "Hi, this is Carmen from Example Realty. You're booked for tomorrow, Monday, at ten in the morning. "
          "Sara will meet you at the flat in Bandra, and I'll send you a reminder before.",
    "hi": "नमस्ते, मैं Example Realty से Carmen बोल रही हूँ। आपका budget कितना है, और Bandra में कौन सा area देख रहे हैं?",
}

# model[:voice]; no voice = the model's own default voice. Carmen uses cartesia/sonic-3 today.
MODELS = [
    "cartesia/sonic-3",
    "cartesia/sonic-3.5",
    "inworld/inworld-tts-2",
    "rime/coda",
    "fishaudio/s3-pro",
    "google/gemini-3.8-flash-tts",
    "xai/tts-1",
    "gradium/default",
    "deepgram/aura-2",
]
ENGLISH_ONLY = {"deepgram/aura-2"}


async def one(spec: str, lang: str, out: Path) -> str:
    from livekit.agents import APIConnectOptions, inference
    tts = inference.TTS(spec, language=lang, disable_system_default_fallback=True)
    try:                                                           # one try each, so a voice that can't do it is skipped quickly
        frame = await tts.synthesize(LINES[lang], conn_options=APIConnectOptions(max_retry=0, timeout=30)).collect()
        path = out / f"{spec.replace('/', '_').replace(':', '_')}_{lang}.wav"
        path.write_bytes(frame.to_wav_bytes())
        return f"ok    {spec} [{lang}] -> {path}"
    except Exception as e:                                         # a model or language the gateway does not offer
        return f"skip  {spec} [{lang}]: {str(e)[:120]}"
    finally:
        await tts.aclose()


async def main() -> None:
    load_dotenv_file()
    missing = [k for k in ("LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET") if not os.environ.get(k)]
    if missing:
        sys.exit("Set " + ", ".join(missing) + " in .env first.")
    logging.basicConfig(level=logging.CRITICAL)                    # the script prints its own one line per sample
    from livekit.agents.utils import http_context
    specs = sys.argv[1:] or MODELS
    out = Path("voice_samples")
    out.mkdir(exist_ok=True)
    async with http_context.open():                                # LiveKit voices need this outside the voice worker
        for spec in specs:
            for lang in LINES:
                if lang != "en" and spec.split(":")[0] in ENGLISH_ONLY:
                    continue
                print(await one(spec, lang, out), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
