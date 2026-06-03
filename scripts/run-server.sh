#!/usr/bin/env bash
cd "$(dirname "$0")/.."
export DASHBOARD_PORT="${DASHBOARD_PORT:-8765}"
export PYTHONPATH="${PYTHONPATH:+$PYTHONPATH:}$(cd "$(dirname "$0")/.." && pwd)/src"
exec python3 -m uvicorn dashboard.server:app --host 0.0.0.0 --port "$DASHBOARD_PORT"
