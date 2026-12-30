"""Bridge between database rows and the C++ engine. No arithmetic on money happens in Python."""
from __future__ import annotations

import ata_engine as eng
import numpy as np

from .errors import AppError
from .models import Trade
from .upstox.candles import Series

SCALE = eng.SCALE


def rs(e4: int | None) -> float | None:
    return None if e4 is None else e4 / SCALE


def fills_array(t: Trade, extra: list[tuple] = ()) -> np.ndarray:
    rows = [(f.ts, f.kind == "ENTRY", f.price_e4, f.qty, f.fee_e4, f.intended_e4) for f in t.fills]
    return np.array([*rows, *extra], dtype=np.int64).reshape(-1, 6)


def position(t: Trade, extra: list[tuple] = ()) -> dict:
    try:
        r = eng.analyze_position(t.direction, fills_array(t, extra), t.stop_e4, t.target_e4)
    except (ValueError, OverflowError) as e:
        raise AppError("invalid_trade", f"This trade does not add up: {e}.", 422) from e
    for k in ("gross", "fees", "net", "peak_notional", "open_cost", "risk"):
        r[k] = rs(r.pop(k + "_e4"))
    return r


def refresh(t: Trade) -> None:
    """Recomputes the stored summary. Called on every write to a trade."""
    m = position(t)
    t.metrics = m
    t.status = "CLOSED" if m["closed"] else "OPEN"
    t.opened_ts = m["first_entry_ts"]
    t.closed_ts = m["last_exit_ts"] if m["closed"] else None


def mark(t: Trade, ltp: float, ts: int) -> dict:
    """Unrealised P&L: ask the engine what happens if the rest were closed at the last price."""
    qty = t.metrics.get("open_qty") or 0
    if qty <= 0:
        return {"total_gross": t.metrics.get("gross"), "unrealised": 0.0}
    last = max(f.ts for f in t.fills)
    r = position(t, [(max(ts, last), 0, round(ltp * SCALE), qty, 0, 0)])
    return {"total_gross": r["gross"], "unrealised": round(r["gross"] - t.metrics["gross"], 4), "net": r["net"]}


def excursion(t: Trade, s: Series) -> dict:
    return eng.analyze_excursion(t.direction, fills_array(t), s.tup, s.bar, t.stop_e4, t.target_e4)


def execution(t: Trade, s: Series, tolerance: float) -> list[dict]:
    out = eng.analyze_execution(t.direction, fills_array(t), s.tup, s.bar, tolerance)
    for e, f in zip(out, t.fills, strict=True):
        e.update(kind=f.kind, price=rs(f.price_e4), qty=f.qty, slippage=rs(e.pop("slippage_e4")))
    return out


def portfolio(trades: list[Trade], capital: float) -> dict:
    r = eng.portfolio_stats(
        [round(t.metrics["net"] * SCALE) for t in trades],
        [t.metrics["r_multiple"] if t.metrics.get("r_multiple") is not None else float("nan") for t in trades],
        [t.closed_ts for t in trades],
        capital,
    )
    for k in ("net", "gross_profit", "gross_loss", "largest_win", "largest_loss"):
        r[k] = rs(r.pop(k + "_e4"))
    r["equity"] = [rs(x) for x in r.pop("equity_e4")]
    r["drawdown"] = [rs(x) for x in r.pop("drawdown_e4")]
    return r


def bootstrap(trades: list[Trade], paths: int = 10_000) -> dict:
    return eng.bootstrap([round(t.metrics["net"] * SCALE) for t in trades], paths)
