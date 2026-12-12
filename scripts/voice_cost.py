#!/usr/bin/env python3
"""Cost per call-minute for the LiveKit stack vs a flat per-minute platform.

No prices are built in: they change, and they were not verifiable from the build environment.
Fill in current numbers from each vendor's pricing page. All prices in the same currency.

Example (ILLUSTRATIVE numbers, not real prices):
  python scripts/voice_cost.py --livekit-min 0.01 --sip-min 0.004 --stt-min 0.0077 \
      --tts-1k-chars 0.03 --llm-in-1m 1.0 --llm-out-1m 5.0 --compare-per-min 0.125
"""
import argparse

p = argparse.ArgumentParser()
p.add_argument("--livekit-min", type=float, default=0, help="LiveKit agent/session price per minute (0 if self-hosted)")
p.add_argument("--sip-min", type=float, default=0, help="LiveKit SIP + carrier price per minute")
p.add_argument("--stt-min", type=float, required=True, help="STT price per audio minute")
p.add_argument("--tts-1k-chars", type=float, required=True, help="TTS price per 1,000 characters")
p.add_argument("--llm-in-1m", type=float, default=0, help="LLM price per 1M input tokens (0 if rules-only)")
p.add_argument("--llm-out-1m", type=float, default=0, help="LLM price per 1M output tokens")
p.add_argument("--chars-per-min", type=float, default=450, help="agent speech per call minute; about 40%% talk time")
p.add_argument("--llm-in-tokens-per-min", type=float, default=1200)
p.add_argument("--llm-out-tokens-per-min", type=float, default=120)
p.add_argument("--compare-per-min", type=float, help="all-in per-minute price of the platform to compare with")
p.add_argument("--minutes-per-call", type=float, default=3)
a = p.parse_args()

tts = a.tts_1k_chars * a.chars_per_min / 1000
llm = (a.llm_in_1m * a.llm_in_tokens_per_min + a.llm_out_1m * a.llm_out_tokens_per_min) / 1e6
total = a.livekit_min + a.sip_min + a.stt_min + tts + llm
print(f"per minute: platform {a.livekit_min:.4f} + sip {a.sip_min:.4f} + stt {a.stt_min:.4f} + tts {tts:.4f} + llm {llm:.4f} = {total:.4f}")
print(f"per {a.minutes_per_call:g}-minute call: {total * a.minutes_per_call:.3f}")
if a.compare_per_min:
    d = a.compare_per_min - total
    print(f"vs {a.compare_per_min:.4f}/min platform: {'saves' if d > 0 else 'costs more by'} {abs(d):.4f}/min ({100 * abs(d) / a.compare_per_min:.0f}%)")
