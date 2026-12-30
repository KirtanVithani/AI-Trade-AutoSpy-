#!/usr/bin/env bash
# Builds everything into this folder. Safe to run again after an update.
set -euo pipefail
cd "$(dirname "$0")/.."
fail() { echo "Setup stopped: $1" >&2; exit 1; }

PY=""
for c in ${PYTHON:-} python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$c" >/dev/null && "$c" -c 'import sys; sys.exit(not (3,10) <= sys.version_info < (3,14))'; then PY="$c"; break; fi
done
[ -n "$PY" ] || fail "Python 3.10 to 3.13 is needed. On a Mac: brew install python@3.12"
command -v npm >/dev/null || fail "Node.js 20.19 or newer is needed. On a Mac: brew install node"
command -v c++ >/dev/null || fail "a C++ compiler is needed. On a Mac: xcode-select --install"

echo "1/4 Python environment ($("$PY" --version))"
[ -d .venv ] || "$PY" -m venv .venv
.venv/bin/python -m pip install --quiet --upgrade pip
echo "2/4 C++ engine"
.venv/bin/python -m pip install --quiet --force-reinstall --no-deps ./cpp-engine
echo "3/4 Backend"
.venv/bin/python -m pip install --quiet -e "./backend"
echo "4/4 Interface"
(cd frontend && npm ci --silent --no-fund --no-audit && npm run build --silent)
(cd backend && ../.venv/bin/python -c 'import app.main') || fail "the app does not load; see the message above"
.venv/bin/python -c 'import ata_engine as e; print("Engine", e.__version__, "ready, SIMD:", e.simd_level())'
if [ "$(uname)" = Darwin ] && ! .venv/bin/python -c 'import xgboost' 2>/dev/null; then
  echo "Optional: run 'brew install libomp' to enable XGBoost."
fi
echo "Done. Start it with: ./scripts/start.sh"
