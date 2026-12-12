"""`carmen demo`: an offline end-to-end run (portal email -> WhatsApp qualification -> viewing booked)."""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone

from .channels import WhatsAppClient
from .config import Settings
from .intake import parse_portal_email
from .report import render_report, weekly_report
from .service import Service
from .store import Store

SAMPLE = """New lead from Property Finder
Name: Ahmed Al Mansoori
Mobile: 050 123 4567
Email: ahmed@example.com
Reference: MAR-12345
Message: Hi, is this 2 bedroom in Dubai Marina still available to rent?
"""


def demo() -> None:
    s = Settings(brokers="Sara:+971500000001,Omar:+971500000002", agency_name="Demo Realty")
    t = {"now": datetime(2026, 12, 14, 19, 30, tzinfo=timezone.utc)}      # 23:30 Dubai: after hours
    wa = WhatsAppClient()
    svc = Service(Store(), s, whatsapp=wa, clock=lambda: t["now"])
    lead = svc.handle_new_lead(parse_portal_email("Property Finder enquiry", SAMPLE))
    print(f"[portal] enquiry from {lead.name} ({lead.phone}) at 23:30 Dubai time")
    print(f"[carmen] {wa.sent[-1].body}\n")
    for text in ["around 140k a year, Marina, moving next month", "2 bed please", "1"]:
        t["now"] += timedelta(seconds=40)
        print(f"[lead  ] {text}")
        reply = svc.handle_inbound(lead.phone, text, wa_id=f"demo{text[:3]}")
        print(f"[carmen] {reply}\n")
    print(render_report(weekly_report(svc.store, s, t["now"]), s.agency_name))


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "demo":
        demo()
    else:
        print("usage: carmen demo   |   uvicorn carmen.api:app")


if __name__ == "__main__":
    main()
