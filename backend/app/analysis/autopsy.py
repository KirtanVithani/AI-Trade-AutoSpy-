"""Rebuilds the market around one trade and measures what happened."""
from __future__ import annotations

import hashlib
import json
from datetime import timedelta

import ata_engine as eng
from sqlalchemy import text
from sqlalchemy.orm import Session

from .. import calc
from ..db import get_setting
from ..errors import AppError
from ..models import Autopsy, Trade
from ..timeutil import DAY, day_start, ist_date, now
from ..upstox import candles
from .context import daily_context, intraday_context

ANALYSIS_VERSION = 3


def plan(t: Trade) -> dict:
    """Finest resolution that is sensible for the holding period and available from Upstox."""
    end = t.closed_ts or now()
    days = (ist_date(end) - ist_date(t.opened_ts)).days
    start = ist_date(t.opened_ts)
    if start < candles.MINUTE_HISTORY_START or days > 45:
        return {"tf": "days/1", "context": DAY, "back": 400, "ahead": 20, "post_bars": 5}
    if days > 3:
        return {"tf": "minutes/15", "context": 3600, "back": 21, "ahead": 5, "post_bars": 25}
    return {"tf": "minutes/1", "context": 300, "back": 7, "ahead": 1, "post_bars": 60}


def window(t: Trade, p: dict):
    end = t.closed_ts or now()
    return ist_date(t.opened_ts) - timedelta(p["back"]), ist_date(end) + timedelta(p["ahead"] if t.closed_ts else 0)


async def fetch(db: Session, t: Trade) -> dict:
    p = plan(t)
    a, b = window(t, p)
    info = await candles.ensure(db, t.instrument_key, p["tf"], a, b)
    if p["tf"] != "days/1":
        d = await candles.ensure(db, t.instrument_key, "days/1", ist_date(t.opened_ts) - timedelta(400), b)
        info["requests"] += d["requests"]
    return info


def _hash(db: Session, t: Trade, p: dict) -> str:
    a, b = window(t, p)
    seen = db.execute(
        text("SELECT count(*), coalesce(sum(close),0) FROM candles WHERE instrument_key=:k AND timeframe IN (:t,'days/1') AND ts BETWEEN :a AND :b"),
        {"k": t.instrument_key, "t": p["tf"], "a": day_start(a) - 400 * DAY, "b": day_start(b) + DAY},
    ).one()
    risk = get_setting(db, "risk")
    blob = [ANALYSIS_VERSION, eng.__version__, t.direction, t.stop_e4, t.target_e4, calc.fills_array(t).tolist(), list(seen), risk, p]
    return hashlib.sha256(json.dumps(blob).encode()).hexdigest()


def cached(db: Session, t: Trade) -> dict | None:
    row = db.get(Autopsy, t.id)
    return row.payload if row and row.input_hash == _hash(db, t, plan(t)) else None


def build(db: Session, t: Trade) -> dict:
    if hit := cached(db, t):
        return hit
    p = plan(t)
    a, b = window(t, p)
    s = candles.load_days(db, t.instrument_key, p["tf"], a, b)
    daily = s if p["tf"] == "days/1" else candles.load_days(db, t.instrument_key, "days/1", ist_date(t.opened_ts) - timedelta(400), b)
    if len(s) == 0:
        raise AppError("no_candles", "No market data is saved for this trade yet. Connect Upstox in Settings, then run the autopsy again.", 409)

    seg, m, warnings = t.instrument.segment, t.metrics, []
    risk = get_setting(db, "risk")
    entry_ts, entry_px = m["first_entry_ts"], t.fills[0].price_e4 / calc.SCALE
    end_ts = t.closed_ts or now()

    exc = calc.excursion(t, s)
    if not exc["available"]:
        warnings.append({"code": "no_bars_during_trade", "text": "There are no candles covering the holding period, so MAE and MFE are unknown."})
    execu = calc.execution(t, s, tolerance=t.instrument.tick_size / 2 + 1e-9)
    for i, e in enumerate(execu, 1):
        if e["bar_found"] and not e["in_range"]:
            warnings.append({
                "code": "price_outside_bar", "fill": i,
                "text": f"Fill {i} ({e['price']:,.2f}) is outside the market's range for that candle ({e['bar_low']:,.2f} to {e['bar_high']:,.2f}). "
                        "Check its time and price. Adjusted historical prices after a split or bonus can also cause this.",
            })
        elif not e["bar_found"]:
            warnings.append({"code": "no_bar_for_fill", "fill": i, "text": f"No candle covers fill {i}. Check that its time is inside market hours."})
    trusted = not any(w["code"] in ("price_outside_bar", "no_bar_for_fill", "no_bars_during_trade") for w in warnings)
    if s.bar == 60 and ist_date(entry_ts) == ist_date(end_ts) and end_ts - entry_ts >= 300:
        expected = (end_ts - entry_ts) // 60
        got = int(((s.ts > entry_ts - 60) & (s.ts <= end_ts)).sum())
        if got < 0.9 * expected:
            warnings.append({"code": "gaps", "text": f"Only {got} of about {expected} one-minute candles exist for this trade. Low liquidity or missing data can hide extremes."})
    if m["stop_wrong_side"]:
        warnings.append({"code": "stop_side", "text": "The stop-loss is on the profitable side of an entry, so risk and R-multiples are not calculated."})

    ctx = candles.aggregate(s, p["context"], seg)
    context = {"entry": intraday_context(ctx, entry_ts, entry_px), "daily": daily_context(daily, entry_ts), "exit": None}
    if context["entry"] is None:
        warnings.append({"code": "thin_context", "text": "Not enough earlier candles to judge the conditions at entry."})
    if t.closed_ts:
        context["exit"] = intraday_context(ctx, t.closed_ts, m["avg_exit"])

    scenarios, after = [], None
    if t.closed_ts and trusted:
        last_entry = max(f.ts for f in t.fills if f.kind == "ENTRY")
        stop = t.stop_e4 / calc.SCALE if t.stop_e4 and not m["stop_wrong_side"] else None
        target = t.target_e4 / calc.SCALE if t.target_e4 else None
        horizon = day_start(ist_date(t.closed_ts)) + DAY if p["tf"] == "minutes/1" else int(s.ts[-1]) + s.bar
        args = dict(direction=t.direction, candles=s.tup, bar_seconds=s.bar, entry_ts=last_entry, entry_price=m["avg_entry"], qty=m["entry_qty"])
        wanted = []
        if stop:
            wanted.append(("stop_only", "Obey the stop, otherwise exit when you did", stop, None, t.closed_ts))
        if stop and target:
            wanted.append(("plan", "Follow the plan: stop or target, whichever came first", stop, target, horizon))
        if p["tf"] == "minutes/1":
            wanted.append(("hold", "Hold to the end of that day with no stop", None, None, horizon))
        for code, label, sl, tg, until in wanted:
            r = eng.simulate_exit(**args, stop=sl, target=tg, end_ts=until)
            if r["reason"] == "none":
                continue
            if code == "stop_only" and r["reason"] == "end":  # the stop never triggered: nothing would change
                r.update(gross=m["gross"], price=m["avg_exit"], ts=t.closed_ts)
            scenarios.append({"code": code, "label": label, **r, "difference": r["gross"] - m["gross"]})
        after = eng.post_exit(t.direction, s.tup, s.bar, t.closed_ts, m["avg_exit"], p["post_bars"])
        after["minutes"] = after["bars"] * s.bar // 60
        after["target_reached"] = bool(target and after["bars"] and (
            after["favourable"] >= (target - m["avg_exit"]) * (1 if t.direction == "LONG" else -1) > 0))

    sizing = None
    if t.stop_e4 and not m["stop_wrong_side"]:
        q = eng.position_size(risk["capital"], risk["risk_pct"] / 100, m["avg_entry"], t.stop_e4 / calc.SCALE, t.instrument.lot_size)
        sizing = {**q, "actual_qty": m["entry_qty"], "actual_risk": m["risk"], "risk_pct_of_capital": 100 * m["risk"] / risk["capital"],
                  "times_budget": m["risk"] / q["risk_budget"]}

    payload = json.loads(json.dumps({
        "trade_id": t.id, "timeframe": p["tf"], "context_minutes": p["context"] // 60, "position": m, "excursion": exc if exc["available"] else None,
        "execution": execu, "context": context, "scenarios": scenarios, "after_exit": after, "sizing": sizing,
        "warnings": warnings, "trusted": trusted, "source": t.instrument.source, "engine": eng.__version__, "computed_at": now(),
    }))
    db.merge(Autopsy(trade_id=t.id, input_hash=_hash(db, t, p), payload=payload, created_at=now()))
    db.commit()
    return payload
