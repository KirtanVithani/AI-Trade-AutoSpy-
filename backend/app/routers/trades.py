from __future__ import annotations

import ata_engine as eng
from fastapi import APIRouter, Depends, Query
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import calc
from ..ai import service
from ..analysis import autopsy
from ..db import get_db
from ..errors import AppError
from ..models import Fill, Instrument, Report, Trade
from ..schemas import TradeIn
from ..timeutil import DAY, day_start, ist_date, now, to_epoch
from ..upstox import candles

router = APIRouter(prefix="/api/trades", tags=["trades"])


def out(t: Trade, full: bool = False) -> dict:
    i = t.instrument
    d = {
        "id": t.id, "status": t.status, "direction": t.direction, "strategy": t.strategy, "emotion": t.emotion, "is_demo": t.is_demo,
        "opened_ts": t.opened_ts, "closed_ts": t.closed_ts, "stop_loss": calc.rs(t.stop_e4) or None, "target": calc.rs(t.target_e4) or None,
        "instrument": {"key": i.instrument_key, "symbol": i.symbol, "name": i.name, "exchange": i.exchange, "segment": i.segment,
                       "lot_size": i.lot_size, "tick_size": i.tick_size, "source": i.source},
        "metrics": t.metrics,
    }
    if full:
        d["journal"] = t.journal
        d["fills"] = [{"id": f.id, "kind": f.kind, "ts": f.ts, "price": calc.rs(f.price_e4), "qty": f.qty, "fees": calc.rs(f.fee_e4),
                       "intended_price": calc.rs(f.intended_e4) or None} for f in t.fills]
    return d


def find(db: Session, trade_id: int) -> Trade:
    if t := db.get(Trade, trade_id):
        return t
    raise AppError("not_found", f"There is no trade #{trade_id}.", 404)


def apply(db: Session, t: Trade, body: TradeIn) -> None:
    ins = db.get(Instrument, body.instrument_key)
    if not ins:
        raise AppError("unknown_instrument", "Pick an instrument from the search list.", 422)
    e4 = lambda x: int(x * calc.SCALE) if x else 0  # noqa: E731  Decimal in, exact integer out
    t.instrument, t.instrument_key = ins, ins.instrument_key
    t.direction, t.stop_e4, t.target_e4 = body.direction, e4(body.stop_loss), e4(body.target)
    t.strategy, t.emotion, t.journal = body.strategy, body.emotion, body.journal
    rows = [Fill(kind=f.kind, ts=to_epoch(f.time), price_e4=e4(f.price), qty=f.qty, fee_e4=e4(f.fees), intended_e4=e4(f.intended_price)) for f in body.fills]
    if max(f.ts for f in rows) > now() + 60:
        raise AppError("future_time", "A fill is dated in the future. Check its date and time.", 422)
    t.fills = sorted(rows, key=lambda f: (f.ts, f.kind == "EXIT"))
    calc.refresh(t)
    t.updated_at = now()


@router.get("")
def list_trades(db: Session = Depends(get_db), status: str | None = Query(None, pattern="^(OPEN|CLOSED)$"), limit: int = Query(1000, ge=1, le=5000), offset: int = Query(0, ge=0)):
    q = select(Trade).order_by(Trade.opened_ts.desc(), Trade.id.desc()).limit(limit).offset(offset)
    return [out(t) for t in db.scalars(q.where(Trade.status == status) if status else q)]


@router.post("", status_code=201)
def create(body: TradeIn, db: Session = Depends(get_db)):
    t = Trade()
    with db.no_autoflush:
        apply(db, t, body)
    db.add(t)
    db.commit()
    return out(t, True)


@router.get("/{trade_id}")
def read(trade_id: int, db: Session = Depends(get_db)):
    return out(find(db, trade_id), True)


@router.put("/{trade_id}")
def update(trade_id: int, body: TradeIn, db: Session = Depends(get_db)):
    t = find(db, trade_id)
    with db.no_autoflush:
        apply(db, t, body)
    db.commit()
    return out(t, True)


@router.delete("/{trade_id}", status_code=204)
def remove(trade_id: int, db: Session = Depends(get_db)):
    db.delete(find(db, trade_id))
    db.commit()


def view(db: Session, t: Trade, a: dict | None) -> dict:
    f, good = service.trade_view(db, t, a)
    return {"autopsy": a, "findings": f, "strengths": good, "written": service.written_report(t, a, f, good)}


@router.get("/{trade_id}/autopsy")
def saved_autopsy(trade_id: int, db: Session = Depends(get_db)):
    """What can be said without downloading anything."""
    t = find(db, trade_id)
    try:
        a = autopsy.build(db, t)
    except AppError as e:
        if e.code != "no_candles":
            raise
        a = None
    return view(db, t, a)


@router.post("/{trade_id}/autopsy")
async def run_autopsy(trade_id: int, db: Session = Depends(get_db)):
    """Downloads missing candles, then rebuilds."""
    t = find(db, trade_id)
    info = await autopsy.fetch(db, t)
    a = await run_in_threadpool(autopsy.build, db, t)
    return {**await run_in_threadpool(view, db, t, a), "download": info}


@router.get("/{trade_id}/chart")
def chart(trade_id: int, minutes: int = Query(0, ge=0, le=1440), db: Session = Depends(get_db)):
    """Candles around the trade. minutes=0 picks a readable bar size; 1440 means daily."""
    t = find(db, trade_id)
    p = autopsy.plan(t)
    end = t.closed_ts or now()
    base = candles.bar_seconds(p["tf"])
    if minutes == 1440 or p["tf"] == "days/1":
        s = candles.load_days(db, t.instrument_key, "days/1", ist_date(t.opened_ts - 200 * DAY), ist_date(end + 30 * DAY))
        lead = 0
    else:
        a, b = autopsy.window(t, p)
        s = candles.load_days(db, t.instrument_key, p["tf"], a, b)
        want = minutes * 60 or (base if end - t.opened_ts <= 3 * 3600 else 300 if base == 60 else 900)
        s = candles.aggregate(s, max(base, want), t.instrument.segment)
        lead = day_start(ist_date(t.opened_ts))
    options = [1440] if p["tf"] == "days/1" else [m for m in (1, 3, 5, 15, 30, 60) if m * 60 >= base] + [1440]
    if len(s) == 0:
        return {"candles": None, "minutes": minutes or base // 60, "options": options}
    ind = eng.indicators(s.tup, s.bar)
    # Overlays are computed on the full history, then the view is cut to the trade's surroundings.
    first = max(0, int((s.ts < lead).sum()) - 75) if lead else 0
    last = min(len(s), int((s.ts <= (day_start(ist_date(end)) + DAY if lead else end + 30 * DAY)).sum()))
    clean = lambda v: [None if x != x else round(float(x), 4) for x in v[first:last]]  # noqa: E731
    return {
        "minutes": s.bar // 60, "options": options,
        "candles": {"ts": s.ts[first:last].tolist(), **{k: clean(getattr(s, k)) for k in ("open", "high", "low", "close", "volume")}},
        "overlays": {"ema20": clean(ind["ema20"]), "ema50": clean(ind["ema50"]), "vwap": None if s.bar >= DAY else clean(ind["vwap"])},
    }


def report_out(r: Report) -> dict:
    return {"id": r.id, "provider": r.provider, "model": r.model, "created_at": r.created_at, "blocks": r.content["blocks"], "evidence": r.evidence, "verification": r.verification}


@router.get("/{trade_id}/report")
def last_report(trade_id: int, db: Session = Depends(get_db)):
    t = find(db, trade_id)
    r = db.scalar(select(Report).where(Report.trade_id == trade_id).order_by(Report.id.desc()).limit(1))
    return {**report_out(r), "outdated": r.created_at < t.updated_at} if r else None


@router.post("/{trade_id}/report")
async def new_report(trade_id: int, db: Session = Depends(get_db)):
    t = find(db, trade_id)
    return {**report_out(await service.make_report(db, t, autopsy.cached(db, t))), "outdated": False}


@router.get("/{trade_id}/report/preview")
def preview(trade_id: int, db: Session = Depends(get_db)):
    """Exactly what the AI would receive."""
    from ..db import get_setting

    t = find(db, trade_id)
    return {"system": service.RULES, "prompt": service.report_payload(db, t, autopsy.cached(db, t), get_setting(db, "ai"))[1]}
