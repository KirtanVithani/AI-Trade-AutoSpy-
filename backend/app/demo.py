"""Synthetic market and journal, so the app can be explored without an Upstox account.

Nothing here is real or derived from exchange data. Prices come from a seeded random walk;
trades are then placed on that path with deliberate habits (and their results fall where
the path takes them) so every detector has something to find.
"""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np
from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from . import calc
from .models import Autopsy, Candle, Fill, Instrument, Trade
from .timeutil import day_start

SYMBOLS = {"ALPHA": (1240.0, 0.0125), "BRAVO": (342.0, 0.017), "CINDER": (2460.0, 0.011), "DRIFT": (815.0, 0.015)}
START, SESSIONS, SEED = date(2026, 9, 1), 75, 20260901
MINUTES = 375


def sessions() -> list[date]:
    out, d = [], START
    while len(out) < SESSIONS:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(1)
    return out


def _tick(x):
    return np.round(np.round(np.asarray(x) / 0.05) * 0.05, 2)


def market(symbol: str) -> tuple[np.ndarray, np.ndarray]:
    """(minute rows, day rows), each ts,o,h,l,c,v."""
    price, vol = SYMBOLS[symbol]
    g = np.random.default_rng([SEED, sorted(SYMBOLS).index(symbol)])
    days, minutes, daily = sessions(), [], []
    hist = []
    d = days[0] - timedelta(1)
    while len(hist) < 260:
        if d.weekday() < 5:
            hist.append(d)
        d -= timedelta(1)
    p = price * float(np.exp(-0.04))
    for h in reversed(hist):
        o = p * np.exp(g.normal(0, vol / 4))
        c = o * np.exp(g.normal(0.00015, vol))
        hi, lo = max(o, c) * np.exp(abs(g.normal(0, vol / 3))), min(o, c) * np.exp(-abs(g.normal(0, vol / 3)))
        daily.append([day_start(h), *(float(_tick(x)) for x in (o, max(hi, o, c), min(lo, o, c), c)), float(g.integers(2, 6) * 1e5)])
        p = c
    shape = 0.6 + 1.1 * np.exp(-np.arange(MINUTES) / 25) + 0.5 * np.exp(-(MINUTES - np.arange(MINUTES)) / 30)
    shape /= np.sqrt((shape**2).mean())
    for day in days:
        drift = g.choice([-1.1, -0.4, 0, 0.4, 1.1]) * vol / MINUTES
        r = g.normal(drift, vol / np.sqrt(MINUTES), MINUTES) * shape
        if g.random() < 0.45:  # an impulsive burst, the kind people chase
            k, sgn = int(g.integers(40, 300)), g.choice([-1, 1])
            r[k : k + 25] += sgn * vol * 0.75 / 25
            r[k + 27 : k + 70] -= sgn * vol * 0.30 / 43
        o0 = p * np.exp(g.normal(0, vol / 5))
        close = _tick(o0 * np.exp(np.cumsum(r)))
        open_ = np.r_[_tick(o0), close[:-1]]
        w = vol / np.sqrt(MINUTES) * shape * close
        hi, lo = _tick(np.maximum(open_, close) + np.abs(g.normal(0, 0.6, MINUTES)) * w), _tick(np.minimum(open_, close) - np.abs(g.normal(0, 0.6, MINUTES)) * w)
        hi, lo = np.maximum(hi, np.maximum(open_, close)), np.minimum(lo, np.minimum(open_, close))
        v = np.round(900 * shape * (1 + 25 * np.abs(r) / (vol / 2)) * g.lognormal(0, 0.4, MINUTES))
        ts = day_start(day) + 9 * 3600 + 900 + 60 * np.arange(MINUTES)
        minutes.append(np.column_stack([ts, open_, hi, lo, close, v]))
        daily.append([day_start(day), float(open_[0]), float(hi.max()), float(lo.min()), float(close[-1]), float(v.sum())])
        p = float(close[-1])
    return np.vstack(minutes), np.array(daily)


def journal(mk: dict[str, np.ndarray]) -> list[dict]:
    """Places trades on the synthetic path. Exits only react to bars as they arrive."""
    g = np.random.default_rng([SEED, 99])
    out = []

    def bar(sym, d, m):
        return mk[sym][d * MINUTES + m]

    def fill(sym, d, m, kind, qty, slip=0.0, side=1):
        b = bar(sym, d, m)
        want = float(_tick(b[2] * 0.5 + b[3] * 0.5))
        px = float(np.clip(_tick(want + side * slip), b[3], b[2]))
        fee = round(20 + px * qty * 0.00035, 2) if px * qty > 60000 else round(px * qty * 0.0007, 2)
        return dict(kind=kind, ts=int(b[0]) + int(g.integers(5, 55)), price=px, qty=qty, fee=fee, intended=want if slip else None)

    def run(sym, d, m, direction, qty, stop_pct, rr, strategy, obey=True, emotion="", note="", add=False, has_stop=True, cut=None, max_hold=170):
        s = 1 if direction == "LONG" else -1
        first = fill(sym, d, m, "ENTRY", qty, slip=float(g.choice([0, 0.05, 0.1])), side=s)
        px, fills = first["price"], [first]
        stop, target = float(_tick(px * (1 - s * stop_pct))), float(_tick(px * (1 + s * stop_pct * rr)))
        added, end = False, min(MINUTES - 6, m + max_hold)
        best = 0.0
        for k in range(m + 1, end + 1):
            b = bar(sym, d, k)
            worst_px, best_px = (b[3], b[2]) if s > 0 else (b[2], b[3])
            loss = s * (worst_px - px) / px
            best = max(best, s * (best_px - px) / px)
            if add and not added and loss <= -stop_pct * 0.7:
                fills.append(fill(sym, d, k, "ENTRY", qty))
                added = True
                continue
            hit_stop, hit_target = s * (worst_px - stop) <= 0, s * (best_px - target) >= 0
            if hit_stop and obey:
                break
            if not obey and loss <= -stop_pct * 2.4:
                break
            if hit_target or (cut and best >= stop_pct * cut and g.random() < 0.15):
                break
        total = sum(f["qty"] for f in fills)
        if total >= 40 and obey and not cut and k < end and g.random() < 0.35 and best >= stop_pct:
            half = total // 2
            fills += [fill(sym, d, k, "EXIT", half, side=-s), fill(sym, d, min(MINUTES - 2, k + int(g.integers(4, 15))), "EXIT", total - half, side=-s)]
        else:
            fills.append(fill(sym, d, k, "EXIT", total, slip=float(g.choice([0, 0.05])), side=-s))
        out.append(dict(symbol=sym, direction=direction, fills=fills, stop=stop if has_stop else None, target=target if has_stop else None,
                        strategy=strategy, emotion=emotion, journal=note, _d=d, _m=k))
        return out[-1]

    def pnl(t):
        s = 1 if t["direction"] == "LONG" else -1
        return s * sum((1 if f["kind"] == "EXIT" else -1) * f["price"] * f["qty"] for f in t["fills"])

    names = list(SYMBOLS)
    for d in range(4, SESSIONS):
        if g.random() < 0.16:
            continue
        sym = str(g.choice(names))
        c = mk[sym][d * MINUTES : (d + 1) * MINUTES, 4]
        qty = max(10, int(round(4200 / (c[0] * 0.007) / 5) * 5))
        mood = g.random()
        if mood < 0.46:  # disciplined pullback
            m = int(g.integers(45, 230))
            side = "LONG" if c[m] > c[m - 40] else "SHORT"
            t = run(sym, d, m, side, qty, 0.006, 2.0, "Pullback", emotion="calm", note="Waited for the pullback. Risk fixed before entry.")
        elif mood < 0.78:  # chases the fastest move of the day so far
            mv = np.abs(c[30:300] - c[:270])
            m = int(np.argmax(mv) + 31)
            side = "LONG" if c[m - 1] > c[m - 31] else "SHORT"
            t = run(sym, d, m, side, int(qty * 1.3), 0.006, 1.5, "Opening range", obey=g.random() > 0.45, emotion=str(g.choice(["excited", "anxious"])),
                    note="It was running without me so I jumped in.")
        elif mood < 0.88:
            m = int(g.integers(40, 200))
            t = run(sym, d, m, "LONG", qty, 0.005, 2.0, "Reversal", obey=False, add=True, note="Added lower to improve my average.")
        else:
            m = int(g.integers(40, 200))
            t = run(sym, d, m, "LONG" if c[m] > c[m - 20] else "SHORT", qty, 0.006, 2.5, "Pullback", cut=0.6, emotion="anxious", note="Took the money while it was there.")
        if pnl(t) < 0 and t["_m"] < 280 and g.random() < 0.5:  # tries to win it back
            m = t["_m"] + int(g.integers(3, 15))
            r = run(sym, d, m, "SHORT" if t["direction"] == "LONG" else "LONG", int(qty * 1.8), 0.006, 1.2, "", obey=False, emotion="frustrated",
                    has_stop=g.random() > 0.5, note="Had to make that back.", max_hold=90)
            if pnl(r) < 0 and r["_m"] < 290:
                for _ in range(3):
                    m = min(330, out[-1]["_m"] + int(g.integers(3, 12)))
                    if m >= 330:
                        break
                    run(str(g.choice(names)), d, m, str(g.choice(["LONG", "SHORT"])), qty, 0.004, 1.0, "", emotion="frustrated", max_hold=25)
    return out


def load(db: Session) -> int:
    clear(db)
    mk = {}
    for sym in SYMBOLS:
        key = f"DEMO_EQ|{sym}"
        db.add(Instrument(instrument_key=key, symbol=sym, name=f"{sym.title()} (synthetic)", exchange="DEMO", segment="DEMO_EQ", type="EQ", source="synthetic"))
        minutes, daily = market(sym)
        mk[sym] = minutes
        for tf, rows in (("minutes/1", minutes), ("days/1", daily)):
            db.execute(
                text("INSERT INTO candles(instrument_key,timeframe,ts,open,high,low,close,volume,oi) VALUES(:k,:t,:ts,:o,:h,:l,:c,:v,0)"),
                [dict(k=key, t=tf, ts=int(r[0]), o=r[1], h=r[2], l=r[3], c=r[4], v=r[5]) for r in rows.tolist()],
            )
    db.flush()
    e4 = lambda x: round(x * calc.SCALE) if x else 0  # noqa: E731
    trades = journal(mk)
    for t in trades:
        row = Trade(instrument_key=f"DEMO_EQ|{t['symbol']}", direction=t["direction"], stop_e4=e4(t["stop"]), target_e4=e4(t["target"]),
                    strategy=t["strategy"], emotion=t["emotion"], journal=t["journal"], is_demo=True)
        row.fills = [Fill(kind=f["kind"], ts=f["ts"], price_e4=e4(f["price"]), qty=f["qty"], fee_e4=e4(f["fee"]), intended_e4=e4(f["intended"])) for f in
                     sorted(t["fills"], key=lambda f: f["ts"])]
        calc.refresh(row)
        db.add(row)
    db.commit()
    return len(trades)


def clear(db: Session) -> None:
    ids = select(Trade.id).where(Trade.is_demo)
    db.execute(delete(Autopsy).where(Autopsy.trade_id.in_(ids)))
    for t in db.scalars(select(Trade).where(Trade.is_demo)):
        db.delete(t)
    db.flush()
    used = select(Trade.instrument_key)
    db.execute(delete(Candle).where(Candle.instrument_key.like("DEMO|_%", escape="|"), Candle.instrument_key.not_in(used)))
    db.execute(delete(Instrument).where(Instrument.source == "synthetic", Instrument.instrument_key.not_in(used)))
    db.commit()


