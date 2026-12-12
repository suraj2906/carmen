"""UAE phone normalisation and language detection."""
from __future__ import annotations

import re

_DIGITS = re.compile(r"\D+")


def normalize_phone(raw: str, default_cc: str = "971") -> str | None:
    """Return E.164 (+<cc><number>) or None if it cannot be a valid number.

    Handles 00971…, +971…, 05x… (UAE local) and 5x… (9 digits). Other country
    codes pass through if they have 8-15 digits (international buyers are common).
    """
    if not raw:
        return None
    s = raw.strip()
    plus = s.startswith("+")
    d = _DIGITS.sub("", s)
    if not d:
        return None
    if d.startswith("00"):
        d, plus = d[2:], True
    if plus:
        pass
    elif d.startswith("0") and len(d) == 10:      # 0501234567
        d = default_cc + d[1:]
    elif len(d) == 9 and d.startswith("5"):       # 501234567
        d = default_cc + d
    elif d.startswith(default_cc):
        pass
    else:
        return None  # ambiguous, don't guess
    if d.startswith(default_cc):
        national = d[len(default_cc):]
        if not (len(national) == 9 and national[0] in "2345679"):
            return None
    elif not (8 <= len(d) <= 15):
        return None
    return "+" + d


def is_uae_mobile(e164: str) -> bool:
    return bool(re.fullmatch(r"\+9715\d{8}", e164 or ""))


def detect_language(text: str) -> str:
    """Script-level detection: ar, ru, hi (Devanagari), ur (Arabic script + Urdu letters), else en."""
    if not text:
        return "en"
    counts = {"ar": 0, "ru": 0, "hi": 0, "lat": 0}
    urdu_only = set("ٹڈڑںھےۓپچڑگکی")
    urdu_hits = 0
    for ch in text:
        o = ord(ch)
        if 0x0600 <= o <= 0x06FF or 0x0750 <= o <= 0x077F:
            counts["ar"] += 1
            if ch in urdu_only:
                urdu_hits += 1
        elif 0x0400 <= o <= 0x04FF:
            counts["ru"] += 1
        elif 0x0900 <= o <= 0x097F:
            counts["hi"] += 1
        elif ch.isalpha():
            counts["lat"] += 1
    top = max(counts, key=counts.get)
    if counts[top] == 0 or top == "lat":
        return "en"
    if top == "ar" and urdu_hits >= 2:
        return "ur"
    return top
