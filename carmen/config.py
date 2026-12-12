from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import time
from zoneinfo import ZoneInfo

DUBAI = ZoneInfo("Asia/Dubai")


def _abs_db(p: str) -> str:
    """An absolute path, so the API and the voice worker open the same file whatever their working directory."""
    return p if p == ":memory:" else os.path.abspath(os.path.expanduser(os.path.expandvars(p)))


@dataclass
class Settings:
    db_path: str = "carmen.db"
    agency_name: str = "Example Realty"
    persona: str = "Carmen"
    anthropic_api_key: str = ""
    model: str = "claude-sonnet-5-5"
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
    intake_key: str = "change-me"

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
            model=e("CARMEN_MODEL", "claude-sonnet-5-5"),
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
            intake_key=e("CARMEN_INTAKE_KEY", "change-me"),
        )
