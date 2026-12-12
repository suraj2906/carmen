"""Weekly owner report: the page that makes the owner keep paying (cf. 'calls you would have missed')."""
from __future__ import annotations

from datetime import datetime, timedelta
from statistics import median

from .brain import missing_fields
from .config import DUBAI, Settings
from .models import Status
from .store import Store


def weekly_report(store: Store, settings: Settings, now: datetime) -> dict:
    since = now - timedelta(days=7)
    leads = [l for l in store.all_leads() if l.created_at and l.created_at >= since]
    resp = [(l.first_response_at - l.created_at).total_seconds() for l in leads if l.first_response_at and l.created_at]
    start, end = settings.voice_window            # reuse office-hours definition
    after_hours = [l for l in leads if not (start <= l.created_at.astimezone(DUBAI).time() < end)]
    qualified = [l for l in leads if not missing_fields(l) and l.intent.value != "unknown"]
    by = lambda st: sum(1 for l in leads if l.status == st)
    return {
        "period_days": 7,
        "leads": len(leads),
        "median_first_response_seconds": round(median(resp)) if resp else None,
        "answered_within_60s_pct": round(100 * sum(1 for r in resp if r <= 60) / len(resp)) if resp else None,
        "after_hours_leads": len(after_hours),
        "qualified": len(qualified),
        "viewings_booked": by(Status.BOOKED),
        "handed_to_broker": by(Status.HANDOFF),
        "gone_cold": by(Status.COLD),
        "opted_out": by(Status.OPTED_OUT),
    }


def render_report(r: dict, agency: str) -> str:
    med = f"{r['median_first_response_seconds']}s" if r["median_first_response_seconds"] is not None else "n/a"
    return (
        f"{agency}: your week with Carmen\n"
        f"- {r['leads']} enquiries, median first reply {med} ({r['answered_within_60s_pct']}% under 60s)\n"
        f"- {r['after_hours_leads']} arrived outside 9am-6pm: leads that usually wait until morning\n"
        f"- {r['qualified']} fully qualified, {r['viewings_booked']} viewings booked, {r['handed_to_broker']} handed to a broker\n"
        f"- {r['gone_cold']} went cold after full follow-up, {r['opted_out']} opted out"
    )
