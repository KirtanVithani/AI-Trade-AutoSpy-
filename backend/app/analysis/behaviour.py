"""Rule-based detectors. Each finding carries the numbers and the rule that produced it.

These rules see behaviour, not feelings: a "possible FOMO" finding means the entry matched
a pattern, and the wording always says so. Confidence is about how many independent signals
agree, not a probability.
"""
from __future__ import annotations

from collections import defaultdict
from statistics import median

from .. import calc
from ..models import Trade
from ..timeutil import ist_date

RULES = {
    "fomo_runup_atr": 2.0, "fomo_vwap_atr": 2.0, "fomo_session_pos": 0.85, "fomo_rsi": 70.0, "fomo_min_signals": 3,
    "revenge_minutes": 30, "revenge_size_ratio": 1.25, "size_history": 20, "size_history_min": 5,
    "overtrade_multiple": 2.0, "overtrade_min_days": 5, "overtrade_min_count": 4,
    "loss_beyond_r": 1.2, "poor_rr": 1.0, "oversize": 1.5, "stop_grace_seconds": 60, "giveback_r": 1.0, "early_exit_efficiency": 0.4,
    "recurring_min": 3,
}
TITLES = {
    "fomo": "Possible FOMO entry", "revenge": "Possible revenge trade", "overtrading": "Overtrading day", "held_past_stop": "Held past the stop",
    "no_stop": "No stop-loss set", "loss_beyond_plan": "Loss larger than planned", "averaging_down": "Added to a losing position",
    "poor_rr": "Reward smaller than risk", "oversized": "Position too large", "counter_trend": "Traded against the trend",
    "gave_back": "Winner turned into a loser", "early_exit": "Cut a winner early",
}
# These rules look at how the trade ended, so their results are bad (or good) by definition.
# Comparing them with "the rest" would say nothing, and they must not headline as causes.
DEFINED_BY_RESULT = {"loss_beyond_plan", "gave_back", "early_exit"}
RULE_TEXT = {
    "fomo": "At least 3 of 4 at entry, in the trade's direction: moved 2+ ATR over six bars; 2+ ATR from VWAP (or the 20 EMA); in the outer 15% of the day's range; RSI beyond 70/30.",
    "revenge": "Entered within 30 minutes of closing a loss, and either 1.25x your usual size, the same instrument again, or you logged feeling frustrated.",
    "overtrading": "More trades that day than your own limit, or, with no limit set, at least 4 and over twice your median trading day.",
    "held_past_stop": "Price traded at your stop in a complete candle and you were still in the trade over a minute later.",
    "no_stop": "No stop-loss recorded.", "loss_beyond_plan": "Net loss above 1.2 times the planned risk.",
    "averaging_down": "Added at a worse price than your average while in the trade.", "poor_rr": "Target closer to entry than the stop.",
    "oversized": "Risk at the stop above 1.5 times your risk budget.", "counter_trend": "Entry against both the daily trend and the shorter-term trend.",
    "gave_back": "Was ahead by at least 1R and closed at a net loss.",
    "early_exit": "Closed with under 40% of the best open profit, before the target, and price then reached the target.",
}


def _ev(label: str, value, unit: str = "") -> dict:
    return {"label": label, "value": value, "unit": unit}


def _finding(code: str, severity: str, confidence: str, summary: str, evidence: list[dict]) -> dict:
    return {"code": code, "title": TITLES[code], "severity": severity, "confidence": confidence, "summary": summary, "evidence": evidence, "rule": RULE_TEXT[code]}


def _notional(t: Trade) -> float:
    return t.metrics.get("peak_notional") or 0.0


def history_findings(t: Trade, trades: list[Trade], risk: dict) -> list[dict]:
    """Needs only the journal, not market data. `trades` may include t and later trades;
    only what was already known when t opened is used."""
    out, m, R = [], t.metrics, RULES
    if not t.stop_e4:
        out.append(_finding("no_stop", "high", "high", "There was no recorded exit point for being wrong, so the risk was undefined.", []))
    if m.get("adverse_adds"):
        out.append(_finding("averaging_down", "high", "high", "You increased the position while it was losing.", [_ev("Entries at a worse price", m["adverse_adds"], "count")]))
    if (r := m.get("r_multiple")) is not None and r <= -R["loss_beyond_r"]:
        out.append(_finding("loss_beyond_plan", "high", "high", "The loss was larger than the stop allowed for.",
                            [_ev("Result", r, "R"), _ev("Planned risk", m["risk"], "INR"), _ev("Net result", m["net"], "INR")]))
    if (rr := m.get("planned_rr")) is not None and rr < R["poor_rr"]:
        out.append(_finding("poor_rr", "medium", "high", "The plan risked more than it stood to gain.", [_ev("Planned reward to risk", rr, "ratio")]))
    if m.get("risk"):
        times = m["risk"] / (risk["capital"] * risk["risk_pct"] / 100)
        if times > R["oversize"]:
            out.append(_finding("oversized", "high" if times > 2 * R["oversize"] else "medium", "high", "More money was at risk than your own limit allows.",
                                [_ev("Risk at stop", m["risk"], "INR"), _ev("Times your risk budget", times, "x")]))

    known = sorted((x for x in trades if x.id != t.id and x.closed_ts and x.closed_ts <= t.opened_ts), key=lambda x: x.closed_ts)
    losses = [x for x in known if x.metrics["net"] < 0 and t.opened_ts - x.closed_ts <= R["revenge_minutes"] * 60]
    if losses:
        prev, signals = losses[-1], []
        ev = [_ev("Time since the losing exit", (t.opened_ts - prev.closed_ts) / 60, "min"), _ev("Previous loss", prev.metrics["net"], "INR")]
        sizes = [_notional(x) for x in known[-R["size_history"]:]]
        if len(sizes) >= R["size_history_min"] and (ratio := _notional(t) / median(sizes)) >= R["revenge_size_ratio"]:
            signals.append("size")
            ev.append(_ev("Size compared with your recent median", ratio, "x"))
        if prev.instrument_key == t.instrument_key:
            signals.append("same instrument")
            ev.append(_ev("Same instrument as the loss", True, "bool"))
        if t.emotion in ("frustrated", "anxious"):
            signals.append("mood")
            ev.append(_ev("Mood you logged", t.emotion, "text"))
        if signals:
            out.append(_finding("revenge", "high" if len(signals) > 1 else "medium", "medium" if len(signals) > 1 else "low",
                                "You re-entered soon after a loss in a way that often means trying to win it back.", ev))

    day = ist_date(t.opened_ts)
    per_day: dict = defaultdict(int)
    for x in trades:
        if x.opened_ts < t.opened_ts or x.id == t.id or (x.opened_ts == t.opened_ts and x.id < t.id):
            per_day[ist_date(x.opened_ts)] += 1
    nth, past = per_day.pop(day), sorted(per_day.values())
    limit = risk.get("max_trades_per_day")
    if limit and nth > limit:
        out.append(_finding("overtrading", "medium", "high", "This trade went past your own daily limit.", [_ev("Trade number that day", nth, "count"), _ev("Your daily limit", limit, "count")]))
    elif not limit and len(past) >= R["overtrade_min_days"] and nth >= R["overtrade_min_count"] and nth > R["overtrade_multiple"] * median(past):
        out.append(_finding("overtrading", "medium", "medium", "This trade came on an unusually busy day for you.", [_ev("Trade number that day", nth, "count"), _ev("Your median trades per day", median(past), "count")]))
    return out


def market_findings(t: Trade, a: dict) -> list[dict]:
    """Needs a trusted autopsy: when a fill sits outside its candle, no market claim is made."""
    if not a["trusted"]:
        return []
    out, m, R = [], t.metrics, RULES
    sign = 1 if t.direction == "LONG" else -1
    e, d, x = a["context"]["entry"], a["context"]["daily"], a["excursion"]
    if e:
        sig = []
        if (v := sign * e["runup_atr"]) >= R["fomo_runup_atr"]:
            sig.append(_ev("Move over the previous six bars", v, "ATR"))
        stretch, name = (e["vwap_distance_atr"], "VWAP") if e["vwap_distance_atr"] is not None else (e["ema20_distance_atr"], "20 EMA")
        if stretch is not None and sign * stretch >= R["fomo_vwap_atr"]:
            sig.append(_ev(f"Distance beyond {name}", sign * stretch, "ATR"))
        if (p := e["session_position"]) is not None and (p if sign > 0 else 1 - p) >= R["fomo_session_pos"]:
            sig.append(_ev("Position in the day's range so far (100% = high)", 100 * p, "%"))
        if (r := e["rsi"]) is not None and (r if sign > 0 else 100 - r) >= R["fomo_rsi"]:
            sig.append(_ev("RSI at entry", r, "number"))
        if len(sig) >= R["fomo_min_signals"]:
            planned = any(w in t.strategy.lower() for w in ("breakout", "momentum", "trend"))
            note = " Your strategy buys strength on purpose, so this may be by design." if planned and sign > 0 else " Your strategy follows moves on purpose, so this may be by design." if planned else ""
            out.append(_finding("fomo", "medium", "low" if planned else "high" if len(sig) == 4 else "medium", "You entered after most of a fast move had already happened." + note, sig))
        against = {"LONG": "down", "SHORT": "up"}[t.direction]
        if d and d["trend"] == against and e["trend"] == against:
            out.append(_finding("counter_trend", "medium", "medium", "Both timeframes were trending the other way.",
                                [_ev("Daily trend", d["trend"], "text"), _ev(f"{e['timeframe_minutes']}-minute trend", e["trend"], "text"), _ev("Trend strength (ADX)", e["adx"], "number")]))
    if x and x["stop_touched"] and x["held_after_stop_seconds"] > R["stop_grace_seconds"]:
        ev = [_ev("Time held after the stop traded", x["held_after_stop_seconds"] / 60, "min")]
        if s := next((s for s in a["scenarios"] if s["code"] == "stop_only"), None):
            ev.append(_ev("Difference if the stop had been obeyed (before fees)", s["difference"], "INR"))
        out.append(_finding("held_past_stop", "high", "high", "Price reached your stop and you stayed in. If you had moved the stop during the trade, this does not apply.", ev))
    if x and t.closed_ts and m.get("risk"):
        mfe_r = x["mfe"] / m["risk"]
        if mfe_r >= R["giveback_r"] and m["net"] < 0:
            out.append(_finding("gave_back", "medium", "high", "A trade that was well ahead ended as a loss.",
                                [_ev("Best open profit", x["mfe"], "INR"), _ev("Best open profit", mfe_r, "R"), _ev("Net result", m["net"], "INR")]))
    if x and t.closed_ts and t.target_e4 and m["net"] > 0 and not x["target_touched"] and (eff := x["exit_efficiency"]) is not None \
            and eff < R["early_exit_efficiency"] and (after := a["after_exit"]) and after["target_reached"]:
        out.append(_finding("early_exit", "medium", "medium", "You took a small part of the move, and price went on to your target.",
                            [_ev("Share of the best open profit kept", 100 * eff, "%"), _ev("Further move after exit, per unit", after["favourable"], "INR")]))
    return out


def strengths(t: Trade, a: dict | None, found: list[dict]) -> list[dict]:
    codes, m, out = {f["code"] for f in found}, t.metrics, []
    if t.stop_e4 and m.get("closed") and m["net"] < 0 and not codes & {"loss_beyond_plan", "held_past_stop"} and m.get("r_multiple") is not None:
        out.append({"title": "Kept the loss inside the plan", "evidence": [_ev("Result", m["r_multiple"], "R")]})
    if (rr := m.get("planned_rr")) and rr >= 1.5:
        out.append({"title": "Planned for more reward than risk", "evidence": [_ev("Planned reward to risk", rr, "ratio")]})
    if a and a["trusted"] and a["excursion"] and (eff := a["excursion"]["exit_efficiency"]) and eff >= 0.7 and m["net"] > 0:
        out.append({"title": "Kept most of the move", "evidence": [_ev("Share of the best open profit kept", 100 * eff, "%")]})
    return out


def recurring(per_trade: dict[int, list[dict]], trades: dict[int, Trade], autopsies: dict[int, dict]) -> list[dict]:
    """How often each pattern occurs and how those trades did. An association, not a cause."""
    closed = {i: t for i, t in trades.items() if t.closed_ts}
    hits: dict[str, list[int]] = defaultdict(list)
    for i, fs in per_trade.items():
        if i in closed:
            for f in fs:
                hits[f["code"]].append(i)
    out = []
    for code, ids in hits.items():
        s = set(ids)
        flagged = calc.portfolio([closed[i] for i in sorted(s)], 0)
        rest = calc.portfolio([t for i, t in closed.items() if i not in s], 0)
        out.append({
            "code": code, "title": TITLES[code], "rule": RULE_TEXT[code], "count": len(s), "share": len(s) / len(closed), "trade_ids": sorted(s),
            "net": flagged["net"], "average": flagged["expectancy"], "average_other": rest["expectancy"],
            "by_result": code in DEFINED_BY_RESULT, "if_obeyed": None, "win_rate": flagged["win_rate"], "recurring": len(s) >= RULES["recurring_min"],
        })
        if code == "held_past_stop":
            # Trades that touch their stop are losers more often anyway, so the fair measure is the replay.
            out[-1]["if_obeyed"] = sum(x["difference"] for i in s for x in autopsies[i]["scenarios"] if x["code"] == "stop_only")
    return sorted(out, key=lambda r: r["net"])
