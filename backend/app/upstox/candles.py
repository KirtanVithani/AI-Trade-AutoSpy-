"""Local candle cache: ask Upstox only for days we have never asked about."""
from __future__ import annotations

import asyncio
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..errors import AppError
from ..timeutil import DAY, IST_OFFSET, day_start, ist_date, now, session_open, today
from .client import RawCandle, client

# Longest span per request, a little inside the documented limits (1 month / 1 quarter / 1 decade).
MAX_SPAN = {"fine": 28, "coarse": 85, "days": 3600}
MINUTE_HISTORY_START = date(2022, 1, 1)
DAY_HISTORY_START = date(2000, 1, 1)
SETTLE_DAYS = 3  # an empty recent day may just not be published yet, so do not remember it

SECONDS = {"minutes": 60, "hours": 3600, "days": DAY}
_locks: dict[tuple, asyncio.Lock] = defaultdict(asyncio.Lock)


@dataclass
class Series:
    """Column arrays, ascending by open time."""

    ts: np.ndarray
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    volume: np.ndarray
    bar: int

    def __len__(self):
        return len(self.ts)

    @property
    def tup(self):
        return (self.ts, self.open, self.high, self.low, self.close, self.volume)

    def slice(self, a: int, b: int) -> Series:
        return Series(*(x[a:b] for x in self.tup), bar=self.bar)

    def closed_by(self, t: int) -> Series:
        """Only bars that had finished by time t. Everything judged 'at entry' goes through here."""
        return self.slice(0, int(np.searchsorted(self.ts, t - self.bar, side="right")))


def parse_tf(tf: str) -> tuple[str, int]:
    unit, _, n = tf.partition("/")
    if unit not in SECONDS or not n.isdigit():
        raise AppError("bad_timeframe", f"Unknown timeframe {tf!r}.")
    k = int(n)
    if not (1 <= k <= {"minutes": 300, "hours": 5, "days": 1}[unit]):
        raise AppError("bad_timeframe", f"Upstox does not offer {tf!r}.")
    return unit, k


def bar_seconds(tf: str) -> int:
    unit, k = parse_tf(tf)
    return SECONDS[unit] * k


def _missing_ranges(db: Session, key: str, tf: str, start: date, end: date) -> list[tuple[date, date]]:
    have = {
        r[0]
        for r in db.execute(
            text("SELECT day FROM candle_days WHERE instrument_key=:k AND timeframe=:t AND day BETWEEN :a AND :b"),
            {"k": key, "t": tf, "a": start.toordinal(), "b": end.toordinal()},
        )
    }
    out: list[tuple[date, date]] = []
    for o in range(start.toordinal(), end.toordinal() + 1):
        if o in have:
            continue
        d = date.fromordinal(o)
        if out and out[-1][1].toordinal() == o - 1:
            out[-1] = (out[-1][0], d)
        else:
            out.append((d, d))
    # A range of only weekend days is not worth a request (special sessions are caught
    # whenever the neighbouring weekdays are fetched).
    return [(a, b) for a, b in out if (b - a).days >= 2 or any((a + timedelta(i)).weekday() < 5 for i in range((b - a).days + 1))]


def store(db: Session, key: str, tf: str, rows: list[RawCandle], days: list[tuple[date, str]]) -> None:
    if rows:
        db.execute(
            text(
                "INSERT INTO candles(instrument_key,timeframe,ts,open,high,low,close,volume,oi) VALUES(:k,:t,:ts,:o,:h,:l,:c,:v,:oi) "
                "ON CONFLICT DO UPDATE SET open=excluded.open,high=excluded.high,low=excluded.low,close=excluded.close,"
                "volume=excluded.volume,oi=excluded.oi"
            ),
            [dict(k=key, t=tf, ts=r.ts, o=r.open, h=r.high, l=r.low, c=r.close, v=r.volume, oi=r.oi) for r in rows],
        )
    if days:
        db.execute(
            text(
                "INSERT INTO candle_days(instrument_key,timeframe,day,status,fetched_at) VALUES(:k,:t,:d,:s,:n) "
                "ON CONFLICT DO UPDATE SET status=excluded.status, fetched_at=excluded.fetched_at"
            ),
            [dict(k=key, t=tf, d=d.toordinal(), s=s, n=now()) for d, s in days],
        )
    db.commit()


async def ensure(db: Session, key: str, tf: str, start: date, end: date) -> dict:
    """Downloads whatever is missing in [start, end]. Returns what it did, for the UI."""
    unit, k = parse_tf(tf)
    floor = DAY_HISTORY_START if unit == "days" else MINUTE_HISTORY_START
    t = today()
    clipped = start < floor
    start, end = max(start, floor), min(end, t)
    info = {"requests": 0, "candles": 0, "clipped_to": floor.isoformat() if clipped else None}
    if start > end or key.startswith("DEMO"):
        return info
    async with _locks[(key, tf)]:
        span = MAX_SPAN["days"] if unit == "days" else MAX_SPAN["fine"] if unit == "minutes" and k <= 15 else MAX_SPAN["coarse"]
        jobs: list[tuple[date, date]] = []
        for a, b in _missing_ranges(db, key, tf, start, min(end, t - timedelta(1))):
            while a <= b:
                stop = min(b, a + timedelta(span - 1))
                jobs.append((a, stop))
                a = stop + timedelta(1)
        # Chunks run concurrently (bounded by the client) but are stored as they arrive,
        # so an interruption never throws away finished work.
        async def fetch(a: date, b: date):
            return a, b, await client().candles(key, unit, k, a, b)

        tasks = [asyncio.create_task(fetch(a, b)) for a, b in jobs]
        try:
            for fut in asyncio.as_completed(tasks):
                a, b, rows = await fut
                info["requests"] += 1
                info["candles"] += len(rows)
                seen = {ist_date(r.ts) for r in rows}
                days = [(d, "complete" if d in seen else "empty") for d in (a + timedelta(i) for i in range((b - a).days + 1))]
                store(db, key, tf, rows, [(d, s) for d, s in days if s == "complete" or (t - d).days > SETTLE_DAYS])
        finally:
            for tk in tasks:
                tk.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
        if end == t:
            newest = db.execute(
                text("SELECT max(ts) FROM candles WHERE instrument_key=:k AND timeframe=:t"), {"k": key, "t": tf}
            ).scalar()
            if newest is None or now() - newest > 2 * bar_seconds(tf) or unit == "days":
                rows = await client().intraday(key, unit, k)
                info["requests"] += 1
                info["candles"] += len(rows)
                store(db, key, tf, rows, [])  # today is never marked complete
    return info


def load(db: Session, key: str, tf: str, start_ts: int, end_ts: int) -> Series:
    # Straight to sqlite3: numpy probes each SQLAlchemy Row by key, which was 85% of an autopsy.
    rows = db.connection().connection.driver_connection.execute(
        "SELECT ts,open,high,low,close,volume FROM candles WHERE instrument_key=? AND timeframe=? AND ts>=? AND ts<? ORDER BY ts",
        (key, tf, start_ts, end_ts),
    ).fetchall()
    a = np.array(rows, dtype=np.float64).reshape(-1, 6)
    return Series(a[:, 0].astype(np.int64), *(a[:, i].copy() for i in range(1, 6)), bar=bar_seconds(tf))


def load_days(db: Session, key: str, tf: str, start: date, end: date) -> Series:
    return load(db, key, tf, day_start(start), day_start(end) + DAY)


def aggregate(s: Series, seconds: int, segment: str) -> Series:
    """Builds coarser bars locally instead of spending API calls. Bars align to the session open."""
    if len(s) == 0 or seconds == s.bar:
        return Series(*s.tup, bar=seconds)
    day = (s.ts + IST_OFFSET) // DAY
    opens = {d: session_open(segment, date(1970, 1, 1) + timedelta(int(d))) for d in np.unique(day)}
    base = np.array([opens[d] for d in day], dtype=np.int64)
    bucket = base + (s.ts - base) // seconds * seconds
    first = np.flatnonzero(np.r_[True, bucket[1:] != bucket[:-1]])
    last = np.r_[first[1:], len(s)] - 1
    return Series(
        bucket[first], s.open[first], np.maximum.reduceat(s.high, first), np.minimum.reduceat(s.low, first),
        s.close[last], np.add.reduceat(s.volume, first), bar=seconds,
    )
