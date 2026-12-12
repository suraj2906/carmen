import hashlib, hmac, json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from carmen.api import build_app
from carmen.booking import parse_slot_choice
from carmen.brain import extract_all, parse_budget, parse_bedrooms, parse_timeline
from carmen.channels import WhatsAppClient, parse_whatsapp_webhook, verify_signature
from carmen.compliance import Compliance, is_opt_out
from carmen.config import Settings
from carmen.followup import due_time, is_due
from carmen.intake import detect_intent, parse_form, parse_portal_email
from carmen.models import Action, AgentTurn, Intent, Lead, Status
from carmen.phone import detect_language, normalize_phone
from carmen.service import Service
from carmen.store import Store

UTC = timezone.utc
def dubai(y, m, d, h, mi=0):  # Dubai is UTC+4, no DST
    return datetime(y, m, d, h, mi, tzinfo=UTC) - timedelta(hours=4)

EMAIL = """Name: sara khan
Mobile: 050 123 4567
Email: s@example.com
Reference: MAR-12345
Message: Is the 2 bedroom for rent still available?
"""

def make(now=None, **kw):
    t = {"now": now or dubai(2026, 12, 14, 11)}
    wa = WhatsAppClient()
    s = Settings(brokers="Sara:+971500000001,Omar:+971500000002", **kw)
    return Service(Store(), s, whatsapp=wa, clock=lambda: t["now"]), wa, t


# ---------- phone / language
@pytest.mark.parametrize("raw,exp", [
    ("050 123 4567", "+971501234567"), ("+971 50 123 4567", "+971501234567"), ("00971501234567", "+971501234567"),
    ("501234567", "+971501234567"), ("+44 7700 900123", "+447700900123"), ("12345", None), ("", None), ("0101234567", None),
])
def test_normalize_phone(raw, exp):
    assert normalize_phone(raw) == exp

def test_language():
    assert detect_language("مرحبا هل الشقة متاحة") == "ar"
    assert detect_language("Is it available?") == "en"
    assert detect_language("Здравствуйте, квартира свободна?") == "ru"
    assert detect_language("क्या यह उपलब्ध है") == "hi"


# ---------- intake
def test_portal_email_parse():
    lead = parse_portal_email("Property Finder enquiry", EMAIL)
    assert lead.phone == "+971501234567" and lead.name == "Sara Khan"
    assert lead.listing_ref == "MAR-12345" and lead.intent == Intent.RENT and lead.source == "propertyfinder"

def test_portal_email_phone_fallback_and_missing():
    assert parse_portal_email("x", "please call me on 0551234567").phone == "+971551234567"
    assert parse_portal_email("x", "no number here") is None

def test_form_parse():
    l = parse_form({"Full-Name": "A B", "phone": "0501234567", "purpose": "buy", "message": "hi"})
    assert l.intent == Intent.BUY and l.source == "website"
    assert parse_form({"name": "x"}) is None

def test_intent():
    assert detect_intent("2 bed apartment for sale, mortgage") == Intent.BUY
    assert detect_intent("studio for rent yearly") == Intent.RENT
    assert detect_intent("hello") == Intent.UNKNOWN


# ---------- extraction
def test_extraction():
    assert parse_budget("budget AED 1.5M") == 1_500_000
    assert parse_budget("around 140k a year") == 140_000
    assert parse_budget("up to 2,200,000") == 2_200_000
    assert parse_budget("I have 2 kids") is None
    assert parse_bedrooms("2BR") == "2" and parse_bedrooms("studio") == "studio" and parse_bedrooms("three bedroom") == "3"
    assert parse_timeline("need it asap") == "immediate"
    e = extract_all("2 bed in JVC, 1.2m, cash, this month", Intent.BUY)
    assert e == {"budget_aed": 1_200_000, "bedrooms": "2", "area": "JVC", "timeline": "immediate", "financing": "cash"}
    assert "financing" not in extract_all("cash", Intent.RENT)

def test_opt_out_detection():
    for t in ["STOP", "please don't contact me", "not interested", "لا تتصل", "إلغاء"]:
        assert is_opt_out(t)
    assert not is_opt_out("stopover in Dubai? no, I want a 2 bed")  # 'stopover' != stop


# ---------- compliance
def test_voice_off_by_default():
    svc, _, t = make()
    lead = svc.store.save_lead(Lead(None, "+971501234567", created_at=t["now"]))
    assert svc.compliance.check_voice(lead, t["now"]).reason == "voice_disabled_pending_legal_review"

def test_voice_window_and_caps():
    svc, _, t = make(voice_enabled=True)
    lead = svc.store.save_lead(Lead(None, "+971501234567", created_at=t["now"]))
    c = svc.compliance
    assert c.check_voice(lead, dubai(2026, 12, 14, 10)).allowed
    d = c.check_voice(lead, dubai(2026, 12, 14, 18, 30))
    assert not d.allowed and d.reason == "outside_09_18_dubai" and d.retry_at.hour == 9
    assert not c.check_voice(lead, dubai(2026, 12, 14, 8, 59)).allowed
    svc.store.add_touch(lead.id, "call", dubai(2026, 12, 14, 10))
    assert c.check_voice(lead, dubai(2026, 12, 14, 15)).reason == "daily_cap"
    svc.store.add_touch(lead.id, "call", dubai(2026, 12, 15, 10))
    assert c.check_voice(lead, dubai(2026, 12, 16, 10)).reason == "weekly_unanswered_cap"

def test_voice_blocked_for_dnc():
    svc, _, t = make(voice_enabled=True)
    lead = svc.store.save_lead(Lead(None, "+971501234567", created_at=t["now"]))
    svc.store.add_dnc(lead.phone, "tdra", t["now"])
    assert svc.compliance.check_voice(lead, dubai(2026, 12, 14, 10)).reason == "opted_out"

def test_whatsapp_quiet_hours_and_window():
    svc, _, t = make()
    lead = svc.store.save_lead(Lead(None, "+971501234567", created_at=t["now"]))
    d = svc.compliance.check_whatsapp(lead, dubai(2026, 12, 14, 23))
    assert not d.allowed and d.reason == "quiet_hours" and d.retry_at.hour == 8
    ok = svc.compliance.check_whatsapp(lead, dubai(2026, 12, 14, 12))
    assert ok.allowed and ok.mode == "template"          # no inbound yet -> template required
    lead.last_inbound_at = dubai(2026, 12, 14, 11)
    assert svc.compliance.check_whatsapp(lead, dubai(2026, 12, 14, 12)).mode == "free_form"


# ---------- full flow
def test_end_to_end_rent_booking():
    svc, wa, t = make(dubai(2026, 12, 14, 23, 30))      # 23:30 Dubai: still answered instantly
    lead = svc.handle_new_lead(parse_portal_email("Property Finder enquiry", EMAIL))
    assert lead.status == Status.CONTACTED and lead.first_response_at == lead.created_at
    assert wa.sent[0].kind == "template" and wa.sent[0].params[0] == "Sara"
    svc.handle_inbound(lead.phone, "140k a year, Marina, moving next month", "w1")
    assert "bedrooms" in wa.sent[-1].body
    r = svc.handle_inbound(lead.phone, "2 bed", "w2")
    assert "1." in r and svc.store.get_lead(lead.id).status == Status.AWAITING_SLOT
    r = svc.handle_inbound(lead.phone, "2", "w3")
    l = svc.store.get_lead(lead.id)
    assert l.status == Status.BOOKED and "Confirmed" in r
    assert len(svc.store.viewings(l.assigned_agent)) == 1
    assert any(p["event"] == "viewing_booked" for p in svc.crm.pushed)
    assert any(o.to == "+971500000001" or o.to == "+971500000002" for o in wa.sent)   # broker alerted

def test_webhook_retry_is_idempotent():
    svc, wa, _ = make()
    lead = svc.handle_new_lead(parse_portal_email("PF", EMAIL))
    svc.handle_inbound(lead.phone, "Marina", "dup1")
    n = len(wa.sent)
    assert svc.handle_inbound(lead.phone, "Marina", "dup1") is None and len(wa.sent) == n

def test_duplicate_enquiries_one_conversation():
    svc, wa, _ = make()
    a = svc.handle_new_lead(parse_portal_email("PF", EMAIL))
    b = svc.handle_new_lead(parse_portal_email("Bayut", EMAIL))
    assert a.id == b.id and len(wa.sent) == 1

def test_opt_out_stops_everything():
    svc, wa, t = make()
    lead = svc.handle_new_lead(parse_portal_email("PF", EMAIL))
    svc.handle_inbound(lead.phone, "STOP", "s1")
    assert svc.store.get_lead(lead.id).status == Status.OPTED_OUT and svc.store.in_dnc(lead.phone)
    t["now"] += timedelta(days=5); n = len(wa.sent)
    assert svc.run_followups() == 0 and len(wa.sent) == n
    # a brand-new enquiry from the same number is not contacted either
    again = svc.handle_new_lead(parse_portal_email("PF", EMAIL.replace("MAR-12345", "MAR-99999")))
    assert again.status == Status.OPTED_OUT and all(o.to != lead.phone for o in wa.sent[n:])

def test_human_request_hands_off():
    svc, wa, _ = make()
    lead = svc.handle_new_lead(parse_portal_email("PF", EMAIL))
    svc.handle_inbound(lead.phone, "can I speak to a real person", "h1")
    assert svc.store.get_lead(lead.id).status == Status.HANDOFF
    n = len(wa.sent)
    assert svc.handle_inbound(lead.phone, "hello?", "h2") is None     # bot stays silent after handoff
    assert any("replied" in o.body for o in wa.sent[n:])               # but the broker is told

def test_guardrail_blocks_overpromising_reply():
    class Bad:
        def respond(self, ctx): return AgentTurn("This is a guaranteed 12% return, risk-free!", {}, Action.CONTINUE)
    svc, wa, t = make()
    svc.brain = Bad()
    lead = svc.handle_new_lead(parse_portal_email("PF", EMAIL))
    svc.handle_inbound(lead.phone, "tell me about returns", "g1")
    assert svc.store.get_lead(lead.id).status == Status.HANDOFF
    assert all("risk-free" not in o.body for o in wa.sent)
    assert any(a["event"] == "guardrail_blocked" for a in svc.store.audit_log(lead.id))

def test_two_bad_slot_replies_hand_off():
    svc, wa, _ = make()
    lead = svc.handle_new_lead(parse_portal_email("PF", EMAIL))
    svc.handle_inbound(lead.phone, "140k Marina 2 bed next month", "a1")
    assert svc.store.get_lead(lead.id).status == Status.AWAITING_SLOT
    svc.handle_inbound(lead.phone, "hmm maybe weekend", "a2")
    assert svc.store.get_lead(lead.id).status == Status.AWAITING_SLOT
    svc.handle_inbound(lead.phone, "saturday evening", "a3")
    assert svc.store.get_lead(lead.id).status == Status.HANDOFF

def test_arabic_reply():
    svc, wa, _ = make()
    lead = svc.handle_new_lead(parse_portal_email("PF", EMAIL.replace("Is the 2 bedroom for rent still available?", "مرحبا هل الشقة للإيجار متاحة؟")))
    assert lead.language == "ar"
    r = svc.handle_inbound(lead.phone, "ميزانيتي ٣٠٠ ألف", "ar1")
    assert any("؀" <= ch <= "ۿ" for ch in r)

def test_voice_note_gets_polite_reply():
    svc, wa, _ = make()
    lead = svc.handle_new_lead(parse_portal_email("PF", EMAIL))
    assert "voice notes" in svc.handle_inbound(lead.phone, "", "v1", media="audio")


# ---------- follow-ups
def test_followup_cadence_and_cold():
    svc, wa, t = make(dubai(2026, 12, 14, 10))
    lead = svc.handle_new_lead(parse_portal_email("PF", EMAIL))
    assert svc.run_followups() == 0                          # too early
    t["now"] = dubai(2026, 12, 14, 13, 5); assert svc.run_followups() == 1      # +3h
    assert svc.run_followups() == 0                          # not twice
    t["now"] = dubai(2026, 12, 15, 10, 1); assert svc.run_followups() == 1      # day 1
    t["now"] = dubai(2026, 12, 17, 10, 1); assert svc.run_followups() == 1      # day 3
    t["now"] = dubai(2026, 12, 21, 11, 1); assert svc.run_followups() == 1      # day 7
    t["now"] = dubai(2026, 12, 28, 11, 1); assert svc.run_followups() == 1      # day 14
    assert svc.store.get_lead(lead.id).status == Status.COLD
    t["now"] = dubai(2027, 1, 20, 11); assert svc.run_followups() == 0

def test_followup_respects_quiet_hours_and_replies():
    svc, wa, t = make(dubai(2026, 12, 14, 19))              # lead at 19:00 -> +3h = 22:00 quiet
    lead = svc.handle_new_lead(parse_portal_email("PF", EMAIL))
    t["now"] = dubai(2026, 12, 14, 22, 30)
    assert svc.run_followups() == 0
    t["now"] = dubai(2026, 12, 15, 8, 30)
    assert svc.run_followups() == 1                          # sent when quiet hours end
    # live conversation: no nudge
    svc.handle_inbound(lead.phone, "Marina", "f1")
    t["now"] = dubai(2026, 12, 15, 10, 30)
    assert svc.run_followups() == 0                          # 2h after the chat: still live
    t["now"] = dubai(2026, 12, 15, 12, 31)
    assert svc.run_followups() == 1                          # 4h of silence: nudge is fine


# ---------- WhatsApp webhook + API
def test_signature():
    body = b'{"a":1}'
    sig = "sha256=" + hmac.new(b"sec", body, hashlib.sha256).hexdigest()
    assert verify_signature("sec", body, sig)
    assert not verify_signature("sec", body, "sha256=00") and not verify_signature("sec", body, None) and not verify_signature("", body, sig)

def wa_payload(text, mid="m1", frm="971501234567"):
    return {"entry": [{"changes": [{"value": {"contacts": [{"wa_id": frm, "profile": {"name": "Sara"}}],
            "messages": [{"from": frm, "id": mid, "type": "text", "text": {"body": text}}]}}]}]}

def test_parse_webhook_ignores_statuses():
    assert parse_whatsapp_webhook({"entry": [{"changes": [{"value": {"statuses": [{"id": "x"}]}}]}]}) == []
    assert parse_whatsapp_webhook(wa_payload("hi"))[0]["from"] == "+971501234567"

def test_api_flow():
    s = Settings(intake_key="k", whatsapp_app_secret="sec", whatsapp_verify_token="vt", brokers="Sara:+971500000001")
    svc = Service(Store(), s, whatsapp=WhatsAppClient())
    c = TestClient(build_app(s, svc))
    assert c.post("/intake/email", json={"subject": "PF", "body": EMAIL}).status_code == 401
    r = c.post("/intake/email", headers={"X-Carmen-Key": "k"}, json={"subject": "Property Finder", "body": EMAIL})
    assert r.status_code == 200 and r.json()["source"] == "propertyfinder"
    assert c.post("/intake/email", headers={"X-Carmen-Key": "k"}, json={"subject": "x", "body": "nothing"}).status_code == 422
    assert c.get("/webhooks/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "vt", "hub.challenge": "42"}).text == "42"
    assert c.get("/webhooks/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "no", "hub.challenge": "42"}).status_code == 403
    raw = json.dumps(wa_payload("140k Marina")).encode()
    bad = c.post("/webhooks/whatsapp", content=raw, headers={"X-Hub-Signature-256": "sha256=bad"})
    assert bad.status_code == 401
    sig = "sha256=" + hmac.new(b"sec", raw, hashlib.sha256).hexdigest()
    ok = c.post("/webhooks/whatsapp", content=raw, headers={"X-Hub-Signature-256": sig})
    assert ok.json() == {"handled": 1}
    lid = c.get("/leads", headers={"X-Carmen-Key": "k"}).json()[0]["id"]
    tr = c.get(f"/leads/{lid}/transcript", headers={"X-Carmen-Key": "k"}).json()
    assert len(tr["messages"]) >= 3 and tr["audit"]
    assert "enquiries" in c.get("/report/weekly?text=true", headers={"X-Carmen-Key": "k"}).text

def test_slot_choice_parser():
    slots = [dubai(2026, 12, 15, 10), dubai(2026, 12, 15, 12), dubai(2026, 12, 16, 10)]
    assert parse_slot_choice("2", slots) == slots[1]
    assert parse_slot_choice("option 3", slots) == slots[2]
    assert parse_slot_choice("12pm works", slots) == slots[1]
    assert parse_slot_choice("10am", slots) is None          # ambiguous (two days)
    assert parse_slot_choice("9", slots) is None


# ---------- Claude brain (fake client: no network)
class _Blk:
    def __init__(self, t): self.type, self.text = "text", t
class _Resp:
    def __init__(self, t): self.content = [_Blk(t)]
class _FakeMsgs:
    def __init__(self, out): self.out = out
    def create(self, **kw):
        if isinstance(self.out, Exception): raise self.out
        return _Resp(self.out)

def _claude(out):
    from carmen.brain import ClaudeBrain
    b = ClaudeBrain("sk-fake", "claude-sonnet-5-5")
    b.client = type("C", (), {"messages": _FakeMsgs(out)})()
    return b

def test_claude_brain_parses_and_cleans():
    b = _claude('Sure! {"reply":"Which area?","updates":{"budget_aed":"x","bedrooms":2,"timeline":"soon","hack":1,"financing":"cash"},"action":"continue","intent":"buy"}')
    svc, wa, _ = make(); svc.brain = b
    lead = svc.handle_new_lead(Lead(None, "+971501234567", name="A", intent=Intent.UNKNOWN))
    svc.handle_inbound(lead.phone, "I want to buy", "c1")
    q = svc.store.get_lead(lead.id).qualification
    assert q == {"bedrooms": "2", "financing": "cash"} and svc.store.get_lead(lead.id).intent == Intent.BUY
    assert wa.sent[-1].body == "Which area?"

def test_claude_brain_falls_back_on_error_and_garbage():
    for out in (RuntimeError("api down"), "not json at all"):
        svc, wa, _ = make(); svc.brain = _claude(out)
        lead = svc.handle_new_lead(parse_portal_email("PF", EMAIL))
        r = svc.handle_inbound(lead.phone, "140k Marina", "c2")
        assert "bedrooms" in r          # rule brain answered
