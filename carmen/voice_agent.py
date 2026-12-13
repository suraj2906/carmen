"""LiveKit voice worker for Carmen (inbound calls via SIP).

Pipeline:  caller -> SIP trunk -> LiveKit room -> VAD -> STT (LiveKit Inference by default; Sarvam or Deepgram selectable)
           -> CarmenAgent.llm_node -> VoiceCall.hear -> Service (rules + Claude, compliance, booking)
           -> TTS (a Cartesia voice via LiveKit Inference by default; Sarvam, Cartesia or ElevenLabs direct) -> caller

The "LLM" step is Carmen's own service, so qualification, guardrails, booking, opt-out and the
audit log are identical to WhatsApp. Run:  python -m carmen.voice_agent dev   (or `start` in prod)

Needs: pip install -e ".[voice]"  and the env vars in .env.example. Written against
livekit-agents 1.9.x; not exercised against a live LiveKit server from the build environment.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import time

from livekit import agents
from livekit.agents import Agent, AgentSession, JobContext, WorkerOptions, cli, inference, llm, stt as lk_stt, tts as lk_tts
from livekit.plugins import cartesia, deepgram, elevenlabs, sarvam, silero

from .brain import MARKET, make_brain, tr
from .envfile import load_dotenv_file
from .channels import WhatsAppClient
from .config import Settings
from .service import Service
from .store import Store
from .phone import normalize_phone
from .voice_core import VoiceCall

log = logging.getLogger("carmen.voice")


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
        log.info("voice worker database: %s", s.db_path)
        _service = Service(Store(s.db_path), s, make_brain(s.anthropic_api_key, s.model),
                           WhatsAppClient(s.whatsapp_token, s.whatsapp_phone_number_id))
    return _service




def market_areas() -> list[str]:
    """Area names for this market first (rupee market: Mumbai; otherwise Dubai), so the speech-to-text hint list favours the right city."""
    from .brain import DUBAI_AREAS, MUMBAI_AREAS
    mumbai = MARKET["cur"] == "INR" or os.environ.get("CARMEN_CURRENCY", "").upper() == "INR"
    return (MUMBAI_AREAS + DUBAI_AREAS) if mumbai else (DUBAI_AREAS + MUMBAI_AREAS)


def _pretty(a: str) -> str:
    return a.upper() if len(a) <= 3 else a.title()


def default_keyterms(agency: str = "") -> list[str]:
    """Words Sarvam saaras:v4 should favour (max 50, 64 chars each): this market's areas first."""
    terms = [_pretty(a) for a in market_areas()] + ["BHK", "lakh", "crore", "RERA"]
    if agency:
        terms.insert(0, agency)
    return list(dict.fromkeys(terms))[:50]


def voice_keyterms(agency: str = "") -> list[str]:
    """Domain words a property-call STT should favour: intent words, numbers, currencies, area names (this market's first)."""
    words = ["buy", "rent", "bedroom", "studio", "budget", "villa", "apartment", "viewing", "AED", "BHK", "crore", "lakh",
             "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]
    terms = words + [_pretty(a) for a in market_areas()]
    if agency:
        terms.insert(0, agency)
    return list(dict.fromkeys(terms))[:50]


def _stt(provider: str):
    env = os.environ.get
    if provider == "inference":
        model = env("CARMEN_STT_MODEL", "deepgram/nova-3") if env("CARMEN_STT", "inference") == "inference" else "deepgram/nova-3"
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
        model = env("CARMEN_STT_MODEL", "saaras:v4") if env("CARMEN_STT") == "sarvam" else "saaras:v4"
        # "unknown" = auto-detect (Hindi / English / Hinglish); or a fixed code such as hi-IN, en-IN.
        kw = {}
        if model == "saaras:v4":                                   # key terms are only accepted by v4
            raw = env("CARMEN_STT_KEYTERMS")
            kw["keyterms"] = [t.strip() for t in raw.split(",") if t.strip()] if raw is not None else default_keyterms(env("CARMEN_AGENCY_NAME", ""))
        # codemix writes Hindi-English mixed speech the way it was said (Hinglish), which is what Mumbai callers speak
        return sarvam.STT(model=model, language=env("CARMEN_STT_LANG", "unknown"), mode=env("CARMEN_STT_MODE", "codemix"), **kw)
    if provider == "deepgram":
        return deepgram.STT(model=env("CARMEN_STT_MODEL", "nova-3") if env("CARMEN_STT") == "deepgram" else "nova-3",
                            language=env("CARMEN_STT_LANG", "multi"), smart_format=True, numerals=True)
    raise ValueError(f"CARMEN_STT must be 'inference', 'sarvam' or 'deepgram', got {provider!r}")


def build_stt(vad=None):
    """CARMEN_STT=inference (default) | sarvam | deepgram. CARMEN_STT_FALLBACK=<provider> adds a backup used if the first fails mid-call.

    inference: LiveKit Inference, billed through the LiveKit Cloud account, so no extra STT key
        (it uses LIVEKIT_URL / LIVEKIT_API_KEY / LIVEKIT_API_SECRET). Default deepgram/nova-3 with language multi (Hindi/English code-switching).
    sarvam:    direct Sarvam plugin (SARVAM_API_KEY), Saaras v4 in code-mix mode. Indian languages incl. Hinglish; no Arabic.
    deepgram:  direct Deepgram plugin (DEEPGRAM_API_KEY); check Arabic support before Dubai.
    """
    env = os.environ.get
    primary = _stt(env("CARMEN_STT", "inference").lower())
    backup = env("CARMEN_STT_FALLBACK", "").lower()
    if not backup:
        return primary
    return lk_stt.FallbackAdapter([primary, _stt(backup)], vad=vad)


def _tts(provider: str):
    env = os.environ.get
    own = env("CARMEN_TTS", "inference").lower() == provider            # CARMEN_TTS_MODEL / VOICE describe the primary only
    voice = env("CARMEN_TTS_VOICE", "") if own else ""
    lang = env("CARMEN_TTS_LANG", "hi")
    if provider == "inference":
        kw = {"voice": voice} if voice else {}
        return inference.TTS(env("CARMEN_TTS_MODEL", "cartesia/sonic-3") if own else "cartesia/sonic-3", language=lang.split("-")[0], **kw)
    if provider == "sarvam":
        # Bulbul: the voice rated best for Hindi and Hindi-English in the review. Speakers are named (e.g. "anushka"); see Sarvam's docs.
        kw = {"speaker": voice} if voice else {}
        code = lang if "-" in lang else f"{lang}-IN"
        return sarvam.TTS(model=env("CARMEN_TTS_MODEL", "bulbul:v4-flash") if own else "bulbul:v4-flash", target_language_code=code,
                          pace=float(env("CARMEN_TTS_PACE", "1.0")), **kw)
    if provider == "elevenlabs":
        kw = {"voice_id": voice} if voice else {}
        return elevenlabs.TTS(model=env("CARMEN_TTS_MODEL", "eleven_turbo_v2_5") if own else "eleven_turbo_v2_5", **kw)
    if provider == "cartesia":
        kw = {"voice": voice} if voice else {}
        return cartesia.TTS(model=env("CARMEN_TTS_MODEL", "sonic-3") if own else "sonic-3", language=lang.split("-")[0], **kw)
    raise ValueError(f"CARMEN_TTS must be 'inference', 'sarvam', 'cartesia' or 'elevenlabs', got {provider!r}")


def build_tts():
    """CARMEN_TTS=inference (default) | sarvam | cartesia | elevenlabs. CARMEN_TTS_FALLBACK=<provider> adds a backup voice used if the first fails.

    inference: a Cartesia voice through LiveKit Inference (no Cartesia key; billed via LiveKit Cloud).
        CARMEN_TTS_VOICE is a Cartesia voice id (pick a Hindi/Hinglish voice from Cartesia's library); empty = the model's default.
    sarvam: Bulbul v4 Flash (SARVAM_API_KEY); CARMEN_TTS_VOICE is the speaker name, CARMEN_TTS_LANG hi-IN or en-IN.
    cartesia / elevenlabs: direct plugins (CARTESIA_API_KEY / ELEVEN_API_KEY).
    """
    env = os.environ.get
    primary = _tts(env("CARMEN_TTS", "inference").lower())
    backup = env("CARMEN_TTS_FALLBACK", "").lower()
    if not backup:
        return primary
    return lk_tts.FallbackAdapter([primary, _tts(backup)])


def turn_handling() -> dict:
    """Turn-taking. CARMEN_TURN_DETECTOR=multilingual (default) is LiveKit's semantic end-of-turn model, which understands Hindi: it answers
    quickly once a sentence is finished and waits while the caller is mid-thought. If its plugin or model files are missing the worker logs
    why and falls back to plain silence timing (CARMEN_TURN_DETECTOR=vad forces that). Endpointing delays are seconds of silence.
    Interruptions: CARMEN_INTERRUPTION=adaptive (default) ignores backchannels such as "haan" or "hmm" so Carmen keeps talking; =vad is the plain mode.
    Early (speculative) replies are off by default because Carmen's reply step writes to the database and can book a slot; CARMEN_PREEMPTIVE=1 turns them on."""
    env = os.environ.get
    th: dict = {}
    detector = None
    if env("CARMEN_TURN_DETECTOR", "multilingual").lower() == "multilingual":
        try:
            from livekit.plugins.turn_detector.multilingual import MultilingualModel
            detector = MultilingualModel()
        except Exception as e:                                    # plugin or model files missing: keep going on VAD/STT
            log.warning("multilingual turn detector unavailable (%s: %s); using silence timing instead. Install livekit-plugins-turn-detector "
                        "and run `python -m carmen.voice_agent download-files`", type(e).__name__, e)
    if detector is not None:
        th["turn_detection"] = detector
    min_d = float(env("CARMEN_ENDPOINT_MIN", "0.4" if detector is not None else "0.9"))
    _STATE["min"] = min_d
    th["endpointing"] = {"mode": "fixed", "min_delay": min_d, "max_delay": float(env("CARMEN_ENDPOINT_MAX", "4.0"))}
    inter: dict = {"mode": "adaptive" if env("CARMEN_INTERRUPTION", "adaptive").lower() == "adaptive" else "vad",
                   "resume_false_interruption": True}
    if env("CARMEN_INTERRUPT_MIN_WORDS"):
        inter["min_words"] = int(env("CARMEN_INTERRUPT_MIN_WORDS", "0"))
    th["interruption"] = inter
    th["preemptive_generation"] = {"enabled": env("CARMEN_PREEMPTIVE", "0") == "1"}
    return th


def noise_options():
    """Phone-line noise filtering (LiveKit Cloud's BVC telephony model, Krisp-based). CARMEN_NOISE=bvc_telephony (default) | bvc | off.
    Needs `pip install livekit-plugins-noise-cancellation`; without it the call simply runs unfiltered."""
    mode = os.environ.get("CARMEN_NOISE", "bvc_telephony").lower()
    if mode == "off":
        return None
    try:
        from livekit.agents.voice import room_io
        from livekit.plugins import noise_cancellation
        nc = noise_cancellation.BVC() if mode == "bvc" else noise_cancellation.BVCTelephony()
        return room_io.RoomOptions(audio_input=room_io.AudioInputOptions(noise_cancellation=nc))
    except Exception as e:
        log.warning("noise filtering unavailable (%s: %s); continuing without it", type(e).__name__, e)
        return None


_STATE = {"min": 0.9}                 # the endpointing minimum chosen in turn_handling(), restored after a number question
NUMBER_QUESTION = re.compile(r"\b(budget|phone|number|date|how many|how much|kitna|kitne|bedrooms?|when|kab)\b|कितना|कितने|कब|बजट|नंबर", re.I)


def last_user_text(chat_ctx: llm.ChatContext) -> str:
    for item in reversed(chat_ctx.items):
        if getattr(item, "type", "") == "message" and item.role == "user":
            return item.text_content or ""
    return ""


class CarmenAgent(Agent):
    def __init__(self, call: VoiceCall, ctx: JobContext | None = None, sip_identity: str = ""):
        super().__init__(instructions="Carmen phone front end. Replies come from the Carmen service, not from an LLM prompt.")
        self.call, self.job_ctx, self.sip_identity = call, ctx, sip_identity
        self._ending = False
        self._spoke = False
        self._transfer_to = ""
        self._silences = 0
        self.soft_timeout = float(os.environ.get("CARMEN_BRAIN_SOFT_TIMEOUT", "5"))    # say "one moment" after this long without a word
        self.hard_timeout = float(os.environ.get("CARMEN_BRAIN_HARD_TIMEOUT", "16"))   # then give up and hand over to a person

    async def llm_node(self, chat_ctx, tools, model_settings):
        """Async generator, as LiveKit expects. The Carmen service runs in a worker thread; its first sentences are yielded while the
        rest is still being written, then the remainder. Nothing is saved or booked until the turn is complete (see VoiceCall.hear)."""
        text = last_user_text(chat_ctx)
        log.info("caller said: %r", text)
        self._silences = 0
        loop = asyncio.get_running_loop()
        q: asyncio.Queue = asyncio.Queue()

        def emit(part: str) -> None:
            loop.call_soon_threadsafe(q.put_nowait, ("early", part))

        def work() -> None:
            try:
                loop.call_soon_threadsafe(q.put_nowait, ("done", self.call.hear(text, emit)))
            except Exception as e:                                 # never leave the caller in silence
                loop.call_soon_threadsafe(q.put_nowait, ("error", e))

        loop.run_in_executor(None, work)
        lang = self.call.lead.language if self.call.lead else "en"
        started, warned, turn, spoken = time.monotonic(), False, None, False
        while turn is None:
            limit = self.soft_timeout if not warned else max(0.1, self.hard_timeout - (time.monotonic() - started))
            try:
                kind, val = await asyncio.wait_for(q.get(), limit)
            except asyncio.TimeoutError:
                if not warned and not spoken:
                    warned = True
                    yield tr(lang, "one_moment") + " "
                    continue
                kind, val = "error", TimeoutError(f"no reply within {self.hard_timeout:.0f}s")
            if kind == "early":
                spoken = True
                yield val + " "
            elif kind == "done":
                turn = val
            else:
                log.error("voice turn failed: %s: %s", type(val).__name__, val)
                turn = await asyncio.to_thread(self.call.backend_trouble)
        if turn.end_call:
            self._ending = True
            self._transfer_to = turn.transfer_to
        self._tune_endpointing(turn.speech)
        if turn.speech:
            yield turn.speech

    def _tune_endpointing(self, said: str) -> None:
        """Wait longer right after asking for a budget, a number or a date: callers pause while they work it out."""
        try:
            env = os.environ.get
            numbers = bool(NUMBER_QUESTION.search(said or ""))
            base = _STATE["min"]
            self.session.update_options(min_endpointing_delay=float(env("CARMEN_ENDPOINT_MIN_NUMBERS", "1.2")) if numbers else base)
        except Exception:
            log.debug("could not retune endpointing", exc_info=True)

    def mark_state(self, new_state: str) -> None:
        """Hang up (or hand the call to a broker) once the final sentence has been spoken."""
        if new_state == "speaking":
            self._spoke = True
        elif new_state == "listening" and self._ending and self._spoke and self.job_ctx:
            self._ending = False
            asyncio.create_task(self._finish())

    async def _finish(self) -> None:
        if self._transfer_to and self.sip_identity:
            try:
                await self.job_ctx.transfer_sip_participant(self.sip_identity, f"tel:{self._transfer_to}")
                self.call.end("transferred_to_broker")
                return
            except Exception:
                log.exception("live transfer failed; ending the call (the broker has already been alerted)")
        self.call.end("agent_ended")
        await self.job_ctx.delete_room()          # ends the SIP leg for the caller


def prewarm(proc: agents.JobProcess) -> None:
    import anthropic, anthropic.types  # noqa: F401  (importing it takes ~24 s on a slow machine: do it before any call starts)
    proc.userdata["vad"] = silero.VAD.load()


async def start_recording(ctx: JobContext, call: VoiceCall) -> None:
    """Record the call to S3-compatible storage through LiveKit egress. Only runs when CARMEN_RECORD_CALLS=true, and only once the
    greeting's recording notice is on (VoiceCall adds it). Needs CARMEN_RECORDING_S3_BUCKET / _REGION / _ACCESS_KEY / _SECRET (+ optional _ENDPOINT).
    Deletion: set a lifecycle rule on the bucket for the same number of days as CARMEN_RECORDING_RETENTION_DAYS."""
    env = os.environ.get
    if not env("CARMEN_RECORDING_S3_BUCKET"):
        log.warning("CARMEN_RECORD_CALLS is on but CARMEN_RECORDING_S3_BUCKET is not set: not recording")
        return
    from datetime import timedelta
    from livekit import api
    path = f"calls/{ctx.room.name}-{int(time.time())}.ogg"
    s3 = api.S3Upload(bucket=env("CARMEN_RECORDING_S3_BUCKET"), region=env("CARMEN_RECORDING_S3_REGION", ""), access_key=env("CARMEN_RECORDING_S3_ACCESS_KEY", ""),
                      secret=env("CARMEN_RECORDING_S3_SECRET", ""), endpoint=env("CARMEN_RECORDING_S3_ENDPOINT", ""))
    req = api.RoomCompositeEgressRequest(room_name=ctx.room.name, audio_only=True,
                                         file_outputs=[api.EncodedFileOutput(file_type=api.EncodedFileType.OGG, filepath=path, s3=s3)])
    await ctx.api.egress.start_room_composite_egress(req)
    if call.call_id is not None:
        days = call.svc.s.recording_retention_days
        call.svc.store.update_call(call.call_id, recording=path, recording_expires=call.svc.clock() + timedelta(days=days))
    log.info("recording started: %s", path)


def _wire_events(session: AgentSession, agent: CarmenAgent, call: VoiceCall) -> None:
    """Timing log (caller stops -> Carmen's first sound), hang-up handling and the silence prompts."""
    st = {"stopped": None}

    def on_agent(ev) -> None:
        agent.mark_state(ev.new_state)
        if ev.new_state == "speaking" and st["stopped"] is not None:
            ms = int((time.monotonic() - st["stopped"]) * 1000)
            st["stopped"] = None
            call.note_latency(ms)
            log.info("voice latency: %d ms from caller stopping to first sound", ms)

    def on_user(ev) -> None:
        if ev.new_state == "listening" and ev.old_state == "speaking":
            st["stopped"] = time.monotonic()
        elif ev.new_state == "speaking":
            st["stopped"] = None
            agent._silences = 0
        elif ev.new_state == "away":                               # nothing said for CARMEN_SILENCE_SECS
            agent._silences += 1
            turn = call.silence(agent._silences)
            session.say(turn.speech, allow_interruptions=True)
            if turn.end_call:
                agent._ending = True

    session.on("agent_state_changed", on_agent)
    session.on("user_state_changed", on_user)


def _is_sip(participant) -> bool:
    """True for a real phone leg. The playground and browser tests join as ordinary participants."""
    try:
        from livekit import rtc
        return participant.kind == rtc.ParticipantKind.PARTICIPANT_KIND_SIP
    except Exception:
        return any(k.startswith("sip.") for k in (participant.attributes or {}))


def pick_caller(attrs: dict, is_sip: bool, outbound: bool, default_cc: str) -> tuple[str, bool]:
    """Caller number for this call and whether it is a test call (each test call starts a new lead).

    A real phone call with a hidden number stays anonymous. A playground or browser test has no caller ID at all,
    so it uses CARMEN_TEST_CALLER, or a clearly fake all-zero number when that is not set, and carries on."""
    caller = attrs.get("sip.phoneNumber", "")            # attribute names per LiveKit SIP docs; verify on first call
    if caller or outbound or is_sip:
        return caller, False
    caller = os.environ.get("CARMEN_TEST_CALLER", "").strip()
    if caller and not normalize_phone(caller, default_cc):
        log.warning("CARMEN_TEST_CALLER=%r is not a valid number for country code %s: using a stand-in", caller, default_cc)
        caller = ""
    if not caller:
        caller = "+" + (default_cc or "91") + "0" * 10       # fake on purpose; the dashboard shows it as "Test caller"
        log.warning("test call with no caller ID: using stand-in %s (set CARMEN_TEST_CALLER to choose one)", caller)
    return caller, os.environ.get("CARMEN_TEST_FRESH", "1") != "0"   # by default each test call starts a new lead


async def entrypoint(ctx: JobContext) -> None:
    await ctx.connect()
    meta = {}
    try:
        meta = json.loads(ctx.job.metadata or "{}")
    except ValueError:
        pass
    participant = await ctx.wait_for_participant()
    attrs = participant.attributes or {}
    outbound = meta.get("direction") == "out" and meta.get("lead_id")
    caller, fresh = pick_caller(attrs, _is_sip(participant), bool(outbound), get_service().s.default_cc)
    called = attrs.get("sip.trunkPhoneNumber", "")
    call = VoiceCall(get_service(), caller, called, fresh=fresh)
    agent = CarmenAgent(call, ctx, sip_identity=participant.identity)
    vad = ctx.proc.userdata["vad"]
    session = AgentSession(stt=build_stt(vad), llm=NullLLM(), vad=vad, tts=build_tts(), turn_handling=turn_handling(),
                           user_away_timeout=float(os.environ.get("CARMEN_SILENCE_SECS", "8")))
    _wire_events(session, agent, call)

    async def _on_shutdown() -> None:
        call.end("room_closed")

    ctx.add_shutdown_callback(_on_shutdown)
    kw = {}
    ro = noise_options()
    if ro is not None:
        kw["room_options"] = ro
    await session.start(agent=agent, room=ctx.room, **kw)
    if os.environ.get("CARMEN_THINKING_SOUND", "1") != "0":        # a soft keyboard sound while Carmen is working on an answer
        try:
            from livekit.agents import AudioConfig, BackgroundAudioPlayer, BuiltinAudioClip
            player = BackgroundAudioPlayer(thinking_sound=[AudioConfig(BuiltinAudioClip.KEYBOARD_TYPING, volume=float(os.environ.get("CARMEN_THINKING_VOLUME", "0.4")))])
            await player.start(room=ctx.room, agent_session=session)
        except Exception:
            log.warning("thinking sound unavailable", exc_info=True)
    greeting = await asyncio.to_thread(call.start_outbound, int(meta["lead_id"])) if outbound else await asyncio.to_thread(call.start)
    if call.svc.s.record_calls:
        try:
            await start_recording(ctx, call)
        except Exception:
            log.exception("could not start recording")
    session.say(greeting.speech, allow_interruptions=True)
    if greeting.end_call:
        agent._ending = True


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    cli.run_app(WorkerOptions(entrypoint_fnc=entrypoint, prewarm_fnc=prewarm, agent_name=AGENT_NAME,
                              num_idle_processes=int(os.environ.get("CARMEN_VOICE_IDLE_PROCS", "1"))))   # fewer warm processes = less RAM
