import os
import asyncio
from datetime import datetime, timedelta, timezone

from carmen.booking import parse_slot_choice
from carmen.brain import parse_budget
from carmen.channels import WhatsAppClient
from carmen.config import Settings
from carmen.models import Status
from carmen.phone import normalize_phone
from carmen.service import Service
from carmen.store import Store
from carmen.voice_core import VoiceCall, normalize_transcript, speakable

UTC = timezone.utc
IST = timedelta(hours=5, minutes=30)
AGENT_PHONE = "+919000000001"       # stand-in for the owner's phone
CALLER = "+919000000002"            # stand-in for the tester


def mumbai(h=11, mi=0):
    return datetime(2026, 12, 14, h, mi, tzinfo=UTC) - IST             # Mon 14 Dec, IST wall clock


def make(now=None, **kw):
    t = {"now": now or mumbai(11)}
    s = Settings(timezone="Asia/Kolkata", default_cc="91", currency="INR", rent_period="monthly",
                 brokers=f"Owner:{AGENT_PHONE}", agency_name="Test Realty", **kw)
    wa = WhatsAppClient()
    return Service(Store(), s, whatsapp=wa, clock=lambda: t["now"]), wa, t


def test_india_phone_and_units():
    assert normalize_phone("098200 12345", "91") == "+919820012345"
    assert normalize_phone("9820012345", "91") == "+919820012345"
    assert normalize_phone("+91 98200 12345", "91") == "+919820012345"
    assert normalize_phone("12345", "91") is None and normalize_phone("5820012345", "91") is None
    assert normalize_phone("0501234567", "971") == "+971501234567"        # UAE unchanged
    assert parse_budget("80 lakh") == 8_000_000 and parse_budget("1.5 crore") == 15_000_000


def test_speakable_and_transcript():
    s = speakable("1. Tue 15 Dec, 10:00 AM\n2. Wed 16 Dec, 1:00 PM\nReply with 1, 2 or 3, or suggest another time.")
    assert "Option 1: Tuesday 15 December, 10 AM" in s and "Say one, two or three" in s and "\n" not in s
    assert normalize_transcript("Um, 10 a.m. works") == "10 am works"


def test_spoken_slot_choices():
    slots = [datetime(2026, 12, 15, 10, tzinfo=UTC), datetime(2026, 12, 15, 12, tzinfo=UTC), datetime(2026, 12, 16, 10, tzinfo=UTC)]
    for said, idx in [("option two", 1), ("the second one", 1), ("two", 1), ("number three please", 2), ("first", 0)]:
        assert parse_slot_choice(said, slots, timezone.utc) == slots[idx], said


def test_call_flow_books_and_confirms_on_whatsapp():
    svc, wa, t = make()
    svc.s.record_calls, svc.s.ask_name = True, False
    call = VoiceCall(svc, "9000000002", "+912200000000")
    g = call.start()
    assert "virtual assistant" in g.speech and "recorded" in g.speech and not g.end_call
    lead = svc.store.latest_lead_by_phone(CALLER)
    assert lead.source == "voice" and lead.phone == CALLER
    # the call must not open the WhatsApp 24h window
    r = call.hear("I want to buy a flat")
    assert "budget" in r.speech.lower() and "INR" in r.speech
    r = call.hear("around 1.5 crore, in Bandra, moving next month, I will take a mortgage")
    assert svc.store.get_lead(lead.id).qualification["area"] == "Bandra"
    r = call.hear("two bedroom")
    assert "I can offer you" in r.speech and "Option 1:" not in r.speech and not r.end_call
    assert svc.store.get_lead(lead.id).last_inbound_at is None
    r = call.hear("option two")
    assert r.end_call and "WhatsApp" not in r.speech          # dry-run WhatsApp: nothing really sent, so nothing promised
    assert svc.store.get_lead(lead.id).status == Status.BOOKED
    # nothing was sent over WhatsApp during the call except: broker alert + caller confirmation template
    kinds = [(o.to, o.kind) for o in wa.sent]
    assert (AGENT_PHONE, "text") in kinds
    assert (CALLER, "template") in kinds
    assert any(o.template == svc.s.confirm_template for o in wa.sent)
    chans = {m.channel for m in svc.store.history(lead.id)}
    assert "voice" in chans
    call.end(); call.end()
    assert sum(a["event"] == "call_ended" for a in svc.store.audit_log(lead.id)) == 1


def test_free_text_area_and_no_infinite_loop():
    svc, wa, t = make()
    call = VoiceCall(svc, CALLER); call.start()
    call.hear("I want to rent")
    call.hear("45k a month")
    r = call.hear("somewhere near Kandivali station")
    assert "bedrooms" in r.speech.lower() or "area" not in r.speech.lower()
    r = call.hear("Mulund West")   # unknown area name, still accepted as free text
    assert svc.store.latest_lead_by_phone(CALLER).qualification.get("area")


def test_opt_out_and_returning_opted_out_caller():
    svc, wa, t = make()
    call = VoiceCall(svc, CALLER); call.start()
    r = call.hear("please stop calling me")
    assert r.end_call and svc.store.in_dnc(CALLER)
    again = VoiceCall(svc, CALLER).start()
    assert again.end_call and "virtual assistant" not in again.speech


def test_anonymous_caller_ends_politely():
    svc, wa, _ = make()
    g = VoiceCall(svc, "", "+912200000000").start()
    assert g.end_call and "WhatsApp" in g.speech and not svc.store.all_leads()


def test_voice_lead_followed_up_on_whatsapp_as_template():
    svc, wa, t = make()
    call = VoiceCall(svc, CALLER); call.start(); call.hear("I want to rent"); call.end()
    t["now"] = mumbai(15)                                   # 4h later, daytime
    assert svc.run_followups() == 1
    assert wa.sent[-1].kind == "template" and wa.sent[-1].to == CALLER


def test_quiet_hours_follow_configured_timezone():
    svc, wa, t = make(mumbai(19))                           # lead at 19:00 IST -> +3h = 22:00 IST, quiet
    call = VoiceCall(svc, CALLER); call.start()
    t["now"] = mumbai(22, 30); assert svc.run_followups() == 0
    t["now"] = mumbai(8, 30) + timedelta(days=1); assert svc.run_followups() == 1


def test_agent_llm_node_uses_service():
    from livekit.agents import llm
    from carmen.voice_agent import CarmenAgent, last_user_text
    svc, wa, _ = make()
    call = VoiceCall(svc, CALLER); call.start()
    agent = CarmenAgent(call)
    ctx = llm.ChatContext()
    ctx.add_message(role="assistant", content="Hello")
    ctx.add_message(role="user", content="I want to rent a flat")
    assert last_user_text(ctx) == "I want to rent a flat"
    async def collect():
        return "".join([c async for c in agent.llm_node(ctx, [], None)])
    out = asyncio.run(collect())
    assert "budget" in out.lower()
    # ends after final sentence
    ctx.add_message(role="user", content="stop"); out = asyncio.run(collect())
    assert agent._ending


def _livekit_env(monkeypatch):
    for k, v in (("LIVEKIT_URL", "wss://x.livekit.cloud"), ("LIVEKIT_API_KEY", "k"), ("LIVEKIT_API_SECRET", "s")):
        monkeypatch.setenv(k, v)
    for k in ("CARMEN_STT", "CARMEN_TTS", "CARMEN_STT_MODEL", "CARMEN_STT_LANG", "CARMEN_TTS_MODEL", "CARMEN_TTS_VOICE", "CARMEN_TTS_LANG",
              "CARMEN_STT_KEYTERMS", "SARVAM_API_KEY", "CARTESIA_API_KEY", "DEEPGRAM_API_KEY", "ELEVEN_API_KEY"):
        monkeypatch.delenv(k, raising=False)


def test_defaults_use_livekit_inference_with_only_livekit_keys(monkeypatch):
    _livekit_env(monkeypatch)                                    # no Sarvam, Cartesia or Deepgram keys at all
    from carmen import voice_agent as v
    stt, tts = v.build_stt(), v.build_tts()
    assert "inference" in type(stt).__module__ and stt.model == "deepgram/nova-3"
    assert "inference" in type(tts).__module__ and tts.model == "cartesia/sonic-3"


def test_inference_options_and_voice(monkeypatch):
    _livekit_env(monkeypatch)
    monkeypatch.setenv("CARMEN_STT_MODEL", "cartesia/ink-2"); monkeypatch.setenv("CARMEN_STT_LANG", "en")
    monkeypatch.setenv("CARMEN_STT_KEYTERMS", "Bandra, Powai")
    monkeypatch.setenv("CARMEN_TTS_MODEL", "cartesia/sonic-3.5"); monkeypatch.setenv("CARMEN_TTS_VOICE", "9626c31c-bec5-4cca-baa8-f8ba9e84c8bc")
    from carmen import voice_agent as v
    assert v.build_stt().model == "cartesia/ink-2"
    assert v.build_tts().model == "cartesia/sonic-3.5"


def test_direct_providers_still_selectable(monkeypatch):
    _livekit_env(monkeypatch)
    for k in ("SARVAM_API_KEY", "DEEPGRAM_API_KEY", "CARTESIA_API_KEY", "ELEVEN_API_KEY"):
        monkeypatch.setenv(k, "x")
    from carmen import voice_agent as v
    monkeypatch.setenv("CARMEN_STT", "sarvam"); assert "sarvam" in type(v.build_stt()).__module__
    monkeypatch.setenv("CARMEN_STT", "deepgram"); assert "deepgram" in type(v.build_stt()).__module__
    monkeypatch.setenv("CARMEN_TTS", "cartesia"); assert "cartesia" in type(v.build_tts()).__module__
    monkeypatch.setenv("CARMEN_TTS", "elevenlabs"); assert "elevenlabs" in type(v.build_tts()).__module__
    import pytest
    monkeypatch.setenv("CARMEN_STT", "whisper")
    with pytest.raises(ValueError):
        v.build_stt()
    monkeypatch.setenv("CARMEN_TTS", "espeak")
    with pytest.raises(ValueError):
        v.build_tts()


def test_sarvam_keyterms_within_limits(monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "x")
    from carmen import voice_agent as v
    terms = v.default_keyterms("Test Realty")
    assert terms[0] == "Test Realty" and "Bandra" in terms and len(terms) <= 50
    from livekit.plugins.sarvam._utils import validate_keyterms
    assert validate_keyterms(terms, "saaras:v4")
    monkeypatch.setenv("CARMEN_STT", "sarvam"); monkeypatch.setenv("CARMEN_STT_LANG", "hi-IN"); monkeypatch.setenv("CARMEN_STT_MODEL", "saaras:v4")
    assert v.build_stt() is not None
    monkeypatch.setenv("CARMEN_STT_MODEL", "saaras:v3")
    assert v.build_stt() is not None


def test_session_has_an_llm_and_llm_node_streams(monkeypatch):
    """Regression: with no llm, LiveKit committed user turns and never replied."""
    import asyncio
    from types import SimpleNamespace
    from livekit.agents import llm
    from carmen import voice_agent as v
    assert isinstance(v.NullLLM(), llm.LLM)

    class FakeCall:
        lead = None
        def hear(self, text, emit=None):
            return SimpleNamespace(speech=f"you said {text}", end_call=False, transfer_to="")

    ctx = llm.ChatContext()
    ctx.add_message(role="user", content="two bedroom in Bandra")
    agent = v.CarmenAgent(FakeCall())

    async def run():
        return [c async for c in agent.llm_node(ctx, [], None)]
    assert asyncio.run(run()) == ["you said two bedroom in Bandra"]


def test_dotenv_loader(tmp_path, monkeypatch):
    from carmen import voice_agent as v
    f = tmp_path / ".env"
    f.write_text('# c\nCARMEN_TEST_DOTENV_A="hello"\nCARMEN_TEST_DOTENV_B=two\n')
    monkeypatch.setenv("CARMEN_ENV_FILE", str(f))
    monkeypatch.delenv("CARMEN_TEST_DOTENV_A", raising=False); monkeypatch.setenv("CARMEN_TEST_DOTENV_B", "keep")
    v.load_dotenv_file()
    assert os.environ["CARMEN_TEST_DOTENV_A"] == "hello" and os.environ["CARMEN_TEST_DOTENV_B"] == "keep"
    monkeypatch.delenv("CARMEN_TEST_DOTENV_A")


def test_first_turn_brain_handoff_is_not_taken_on_a_greeting():
    """Regression: voice caller said 'Hello? Am I audible?' and got the handoff line."""
    from carmen.models import Action, AgentTurn
    class HandoffBrain:
        def respond(self, ctx):
            return AgentTurn(reply="", action=Action.HANDOFF)
    svc, wa, _ = make()
    svc.brain = HandoffBrain()
    call = VoiceCall(svc, CALLER); call.start()
    turn = call.hear("Hello? Am I audible?")
    assert "passing you to one of our agents" not in turn.speech
    assert not turn.end_call
    assert svc.store.latest_lead_by_phone(CALLER).status != Status.HANDOFF


def test_claude_brain_voice_prompt_and_logged_failure(caplog):
    import logging, types
    from carmen.brain import ClaudeBrain, Context
    from carmen.models import Lead
    seen = {}
    class Boom:
        class messages:
            @staticmethod
            def create(**kw):
                seen.update(kw); raise RuntimeError("model not found")
    b = ClaudeBrain.__new__(ClaudeBrain)
    b.client, b.model = Boom(), "claude-haiku-5-5"
    from carmen.brain import RuleBrain
    b.fallback = RuleBrain()
    ctx = Context(Lead(id=1, phone="+911"), [], "hello", "Test Realty", "Carmen", "voice")
    with caplog.at_level(logging.ERROR):
        b.respond(ctx)
    assert "spoken phone call" in str(seen["system"]) and "NOT handoffs" in str(seen["system"])
    assert any("Claude call or reply parsing failed" in r.message for r in caplog.records)


def _claude_continue_brain():
    """A real ClaudeBrain whose Anthropic client is stubbed to return action 'continue'."""
    import json as _json
    from carmen.brain import ClaudeBrain, RuleBrain
    class Msg:
        class messages:
            @staticmethod
            def create(**kw):
                block = type("B", (), {"type": "text", "text": _json.dumps(
                    {"reply": "Lovely. Is it to buy or to rent?", "updates": {}, "action": "continue"})})
                return type("R", (), {"content": [block]})
    b = ClaudeBrain.__new__(ClaudeBrain)
    b.client, b.model, b.fallback = Msg(), "claude-haiku-5-5", RuleBrain()
    return b


def test_real_voice_turn_with_claude_continue_does_not_hand_off(caplog):
    import logging
    svc, wa, _ = make()
    svc.brain = _claude_continue_brain()
    call = VoiceCall(svc, CALLER); call.start()
    with caplog.at_level(logging.INFO):
        t = call.hear("Hello? Am I audible?")
    assert t.speech == "Lovely. Is it to buy or to rent?" and not t.end_call
    assert svc.store.latest_lead_by_phone(CALLER).status != Status.HANDOFF
    assert any("path=brain:ClaudeBrain:continue" in r.message for r in caplog.records)


def test_stale_handoff_lead_from_earlier_call(caplog):
    """Regression for the repeated handoff line: an earlier test call left this phone's lead in 'handoff'."""
    import logging
    svc, wa, _ = make()
    first = VoiceCall(svc, CALLER); first.start(); first.hear("I want to speak to a person")
    assert svc.store.latest_lead_by_phone(CALLER).status == Status.HANDOFF
    # same number calls again: honest message, broker told, not a fake 'passing you now' per turn
    again = VoiceCall(svc, CALLER); g = again.start()
    assert "already has your enquiry" in g.speech and g.end_call
    # test mode (fresh=True): a clean lead, normal conversation
    svc.brain = _claude_continue_brain()
    fresh = VoiceCall(svc, CALLER, fresh=True); fresh.start()
    with caplog.at_level(logging.INFO):
        t = fresh.hear("Hello, can you hear me?")
    assert "passing you" not in t.speech and not t.end_call
    assert svc.store.latest_lead_by_phone(CALLER).id != first.lead.id


def test_voice_optout_is_strict_but_still_catches_explicit_requests():
    from carmen.compliance import is_opt_out
    for ok in ["please stop calling me", "don't call me again", "remove me from your list", "मुझे फोन मत करो",
               "call mat karo", "do not contact me", "stop", "please stop"]:
        assert is_opt_out(ok, strict=True), ok
    for not_ok in ["एक minute रुकिए", "wait a minute", "hold on", "stop for a second", "not interested right now", "बंद"]:
        assert not is_opt_out(not_ok, strict=True), not_ok
    assert is_opt_out("stop") and is_opt_out("not interested")            # WhatsApp keeps the broad list


def test_voice_wait_a_minute_does_not_opt_out():
    svc, wa, _ = make()
    call = VoiceCall(svc, CALLER); call.start()
    call.hear("एक minute रुकिए")
    assert svc.store.latest_lead_by_phone(CALLER).status != Status.OPTED_OUT


def test_first_json_object_and_tool_use_reply():
    import json as _json
    from carmen.brain import ClaudeBrain, RuleBrain, Context, _first_json_object
    from carmen.models import Lead
    assert _first_json_object('ok {"reply": "hi", "action": "continue"}\n{"extra": 1} note')["reply"] == "hi"
    class Tool:
        class messages:
            @staticmethod
            def create(**kw):
                assert kw["tool_choice"]["name"] == "respond"
                blk = type("B", (), {"type": "tool_use", "input": {"reply": "Which area?", "action": "continue", "updates": {"bedrooms": "2"}}})
                return type("R", (), {"content": [blk]})
    b = ClaudeBrain.__new__(ClaudeBrain); b.client, b.model, b.fallback = Tool(), "m", RuleBrain()
    t = b.respond(Context(Lead(id=1, phone="+911"), [], "two bedroom", "A", "Carmen", "voice"))
    assert t.reply == "Which area?" and t.updates == {"bedrooms": "2"} and b.last_used == "ClaudeBrain"


def test_bad_json_falls_back_and_is_labelled_and_raw_text_logged(caplog):
    import logging
    from carmen.brain import ClaudeBrain, RuleBrain, Context
    from carmen.models import Lead
    class Junk:
        class messages:
            @staticmethod
            def create(**kw):
                if "tools" in kw: raise RuntimeError("no tools")
                return type("R", (), {"content": [type("B", (), {"type": "text", "text": 'sure {"reply": "x" "action"}'})]})
    b = ClaudeBrain.__new__(ClaudeBrain); b.client, b.model, b.fallback = Junk(), "m", RuleBrain()
    with caplog.at_level(logging.WARNING):
        b.respond(Context(Lead(id=1, phone="+911"), [], "hello there", "A", "Carmen", "voice"))
    assert b.last_used == "RuleBrain(fallback)"
    assert any("Raw reply text" in r.getMessage() and "sure" in r.getMessage() for r in caplog.records)


def test_stt_defaults_keyterms_and_turn_options(monkeypatch):
    _livekit_env(monkeypatch)
    from carmen import voice_agent as v
    stt = v.build_stt()
    kt = stt._opts.extra_kwargs["keyterm"]
    assert "buy" in kt and "bedroom" in kt and stt._opts.extra_kwargs["numerals"] is True
    monkeypatch.setenv("CARMEN_STT_KEYTERMS", ""); monkeypatch.setenv("CARMEN_STT_LANG", "en")
    monkeypatch.setenv("CARMEN_STT_LANG_HINT", "en,hi")
    s2 = v.build_stt()
    assert "keyterm" not in s2._opts.extra_kwargs and s2._opts.extra_kwargs["language_hint"] == ["en", "hi"]
    th = v.turn_handling()
    assert th["endpointing"]["min_delay"] == 0.9 and th["endpointing"]["max_delay"] == 4.0
    monkeypatch.setenv("CARMEN_ENDPOINT_MIN", "1.2"); monkeypatch.setenv("CARMEN_INTERRUPT_MIN_WORDS", "2")
    th = v.turn_handling()
    assert th["endpointing"]["min_delay"] == 1.2 and th["interruption"]["min_words"] == 2


def _slots():
    from zoneinfo import ZoneInfo
    tz = ZoneInfo("Asia/Kolkata")
    return [datetime(2026, 12, 12, 18, 0, tzinfo=tz), datetime(2026, 12, 14, 10, 0, tzinfo=tz), datetime(2026, 12, 15, 15, 0, tzinfo=tz)], tz


def test_voice_slot_phrasings():
    from carmen.booking import parse_voice_slot_choice as p, speak_offer
    slots, tz = _slots()
    now = datetime(2026, 12, 12, 9, 0, tzinfo=tz)
    for said, idx in [("Saturday at 6 in the evening", 0), ("saturday", 0), ("Monday at 10 in the morning", 1), ("Monday morning", 1),
                      ("Tuesday", 2), ("3 pm", 2), ("three pm", 2), ("at three in the afternoon", 2), ("10 am", 1), ("6", 0), ("the evening one", 0),
                      ("3,", 2), ("3.", 2), ("3", 2), ("Three", 2), ("the third one", 2), ("third", 2), ("option three please", 2), ("number 3", 2),
                      ("tree", 2), ("free", 2), ("Z", 2), ("Please", 2), ("Please.", 2), ("the last one", 2), ("last one", 2),
                      ("one", 0), ("won", 0), ("the first one", 0), ("2", 1), ("two", 1), ("too", 1), ("to", 1), ("the second one", 1), ("option two", 1)]:
        got = p(said, slots, tz, now)
        assert got == slots[idx], (said, got)
    for said in ["", "banana", "what", "Friday", "9 pm", "tomorrow"]:
        assert p(said, slots, tz, now) is None, said
    spoken = speak_offer(slots, tz, now)
    assert "today at 6 in the evening" in spoken and "Monday at 10 in the morning" in spoken and "Tuesday at 3 in the afternoon" in spoken
    assert "1." not in spoken and "reply" not in spoken.lower()


def _voice_at_slots(brain=None):
    svc, wa, t = make()
    call = VoiceCall(svc, CALLER); call.start()
    call.hear("I want to buy a flat")
    call.hear("around 1.5 crore, in Bandra, moving next month, I will take a mortgage")
    r = call.hear("two bedroom")
    assert svc.store.latest_lead_by_phone(CALLER).status == Status.AWAITING_SLOT
    if brain: svc.brain = brain                                   # swapped in only once the slots are on the table
    return svc, call, r


def test_voice_digits_after_offer_book_not_hand_off():
    svc, call, _ = _voice_at_slots()
    r = call.hear("3,")
    lead = svc.store.latest_lead_by_phone(CALLER)
    assert lead.status == Status.BOOKED and r.end_call and "passing you" not in r.speech


def test_voice_unclear_slot_never_hands_off_then_yes_books():
    svc, call, _ = _voice_at_slots()
    r1 = call.hear("banana")
    assert "Which is better" in r1.speech and not r1.end_call
    r2 = call.hear("hmm what")
    assert "yes or no" in r2.speech and not r2.end_call
    assert svc.store.latest_lead_by_phone(CALLER).status == Status.AWAITING_SLOT
    r3 = call.hear("yes")
    assert svc.store.latest_lead_by_phone(CALLER).status == Status.BOOKED and r3.end_call


def test_voice_unclear_then_claude_reads_it():
    class Picker:
        def respond(self, ctx):
            from carmen.models import AgentTurn
            return AgentTurn(reply="ok")
        def pick_slot(self, text, labels):
            return 2 if "later" in text else None
    svc, call, _ = _voice_at_slots(Picker())
    call.hear("the later one I think")
    lead = svc.store.latest_lead_by_phone(CALLER)
    assert lead.status == Status.BOOKED
    assert datetime.fromisoformat(svc.store.viewings("Owner")[-1]["start"]) == datetime.fromisoformat(lead.offered_slots[1])


def test_whatsapp_slot_flow_unchanged():
    svc, wa, t = make()
    svc.handle_inbound(CALLER, "I want to buy a flat"); svc.handle_inbound(CALLER, "1.5 crore Bandra, next month, mortgage, two bedroom")
    lead = svc.store.latest_lead_by_phone(CALLER)
    assert lead.status == Status.AWAITING_SLOT
    assert any("1." in o.body for o in wa.sent)                 # numbered list still used on WhatsApp
    svc.handle_inbound(CALLER, "banana"); svc.handle_inbound(CALLER, "what")
    assert svc.store.latest_lead_by_phone(CALLER).status == Status.HANDOFF   # two misses still hand off on WhatsApp


def test_voice_call_visible_in_dashboard_through_shared_sqlite_file(tmp_path, monkeypatch):
    """Voice worker and web server are separate processes with separate Store objects on one file."""
    from fastapi.testclient import TestClient
    from carmen.api import build_app
    db = str(tmp_path / "shared.db")
    monkeypatch.setenv("CARMEN_DB", db); monkeypatch.setenv("CARMEN_INTAKE_KEY", "k")
    monkeypatch.setenv("CARMEN_ADMIN_PASSWORD", "pw-1234"); monkeypatch.setenv("CARMEN_ENV_FILE", str(tmp_path / "none.env"))
    monkeypatch.setenv("CARMEN_TZ", "Asia/Kolkata"); monkeypatch.setenv("CARMEN_DEFAULT_CC", "91")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    web = TestClient(build_app())                                  # the web server process
    s = Settings(timezone="Asia/Kolkata", default_cc="91", currency="INR", rent_period="monthly", db_path=db)
    voice_svc = Service(Store(s.db_path), s, whatsapp=WhatsAppClient())   # the voice worker process
    call = VoiceCall(voice_svc, CALLER); call.start(); call.hear("I want to buy a flat")
    assert web.post("/auth/login", json={"username": "owner", "password": "pw-1234"}).status_code == 200
    rows = web.get("/leads").json()
    assert rows and rows[0]["phone"] == CALLER and rows[0]["source"] == "voice"
    tr = web.get(f"/leads/{rows[0]['id']}/transcript").json()
    assert {m["channel"] for m in tr["messages"]} == {"voice"} and any("buy" in m["body"] for m in tr["messages"] if m["dir"] == "in")


def test_db_path_is_absolute(monkeypatch):
    import os
    monkeypatch.setenv("CARMEN_DB", "relative/carmen.db")
    assert os.path.isabs(Settings.from_env().db_path)
