#!/usr/bin/env bash
# Runs the API (foreground) and the LiveKit voice worker (restarted if it crashes) in one container.
# Why one container: both processes share one SQLite file (leads, opt-outs, bookings), and a
# persistent disk can be mounted on only one service.
set -u

if [ -n "${LIVEKIT_URL:-}" ] && [ -n "${LIVEKIT_API_KEY:-}" ] && [ -n "${LIVEKIT_API_SECRET:-}" ]; then
  # model files for the turn detector and noise filter; harmless to fail (Carmen falls back to silence timing)
  python -m carmen.voice_agent download-files || echo "download-files failed: using fallbacks" >&2
  (
    while true; do
      python -m carmen.voice_agent start
      echo "voice worker exited with $?, restarting in 10s" >&2
      sleep 10
    done
  ) &
else
  echo "LIVEKIT_* not set: voice worker not started (API only)" >&2
fi

# If the API dies the container exits and Render restarts it (the voice loop dies with it).
exec uvicorn carmen.api:app --host 0.0.0.0 --port "${PORT:-8000}"
