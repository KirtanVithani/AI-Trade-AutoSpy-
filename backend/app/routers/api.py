from __future__ import annotations

import asyncio

import ata_engine as eng
from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from .. import calc, config, credentials, demo
from ..ai import providers, service
from ..analysis import autopsy, portfolio
from ..db import SessionLocal, get_db, get_setting, put_setting
from ..errors import AppError
from ..ml import model as ml
from ..models import ChatMessage, Instrument, Trade
from ..schemas import AiSettingsIn, ChatIn, InstrumentIn, RiskIn, SizeIn, TokenIn
from ..upstox import instruments
from ..upstox.client import client, token_expiry
from ..upstox.live import hub

router = APIRouter(prefix="/api")


@router.get("/health")
def health():
    return {"ok": True, "engine": eng.__version__, "simd": eng.simd_level()}


# -- instruments ---------------------------------------------------------------------
def ins_out(i: Instrument) -> dict:
    return {"key": i.instrument_key, "symbol": i.symbol, "name": i.name, "exchange": i.exchange, "segment": i.segment, "type": i.type,
            "lot_size": i.lot_size, "expiry_ts": i.expiry_ts, "strike": i.strike, "source": i.source}


@router.get("/instruments")
async def search(q: str = Query(min_length=1, max_length=60), db: Session = Depends(get_db)):
    found, note = await instruments.search(db, q)
    return {"items": [ins_out(i) for i in found], "note": note}


@router.post("/instruments/sync")
async def sync(exchange: str = Query(pattern="^(NSE|BSE|MCX)$"), db: Session = Depends(get_db)):
    return {"exchange": exchange, "saved": await instruments.sync(db, exchange)}


@router.post("/instruments/manual", status_code=201)
def manual(body: InstrumentIn, db: Session = Depends(get_db)):
    """A symbol without market data: P&L and habits work, charts and MAE/MFE do not."""
    sym = body.symbol.upper()
    i = db.merge(Instrument(instrument_key=f"MANUAL_{body.exchange}|{sym}", symbol=sym, name="Added by you, no market data", exchange=body.exchange,
                            segment=f"{body.exchange}_MANUAL", lot_size=body.lot_size, source="manual"))
    db.commit()
    return ins_out(i)


# -- analytics -----------------------------------------------------------------------
@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db)):
    return portfolio.dashboard(db)


@router.post("/position-size")
def position_size(body: SizeIn, db: Session = Depends(get_db)):
    r = get_setting(db, "risk")
    if body.entry == body.stop:
        raise AppError("same_price", "Entry and stop-loss are the same price.", 422)
    return {**eng.position_size(r["capital"], r["risk_pct"] / 100, float(body.entry), float(body.stop), body.lot_size), "risk_pct": r["risk_pct"], "capital": r["capital"]}


job: dict = {"running": False, "done": 0, "total": 0, "errors": [], "stopped": None}
_task: asyncio.Task | None = None


async def _analyse_all(ids: list[int]):
    try:
        for i in ids:
            with SessionLocal() as db:
                t = db.get(Trade, i)
                try:
                    if t:
                        await autopsy.fetch(db, t)
                        await run_in_threadpool(autopsy.build, db, t)
                except AppError as e:
                    if e.code in ("upstox_auth", "upstox_not_connected", "upstox_unavailable"):
                        job["stopped"] = e.message  # the next trade would fail the same way
                        return
                    job["errors"].append({"trade_id": i, "message": e.message})
            job["done"] += 1
            await asyncio.sleep(0)
    finally:
        job["running"] = False


@router.post("/analyse-all")
async def analyse_all(db: Session = Depends(get_db)):
    global _task
    if not job["running"]:
        trades = db.scalars(select(Trade).order_by(Trade.opened_ts)).all()
        ids = [t.id for t in trades if t.instrument.source != "manual" and (autopsy.cached(db, t) is None)]
        # Local (sample) trades first, so a missing token cannot block them.
        ids.sort(key=lambda i: next(t.instrument.source != "synthetic" for t in trades if t.id == i))
        job.update(running=True, done=0, total=len(ids), errors=[], stopped=None)
        _task = asyncio.create_task(_analyse_all(ids))
    return job


@router.get("/analyse-all")
def analyse_status():
    return job


@router.get("/ml")
def ml_view(db: Session = Depends(get_db)):
    trades = portfolio.all_trades(db)
    closed = [t for t in trades if t.closed_ts]
    _, autopsies = portfolio.findings_for_all(db, trades)
    names = {t.id: t.instrument.symbol for t in closed}
    odd = ml.unusual(closed, autopsies)
    return {"edge": ml.edge_test(closed, autopsies), "unusual": {**odd, "items": [{**x, "symbol": names[x["trade_id"]]} for x in odd["items"]]}}


# -- AI ------------------------------------------------------------------------------
@router.post("/chat")
async def chat(body: ChatIn, db: Session = Depends(get_db)):
    return await service.chat(db, body.session_id, body.message, body.trade_id)


@router.get("/chat/{session_id}")
def chat_history(session_id: str, db: Session = Depends(get_db)):
    q = select(ChatMessage).where(ChatMessage.session_id == session_id).order_by(ChatMessage.id)
    return [{"role": m.role, **m.content} for m in db.scalars(q)]


@router.delete("/chat", status_code=204)
def clear_chat(db: Session = Depends(get_db)):
    db.execute(text("DELETE FROM chat_messages"))
    db.commit()


# -- settings ------------------------------------------------------------------------
@router.get("/settings")
def settings(db: Session = Depends(get_db)):
    tok = credentials.get("upstox")
    ai = get_setting(db, "ai")
    counts = db.execute(select(Instrument.exchange, func.count()).where(Instrument.source == "upstox").group_by(Instrument.exchange)).all()
    return {
        "risk": get_setting(db, "risk"),
        "ai": {**ai, "leaves_device": providers.leaves_device(ai),
               "providers": {k: {**v, "key": credentials.describe(k) if v["cloud"] else None} for k, v in providers.PROVIDERS.items()}},
        "upstox": {**credentials.describe("upstox"), "expires_at": token_expiry(tok) if tok else None, "instruments": {e: n for e, n in counts}},
        "data": {"path": str(config.DATA_DIR), "candles": db.scalar(text("SELECT count(*) FROM candles")), "trades": db.scalar(select(func.count(Trade.id)))},
    }


@router.put("/settings/risk")
def save_risk(body: RiskIn, db: Session = Depends(get_db)):
    return put_setting(db, "risk", body.model_dump())


@router.put("/settings/ai")
def save_ai(body: AiSettingsIn, db: Session = Depends(get_db)):
    d = body.model_dump(exclude_none=True)
    if "models" in d:
        d["models"] = {**get_setting(db, "ai")["models"], **d["models"]}
    return put_setting(db, "ai", d)


@router.put("/settings/upstox")
async def save_upstox(body: TokenIn):
    r = await client().validate(body.token)  # nothing is stored unless Upstox accepts it
    credentials.put("upstox", body.token)
    return r


@router.post("/settings/upstox/check")
async def check_upstox():
    if not (t := credentials.get("upstox")):
        raise AppError("upstox_not_connected", "No Upstox token is saved.", 409)
    return await client().validate(t)


@router.put("/settings/keys/{provider}")
async def save_key(provider: str, body: TokenIn, db: Session = Depends(get_db)):
    if provider not in ("openai", "anthropic", "gemini"):
        raise AppError("unknown_provider", "Unknown AI provider.", 404)
    old = credentials.get(provider)
    credentials.put(provider, body.token)
    try:
        return {"models": await providers.list_models(provider, get_setting(db, "ai"))}
    except AppError as e:
        if e.code == "ai_auth":  # keep the previous working key rather than a rejected one
            credentials.put(provider, old) if old else credentials.delete(provider)
        raise


@router.delete("/settings/keys/{provider}", status_code=204)
def delete_key(provider: str):
    if provider not in credentials.NAMES:
        raise AppError("unknown_provider", "Unknown provider.", 404)
    credentials.delete(provider)


@router.get("/ai/models/{provider}")
async def models(provider: str, db: Session = Depends(get_db)):
    if provider not in providers.PROVIDERS:
        raise AppError("unknown_provider", "Unknown AI provider.", 404)
    return {"models": await providers.list_models(provider, get_setting(db, "ai"))}


# -- sample data ---------------------------------------------------------------------
@router.post("/demo")
async def load_demo(db: Session = Depends(get_db)):
    n = await run_in_threadpool(demo.load, db)
    await analyse_all(db)
    return {"trades": n}


@router.delete("/demo", status_code=204)
def clear_demo(db: Session = Depends(get_db)):
    if job["running"]:
        raise AppError("busy", "Wait for the analysis to finish first.", 409)
    demo.clear(db)


# -- live ----------------------------------------------------------------------------
def _marks(ticks: dict) -> dict:
    with SessionLocal() as db:
        q = select(Trade).where(Trade.status == "OPEN", Trade.instrument_key.in_(ticks))
        return {t.id: calc.mark(t, ticks[t.instrument_key]["ltp"], ticks[t.instrument_key]["ts"]) for t in db.scalars(q)}


hub.enrich = _marks


@router.websocket("/live")
async def live(ws: WebSocket):
    if ws.headers.get("origin") not in config.ALLOWED_ORIGINS:
        await ws.close(1008)
        return
    await ws.accept()
    try:
        while True:
            msg = await ws.receive_json()
            keys = msg.get("subscribe") if isinstance(msg, dict) else None
            if isinstance(keys, list):
                await hub.subscribe(ws, {k for k in keys if isinstance(k, str)})
    except (WebSocketDisconnect, ValueError):
        pass
    finally:
        await hub.drop(ws)
