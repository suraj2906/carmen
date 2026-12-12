"""LiveKit voice worker for Carmen (inbound calls via SIP).

Pipeline:  caller -> SIP trunk -> LiveKit room -> VAD -> STT (LiveKit Inference by default; Sarvam or Deepgram selectable)
           -> CarmenAgent.llm_node -> VoiceCall.hear -> Service (rules + Claude, compliance, booking)
           -> TTS (a Cartesia voice via LiveKit Inference by default; Cartesia or ElevenLabs direct) -> caller

The "LLM" step is Carmen's own service, so qualification, guardrails, booking, opt-out and the
audit log are identical to WhatsApp. Run:  python -m carmen.voice_agent dev   (or `start` in prod)

Needs: pip install -e ".[voice]"  and the env vars in .env.example. Written against
livekit-agents 1.9.x; not exercised against a live LiveKit server from the build environment.
"""
from __future__ import annotations

import asyncio
import logging
import os

from livekit import agents
from livekit.agents import Agent, AgentSession, JobContext, WorkerOptions, cli, inference, llm
from livekit.plugins import cartesia, deepgram, elevenlabs, sarvam, silero

from .brain import make_brain
from .channels import WhatsAppClient
from .config import Settings
from .service import Service
from .store import Store
from .voice_core import VoiceCall

log = logging.getLogger("carmen.voice")


def load_dotenv_file() -> None:
    """Load ./.env (or CARMEN_ENV_FILE) into os.environ without overriding real env vars."""
    path = os.environ.get("CARMEN_ENV_FILE", ".env")
    try:
        from dotenv import load_dotenv
        load_dotenv(path, override=False)
        return
    except ImportError:
        pass
    if os.path.exists(path):
        for line in open(path, encoding="utf-8-sig"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                os.environ.setdefault(k.strip(), v.strip().strip("\"'"))


load_dotenv_file()                       # before AGENT_NAME / Settings read the environment
AGENT_NAME = os.environ.get("CARMEN_VOICE_AGENT_NAME", "carmen-voice")

_service: Service | None = None


class NullLLM(llm.LLM):
    """Placeholder so AgentSession generates replies at all.

    Without an LLM, LiveKit commits the user's turn and then silently produces nothing. The real
    reply comes from CarmenAgent.llm_node (the Carmen service), so this chat() is never called.
    """

    def chat(self, *, chat_ctx, tools=None, conn_options=None, **kwargs):
        raise RuntimeError("NullLLM.chat should never run: CarmenAgent.llm_node replaces it")


def get_service() -> Service:
    """One Service per worker process; the SQLite file (WAL mode) is shared with the API process."""
    global _service
    if _service is None:
        s = Settings.from_env()
        _service = Service(Store(s.db_path), s, make_brain(s.anthropic_api_key, s.model),
                           WhatsAppClient(s.whatsapp_token, s.whatsapp_phone_number_id))
    return _service


def default_keyterms(agency: str = "") -> list[str]:
    """Words Sarvam saaras:v4 should favour (max 50, 64 chars each): Mumbai first, then Dubai areas."""
    from .brain import AREAS
    terms = [a.title() for a in AREAS] + ["BHK", "lakh", "crore", "RERA"]
    if agency:
        terms.insert(0, agency)
    return list(dict.fromkeys(terms))[:50]


def voice_keyterms(agency: str = "") -> list[str]:
    """Domain words a property-call STT should favour: intent words, numbers, currencies, area names."""
    from .brain import AREAS
    words = ["buy", "rent", "bedroom", "studio", "budget", "villa", "apartment", "viewing", "AED", "BHK", "crore", "lakh",
             "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]
    terms = words + [a.upper() if len(a) <= 3 else a.title() for a in AREAS]
    if agency:
        terms.insert(0, agency)
    return list(dict.fromkeys(terms))[:50]


def build_stt():
    """CARMEN_STT=inference (default) | sarvam | deepgram.

    inference: LiveKit Inference, billed through the LiveKit Cloud account, so no extra STT key
        (it uses LIVEKIT_URL / LIVEKIT_API_KEY / LIVEKIT_API_SECRET). Default deepgram/nova-3 with language multi (Hindi/English code-switching).
    sarvam:    direct Sarvam plugin (SARVAM_API_KEY). Indian languages incl. Hinglish; no Arabic.
    deepgram:  direct Deepgram plugin (DEEPGRAM_API_KEY); check Arabic support before Dubai.
    """
    provider = os.environ.get("CARMEN_STT", "inference").lower()
    env = os.environ.get
    if provider == "inference":
        model = env("CARMEN_STT_MODEL", "deepgram/nova-3")
        extra: dict = {}
        raw = env("CARMEN_STT_KEYTERMS")                         # unset = domain defaults (Deepgram nova-3 only); "" = off
        if raw is None and model.startswith("deepgram/nova-3"):
            terms = voice_keyterms(env("CARMEN_AGENCY_NAME", ""))
        else:
            terms = [t.strip() for t in (raw or "").split(",") if t.strip()]
        if terms:
            extra["keyterm"] = terms
        if model.startswith("deepgram/") and env("CARMEN_STT_NUMERALS", "1") != "0":
            extra["numerals"] = True                              # "ten" -> 10
        if env("CARMEN_STT_LANG_HINT"):                          # nova-3 multi only: bias toward e.g. "en,hi" without restricting
            extra["language_hint"] = [t.strip() for t in env("CARMEN_STT_LANG_HINT").split(",") if t.strip()]
        kw = {"extra_kwargs": extra} if extra else {}
        return inference.STT(model, language=env("CARMEN_STT_LANG", "multi"), **kw)
    if provider == "sarvam":
        model = env("CARMEN_STT_MODEL", "saaras:v4")
        # "unknown" = auto-detect (Hindi / English / Hinglish); or a fixed code such as hi-IN, en-IN.
        kw = {}
        if model == "saaras:v4":                                   # key terms are only accepted by v4
            raw = env("CARMEN_STT_KEYTERMS")
            kw["keyterms"] = [t.strip() for t in raw.split(",") if t.strip()] if raw is not None else default_keyterms(env("CARMEN_AGENCY_NAME", ""))
        return sarvam.STT(model=model, language=env("CARMEN_STT_LANG", "unknown"), mode=env("CARMEN_STT_MODE", "transcribe"), **kw)
    if provider == "deepgram":
        return deepgram.STT(model=env("CARMEN_STT_MODEL", "nova-3"), language=env("CARMEN_STT_LANG", "multi"),
                            smart_format=True, numerals=True)
    raise ValueError(f"CARMEN_STT must be 'inference', 'sarvam' or 'deepgram', got {provider!r}")


def build_tts():
    """CARMEN_TTS=inference (default) | cartesia | elevenlabs.

    inference: a Cartesia voice through LiveKit Inference (no Cartesia key; billed via LiveKit Cloud).
        CARMEN_TTS_VOICE is a Cartesia voice id; leave it empty to use the model's default voice.
    cartesia / elevenlabs: direct plugins (CARTESIA_API_KEY / ELEVEN_API_KEY).
    """
    provider = os.environ.get("CARMEN_TTS", "inference").lower()
    env = os.environ.get
    voice, lang = env("CARMEN_TTS_VOICE", ""), env("CARMEN_TTS_LANG", "hi")
    if provider == "inference":
        kw = {"voice": voice} if voice else {}
        return inference.TTS(env("CARMEN_TTS_MODEL", "cartesia/sonic-3"), language=lang, **kw)
    if provider == "elevenlabs":
        kw = {"voice_id": voice} if voice else {}
        return elevenlabs.TTS(model=env("CARMEN_TTS_MODEL", "eleven_turbo_v2_5"), **kw)
    if provider == "cartesia":
        kw = {"voice": voice} if voice else {}
        return cartesia.TTS(model=env("CARMEN_TTS_MODEL", "sonic-3"), language=lang, **kw)
    raise ValueError(f"CARMEN_TTS must be 'inference', 'cartesia' or 'elevenlabs', got {provider!r}")


def turn_handling() -> dict:
    """Turn-taking knobs. CARMEN_ENDPOINT_MIN / _MAX: seconds of silence before the caller's turn is closed
    (LiveKit's own default is 0.5 / 3.0; 0.3 was cutting people off). CARMEN_TURN_DETECTOR=multilingual
    adds LiveKit's semantic end-of-turn model (needs the turn-detector plugin and its model files)."""
    env = os.environ.get
    th: dict = {"endpointing": {"mode": "fixed", "min_delay": float(env("CARMEN_ENDPOINT_MIN", "0.9")),
                                "max_delay": float(env("CARMEN_ENDPOINT_MAX", "4.0"))}}
    if env("CARMEN_INTERRUPT_MIN_WORDS"):
        th["interruption"] = {"min_words": int(env("CARMEN_INTERRUPT_MIN_WORDS", "0"))}
    if env("CARMEN_TURN_DETECTOR", "vad").lower() == "multilingual":
        try:
            from livekit.plugins.turn_detector.multilingual import MultilingualModel
            th["turn_detection"] = MultilingualModel()
        except Exception as e:                                    # plugin or model files missing: keep going on VAD/STT
            log.warning("CARMEN_TURN_DETECTOR=multilingual unavailable (%s: %s); using the default turn detection. "
                        "Install livekit-plugins-turn-detector and run `python -m carmen.voice_agent download-files`", type(e).__name__, e)
    return th


def last_user_text(chat_ctx: llm.ChatContext) -> str:
    for item in reversed(chat_ctx.items):
        if getattr(item, "type", "") == "message" and item.role == "user":
            return item.text_content or ""
    return ""


class CarmenAgent(Agent):
    def __init__(self, call: VoiceCall, ctx: JobContext | None = None):
        super().__init__(instructions="Carmen phone front end. Replies come from the Carmen service, not from an LLM prompt.")
        self.call, self.job_ctx = call, ctx
        self._ending = False
        self._spoke = False

    async def llm_node(self, chat_ctx, tools, model_settings):
        """Async generator, as LiveKit expects: yields the Carmen service's reply as one chunk."""
        text = last_user_text(chat_ctx)
        log.info("caller said: %r", text)
        # VoiceCall.hear is synchronous (SQLite, and possibly an Anthropic call): keep it off the event loop.
        turn = await asyncio.to_thread(self.call.hear, text)
        if turn.end_call:
            self._ending = True
        yield turn.speech

    def mark_state(self, new_state: str) -> None:
        """Hang up once the final sentence has been spoken."""
        if new_state == "speaking":
            self._spoke = True
        elif new_state == "listening" and self._ending and self._spoke and self.job_ctx:
            asyncio.create_task(self._hangup())

    async def _hangup(self) -> None:
        self.call.end("agent_ended")
        await self.job_ctx.delete_room()          # ends the SIP leg for the caller


def prewarm(proc: agents.JobProcess) -> None:
    import anthropic, anthropic.types  # noqa: F401  (importing it takes ~24 s on a slow machine: do it before any call starts)
    proc.userdata["vad"] = silero.VAD.load()


async def entrypoint(ctx: JobContext) -> None:
    await ctx.connect()
    participant = await ctx.wait_for_participant()
    attrs = participant.attributes or {}
    caller = attrs.get("sip.phoneNumber", "")            # attribute names per LiveKit SIP docs; verify on first call
    fresh = False
    if not caller:                                       # browser/playground test: no SIP leg, so use a stand-in number
        caller = os.environ.get("CARMEN_TEST_CALLER", "")
        fresh = bool(caller) and os.environ.get("CARMEN_TEST_FRESH", "1") != "0"   # each test call starts a new lead
    called = attrs.get("sip.trunkPhoneNumber", "")
    call = VoiceCall(get_service(), caller, called, fresh=fresh)
    agent = CarmenAgent(call, ctx)
    session = AgentSession(stt=build_stt(), llm=NullLLM(), vad=ctx.proc.userdata["vad"], tts=build_tts(), turn_handling=turn_handling())
    session.on("agent_state_changed", lambda ev: agent.mark_state(ev.new_state))

    async def _on_shutdown() -> None:
        call.end("room_closed")

    ctx.add_shutdown_callback(_on_shutdown)
    await session.start(agent=agent, room=ctx.room)
    greeting = await asyncio.to_thread(call.start)
    session.say(greeting.speech, allow_interruptions=True)
    if greeting.end_call:
        agent._ending = True


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    cli.run_app(WorkerOptions(entrypoint_fnc=entrypoint, prewarm_fnc=prewarm, agent_name=AGENT_NAME,
                              num_idle_processes=int(os.environ.get("CARMEN_VOICE_IDLE_PROCS", "1"))))   # fewer warm processes = less RAM
