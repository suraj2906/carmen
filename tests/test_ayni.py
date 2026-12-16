"""Carmen keeps Ayni posted with signed notes, and stays quiet when the link isn't set up."""
import hashlib
import hmac
import json
import threading

import httpx

from carmen import ayni
from carmen.config import Settings
from carmen.intake import parse_portal_email

from test_all import EMAIL, make


def _capture(monkeypatch):
    sent, lock = [], threading.Lock()

    def fake_post(url, content=None, headers=None, timeout=None):
        with lock:
            sent.append((url, content, headers))
        return httpx.Response(200, request=httpx.Request("POST", url))

    monkeypatch.setattr(ayni.httpx, "post", fake_post)
    threads = []
    real = ayni.notify

    def tracked(*a, **k):
        t = real(*a, **k)
        if t:
            threads.append(t)
        return t

    monkeypatch.setattr(ayni, "notify", tracked)
    return sent, threads


def _events(sent, threads):
    for t in threads:
        t.join(5)
    return [json.loads(b)["event"] for _, b, _ in sent]


def test_off_without_webhook_or_with_default_key():
    assert not ayni.enabled(Settings())
    assert not ayni.enabled(Settings(ayni_webhook="https://a.example/webhooks/carmen/t"))
    assert ayni.enabled(Settings(ayni_webhook="https://a.example/webhooks/carmen/t", intake_key="k3y"))


def test_new_lead_and_booking_are_signed_and_sent(monkeypatch):
    sent, threads = _capture(monkeypatch)
    svc, wa, t = make(ayni_webhook="https://ayni.example/webhooks/carmen/tok", intake_key="k3y")
    lead = svc.handle_new_lead(parse_portal_email("Property Finder enquiry", EMAIL))
    svc.handle_inbound(lead.phone, "140k a year, Marina, moving next month", "w1")
    svc.handle_inbound(lead.phone, "2 bed", "w2")
    svc.handle_inbound(lead.phone, "2", "w3")
    events = _events(sent, threads)
    assert events[0] == "lead.new" and "lead.booked" in events
    url, body, headers = sent[0]
    assert url == "https://ayni.example/webhooks/carmen/tok"
    assert headers["X-Ayni-Signature"] == "sha256=" + hmac.new(b"k3y", body, hashlib.sha256).hexdigest()
    first = json.loads(body)
    assert first["lead"]["phone"] == lead.phone and first["lead"]["name"] and first["id"]
    booked = next(json.loads(b) for _, b, _ in sent if json.loads(b)["event"] == "lead.booked")
    assert booked["when"] and booked["start"]


def test_nothing_sent_when_off(monkeypatch):
    sent, threads = _capture(monkeypatch)
    svc, wa, t = make()
    svc.handle_new_lead(parse_portal_email("Property Finder enquiry", EMAIL))
    assert _events(sent, threads) == []


def test_handoff_carries_reason(monkeypatch):
    sent, threads = _capture(monkeypatch)
    svc, wa, t = make(ayni_webhook="https://ayni.example/w", intake_key="k3y")
    lead = svc.handle_new_lead(parse_portal_email("Property Finder enquiry", EMAIL))
    svc._handoff(lead, "wants to negotiate")
    _events(sent, threads)
    h = next(json.loads(b) for _, b, _ in sent if json.loads(b)["event"] == "lead.handoff")
    assert h["reason"] == "wants to negotiate"


def test_call_end_tells_ayni(monkeypatch):
    import test_voice
    from carmen.voice_core import VoiceCall
    sent, threads = _capture(monkeypatch)
    svc, wa, t = test_voice.make(ayni_webhook="https://ayni.example/w", intake_key="k3y")
    call = VoiceCall(svc, "+919876543210")
    call.start(); call.hear("I want to rent"); call.end()
    _events(sent, threads)
    ended = next(json.loads(b) for _, b, _ in sent if json.loads(b)["event"] == "call.ended")
    assert ended["reason"] == "hangup" and "They hung up after 1 turn" in ended["summary"]
