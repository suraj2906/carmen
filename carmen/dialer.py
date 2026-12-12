"""Outbound calling through LiveKit SIP. Nothing here runs unless CARMEN_VOICE_ENABLED=true and an outbound trunk is configured.

Flow: dispatch the Carmen voice agent into a new room (its job metadata says which lead), then ask the SIP trunk to dial the
lead into that room. The worker's entrypoint (voice_agent.py) reads the metadata and speaks the outbound opening.

Needs LIVEKIT_URL / LIVEKIT_API_KEY / LIVEKIT_API_SECRET and CARMEN_SIP_OUTBOUND_TRUNK_ID (a LiveKit outbound SIP trunk, e.g. on Exotel).
Written against livekit-api 2.x; not run against a live trunk from the build environment.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import uuid
from typing import Any

log = logging.getLogger("carmen.dialer")


class LiveKitDialer:
    def __init__(self, trunk_id: str | None = None, agent_name: str | None = None):
        self.trunk_id = trunk_id or os.environ.get("CARMEN_SIP_OUTBOUND_TRUNK_ID", "")
        self.agent_name = agent_name or os.environ.get("CARMEN_VOICE_AGENT_NAME", "carmen-voice")

    def call(self, phone: str, script_context: dict[str, Any]) -> bool:
        if not self.trunk_id:
            log.warning("outbound call skipped: CARMEN_SIP_OUTBOUND_TRUNK_ID is not set")
            return False
        try:
            return asyncio.run(self._dial(phone, script_context))
        except Exception:
            log.exception("outbound call to %s failed", phone[-4:].rjust(len(phone), "*"))
            return False

    async def _dial(self, phone: str, ctx: dict[str, Any]) -> bool:
        from livekit import api
        room = f"out-{ctx.get('lead_id', 'x')}-{uuid.uuid4().hex[:8]}"
        meta = json.dumps({"direction": "out", "lead_id": ctx.get("lead_id"), "reason": ctx.get("reason", "")})
        async with api.LiveKitAPI() as lk:
            await lk.agent_dispatch.create_dispatch(api.CreateAgentDispatchRequest(agent_name=self.agent_name, room=room, metadata=meta))
            await lk.sip.create_sip_participant(api.CreateSIPParticipantRequest(
                sip_trunk_id=self.trunk_id, sip_call_to=phone, room_name=room,
                participant_identity=f"lead-{ctx.get('lead_id', 'x')}", participant_name="Lead", wait_until_answered=True))
        return True
