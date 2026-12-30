from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30), "IST")  # India has no DST, so a fixed offset is exact
IST_OFFSET = 19_800
DAY = 86_400


def to_epoch(dt: datetime) -> int:
    """Times without an offset are read as IST, which is what Indian brokers print."""
    return int((dt if dt.tzinfo else dt.replace(tzinfo=IST)).timestamp())


def ist(ts: int) -> datetime:
    return datetime.fromtimestamp(ts, IST)


def ist_date(ts: int) -> date:
    return ist(ts).date()


def day_start(d: date) -> int:
    return int(datetime.combine(d, time(), IST).timestamp())


def now() -> int:
    return int(datetime.now(timezone.utc).timestamp())


def today() -> date:
    return ist_date(now())


def session_open(segment: str, d: date) -> int:
    """Regular session open. Used only to align aggregated bars, so special sessions are harmless."""
    return day_start(d) + (9 * 3600 if segment.startswith("MCX") else 9 * 3600 + 900)
