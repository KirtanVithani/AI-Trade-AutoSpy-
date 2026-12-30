#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
[ -x .venv/bin/python ] && [ -d frontend/dist ] || { echo "Run ./scripts/setup.sh first." >&2; exit 1; }
export ATA_PORT="${ATA_PORT:-8000}"
echo "Trade Autopsy: http://127.0.0.1:$ATA_PORT  (press Ctrl+C to stop)"
exec .venv/bin/python -m app
