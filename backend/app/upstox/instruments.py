from __future__ import annotations

import gzip
import json

import httpx
from sqlalchemy import case, or_, select, text
from sqlalchemy.orm import Session

from .. import config, credentials
from ..errors import AppError
from ..models import Instrument
from ..timeutil import now
from .client import client


def _row(d: dict) -> dict | None:
    key, symbol = d.get("instrument_key"), d.get("trading_symbol")
    if not key or not symbol:
        return None
    expiry = d.get("expiry")
    if isinstance(expiry, str):  # the search API returns dates, the file returns epoch milliseconds
        from datetime import date

        from ..timeutil import day_start

        try:
            expiry = day_start(date.fromisoformat(expiry[:10])) * 1000
        except ValueError:
            expiry = None
    return dict(
        instrument_key=key, symbol=symbol, name=(d.get("name") or d.get("short_name") or "")[:160], exchange=d.get("exchange") or key.split("_")[0],
        segment=d.get("segment") or key.split("|")[0], type=d.get("instrument_type") or "EQ", lot_size=max(1, int(d.get("lot_size") or 1)),
        tick_size=float(d.get("tick_size") or 5) / 100,  # Upstox publishes tick size in paise
        expiry_ts=int(expiry) // 1000 if expiry else None, strike=d.get("strike_price") or None, source="upstox", updated_at=now(),
    )


def upsert(db: Session, rows: list[dict]) -> int:
    clean = [r for r in (_row(d) for d in rows) if r]
    if clean:
        cols = list(clean[0])
        db.execute(
            text(
                f"INSERT INTO instruments({','.join(cols)}) VALUES({','.join(':' + c for c in cols)}) "
                f"ON CONFLICT(instrument_key) DO UPDATE SET {','.join(f'{c}=excluded.{c}' for c in cols[1:])}"
            ),
            clean,
        )
        db.commit()
    return len(clean)


async def sync(db: Session, exchange: str) -> int:
    """Downloads the public daily instrument file. Options are left out because there are
    tens of thousands of them; searching finds them on demand."""
    try:
        async with httpx.AsyncClient(timeout=60) as h:
            r = await h.get(f"{config.UPSTOX_ASSETS}/market-quote/instruments/exchange/{exchange}.json.gz")
            r.raise_for_status()
        body = r.content
        rows = json.loads(gzip.decompress(body) if body[:2] == b"\x1f\x8b" else body)
    except (httpx.HTTPError, ValueError, OSError) as e:
        raise AppError("instrument_sync", f"Could not download the {exchange} instrument list ({type(e).__name__}).", 502) from e
    keep = [d for d in rows if (d.get("segment") or "").endswith(("_EQ", "_INDEX")) or d.get("instrument_type") == "FUT"]
    return upsert(db, keep)


def _local(db: Session, q: str, limit: int) -> list[Instrument]:
    q = q.strip().upper().replace("%", "").replace("_", r"\_")
    exact = case((Instrument.symbol == q, 0), (Instrument.symbol.like(q + "%", escape="\\"), 1), else_=2)
    cond = or_(Instrument.symbol.like(q + "%", escape="\\"), Instrument.name.like("%" + q + "%", escape="\\"))
    # NSE and BSE cash first: that is what most people mean by a bare symbol.
    kind = case((Instrument.segment.like("%\\_EQ", escape="\\"), 0), (Instrument.type == "INDEX", 1), else_=2)
    order = (exact, kind, Instrument.exchange.desc(), Instrument.expiry_ts, Instrument.symbol)
    return list(db.scalars(select(Instrument).where(cond).order_by(*order).limit(limit)))


async def search(db: Session, q: str, limit: int = 20) -> tuple[list[Instrument], str | None]:
    """Local first. Remote only when local has nothing convincing and a token exists."""
    found = _local(db, q, limit)
    note = None
    strong = any(i.symbol.startswith(q.strip().upper()) and i.source == "upstox" for i in found)
    if not strong and len(q.strip()) >= 2 and credentials.get("upstox"):
        try:
            upsert(db, await client().search(q.strip()))
            found = _local(db, q, limit) or found
        except AppError as e:
            note = e.message
    return found, note
