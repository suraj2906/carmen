"""UAE phone normalisation and language detection."""
from __future__ import annotations

import re

_DIGITS = re.compile(r"\D+")


_NAT_LEN = {"971": 9, "91": 10}
_NAT_FIRST = {"971": "2345679", "91": "6789"}
_MOBILE_FIRST = {"971": "5", "91": "6789"}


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
    n_len, first, mobile = _NAT_LEN.get(default_cc), _NAT_FIRST.get(default_cc, ""), _MOBILE_FIRST.get(default_cc, "")
    if plus:
        pass
    elif n_len and d.startswith("0") and len(d) == n_len + 1:   # 0501234567 / 09820012345
        d = default_cc + d[1:]
    elif n_len and len(d) == n_len and d[0] in mobile:          # 501234567 / 9820012345
        d = default_cc + d
    elif d.startswith(default_cc):
        pass
    else:
        return None  # ambiguous, don't guess
    if d.startswith(default_cc) and n_len:
        national = d[len(default_cc):]
        if not (len(national) == n_len and national[0] in first):
            return None
    elif not (8 <= len(d) <= 15):
        return None
    return "+" + d


def is_stand_in(e164: str) -> bool:
    """The fake all-zero number a playground test call uses when it has no caller ID."""
    return bool(re.fullmatch(r"\+\d{1,3}0{10}", e164 or ""))


def is_uae_mobile(e164: str) -> bool:
    return bool(re.fullmatch(r"\+9715\d{8}", e164 or ""))


_HINGLISH = frozenset("""hai hain nahi nahin chahiye chahie mujhe mereko mera meri mere aap aapka aapki aapko kitna kitne kitni kya kaun kahan
kaise bhai haan theek thik accha acha abhi kal parso karna karo karni dekhna dikhao dikha batao bataiye bataye lena lene lunga lungi rehna
chahta chahti chahte hoon hun toh bhi aur lekin kyunki ghar jaldi agle pichle mahine saal""".split())


def _hinglish_hits(text: str) -> int:
    """How many distinct common Hindi words appear in Roman letters (Hinglish)."""
    return len({w for w in re.findall(r"[a-z]+", text.lower()) if w in _HINGLISH})


def detect_language(text: str) -> str:
    """Script-level detection: ar, ru, hi (Devanagari, or Hinglish in Roman letters), ur (Arabic script + Urdu letters), else en."""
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
    if counts["hi"] and counts["hi"] >= counts["lat"] * 0.3:          # Devanagari mixed with English words is still Hindi
        return "hi"
    if counts[top] == 0 or top == "lat":
        return "hi" if _hinglish_hits(text) >= 2 else "en"
    if top == "ar" and urdu_hits >= 2:
        return "ur"
    return top
