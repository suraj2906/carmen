"""Fixes from the Bandra test call on Dec 13: name, buy -> rent, unclear timeline, numbers read in Hindi, booking line."""
from datetime import datetime, timezone

from carmen.booking import speak_slot
from carmen.brain import parse_timeline
from carmen.models import Intent, Status
from carmen.voice_core import VoiceCall, extract_name, spell_numbers, voice_text

from test_voice import CALLER, make, mumbai

from zoneinfo import ZoneInfo
IST_TZ = ZoneInfo("Asia/Kolkata")


def test_filler_is_not_a_name_and_name_is_asked_once_more():
    for said in ("Still here", "yes speaking", "one minute", "I am here", "Hello, can you hear me"):
        assert extract_name(said) is None, said
    assert extract_name("Rohan Mehta") == "Rohan Mehta" and extract_name("my name is Priya") == "Priya"
    svc, wa, t = make()
    svc.s.ask_name = True
    call = VoiceCall(svc, "9000000002", "+912200000000")
    call.start()
    r = call.hear("Still here")
    assert "name" in r.speech.lower()
    r = call.hear("Rohan")
    assert svc.store.latest_lead_by_phone(CALLER).name == "Rohan" and "Rohan" in r.speech


def test_second_miss_carries_on_without_a_name():
    svc, wa, t = make()
    svc.s.ask_name = True
    call = VoiceCall(svc, "9000000002", "+912200000000")
    call.start()
    call.hear("still here")
    r = call.hear("yes yes")
    assert "name" not in r.speech.lower()
    assert svc.store.latest_lead_by_phone(CALLER).name in ("", "Test caller")


def test_switch_from_buy_to_rent_updates_the_lead():
    svc, wa, t = make()
    svc.s.ask_name = False
    call = VoiceCall(svc, "9000000002", "+912200000000")
    call.start()
    call.hear("I want to buy a flat")
    lead = svc.store.latest_lead_by_phone(CALLER)
    assert lead.intent == Intent.BUY
    call.hear("No, I'm looking to rent")
    lead = svc.store.get_lead(lead.id)
    assert lead.intent == Intent.RENT and "financing" not in lead.qualification


def test_unclear_timeline_is_not_guessed():
    assert parse_timeline("About from now") is None
    assert parse_timeline("about a month from now") == "1-3 months"
    assert parse_timeline("two weeks from now") == "immediate"
    assert parse_timeline("right now") == "immediate"


def test_english_reply_says_numbers_in_english_words():
    assert spell_numbers("10 in the morning") == "ten in the morning"
    assert spell_numbers("Rs 15,000 a month") == "fifteen thousand rupees a month"
    assert spell_numbers("at 10:30 AM on the 14th") == "at ten thirty AM on the fourteenth"
    assert voice_text("Budget 1,20,00,000", "en") == "Budget one point two crore rupees"
    assert voice_text("10 बजे", "hi") == "10 बजे"                 # a Hindi reply is left to the Hindi voice


def test_spoken_booking_line():
    now = mumbai(11)                                                   # Mon 14 Dec, 11 AM
    slot = datetime(2026, 12, 15, 6, 30, tzinfo=timezone.utc)          # Tue 15 Dec, 12 noon IST
    assert speak_slot(slot, IST_TZ, now, "en", weekday=True) == "tomorrow, Tuesday, at 12 noon"
    assert speak_slot(slot, IST_TZ, now, "en") == "tomorrow at 12 noon"
    svc, wa, t = make()
    svc.s.ask_name = False
    call = VoiceCall(svc, "9000000002", "+912200000000")
    call.start()
    call.hear("I want to buy a flat")
    call.hear("around 1.5 crore, in Bandra, moving next month, I will take a mortgage")
    call.hear("two bedroom")
    r = call.hear("option two")
    assert svc.store.latest_lead_by_phone(CALLER).status == Status.BOOKED
    assert r.speech.startswith("You're booked for ") and "Confirmed:" not in r.speech
    assert not any(ch.isdigit() for ch in r.speech)


def test_switch_keeps_the_new_rent_budget_from_the_same_sentence():
    svc, wa, t = make()
    svc.s.ask_name = False
    call = VoiceCall(svc, "9000000002", "+912200000000")
    call.start()
    call.hear("I want to buy a flat")
    call.hear("around 1.5 crore")
    call.hear("No, I'm looking to rent for 15,000")
    lead = svc.store.latest_lead_by_phone(CALLER)
    assert lead.intent == Intent.RENT and lead.qualification.get("budget_aed") == 15000
