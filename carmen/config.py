from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import time
from zoneinfo import ZoneInfo

DUBAI = ZoneInfo("Asia/Dubai")


def _abs_db(p: str) -> str:
    """An absolute path, so the API and the voice worker open the same file whatever their working directory."""
    return p if p == ":memory:" else os.path.abspath(os.path.expanduser(os.path.expandvars(p)))


def _flag(v: str) -> bool:
    return v.strip().lower() in ("1", "true", "yes", "on")


@dataclass
class Settings:
    db_path: str = "carmen.db"
    agency_name: str = "Example Realty"
    persona: str = "Carmen"
    anthropic_api_key: str = ""
    model: str = "claude-haiku-5-5"
    whatsapp_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_app_secret: str = ""
    whatsapp_verify_token: str = "change-me"
    first_touch_template: str = "lead_first_touch"
    nudge_template: str = "lead_nudge"
    timezone: str = "Asia/Dubai"   # IANA zone for quiet hours, windows, slots
    default_cc: str = "971"        # country code assumed for numbers written locally
    currency: str = "AED"          # shown in questions to the customer
    rent_period: str = "yearly"    # UAE rents are quoted yearly; India monthly
    confirm_template: str = "viewing_confirmation"
    brokers: str = ""            # "Name:+9715...,Name2:+9715..." round-robin
    voice_enabled: bool = False
    crm_webhook_url: str = ""
    # Voice features that are OFF until someone decides to switch them on (some need accounts, some need a legal view).
    ask_name: bool = True              # voice: ask the caller's name early
    max_call_turns: int = 40           # a call longer than this is handed to a broker
    live_transfer: bool = False        # voice: ring the broker's phone through the SIP trunk on handoff
    call_summary: bool = False         # WhatsApp recap after a call (needs its own approved template)
    summary_template: str = "call_summary"
    record_calls: bool = False         # record audio (LiveKit egress); the greeting only mentions recording when this is on
    recording_retention_days: int = 30
    callback_new_leads: bool = False   # outbound: ring new portal/website leads within a minute (also needs voice_enabled)
    callback_queue: bool = False       # outbound: return missed and after-hours calls in the next legal window
    intake_key: str = "change-me"
    ayni_webhook: str = ""
    # Lead Resurrection (carmen/revive.py). Sending is OFF until consent for new-listing messages is settled.
    listings_file: str = ""
    revive_mode: str = "off"           # off (show matches only) | manual (owner presses Send) | auto (job sends)
    revive_template: str = "new_listing_match"
    revive_gap_days: int = 14          # at least this long between invitations to one lead
    revive_max: int = 3                # stop after this many invitations without a reply
    revive_stale_days: int = 14        # a lead that is not cold counts as quiet after this long
    revive_per_listing: int = 25       # most leads invited per listing

    # Policy knobs (defaults follow docs/03-compliance.md; verify with counsel).
    voice_window: tuple[time, time] = (time(9, 0), time(18, 0))  # Cabinet Res. 56/2024
    voice_max_per_day: int = 1
    voice_max_per_week_unanswered: int = 2
    messaging_quiet: tuple[time, time] = (time(21, 0), time(8, 0))  # house policy, not law
    max_followups: int = 5
    # Viewings: Mon=0 .. Sun=6. Dubai weekend is Sat/Sun but brokers work Saturdays.
    viewing_days: tuple[int, ...] = (0, 1, 2, 3, 4, 5)
    viewing_hours: tuple[int, int] = (10, 19)
    viewing_minutes: int = 60
    min_lead_hours: int = 3

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    @classmethod
    def from_env(cls) -> "Settings":
        e = os.environ.get
        return cls(
            db_path=_abs_db(e("CARMEN_DB", "carmen.db")),
            agency_name=e("CARMEN_AGENCY_NAME", "Example Realty"),
            persona=e("CARMEN_BRAND_PERSONA", "Carmen"),
            anthropic_api_key=e("ANTHROPIC_API_KEY", ""),
            model=e("CARMEN_MODEL", "claude-haiku-5-5"),
            whatsapp_token=e("WHATSAPP_TOKEN", ""),
            whatsapp_phone_number_id=e("WHATSAPP_PHONE_NUMBER_ID", ""),
            whatsapp_app_secret=e("WHATSAPP_APP_SECRET", ""),
            whatsapp_verify_token=e("WHATSAPP_VERIFY_TOKEN", "change-me"),
            first_touch_template=e("WHATSAPP_FIRST_TOUCH_TEMPLATE", "lead_first_touch"),
            nudge_template=e("WHATSAPP_NUDGE_TEMPLATE", "lead_nudge"),
            brokers=e("CARMEN_BROKERS", ""),
            currency=e("CARMEN_CURRENCY", "AED"),
            rent_period=e("CARMEN_RENT_PERIOD", "yearly"),
            confirm_template=e("WHATSAPP_CONFIRM_TEMPLATE", "viewing_confirmation"),
            timezone=e("CARMEN_TZ", "Asia/Dubai"),
            default_cc=e("CARMEN_DEFAULT_CC", "971"),
            voice_enabled=e("CARMEN_VOICE_ENABLED", "false").lower() == "true",
            crm_webhook_url=e("CARMEN_CRM_WEBHOOK_URL", ""),
            ask_name=_flag(e("CARMEN_ASK_NAME", "true")),
            max_call_turns=int(e("CARMEN_MAX_CALL_TURNS", "40")),
            live_transfer=_flag(e("CARMEN_LIVE_TRANSFER", "false")),
            call_summary=_flag(e("CARMEN_CALL_SUMMARY", "false")),
            summary_template=e("WHATSAPP_SUMMARY_TEMPLATE", "call_summary"),
            record_calls=_flag(e("CARMEN_RECORD_CALLS", "false")),
            recording_retention_days=int(e("CARMEN_RECORDING_RETENTION_DAYS", "30")),
            callback_new_leads=_flag(e("CARMEN_CALLBACK_NEW_LEADS", "false")),
            callback_queue=_flag(e("CARMEN_CALLBACK_QUEUE", "false")),
            intake_key=e("CARMEN_INTAKE_KEY", "change-me"),
            ayni_webhook=e("CARMEN_AYNI_WEBHOOK", "").strip(),
            listings_file=e("CARMEN_LISTINGS_FILE", ""),
            revive_mode=(e("CARMEN_REVIVE", "off").strip().lower() if e("CARMEN_REVIVE", "off").strip().lower() in ("off", "manual", "auto") else "off"),
            revive_template=e("WHATSAPP_REVIVE_TEMPLATE", "new_listing_match"),
            revive_gap_days=int(e("CARMEN_REVIVE_GAP_DAYS", "14")),
            revive_max=int(e("CARMEN_REVIVE_MAX", "3")),
            revive_stale_days=int(e("CARMEN_REVIVE_STALE_DAYS", "14")),
            revive_per_listing=int(e("CARMEN_REVIVE_PER_LISTING", "25")),
        )
