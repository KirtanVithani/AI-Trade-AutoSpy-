"""Times whole operations on the sample journal, in a throwaway database."""
import cProfile
import os
import pstats
import statistics
import sys
import tempfile
import time
from pathlib import Path

os.environ["ATA_DATA_DIR"] = tempfile.mkdtemp(prefix="ata-bench-")
os.environ["ATA_CREDENTIALS"] = "file"
sys.path.insert(0, str(Path(__file__).parents[1] / "backend"))

from app import calc, db, demo  # noqa: E402
from app.analysis import autopsy, portfolio  # noqa: E402
from app.ml import model  # noqa: E402

db.init_db()
s = db.SessionLocal()


def ms(f, n=1):
    t = []
    for _ in range(n):
        a = time.perf_counter()
        f()
        t.append((time.perf_counter() - a) * 1000)
    return statistics.median(t)


print("\n| Whole operation | Time |\n|---|---|")
print(f"| Create sample data (112,500 minute candles) | {ms(lambda: demo.load(s)):.0f} ms |")
trades = portfolio.all_trades(s)
prof = cProfile.Profile()
cold = [ms(lambda t=t: autopsy.build(s, t)) for t in trades[:-20]]
prof.enable()
for t in trades[-20:]:
    autopsy.build(s, t)
prof.disable()
print(f"| Examine one trade, median of {len(cold)} | {statistics.median(cold):.1f} ms |")
print(f"| Open an already examined trade | {ms(lambda: autopsy.build(s, trades[0]), 30):.2f} ms |")
print(f"| Dashboard, {len(trades)} trades including bootstrap | {ms(lambda: portfolio.dashboard(s), 15):.1f} ms |")
_, a = portfolio.findings_for_all(s, trades)
print(f"| Model test (first run loads the libraries) | {ms(lambda: model.edge_test(trades, a)):.0f} ms |")
print(f"| Recompute one trade's P&L from Python | {ms(lambda: [calc.position(trades[0]) for _ in range(1000)], 5):.1f} us |")
if "--profile" in sys.argv:
    pstats.Stats(prof).sort_stats("tottime").print_stats(12)
