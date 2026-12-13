"""Lead Resurrection: matching, guard rails, modes, the reply flow and the dashboard API."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from carmen.api import build_app
from carmen.channels import WhatsAppClient
from carmen.config import Settings
from carmen.models import Intent, Lead, Status
from carmen.revive import load_listings, score
from carmen.service import Service
from carmen.store import Store

IST = timezone(timedelta(hours=5, minutes=30))
CSV = """ref,title,area,bedrooms,price,deal,status
PWI-1,2 BHK Hiranandani,Powai,2,2.9 crore,sale,available
PWI-2,3 BHK lake view,Powai,3,6 crore,sale,available
BND-R,1 BHK sea view,Bandra West,1,"1,20,000",rent,available
THN-9,3 BHK,Thane,3,1.7 crore,sale,under offer
"""


def make(tmp_path, mode="off", now=None, **kw):
    f = tmp_path / "listings.csv"; f.write_text(CSV)
    t = {"now": now or datetime(2026, 12, 14, 11, 0, tzinfo=IST)}
    s = Settings(timezone="Asia/Kolkata", default_cc="91", currency="INR", rent_period="monthly", agency_name="Test Realty",
                 listings_file=str(f), revive_mode=mode, intake_key="k", **kw)
    wa = WhatsAppClient()
    return Service(Store(), s, whatsapp=wa, clock=lambda: t["now"]), wa, t


def old_lead(svc, phone, intent=Intent.BUY, status=Status.COLD, days=40, **q):
    when = svc.clock() - timedelta(days=days)
    l = Lead(id=None, phone=phone, name="Asha Rao", intent=intent, status=status, qualification=q, created_at=when, last_outbound_at=when)
    return svc.store.save_lead(l)


def test_listing_sheet_parses_prices_deals_and_status(tmp_path):
    svc, _, _ = make(tmp_path)
    ls = {l.ref: l for l in load_listings(svc.s.listings_file)}
    assert ls["PWI-1"].price == 29_000_000 and ls["PWI-1"].deal == "sale" and ls["PWI-1"].bedrooms == "2"
    assert ls["BND-R"].price == 120_000 and ls["BND-R"].deal == "rent"
    assert ls["PWI-1"].available and not ls["THN-9"].available


def test_scoring_needs_deal_area_and_fit(tmp_path):
    svc, _, _ = make(tmp_path)
    ls = {l.ref: l for l in load_listings(svc.s.listings_file)}
    buyer = Lead(None, "+919000000001", intent=Intent.BUY, qualification={"area": "Powai", "bedrooms": "2", "budget_aed": 30_000_000})
    m = score(buyer, ls["PWI-1"])
    assert m and m.score >= 90 and "within budget" in m.reasons
    assert score(buyer, ls["PWI-2"]) is None                                  # 6 crore is far over a 3 crore budget
    assert score(buyer, ls["BND-R"]) is None                                  # rental, and Bandra
    renter = Lead(None, "+919000000002", intent=Intent.RENT, qualification={"area": "Bandra", "bedrooms": "1", "budget_aed": 115_000})
    m2 = score(renter, ls["BND-R"])
    assert m2 and "4% over budget" in m2.reasons                              # "Bandra" fits "Bandra West"; slightly over is allowed
    vague = Lead(None, "+919000000003", intent=Intent.BUY, qualification={"area": "Powai"})
    assert score(vague, ls["PWI-1"]) is None                                  # area alone is not enough to message someone


def test_off_by_default_shows_matches_but_sends_nothing(tmp_path):
    svc, wa, _ = make(tmp_path)
    assert Settings().revive_mode == "off"
    old_lead(svc, "+919000000010", area="Powai", bedrooms="2", budget_aed=30_000_000)
    svc.reviver.run(); svc.reviver.run()
    assert wa.sent == []
    c = TestClient(build_app(svc.s, svc))
    d = c.get("/revive", headers={"X-Carmen-Key": "k"}).json()
    pwi = next(x for x in d["listings"] if x["ref"] == "PWI-1")
    assert d["mode"] == "off" and not d["can_send"] and len(pwi["matches"]) == 1
    assert c.post("/revive/PWI-1/send", headers={"X-Carmen-Key": "k"}).status_code == 409


def test_manual_send_invites_once_and_respects_guard_rails(tmp_path):
    svc, wa, t = make(tmp_path, mode="manual")
    fits = old_lead(svc, "+919000000020", area="Powai", bedrooms="2", budget_aed=30_000_000)
    old_lead(svc, "+919000000021", status=Status.OPTED_OUT, area="Powai", bedrooms="2", budget_aed=30_000_000)
    old_lead(svc, "+919000000022", status=Status.QUALIFYING, days=2, area="Powai", bedrooms="2", budget_aed=30_000_000)   # still talking
    old_lead(svc, "+919000000023", status=Status.BOOKED, area="Powai", bedrooms="2", budget_aed=30_000_000)
    svc.store.add_dnc("+919000000024", "manual", t["now"]); old_lead(svc, "+919000000024", area="Powai", bedrooms="2", budget_aed=30_000_000)
    c = TestClient(build_app(svc.s, svc))
    pwi = next(x for x in c.get("/revive", headers={"X-Carmen-Key": "k"}).json()["listings"] if x["ref"] == "PWI-1")
    assert [m["lead_id"] for m in pwi["matches"]] == [fits.id]
    assert {h["why"] for h in pwi["held"]} == {"opted out", "conversation still active", "viewing booked"}
    r = c.post("/revive/PWI-1/send", headers={"X-Carmen-Key": "k"}).json()
    assert r["sent"] == 1 and len(wa.sent) == 1
    msg = wa.sent[0]
    assert msg.to == "+919000000020" and msg.kind == "template" and msg.template == "new_listing_match"
    assert msg.params == ["Asha", "2 BHK Hiranandani", "Powai", "2.9 crore"] and "STOP" in msg.body
    assert svc.store.get_lead(fits.id).listing_ref == "PWI-1"
    assert c.post("/revive/PWI-1/send", headers={"X-Carmen-Key": "k"}).json()["sent"] == 0      # never the same listing twice
    svc.s.revive_gap_days = 14
    fits2 = svc.store.get_lead(fits.id); fits2.qualification["bedrooms"] = "3"; fits2.qualification["budget_aed"] = 60_000_000; svc.store.save_lead(fits2)
    assert svc.reviver.invite(next(l for l in svc.reviver.listings() if l.ref == "PWI-2"))["sent"] == 0   # too soon after the last one
    t["now"] += timedelta(days=15)
    assert svc.reviver.invite(next(l for l in svc.reviver.listings() if l.ref == "PWI-2"))["sent"] == 1


def test_stops_after_unanswered_invitations(tmp_path):
    svc, wa, t = make(tmp_path, mode="manual", revive_max=1)
    old_lead(svc, "+919000000030", area="Powai", bedrooms="2", budget_aed=30_000_000)
    l1 = next(l for l in svc.reviver.listings() if l.ref == "PWI-1")
    assert svc.reviver.invite(l1)["sent"] == 1
    t["now"] += timedelta(days=30)
    svc.s.listings_file = str(tmp_path / "l2.csv")
    (tmp_path / "l2.csv").write_text("ref,title,area,bedrooms,price\nPWI-3,2 BHK new tower,Powai,2,2.5 crore\n")
    ready, held = svc.reviver.matches(svc.reviver.listings()[0])
    assert not ready and "without a reply" in held[0][1]


def test_auto_mode_takes_first_sheet_as_baseline_then_invites_new_listings(tmp_path):
    svc, wa, t = make(tmp_path, mode="auto")
    old_lead(svc, "+919000000040", area="Powai", bedrooms="2", budget_aed=30_000_000)
    assert svc.reviver.run()["sent"] == 0 and wa.sent == []                  # existing stock is not blasted on day one
    f = tmp_path / "listings.csv"; f.write_text(CSV + "PWI-4,2 BHK garden,Powai,2,2.8 crore,sale,available\n")
    r = svc.reviver.run()
    assert r == {"new_listings": 1, "sent": 1, "deferred": 0} and "2 BHK garden" in wa.sent[0].params


def test_quiet_hours_defer_then_retry(tmp_path):
    svc, wa, t = make(tmp_path, mode="auto", now=datetime(2026, 12, 14, 22, 30, tzinfo=IST))
    old_lead(svc, "+919000000050", area="Powai", bedrooms="2", budget_aed=30_000_000)
    svc.reviver.run()
    f = tmp_path / "listings.csv"; f.write_text(CSV + "PWI-4,2 BHK garden,Powai,2,2.8 crore,sale,available\n")
    assert svc.reviver.run()["deferred"] == 1 and wa.sent == []
    t["now"] = datetime(2026, 12, 15, 9, 0, tzinfo=IST)
    assert svc.reviver.run()["sent"] == 1


def test_reply_to_invitation_reopens_the_lead_and_stop_opts_out(tmp_path):
    svc, wa, t = make(tmp_path, mode="manual")
    lead = old_lead(svc, "+919000000060", area="Powai", bedrooms="2", budget_aed=30_000_000)
    svc.reviver.invite(next(l for l in svc.reviver.listings() if l.ref == "PWI-1"))
    t["now"] += timedelta(hours=1)
    reply = svc.handle_inbound("+919000000060", "Yes I'd like to see it")
    l = svc.store.get_lead(lead.id)
    assert reply and l.status != Status.COLD and l.listing_ref == "PWI-1"
    assert svc.reviver.stats()["replied"] == 1
    other = old_lead(svc, "+919000000061", area="Powai", bedrooms="2", budget_aed=30_000_000)
    svc.reviver.invite(next(l for l in svc.reviver.listings() if l.ref == "PWI-1"))
    svc.handle_inbound("+919000000061", "STOP")
    assert svc.store.get_lead(other.id).status == Status.OPTED_OUT


def test_agents_cannot_send(tmp_path, monkeypatch):
    monkeypatch.setenv("CARMEN_ADMIN_PASSWORD", "pw"); monkeypatch.setenv("CARMEN_SESSION_SECRET", "s")
    svc, wa, t = make(tmp_path, mode="manual", brokers="Sara:+919800000001")
    app = build_app(svc.s, svc)
    svc.store.db.execute("INSERT INTO users VALUES('sara',?,'agent','Sara')", (__import__("carmen.dashboard", fromlist=["hash_pw"]).hash_pw("x"),))
    svc.store.db.commit()
    c = TestClient(app)
    assert c.post("/auth/login", json={"username": "sara", "password": "x"}).status_code == 200
    assert c.get("/revive").status_code == 200
    assert c.post("/revive/PWI-1/send").status_code == 403
