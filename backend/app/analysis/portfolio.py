from __future__ import annotations

from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import calc
from ..db import get_setting
from ..models import Autopsy, Trade
from ..timeutil import ist
from . import behaviour

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def all_trades(db: Session) -> list[Trade]:
    return list(db.scalars(select(Trade).order_by(Trade.opened_ts, Trade.id)))


def findings_for_all(db: Session, trades: list[Trade]) -> tuple[dict[int, list[dict]], dict[int, dict]]:
    risk = get_setting(db, "risk")
    autopsies = {a.trade_id: a.payload for a in db.scalars(select(Autopsy))}
    per = {}
    for t in trades:
        a = autopsies.get(t.id)
        per[t.id] = behaviour.history_findings(t, trades, risk) + (behaviour.market_findings(t, a) if a else [])
    return per, autopsies


def _group(trades: list[Trade], key) -> list[dict]:
    groups: dict = defaultdict(list)
    for t in trades:
        groups[key(t)].append(t)
    out = []
    for k, ts in groups.items():
        s = calc.portfolio(ts, 0)
        out.append({"key": k, **{f: s[f] for f in ("trades", "wins", "net", "win_rate", "expectancy", "profit_factor", "expectancy_r")}})
    return out


def dashboard(db: Session) -> dict:
    trades = all_trades(db)
    closed = [t for t in trades if t.closed_ts]
    risk = get_setting(db, "risk")
    stats = calc.portfolio(closed, risk["capital"])
    per, autopsies = findings_for_all(db, trades)
    return {
        "open_trades": len(trades) - len(closed),
        "stats": stats,
        # Thirty trades is a common minimum; below it the interval is mostly noise.
        "uncertainty": calc.bootstrap(closed) if len(closed) >= 20 else None,
        "capital": risk["capital"],
        "by_strategy": sorted(_group(closed, lambda t: t.strategy or "No strategy"), key=lambda g: g["net"]),
        "by_symbol": sorted(_group(closed, lambda t: t.instrument.symbol), key=lambda g: g["net"]),
        "by_direction": _group(closed, lambda t: t.direction),
        "by_weekday": sorted(_group(closed, lambda t: ist(t.opened_ts).weekday()), key=lambda g: g["key"]),
        "by_hour": sorted(_group(closed, lambda t: ist(t.opened_ts).hour), key=lambda g: g["key"]),
        "patterns": behaviour.recurring(per, {t.id: t for t in trades}, autopsies),
        "coverage": {"analysed": sum(1 for t in closed if t.id in autopsies), "closed": len(closed)},
        "has_demo": any(t.is_demo for t in trades),
    }
