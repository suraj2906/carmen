import os

from fastapi.testclient import TestClient

from carmen.api import build_app
from carmen.channels import WhatsAppClient
from carmen.config import Settings
from carmen.service import Service
from carmen.store import Store
from tests.test_all import EMAIL


def make(monkeypatch):
    monkeypatch.setenv("CARMEN_ADMIN_USER", "boss")
    monkeypatch.setenv("CARMEN_ADMIN_PASSWORD", "s3cret-pass")
    s = Settings(intake_key="k", brokers="Sara:+971500000001,Omar:+971500000002")
    svc = Service(Store(), s, whatsapp=WhatsAppClient())
    c = TestClient(build_app(s, svc))
    c.post("/intake/email", headers={"X-Carmen-Key": "k"}, json={"subject": "Property Finder", "body": EMAIL})
    return c, svc


def test_login_and_cookie(monkeypatch):
    c, _ = make(monkeypatch)
    assert c.get("/leads").status_code == 401 and c.get("/me").status_code == 401
    assert c.post("/auth/login", json={"username": "boss", "password": "nope"}).status_code == 401
    assert c.post("/auth/login", json={"username": "boss", "password": "s3cret-pass"}).status_code == 200
    me = c.get("/me").json()
    assert me["role"] == "owner" and me["agency"]
    assert c.get("/leads").status_code == 200
    c.post("/auth/logout")
    assert c.get("/me").status_code == 401


def test_tampered_cookie_rejected(monkeypatch):
    c, _ = make(monkeypatch)
    c.cookies.set("carmen_session", "eyJ1IjoieCJ9.deadbeef")
    assert c.get("/me").status_code == 401


def test_dashboard_reads(monkeypatch):
    c, svc = make(monkeypatch)
    h = {"X-Carmen-Key": "k"}
    rows = c.get("/leads", headers=h).json()
    assert rows and {"first_reply_seconds", "last_activity", "listing", "missing"} <= rows[0].keys()
    lid = rows[0]["id"]
    assert c.get("/leads", params={"status": "booked"}, headers=h).json() == []
    assert c.get("/leads", params={"q": rows[0]["phone"][-6:]}, headers=h).json()
    assert c.get("/leads/counts", headers=h).json()["all"] == len(rows)
    d = c.get(f"/leads/{lid}", headers=h).json()
    assert d["brief"]["summary"] and "audit" in d and "viewings" in d
    assert all("channel" in m for m in c.get(f"/leads/{lid}/transcript", headers=h).json()["messages"])
    st = c.get("/stats?range=30d", headers=h).json()
    assert st["new_leads"] >= 1 and "buyer_quality" in st and "waiting_on_you" in st and len(st["per_day"]) == 30
    assert c.get("/viewings", headers=h).json() == []
    assert c.get("/leads/9999", headers=h).status_code == 404


def test_agent_sees_only_own(monkeypatch):
    c, svc = make(monkeypatch)
    from carmen.dashboard import hash_pw
    svc.store.db.execute("INSERT INTO users VALUES('omar',?,?,?)", (hash_pw("pw"), "agent", "NoSuchAgent"))
    svc.store.db.commit()
    assert c.post("/auth/login", json={"username": "omar", "password": "pw"}).status_code == 200
    assert c.get("/leads").json() == []
    lid = svc.store.all_leads()[0].id
    assert c.get(f"/leads/{lid}").status_code == 404


def test_app_served(monkeypatch):
    c, _ = make(monkeypatch)
    assert "Carmen" in c.get("/app").text
    assert c.get("/app/static/app.js").status_code == 200


def test_landing_is_public(monkeypatch):
    c, _ = make(monkeypatch)
    r = c.get("/", follow_redirects=False)
    assert r.status_code == 200 and "AI lead responder" in r.text and 'href="/app"' in r.text


def test_readable_handoff_reason_and_test_caller_name(monkeypatch):
    c, svc = make(monkeypatch)
    h = {"X-Carmen-Key": "k"}
    lid = c.get("/leads", headers=h).json()[0]["id"]
    lead = svc.store.get_lead(lid)
    svc._handoff(lead, "customer_wants_other_time", "")
    d = c.get(f"/leads/{lid}", headers=h).json()
    assert d["brief"]["handoff_reason"] == "The lead wants a viewing time that was not on offer." and d["handoff_code"] == "customer_wants_other_time"
    from carmen.models import Lead
    t = svc.store.save_lead(Lead(id=None, phone="+910000000000", source="voice"))
    assert next(r for r in c.get("/leads", headers=h).json() if r["id"] == t.id)["name"] == "Test caller"


def test_ui_has_no_emoji():
    import re, pathlib
    rx = re.compile("[\U0001F000-\U0001FAFF←-⇿⌀-⏿■-➿⬀-⯿️]")
    for f in pathlib.Path("carmen/web").glob("*"):
        assert not rx.search(f.read_text(encoding="utf-8")), f
