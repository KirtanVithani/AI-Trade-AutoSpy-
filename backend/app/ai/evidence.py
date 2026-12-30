"""The only facts a language model is ever shown.

Each fact has an ID and a display string prepared here. The model refers to facts by ID and
the backend inserts the display string, so a number in a report is one the engine computed.
Raw candles are never included: Upstox data is licensed for the user's private use, and the
model does not need it.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..models import Trade
from ..timeutil import ist


def display(value, unit: str) -> str:
    if value is None:
        return "not available"
    if unit == "bool" or isinstance(value, bool):
        return "yes" if value else "no"
    if unit == "text":
        return str(value)
    v = float(value)
    neg, a = "−" if v < 0 else "", abs(v)
    if unit == "INR":
        return f"{neg}₹{a:,.2f}"
    if unit == "%":
        return f"{neg}{a:.1f}%"
    if unit == "R":
        return f"{neg}{a:.2f}R"
    if unit == "x":
        return f"{neg}{a:.2f}x"
    if unit == "ATR":
        return f"{neg}{a:.1f} ATR"
    if unit == "min":
        m = round(a)
        return f"{neg}{m} minute{'s' if m != 1 else ''}" if m < 120 else f"{neg}{a / 60:.1f} hours" if a < 2880 else f"{neg}{a / 1440:.1f} days"
    if unit == "bps":
        return f"{neg}{a:.1f} bps"
    if unit == "count":
        return f"{neg}{a:g}"
    return f"{neg}{a:.2f}"


@dataclass
class Pack:
    facts: list[dict] = field(default_factory=list)

    def add(self, label: str, value, unit: str = "number", group: str = "") -> str | None:
        if value is None:
            return None
        for f in self.facts:
            if f["label"] == label and f["group"] == group and f["display"] == display(value, unit):
                return f["id"]
        fid = f"E{len(self.facts) + 1}"
        self.facts.append({"id": fid, "group": group, "label": label, "display": display(value, unit), "value": value, "unit": unit})
        return fid

    def prompt(self) -> str:
        lines, group = [], None
        for f in self.facts:
            if f["group"] != group:
                group = f["group"]
                lines.append(f"## {group}")
            lines.append(f"[[{f['id']}]] {f['label']}: {f['display']}")
        return "\n".join(lines)


def trade_name(t: Trade) -> str:
    return f"Trade #{t.id} {t.instrument.symbol} {t.direction.lower()}"


def add_trade(p: Pack, t: Trade, a: dict | None, findings: list[dict], good: list[dict], detail: bool = True) -> None:
    m, g = t.metrics, trade_name(t)
    p.add("Opened", f"{ist(t.opened_ts):%a %d %b %Y, %H:%M} IST", "text", g)
    p.add("Strategy", t.strategy or None, "text", g)
    p.add("Net result", m["net"] if m["closed"] else None, "INR", g)
    p.add("Status", None if m["closed"] else "still open", "text", g)
    p.add("Result", m.get("r_multiple"), "R", g)
    p.add("Held for", m["holding_seconds"] / 60 if m.get("holding_seconds") is not None else None, "min", g)
    if detail:
        p.add("Gross result", m["gross"], "INR", g)
        p.add("Fees", m["fees"], "INR", g)
        p.add("Average entry", m["avg_entry"], "INR", g)
        p.add("Average exit", m["avg_exit"], "INR", g)
        p.add("Quantity", m["entry_qty"], "count", g)
        p.add("Stop-loss set", bool(t.stop_e4), "bool", g)
        p.add("Planned risk", m.get("risk"), "INR", g)
        p.add("Planned reward to risk", m.get("planned_rr"), "number", g)
        p.add("Mood logged before entry", t.emotion or None, "text", g)
    if a and a["trusted"] and detail:
        if x := a["excursion"]:
            p.add("Worst open loss (MAE)", x["mae"], "INR", g)
            p.add("Best open profit (MFE)", x["mfe"], "INR", g)
            p.add("Share of the best open profit kept", 100 * x["exit_efficiency"] if x["exit_efficiency"] is not None else None, "%", g)
            p.add("Price touched the stop during the trade", x["stop_touched"] if t.stop_e4 else None, "bool", g)
            p.add("Price touched the target during the trade", x["target_touched"] if t.target_e4 else None, "bool", g)
        e, d = a["context"]["entry"], a["context"]["daily"]
        if e:
            f = f"{e['timeframe_minutes']}-minute"
            for label, k, u in ((f"{f} trend at entry", "trend", "text"), ("Trend strength at entry (ADX)", "adx", "number"), ("RSI at entry", "rsi", "number"),
                                ("Volatility at entry", "volatility", "text"), ("Distance from VWAP at entry", "vwap_distance_atr", "ATR"),
                                ("Price move over the six bars before entry", "runup_atr", "ATR"), ("Volume at entry compared with average", "relative_volume", "x")):
                p.add(label, e[k], u, g)
            if e["session_position"] is not None:
                p.add("Place in the day's range at entry (100% = high)", 100 * e["session_position"], "%", g)
        if d:
            p.add("Daily trend before entry", d["trend"], "text", g)
        for s in a["scenarios"]:
            p.add(f"What-if, before fees: {s['label']}", s["gross"], "INR", g)
        if (z := a["after_exit"]) and z["bars"]:
            p.add(f"Further favourable move in the {display(z['minutes'], 'min')} after exit, per unit", z["favourable"], "INR", g)
        if z := a["sizing"]:
            p.add("Risk as a share of capital", z["risk_pct_of_capital"], "%", g)
    for f in findings:
        p.add("Detected pattern", f"{f['title']} ({f['confidence']} confidence)", "text", g)
        if detail:
            for e in f["evidence"]:
                p.add(e["label"], e["value"], e["unit"] or "number", g)
    for s in good:
        p.add("Done well", s["title"], "text", g)
    if a and detail:
        for w in a["warnings"]:
            p.add("Data warning", w["code"].replace("_", " "), "text", g)


def add_portfolio(p: Pack, d: dict) -> None:
    s, g = d["stats"], "All closed trades"
    if not s["trades"]:
        return
    for label, v, u in (
        ("Closed trades", s["trades"], "count"), ("Net result", s["net"], "INR"), ("Win rate", 100 * s["win_rate"], "%"),
        ("Win rate, low end of 95% range", 100 * s["win_rate_lo"], "%"), ("Win rate, high end of 95% range", 100 * s["win_rate_hi"], "%"),
        ("Profit factor", s["profit_factor"], "number"), ("Average result per trade", s["expectancy"], "INR"), ("Average result per trade in R", s["expectancy_r"], "R"),
        ("Average win", s["avg_win"], "INR"), ("Average loss", s["avg_loss"], "INR"), ("Largest drawdown", s["max_drawdown"], "INR"),
        ("Longest losing streak", s["max_loss_streak"], "count"), ("Longest winning streak", s["max_win_streak"], "count"),
    ):
        p.add(label, v, u, g)
    if u := d["uncertainty"]:
        p.add("Average result per trade, low end of 95% range", u["mean_lo"], "INR", g)
        p.add("Average result per trade, high end of 95% range", u["mean_hi"], "INR", g)
    for q in d["patterns"]:
        gg = f"Pattern: {q['title']}"
        p.add("Trades with this pattern", q["count"], "count", gg)
        p.add("Net result of these trades", q["net"], "INR", gg)
        if q["by_result"]:
            p.add("Note", "selected by its result, so not a cause", "text", gg)
        else:
            p.add("Average result with this pattern", q["average"], "INR", gg)
            p.add("Average result without it", q["average_other"], "INR", gg)
        p.add("Change in result if the stop had been obeyed, before fees", q["if_obeyed"], "INR", gg)
    for title, rows in (("Strategy", d["by_strategy"]), ("Instrument", d["by_symbol"]), ("Direction", d["by_direction"])):
        for r in (rows if len(rows) <= 8 else [*rows[:4], *rows[-4:]]):
            gg = f"{title}: {str(r['key']).lower() if title == 'Direction' else r['key']}"
            p.add("Trades", r["trades"], "count", gg)
            p.add("Net result", r["net"], "INR", gg)
            p.add("Win rate", 100 * r["win_rate"], "%", gg)
