"""Market conditions at a moment, using only bars that had already closed.

Indicators come from the C++ engine; this file only turns them into plain-language labels
with fixed, documented thresholds.
"""
from __future__ import annotations

import ata_engine as eng
import numpy as np

from ..timeutil import DAY, IST_OFFSET
from ..upstox.candles import Series

MIN_BARS = 30


def _f(x) -> float | None:
    x = float(x)
    return x if np.isfinite(x) else None


def _trend(close, ema20, ema50, adx, slope) -> str:
    if None in (ema20, ema50, adx, slope):
        return "unknown"
    if adx < 20:
        return "range"
    if close > ema20 > ema50 and slope > 0:
        return "up"
    if close < ema20 < ema50 and slope < 0:
        return "down"
    return "mixed"


def _patterns(s: Series) -> list[str]:
    if len(s) < 3:
        return []
    o, h, lo, c = (x[-3:] for x in (s.open, s.high, s.low, s.close))
    out = []
    body, rng = abs(c[-1] - o[-1]), h[-1] - lo[-1]
    if c[-1] > o[-1] and c[-2] < o[-2] and c[-1] >= o[-2] and o[-1] <= c[-2]:
        out.append("bullish engulfing")
    if c[-1] < o[-1] and c[-2] > o[-2] and c[-1] <= o[-2] and o[-1] >= c[-2]:
        out.append("bearish engulfing")
    if rng > 0 and body <= rng / 3:
        upper, lower = h[-1] - max(o[-1], c[-1]), min(o[-1], c[-1]) - lo[-1]
        if lower >= 2 * max(body, rng * 0.05) and lower > 2 * upper:
            out.append("long lower wick")
        elif upper >= 2 * max(body, rng * 0.05) and upper > 2 * lower:
            out.append("long upper wick")
    if rng > 0 and h[-1] <= h[-2] and lo[-1] >= lo[-2]:
        out.append("inside bar")
    return out


def intraday_context(series: Series, ts: int, price: float) -> dict | None:
    """`series` may extend past ts; everything unfinished at ts is cut off first."""
    s = series.closed_by(ts)
    if len(s) < MIN_BARS:
        return None
    ind = eng.indicators(s.tup, s.bar)
    last = {k: _f(v[-1]) for k, v in ind.items()}
    atr = last["atr14"]
    if not atr:
        return None
    ema = ind["ema20"]
    slope = _f(ema[-1] - ema[-6]) if len(s) > 6 else None
    atrs = ind["atr14"][np.isfinite(ind["atr14"])][-250:]
    atr_pct = float((atrs <= atr).mean() * 100) if len(atrs) >= 50 else None
    day = (s.ts + IST_OFFSET) // DAY
    in_session = day == (ts + IST_OFFSET) // DAY
    out = {
        "timeframe_minutes": s.bar // 60,
        "as_of": int(s.ts[-1] + s.bar),
        "bars_used": len(s),
        "close": float(s.close[-1]),
        "trend": _trend(float(s.close[-1]), last["ema20"], last["ema50"], last["adx14"], slope),
        "adx": last["adx14"], "rsi": last["rsi14"], "atr": atr, "atr_pct_of_price": 100 * atr / price,
        "atr_percentile": atr_pct,
        "volatility": None if atr_pct is None else "high" if atr_pct >= 80 else "low" if atr_pct <= 20 else "normal",
        "ema20_distance_atr": None if last["ema20"] is None else (price - last["ema20"]) / atr,
        "vwap": last["vwap"] if in_session[-1] else None,
        "vwap_distance_atr": (price - last["vwap"]) / atr if in_session[-1] and last["vwap"] is not None else None,
        "runup_atr": (price - float(s.close[-7])) / atr,  # move over the previous six closed bars
        "relative_volume": float(s.volume[-1] / last["vol_sma20"]) if last["vol_sma20"] else None,
        "patterns": _patterns(s),
        "session_position": None, "gap_pct": None, "breaks_20bar_high": None, "breaks_20bar_low": None,
    }
    if in_session.any():
        hi, lo = float(s.high[in_session].max()), float(s.low[in_session].min())
        if hi > lo:
            out["session_position"] = min(1.0, max(0.0, (price - lo) / (hi - lo)))
        before = np.flatnonzero(~in_session)
        if len(before):
            out["gap_pct"] = float(100 * (s.open[in_session][0] / s.close[before[-1]] - 1))
    if len(s) >= 20:
        out["breaks_20bar_high"] = bool(price > s.high[-20:].max())
        out["breaks_20bar_low"] = bool(price < s.low[-20:].min())
    return out


def daily_context(daily: Series, ts: int) -> dict | None:
    # The entry day's own daily bar is unfinished at entry, so closed_by() drops it.
    s = daily.closed_by(ts)
    if len(s) < 50:
        return None
    ind = eng.indicators(s.tup, s.bar)
    last = {k: _f(v[-1]) for k, v in ind.items()}
    slope = _f(ind["ema20"][-1] - ind["ema20"][-6])
    w = min(len(s), 250)
    hi, lo = float(s.high[-w:].max()), float(s.low[-w:].min())
    return {
        "trend": _trend(float(s.close[-1]), last["ema20"], last["ema50"], last["adx14"], slope),
        "adx": last["adx14"], "rsi": last["rsi14"], "atr": last["atr14"],
        "atr_pct_of_price": 100 * last["atr14"] / float(s.close[-1]),
        "position_in_range": (float(s.close[-1]) - lo) / (hi - lo) if hi > lo else None, "range_days": w,
        "change_5d_pct": float(100 * (s.close[-1] / s.close[-6] - 1)),
    }
