"""Writes data/sample from the same generator the app uses for its sample journal."""
import csv
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("ATA_DATA_DIR", tempfile.mkdtemp())
root = Path(__file__).parents[1]
sys.path.insert(0, str(root / "backend"))
from app import demo  # noqa: E402
from app.timeutil import ist  # noqa: E402

out = root / "data" / "sample"
mk = {}
for sym in demo.SYMBOLS:
    minutes, daily = demo.market(sym)
    mk[sym] = minutes
    for name, rows in ((f"{sym}_1min_first_5_days", minutes[: 5 * demo.MINUTES]), (f"{sym}_daily", daily)):
        with open(out / f"{name}.csv", "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["time_ist", "open", "high", "low", "close", "volume"])
            w.writerows([ist(int(r[0])).strftime("%Y-%m-%d %H:%M"), *(f"{x:.2f}" for x in r[1:5]), int(r[5])] for r in rows)
trades = [{k: v for k, v in t.items() if k[0] != "_"} | {"fills": [{**f, "time_ist": ist(f["ts"]).isoformat()} for f in t["fills"]]} for t in demo.journal(mk)]
(out / "trades.json").write_text(json.dumps(trades, indent=1, default=float))
print(len(trades), "trades")
