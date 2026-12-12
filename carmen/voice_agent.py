"""LiveKit voice worker for Carmen (inbound calls via SIP).

Pipeline:  caller -> SIP trunk -> LiveKit room -> VAD -> STT (Sarvam by default; Deepgram selectable)
           -> CarmenAgent.llm_node -> VoiceCall.hear -> Service (rules + Claude, compliance, booking)
           -> TTS (Cartesia or ElevenLabs) -> caller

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
from livekit.agents import Agent, AgentSession, JobContext, WorkerOptions, cli, llm
from livekit.plugins import cartesia, deepgram, elevenlabs, sarvam, silero

from .brain import make_brain
from .channels import WhatsAppClient
from .config import Settings
from .service import Service
from .store import Store
from .voice_core import VoiceCall

log = logging.getLogger("carmen.voice")
AGENT_NAME = os.environ.get("CARMEN_VOICE_AGENT_NAME", "carmen-voice")

_service: Service | None = None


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


def build_stt():
    """CARMEN_STT=sarvam (default, Indian languages incl. Hinglish) or deepgram (e.g. Dubai/Arabic: check support).

    Sarvam has no Arabic. For Dubai use deepgram or another Arabic-capable provider.
    """
    provider = os.environ.get("CARMEN_STT", "sarvam").lower()
    if provider == "sarvam":
        model = os.environ.get("CARMEN_STT_MODEL", "saaras:v4")
        # "unknown" = auto-detect (Hindi / English / Hinglish); or a fixed code such as hi-IN, en-IN.
        kw = {}
        if model == "saaras:v4":                                   # key terms are only accepted by v4
            raw = os.environ.get("CARMEN_STT_KEYTERMS")
            kw["keyterms"] = [t.strip() for t in raw.split(",") if t.strip()] if raw is not None else default_keyterms(os.environ.get("CARMEN_AGENCY_NAME", ""))
        return sarvam.STT(model=model, language=os.environ.get("CARMEN_STT_LANG", "unknown"),
                          mode=os.environ.get("CARMEN_STT_MODE", "transcribe"), **kw)
    if provider == "deepgram":
        return deepgram.STT(model=os.environ.get("CARMEN_STT_MODEL", "nova-3"),
                            language=os.environ.get("CARMEN_STT_LANG", "en-IN"), smart_format=True, numerals=True)
    raise ValueError(f"CARMEN_STT must be 'sarvam' or 'deepgram', got {provider!r}")


def build_tts():
    provider = os.environ.get("CARMEN_TTS", "cartesia").lower()
    voice = os.environ.get("CARMEN_TTS_VOICE", "")
    lang = os.environ.get("CARMEN_TTS_LANG", "en")
    if provider == "elevenlabs":
        kw = {"voice_id": voice} if voice else {}
        return elevenlabs.TTS(model=os.environ.get("CARMEN_TTS_MODEL", "eleven_turbo_v2_5"), **kw)
    kw = {"voice": voice} if voice else {}
    return cartesia.TTS(model=os.environ.get("CARMEN_TTS_MODEL", "sonic-3"), language=lang, **kw)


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
        text = last_user_text(chat_ctx)
        # VoiceCall.hear is synchronous (SQLite, and possibly an Anthropic call): keep it off the event loop.
        turn = await asyncio.to_thread(self.call.hear, text)
        if turn.end_call:
            self._ending = True
        return turn.speech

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
    proc.userdata["vad"] = silero.VAD.load()


async def entrypoint(ctx: JobContext) -> None:
    await ctx.connect()
    participant = await ctx.wait_for_participant()
    attrs = participant.attributes or {}
    caller = attrs.get("sip.phoneNumber", "")            # attribute names per LiveKit SIP docs; verify on first call
    called = attrs.get("sip.trunkPhoneNumber", "")
    call = VoiceCall(get_service(), caller, called)
    agent = CarmenAgent(call, ctx)
    session = AgentSession(stt=build_stt(), vad=ctx.proc.userdata["vad"], tts=build_tts())
    session.on("agent_state_changed", lambda ev: agent.mark_state(ev.new_state))
    ctx.add_shutdown_callback(lambda: call.end("room_closed"))
    await session.start(agent=agent, room=ctx.room)
    greeting = await asyncio.to_thread(call.start)
    session.say(greeting.speech, allow_interruptions=True)
    if greeting.end_call:
        agent._ending = True


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    cli.run_app(WorkerOptions(entrypoint_fnc=entrypoint, prewarm_fnc=prewarm, agent_name=AGENT_NAME,
                              num_idle_processes=int(os.environ.get("CARMEN_VOICE_IDLE_PROCS", "1"))))   # fewer warm processes = less RAM
