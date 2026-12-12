"""A small listings sheet the brain can answer from ("Is it available?", "What's the carpet area?").

CSV with a header row. Recognised columns (any subset): ref, title, area, bedrooms, price, carpet_sqft, status, notes.
Set CARMEN_LISTINGS_FILE to its path. The sheet is read into the prompt, so keep it to a few hundred lines.
Carmen may only state what is in it; anything else goes to an agent.
"""
from __future__ import annotations

import csv
import os
from pathlib import Path

_cache: dict[str, tuple[float, str]] = {}
MAX_CHARS = 8000


def listings_block(path: str | None = None) -> str:
    path = path if path is not None else os.environ.get("CARMEN_LISTINGS_FILE", "")
    if not path:
        return ""
    p = Path(path).expanduser()
    try:
        mtime = p.stat().st_mtime
    except OSError:
        return ""
    hit = _cache.get(str(p))
    if hit and hit[0] == mtime:
        return hit[1]
    lines: list[str] = []
    with p.open(newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
            if not any(row.values()):
                continue
            ref = row.get("ref") or row.get("id") or row.get("title", "")
            rest = "; ".join(f"{k.replace('_', ' ')} {v}" for k, v in row.items() if v and k not in ("ref", "id"))
            lines.append(f"- {ref}: {rest}")
    text = ""
    if lines:
        text = ("- LISTINGS (the only facts you may state about properties; if a detail is not here, say an agent will confirm it):\n"
                + "\n".join(lines))[:MAX_CHARS]
    _cache[str(p)] = (mtime, text)
    return text
