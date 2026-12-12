"""Replay scripted caller conversations through Carmen's voice logic and check the outcome.

Offline by default (the rule-based brain, no network, no cost):
    python scripts/voice_eval.py
With a real model as the brain and a second model as judge (needs ANTHROPIC_API_KEY, costs a few cents):
    python scripts/voice_eval.py --llm
Run this before every change to a prompt, a model or a voice setting.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from carmen.config import Settings  # noqa: E402
from carmen.service import Service  # noqa: E402
from carmen.store import Store  # noqa: E402
from carmen.voice_core import VoiceCall  # noqa: E402

SCRIPTS = ROOT / "tests" / "voice_scripts.json"


def _service(brain=None) -> Service:
    now = datetime(2026, 12, 14, 11, 0, tzinfo=timezone(timedelta(hours=5, minutes=30)))     # Monday, inside calling hours
    s = Settings(timezone="Asia/Kolkata", default_cc="91", currency="INR", rent_period="monthly", agency_name="Test Realty", ask_name=False,
                 brokers="Owner:+919800000009")
    return Service(Store(), s, brain=brain, clock=lambda: now)


def run_script(sc: dict, brain=None, n: int = 0) -> dict:
    svc = _service(brain)
    call = VoiceCall(svc, f"90000{n:05d}", "+912200000000")
    call.start()
    said = []
    for line in sc["turns"]:
        said.append((line, call.hear(line).speech))
    lead = svc.store.get_lead(call.lead.id)
    q = lead.qualification.model_dump() if hasattr(lead.qualification, "model_dump") else dict(lead.qualification)
    return {"status": lead.status.value, "intent": lead.intent.value, "q": q, "said": said}


def check(sc: dict, got: dict) -> list[str]:
    exp, bad = sc["expect"], []
    if "status" in exp and got["status"] != exp["status"]:
        bad.append(f"status {got['status']} != {exp['status']}")
    if "not_status" in exp and got["status"] == exp["not_status"]:
        bad.append(f"status must not be {exp['not_status']}")
    if "intent" in exp and got["intent"] != exp["intent"]:
        bad.append(f"intent {got['intent']} != {exp['intent']}")
    for k, v in exp.get("has", {}).items():
        if str(got["q"].get(k)) != str(v):
            bad.append(f"{k}: {got['q'].get(k)!r} != {v!r}")
    return bad


def judge(sc: dict, got: dict) -> str:
    """Optional: a second model reads the transcript and scores it. Returns a short verdict line."""
    import anthropic
    transcript = "\n".join(f"Caller: {a}\nCarmen: {b}" for a, b in got["said"])
    r = anthropic.Anthropic().messages.create(
        model="claude-haiku-5-5", max_tokens=200,
        messages=[{"role": "user", "content": "You grade a phone assistant for a Mumbai property agency. Score 1-5 each: understood the caller, "
                   "natural spoken Hinglish/English, never promised anything it cannot do, short enough to say aloud. Reply as one line: "
                   f"'U=. N=. P=. S=. note'.\n\n{transcript}"}])
    return r.content[0].text.strip().splitlines()[0]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm", action="store_true", help="use the real model as brain and a judge (costs money)")
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args()
    scripts = json.loads(SCRIPTS.read_text())
    brain = None
    if a.llm:
        from carmen.brain import make_brain
        cfg = Settings.from_env() if hasattr(Settings, "from_env") else Settings()
        brain = make_brain(cfg.anthropic_api_key, cfg.model)
    failed = 0
    for i, sc in enumerate(scripts):
        got = run_script(sc, brain, i)
        bad = check(sc, got)
        failed += bool(bad)
        print(("FAIL " if bad else "ok   ") + sc["name"] + ("  -> " + "; ".join(bad) if bad else ""))
        if a.verbose or (bad and not a.llm):
            for x, y in got["said"]:
                print(f"       caller: {x}\n       carmen: {y}")
        if a.llm:
            print("       judge:", judge(sc, got))
    print(f"\n{len(scripts) - failed}/{len(scripts)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
