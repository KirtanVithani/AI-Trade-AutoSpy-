#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
PATH="$PWD/.venv/bin:$PATH"
command -v cmake >/dev/null || python -m pip install --quiet cmake
cmake -S cpp-engine -B cpp-engine/build/bench -DATA_BUILD_PYTHON=OFF -DATA_BUILD_BENCH=ON >/dev/null
cmake --build cpp-engine/build/bench -j4 >/dev/null
cpp-engine/build/bench/ata_bench
python scripts/benchmark_app.py
