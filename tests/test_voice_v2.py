"""Voice improvements: streaming, caching, Hinglish, turn handling, call log, transfer, summaries, callbacks."""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from carmen.booking import parse_yes_no, speak_offer, speak_slot
from carmen.brain import ClaudeBrain, Context, RuleBrain, _ReplyStream, tr
from carmen.channels import WhatsAppClient
from carmen.config import Settings
from carmen.models import Lead, Status
from carmen.phone import detect_language
from carmen.service import Service
from carmen.store import Store
from carmen.voice_core import VoiceCall, extract_name, speak_money

UTC = timezone.utc
AGENT = "+919800000009"


def mumbai(h, day=14):                       # Mon 14 Dec 2026, local India time
    return datetime(2026, 12, day, h, 0, tzinfo=timezone(timedelta(hours=5, minutes=30)))


def make(now=None, brain=None, wa=None, **kw):
    t = {"now": now or mumbai(11)}
    s = Settings(timezone="Asia/Kolkata", default_cc="91", currency="INR", rent_period="monthly", brokers=f"Owner:{AGENT}", agency_name="Test Realty",
                 ask_name=kw.pop("ask_name", False), **kw)
    wa = wa or WhatsAppClient()
    return Service(Store(), s, brain=brain, whatsapp=wa, clock=lambda: t["now"]), wa, t


# ---------------------------------------------------------------- 1. speed: streaming, caching, forced-tool flag
def test_reply_stream_pulls_sentences_out_of_partial_json():
    rs = _ReplyStream()
    for chunk in ['{"action": "continue", "intent": "buy", "updates": {"area": "Bandra"}, "rep', 'ly": "Got it. Which a', 'rea do you prefer? Say 1.5 crore', ' if you like.", "x": 1}']:
        rs.feed(chunk)
        head = rs.head()
        if head is not None:
            assert head["action"] == "continue" and head["updates"] == {"area": "Bandra"}
    assert rs.reply_so_far() == ("Got it. Which area do you prefer? Say 1.5 crore if you like.", True)
    rs2 = _ReplyStream(); rs2.feed('{"action":"continue","reply":"Hi there. It is 1.5 crore. Next'); 
    assert rs2.new_sentences() == ["Hi there.", "It is 1.5 crore."]          # no split inside 1.5; last sentence held back
    rs3 = _ReplyStream(); rs3.feed('{"reply": "Line\\none \\u0928\\u092e\\u0938\\u094d\\u0924\\u0947 \\"q\\" end')
    assert rs3.reply_so_far()[0] == 'Line\none नमस्ते "q" end'


class _Ev:
    def __init__(self, partial): self.type, self.delta = "content_block_delta", SimpleNamespace(type="input_json_delta", partial_json=partial)


def _stream_client(chunks, final_input):
    final = SimpleNamespace(content=[SimpleNamespace(type="tool_use", input=final_input)])
    class Stream:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def __iter__(self): return iter([_Ev(c) for c in chunks])
        def get_final_message(self): return final
    class C:
        seen = {}
        class messages:
            @staticmethod
            def stream(**kw): C.seen.update(kw); return Stream()
            @staticmethod
            def create(**kw): C.seen.update(kw); return final
    return C()


def _brain(client):
    b = ClaudeBrain.__new__(ClaudeBrain); b.client, b.model, b.fallback = client, "claude-haiku-5-5", RuleBrain()
    return b


def test_first_sentences_are_streamed_only_when_the_reply_is_final():
    data = {"action": "continue", "intent": "buy", "updates": {"area": "Bandra"}, "reply": "Got it. Which budget do you have in mind? Please tell me."}
    chunks = ['{"action":"continue","intent":"buy","updates":{"area":"Bandra"},"reply":"Got it. Which budget do you have', ' in mind? Please tell me."}']
    b = _brain(_stream_client(chunks, data)); got = []
    lead = Lead(id=1, phone="+911")
    t = b.respond(Context(lead, [], "bandra", "Test Realty", "Carmen", "voice", got.append))
    assert got == ["Got it.", "Which budget do you have in mind?"] and t.reply.startswith("Got it. Which budget")
    # action other than continue: nothing may be spoken early
    data2 = {"action": "handoff", "reply": "Sure. Connecting you."}
    got2 = []; b2 = _brain(_stream_client(['{"action":"handoff","reply":"Sure. Connecting you. Bye."}'], data2))
    b2.respond(Context(Lead(id=1, phone="+911"), [], "x", "A", "C", "voice", got2.append))
    assert got2 == []
    # all details complete after this turn: the orchestrator will offer slots instead, so the reply must not be spoken
    lead3 = Lead(id=1, phone="+911", intent=__import__("carmen.models", fromlist=["Intent"]).Intent.RENT, qualification={"budget_aed": 1, "bedrooms": "2", "area": "x"})
    got3 = []; b3 = _brain(_stream_client(['{"action":"continue","updates":{"timeline":"immediate"},"reply":"Great. Lovely. Done."}'],
                                          {"action": "continue", "updates": {"timeline": "immediate"}, "reply": "Great. Lovely. Done."}))
    b3.respond(Context(lead3, [], "now", "A", "C", "voice", got3.append))
    assert got3 == []
    # a forbidden claim is never spoken early
    got4 = []; b4 = _brain(_stream_client(['{"action":"continue","intent":"buy","updates":{},"reply":"We guarantee returns. Which area?"}'],
                                          {"action": "continue", "intent": "buy", "updates": {}, "reply": "We guarantee returns. Which area?"}))
    b4.respond(Context(Lead(id=1, phone="+911"), [], "x", "A", "C", "voice", got4.append))
    assert got4 == []


def test_system_prompt_is_cached_and_per_lead_facts_stay_outside_the_cache():
    from carmen.brain import set_market
    set_market("INR", "monthly")
    b = _brain(_stream_client([], {"action": "continue", "reply": "ok"}))
    sysm = b._system(Context(Lead(id=1, phone="+911", qualification={"area": "Powai"}), [], "hi", "Test Realty", "Carmen", "voice"))
    assert sysm[0]["cache_control"] == {"type": "ephemeral"} and "cache_control" not in sysm[1]
    assert "Powai" in sysm[1]["text"] and "Powai" not in sysm[0]["text"]
    assert "Hinglish" in sysm[0]["text"] and "lakh" in sysm[0]["text"] and "INR" in sysm[0]["text"]


def test_refused_forced_tool_call_is_remembered_so_only_one_turn_pays_for_it():
    calls = []
    final = SimpleNamespace(content=[SimpleNamespace(type="text", text='{"action":"continue","reply":"Which area?"}')])
    class C:
        class messages:
            @staticmethod
            def create(**kw):
                calls.append(kw.get("tool_choice"))
                if kw.get("tool_choice", {}).get("type") == "tool":
                    raise RuntimeError("tool_choice forced tool use is not supported with this model")
                return final
    b = _brain(C()); b.__class__ = type("B", (ClaudeBrain,), {"_force_ok": True})
    b.respond(Context(Lead(id=1, phone="+911"), [], "hi", "A", "C", "whatsapp"))
    b.respond(Context(Lead(id=1, phone="+911"), [], "hi", "A", "C", "whatsapp"))
    forced = [c for c in calls if c and c.get("type") == "tool"]
    assert len(forced) == 1 and b._force_ok is False


def test_listings_sheet_is_read_into_the_prompt(tmp_path):
    f = tmp_path / "l.csv"; f.write_text("ref,title,area,bedrooms,price,carpet_sqft,status\nBND-1,2 BHK,Bandra West,2,4.2 crore,820,available\n")
    b = _brain(None); b.listings_file = str(f)
    text = b._system(Context(Lead(id=1, phone="+911"), [], "hi", "A", "C", "voice"))[0]["text"]
    assert "BND-1" in text and "carpet sqft 820" in text and "only facts" in text


# ---------------------------------------------------------------- 2. Hinglish
def test_hinglish_in_roman_letters_counts_as_hindi_and_gets_hindi_lines():
    assert detect_language("mujhe 2 bhk chahiye bandra mein") == "hi"
    assert detect_language("I want a 2 bhk in Bandra") == "en"
    assert detect_language("मुझे flat चाहिए with 2 bedroom") == "hi"
    assert "budget" in tr("hi", "q_budget_aed") and "कितना" in tr("hi", "q_budget_aed")


def test_hindi_speech_helpers():
    assert parse_yes_no("हाँ ठीक है") is True and parse_yes_no("nahi yaar") is False and parse_yes_no("नहीं") is False
    when = datetime(2026, 12, 19, 18, tzinfo=timezone(timedelta(hours=5, minutes=30)))
    assert speak_slot(when, when.tzinfo, lang="hi") == "Saturday शाम 6 बजे"
    assert speak_offer([when], when.tzinfo, lang="hi").startswith("मैं आपको Saturday शाम 6 बजे")


def test_money_is_spoken_in_lakh_and_crore(monkeypatch):
    from carmen.brain import set_market
    set_market("INR", "monthly")
    assert speak_money("Budget is INR 8,500,000 and rent 65000") == "Budget is 85 lakh rupees and rent 65000"
    assert speak_money("Rs 12000000 ok") == "12000000 ok".replace("12000000", "1.2 crore rupees")
    set_market("AED", "yearly")
    assert speak_money("AED 1,500,000") == "1.5 million dirhams"
    set_market("INR", "monthly")


def test_mumbai_areas_are_understood():
    from carmen.brain import parse_area
    assert parse_area("something near Kharghar please") == "Kharghar" and parse_area("BKC side") == "BKC"
    assert parse_area("lokhandwala andheri west") == "Lokhandwala"           # longest match wins
    assert parse_bedrooms_hi("do bhk chahiye") == "2"


def parse_bedrooms_hi(t):
    from carmen.brain import parse_bedrooms
    return parse_bedrooms(t)


def test_extract_name():
    assert extract_name("my name is Rohan Mehta") == "Rohan Mehta" and extract_name("Priya here") == "Priya"
    assert extract_name("mera naam Amit hai") == "Amit" or extract_name("mera naam Amit") == "Amit"
    assert extract_name("Rohan") == "Rohan"
    assert extract_name("I want to buy a flat in Bandra") is None and extract_name("hello") is None and extract_name("yes") is None


def test_call_asks_the_name_first_then_carries_on():
    svc, wa, t = make(ask_name=True)
    call = VoiceCall(svc, "9000000010", "+912200000000")
    g = call.start()
    assert "name" in g.speech.lower()
    r = call.hear("Rohan Mehta")
    assert "Rohan" in r.speech and "buy or to rent" in r.speech
    assert svc.store.latest_lead_by_phone("+919000000010").name == "Rohan Mehta"
    # caller answers with the enquiry instead of a name: nothing is lost
    call2 = VoiceCall(svc, "9000000011", "+912200000000"); call2.start()
    r2 = call2.hear("I want to buy a flat")
    assert "budget" in r2.speech.lower() and svc.store.latest_lead_by_phone("+919000000011").name == ""


# ---------------------------------------------------------------- 3. turn handling
def test_turn_handling_defaults(monkeypatch):
    from carmen import voice_agent as v
    for k in ("CARMEN_TURN_DETECTOR", "CARMEN_ENDPOINT_MIN", "CARMEN_INTERRUPTION", "CARMEN_PREEMPTIVE"):
        monkeypatch.delenv(k, raising=False)
    th = v.turn_handling()
    assert th["interruption"]["mode"] == "adaptive" and th["interruption"]["resume_false_interruption"] is True
    assert th["preemptive_generation"] == {"enabled": False}                     # nothing speculative: replies write to the database
    assert th["endpointing"]["max_delay"] == 4.0
    monkeypatch.setenv("CARMEN_TURN_DETECTOR", "vad"); monkeypatch.setenv("CARMEN_INTERRUPTION", "vad"); monkeypatch.setenv("CARMEN_PREEMPTIVE", "1")
    th = v.turn_handling()
    assert "turn_detection" not in th and th["interruption"]["mode"] == "vad" and th["preemptive_generation"]["enabled"] is True and th["endpointing"]["min_delay"] == 0.9


def test_noise_filter_is_optional(monkeypatch):
    from carmen import voice_agent as v
    monkeypatch.setenv("CARMEN_NOISE", "off")
    assert v.noise_options() is None
    monkeypatch.setenv("CARMEN_NOISE", "bvc_telephony")
    v.noise_options()                                   # plugin absent here: must not raise


def test_silence_prompts_then_goodbye():
    svc, wa, t = make()
    call = VoiceCall(svc, "9000000012", "+912200000000"); call.start()
    assert "still there" in call.silence(1).speech and not call.silence(1).end_call
    last = call.silence(2)
    assert last.end_call and "Goodbye" in last.speech
    assert any(a["event"] == "call_silent" for a in svc.store.audit_log(call.lead.id))


# ---------------------------------------------------------------- 4. false handoffs
@pytest.mark.parametrize("text", ["can you call me back tomorrow morning", "your agent told me it is available", "the estate agent showed me this flat",
                                  "call me after 5"])
def test_ordinary_sentences_do_not_hand_off(text):
    svc, wa, t = make()
    svc.handle_new_lead(Lead(id=None, phone="+919000000020", source="form", language="en"))
    svc.handle_inbound("+919000000020", text)
    assert svc.store.latest_lead_by_phone("+919000000020").status != Status.HANDOFF, text


def test_ambiguous_ask_is_confirmed_first_and_clear_ask_hands_off_at_once():
    svc, wa, t = make()
    svc.handle_new_lead(Lead(id=None, phone="+919000000021", source="form", language="en"))
    r = svc.handle_inbound("+919000000021", "I need an agent")
    assert "connect you" in r and svc.store.latest_lead_by_phone("+919000000021").status != Status.HANDOFF
    svc.handle_inbound("+919000000021", "no, I want a 2 bhk in Powai")                 # declined: carries on
    assert svc.store.latest_lead_by_phone("+919000000021").status != Status.HANDOFF
    svc.handle_inbound("+919000000021", "agent")
    svc.handle_inbound("+919000000021", "yes please")
    assert svc.store.latest_lead_by_phone("+919000000021").status == Status.HANDOFF
    svc.handle_new_lead(Lead(id=None, phone="+919000000022", source="form", language="en"))
    svc.handle_inbound("+919000000022", "I want to speak to a real person")
    assert svc.store.latest_lead_by_phone("+919000000022").status == Status.HANDOFF


# ---------------------------------------------------------------- 5. WhatsApp promise only when it really goes out
def _book(call):
    call.start(); call.hear("I want to buy a flat"); call.hear("around 1.5 crore in Bandra, moving next month, cash"); call.hear("two bedroom")
    return call.hear("option two")


def test_whatsapp_is_promised_only_when_a_message_is_really_sent(monkeypatch):
    svc, wa, t = make()
    assert "WhatsApp" not in _book(VoiceCall(svc, "9000000030", "+912200000000")).speech      # dry-run
    live = WhatsAppClient("tok", "pnid"); monkeypatch.setattr(live, "send", lambda m: live.sent.append(m) or "wamid")
    svc2, wa2, t2 = make(wa=live)
    assert "WhatsApp" in _book(VoiceCall(svc2, "9000000031", "+912200000000")).speech


# ---------------------------------------------------------------- 7. call log
def test_call_is_logged_with_turns_latency_outcome_and_cost():
    svc, wa, t = make()
    call = VoiceCall(svc, "9000000040", "+912200000000")
    _book(call); call.note_latency(950); call.note_latency(1200)
    t["now"] += timedelta(seconds=150); call.end("agent_ended")
    row = svc.store.calls()[0]
    assert row["direction"] == "in" and row["turns"] == 4 and row["outcome"] == "booked" and row["first_sound_ms"] == [950, 1200]
    assert row["end_reason"] == "agent_ended" and row["cost_est"] > 0 and row["chars_spoken"] > 50


def test_dashboard_lists_calls():
    from fastapi.testclient import TestClient
    from carmen.api import build_app
    svc, wa, t = make(admin_password="pw") if False else make()
    s = svc.s; s.intake_key = "k"; s.admin_password = "pw" if hasattr(s, "admin_password") else ""
    app = build_app(s, svc)
    call = VoiceCall(svc, "9000000041", "+912200000000"); call.start(); call.hear("hello"); call.end()
    c = TestClient(app)
    r = c.get("/calls", headers={"X-Carmen-Key": "k"})
    assert r.status_code == 200 and r.json()[0]["turns"] == 1 and "lead_name" in r.json()[0]


# ---------------------------------------------------------------- 8. live transfer (off by default)
def test_live_transfer_only_when_switched_on():
    for on, expect in ((False, ""), (True, AGENT)):
        svc, wa, t = make(live_transfer=on)
        call = VoiceCall(svc, "9000000050", "+912200000000"); call.start()
        r = call.hear("I want to speak to a real person")
        assert r.end_call and r.transfer_to == expect
        assert ("connecting you" in r.speech) == on


# ---------------------------------------------------------------- 10. WhatsApp recap (off by default)
def test_call_recap_is_off_by_default_and_uses_its_own_template_when_on():
    svc, wa, t = make()
    call = VoiceCall(svc, "9000000060", "+912200000000"); call.start(); call.hear("I want to buy a 2 bhk in Powai"); call.end()
    assert not any(o.template == "call_summary" for o in wa.sent)
    svc2, wa2, t2 = make(call_summary=True)
    call2 = VoiceCall(svc2, "9000000061", "+912200000000"); call2.start(); call2.hear("I want to buy a 2 bhk in Powai"); call2.end()
    out = [o for o in wa2.sent if o.template == "call_summary"]
    assert out and "Powai" in out[0].params[1]


# ---------------------------------------------------------------- 11. recording notice only when recording is on
def test_recording_notice_only_when_recording_is_enabled():
    svc, wa, t = make()
    assert "recorded" not in VoiceCall(svc, "9000000070", "+912200000000").start().speech
    svc2, _, _ = make(record_calls=True)
    assert "recorded" in VoiceCall(svc2, "9000000071", "+912200000000").start().speech


# ---------------------------------------------------------------- 12. backups
def test_backend_trouble_hands_off_honestly():
    svc, wa, t = make()
    call = VoiceCall(svc, "9000000080", "+912200000000"); call.start()
    r = call.backend_trouble()
    assert r.end_call and "technical problem" in r.speech and svc.store.latest_lead_by_phone("+919000000080").status == Status.HANDOFF


def test_call_over_the_turn_cap_goes_to_a_person():
    svc, wa, t = make(max_call_turns=2)
    call = VoiceCall(svc, "9000000081", "+912200000000"); call.start()
    call.hear("I want to buy"); call.hear("bandra")
    r = call.hear("and also")
    assert r.end_call and svc.store.latest_lead_by_phone("+919000000081").status == Status.HANDOFF


class _FakeCall:
    def __init__(self, script):
        self.script, self.lead = script, SimpleNamespace(language="en")
    def hear(self, text, emit=None):
        return self.script(text, emit)
    def backend_trouble(self):
        return SimpleNamespace(speech="technical problem", end_call=True, transfer_to="")


def _run_node(agent):
    from livekit.agents import llm
    ctx = llm.ChatContext(); ctx.add_message(role="user", content="hi")
    async def go():
        return [c async for c in agent.llm_node(ctx, [], None)]
    return asyncio.run(go())


def test_llm_node_yields_early_sentences_then_the_rest():
    from carmen import voice_agent as v
    import time
    def script(text, emit):
        emit("Got it."); time.sleep(0.05)
        return SimpleNamespace(speech="Which area?", end_call=False, transfer_to="")
    chunks = _run_node(v.CarmenAgent(_FakeCall(script)))
    assert [c.strip() for c in chunks] == ["Got it.", "Which area?"]


def test_llm_node_says_one_moment_then_gives_up_politely():
    from carmen import voice_agent as v
    import time
    agent = v.CarmenAgent(_FakeCall(lambda t, e: (time.sleep(1.0), SimpleNamespace(speech="late", end_call=False, transfer_to=""))[1]))
    agent.soft_timeout, agent.hard_timeout = 0.15, 0.5
    chunks = _run_node(agent)
    assert chunks[0].strip() == "One moment please." and chunks[-1] == "technical problem" and agent._ending


def test_llm_node_survives_a_crash_in_the_reply_step():
    from carmen import voice_agent as v
    def boom(text, emit): raise RuntimeError("db locked")
    assert _run_node(v.CarmenAgent(_FakeCall(boom))) == ["technical problem"]


def test_fallback_voices_wrap_when_configured(monkeypatch):
    from carmen import voice_agent as v
    from livekit.agents import tts as lk_tts, stt as lk_stt
    monkeypatch.setenv("LIVEKIT_URL", "wss://x.livekit.cloud"); monkeypatch.setenv("LIVEKIT_API_KEY", "k"); monkeypatch.setenv("LIVEKIT_API_SECRET", "s" * 32)
    monkeypatch.setenv("SARVAM_API_KEY", "sk"); monkeypatch.setenv("CARMEN_TTS", "sarvam"); monkeypatch.setenv("CARMEN_TTS_FALLBACK", "inference")
    assert isinstance(v.build_tts(), lk_tts.FallbackAdapter)
    monkeypatch.delenv("CARMEN_TTS_FALLBACK")
    assert not isinstance(v.build_tts(), lk_tts.FallbackAdapter)
    monkeypatch.setenv("CARMEN_STT", "sarvam"); monkeypatch.setenv("CARMEN_STT_FALLBACK", "inference")
    assert isinstance(v.build_stt(), lk_stt.FallbackAdapter)


def test_default_voice_setup_is_unchanged(monkeypatch):
    from carmen import voice_agent as v
    for k in ("CARMEN_TTS", "CARMEN_STT", "CARMEN_TTS_FALLBACK", "CARMEN_STT_FALLBACK"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("LIVEKIT_URL", "wss://x.livekit.cloud"); monkeypatch.setenv("LIVEKIT_API_KEY", "k"); monkeypatch.setenv("LIVEKIT_API_SECRET", "s" * 32)
    from livekit.agents import inference
    assert isinstance(v.build_tts(), inference.TTS) and isinstance(v.build_stt(), inference.STT)


# ---------------------------------------------------------------- 13 and 14. callbacks (off by default)
class FakeDialer:
    def __init__(self): self.calls = []
    def call(self, phone, ctx): self.calls.append((phone, ctx)); return True


def _svc_with_dialer(now, **kw):
    svc, wa, t = make(now=now, **kw)
    svc.dialer = FakeDialer()
    return svc, t


def test_callbacks_do_nothing_unless_switched_on():
    svc, t = _svc_with_dialer(mumbai(11))                       # defaults: voice disabled, callbacks off
    svc.handle_new_lead(Lead(id=None, phone="+919000000090", source="form", language="en"))
    assert svc.dialer.calls == [] and svc.store.callbacks() == []


def test_new_lead_is_called_back_when_enabled_and_inside_the_window():
    svc, t = _svc_with_dialer(mumbai(11), voice_enabled=True, callback_new_leads=True, callback_queue=True,
                              voice_window=(datetime(2026, 1, 1, 9).time(), datetime(2026, 1, 1, 18).time()))
    svc.handle_new_lead(Lead(id=None, phone="+919000000091", source="form", language="en"))
    assert len(svc.dialer.calls) == 1 and svc.dialer.calls[0][1]["reason"] == "new_lead"


def test_after_hours_lead_is_queued_then_called_in_the_next_window():
    svc, t = _svc_with_dialer(mumbai(22), voice_enabled=True, callback_new_leads=True, callback_queue=True)
    svc.handle_new_lead(Lead(id=None, phone="+919000000092", source="form", language="en"))
    assert svc.dialer.calls == [] and len(svc.store.callbacks()) == 1
    assert svc.run_callbacks() == 0                             # still night
    t["now"] = mumbai(10, day=15)
    assert svc.run_callbacks() == 1 and svc.store.callbacks()[0]["status"] == "done"


def test_opted_out_lead_is_never_called():
    svc, t = _svc_with_dialer(mumbai(11), voice_enabled=True, callback_new_leads=True, callback_queue=True)
    svc.store.add_dnc("+919000000093", "stop", t["now"])
    svc.handle_new_lead(Lead(id=None, phone="+919000000093", source="form", language="en"))
    assert svc.dialer.calls == []


def test_missed_call_is_queued_when_the_queue_is_on():
    svc, t = _svc_with_dialer(mumbai(22), voice_enabled=True, callback_queue=True)
    call = VoiceCall(svc, "9000000094", "+912200000000"); call.start(); call.end("hangup")    # rang, said nothing
    assert [c["reason"] for c in svc.store.callbacks()] == ["missed_call"]


def test_outbound_opening_discloses_ai_and_offers_stop():
    svc, t = _svc_with_dialer(mumbai(11), voice_enabled=True, callback_new_leads=True)
    lead = svc.handle_new_lead(Lead(id=None, phone="+919000000095", name="Neha Rao", source="form", language="en", listing_ref="BND-1"))
    call = VoiceCall(svc, "", "")
    g = call.start_outbound(lead.id)
    assert "virtual assistant" in g.speech and "say stop" in g.speech and "Neha" in g.speech and "BND-1" in g.speech
    assert svc.store.calls()[0]["direction"] == "out"


# ---------------------------------------------------------------- 6. caller-script regression suite (offline)
def test_hinglish_caller_scripts_all_pass():
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("voice_eval", Path(__file__).resolve().parent.parent / "scripts" / "voice_eval.py")
    ev = importlib.util.module_from_spec(spec); spec.loader.exec_module(ev)
    scripts = json.loads(ev.SCRIPTS.read_text())
    assert len(scripts) >= 20
    failures = []
    for i, sc in enumerate(scripts):
        bad = ev.check(sc, ev.run_script(sc, None, i))
        if bad:
            failures.append((sc["name"], bad))
    assert not failures, failures


def test_pick_caller_playground_without_test_number(monkeypatch):
    from carmen import voice_agent as v
    monkeypatch.delenv("CARMEN_TEST_CALLER", raising=False)
    caller, fresh = v.pick_caller({}, is_sip=False, outbound=False, default_cc="91")
    assert caller == "+910000000000" and fresh


def test_pick_caller_bad_test_number_falls_back(monkeypatch):
    from carmen import voice_agent as v
    monkeypatch.setenv("CARMEN_TEST_CALLER", "12345")
    assert v.pick_caller({}, is_sip=False, outbound=False, default_cc="91")[0] == "+910000000000"
    monkeypatch.setenv("CARMEN_TEST_CALLER", "+919820012345")
    assert v.pick_caller({}, is_sip=False, outbound=False, default_cc="91")[0] == "+919820012345"


def test_pick_caller_real_phone_with_hidden_number_stays_anonymous(monkeypatch):
    from carmen import voice_agent as v
    monkeypatch.setenv("CARMEN_TEST_CALLER", "+919820012345")
    assert v.pick_caller({}, is_sip=True, outbound=False, default_cc="91") == ("", False)
    assert v.pick_caller({"sip.phoneNumber": "+919820099999"}, is_sip=True, outbound=False, default_cc="91")[0] == "+919820099999"


def test_stand_in_number_starts_a_call(tmp_path):
    from carmen.config import Settings
    from carmen.service import Service
    from carmen.store import Store
    from carmen.brain import RuleBrain
    from carmen.channels import WhatsAppClient
    from carmen.voice_core import VoiceCall
    s = Settings.from_env()
    s.db_path = str(tmp_path / "t.db")
    svc = Service(Store(s.db_path), s, RuleBrain(), WhatsAppClient("", ""))
    call = VoiceCall(svc, "+910000000000", fresh=True)
    turn = call.start()
    assert call.phone == "+910000000000" and "can't see your number" not in turn.speech and not turn.end_call
