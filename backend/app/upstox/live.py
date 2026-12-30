"""One upstream Upstox socket shared by every browser tab, in the lightest mode (ltpc)."""
from __future__ import annotations

import asyncio
import json
import logging
import random
import uuid
from collections import Counter

import websockets
from fastapi import WebSocket

from ..errors import AppError
from . import market_feed_pb2 as pb
from .client import client

log = logging.getLogger("ata.live")
MAX_KEYS = 100


def decode(raw: bytes) -> tuple[str, dict]:
    m = pb.FeedResponse()
    m.ParseFromString(raw)
    if m.type == pb.market_info:
        return "market", {k: pb.MarketStatus.Name(v) for k, v in m.marketInfo.segmentStatus.items()}
    ticks = {}
    for key, feed in m.feeds.items():
        kind = feed.WhichOneof("FeedUnion")
        if kind == "ltpc":
            x = feed.ltpc
        elif kind == "fullFeed":
            ff = feed.fullFeed
            x = ff.marketFF.ltpc if ff.WhichOneof("FullFeedUnion") == "marketFF" else ff.indexFF.ltpc
        elif kind == "firstLevelWithGreeks":
            x = feed.firstLevelWithGreeks.ltpc
        else:
            continue
        if x.ltp > 0:
            ticks[key] = {"ltp": x.ltp, "ts": x.ltt // 1000, "prev_close": x.cp or None}
    return "ticks", ticks


class LiveHub:
    def __init__(self):
        self.subs: dict[WebSocket, set[str]] = {}
        self.last: dict[str, dict] = {}
        self.dirty: set[str] = set()
        self.status = "idle"
        self.task: asyncio.Task | None = None
        self.upstream = None
        self.enrich = None  # optional: ticks -> {trade_id: unrealised P&L}

    @property
    def wanted(self) -> set[str]:
        return {k for s in self.subs.values() for k in s}

    async def _tell(self, ws: WebSocket, msg: dict):
        try:
            await ws.send_json(msg)
        except Exception:
            self.subs.pop(ws, None)

    async def _status(self, s: str, detail: str | None = None):
        self.status = s
        for ws in list(self.subs):
            await self._tell(ws, {"type": "status", "status": s, "detail": detail})

    async def subscribe(self, ws: WebSocket, keys: set[str]):
        keys = {k for k in keys if "|" in k and not k.startswith("DEMO")}
        before = Counter(k for s in self.subs.values() for k in s)
        old = self.subs.get(ws, set())
        self.subs[ws] = set(list(keys)[:MAX_KEYS])
        await self._tell(ws, {"type": "status", "status": self.status if self.wanted else "idle"})
        if known := {k: self.last[k] for k in self.subs[ws] if k in self.last}:
            await self._tell(ws, {"type": "ticks", "ticks": known})
        if self.upstream:
            gone = {k for k in old - self.subs[ws] if before[k] == 1}
            new = {k for k in self.subs[ws] if before[k] == 0}
            await self._send("sub", new)
            await self._send("unsub", gone)
        if self.wanted and (self.task is None or self.task.done()):
            self.task = asyncio.create_task(self._run())

    async def drop(self, ws: WebSocket):
        gone = self.subs.pop(ws, set()) - self.wanted
        if self.upstream and gone:
            await self._send("unsub", gone)
        if not self.wanted and self.task:
            self.task.cancel()

    async def _send(self, method: str, keys: set[str]):
        if keys and self.upstream:
            data = {"instrumentKeys": sorted(keys)} | ({"mode": "ltpc"} if method == "sub" else {})
            try:
                # Upstox requires the JSON request in a binary frame.
                await self.upstream.send(json.dumps({"guid": uuid.uuid4().hex[:20], "method": method, "data": data}).encode())
            except websockets.ConnectionClosed:
                pass

    async def _flush(self):
        while True:  # coalesce ticks: a person cannot read more than a couple of updates a second
            await asyncio.sleep(0.5)
            dirty, self.dirty = self.dirty, set()
            for ws, keys in list(self.subs.items()):
                if out := {k: self.last[k] for k in keys & dirty}:
                    marks = await asyncio.to_thread(self.enrich, out) if self.enrich else {}
                    await self._tell(ws, {"type": "ticks", "ticks": out, "marks": marks})

    async def _run(self):
        flusher = asyncio.create_task(self._flush())
        attempt = 0
        try:
            while self.wanted:
                await self._status("connecting")
                try:
                    async with websockets.connect(await client().feed_url(), max_size=2**22, open_timeout=15) as up:
                        self.upstream = up
                        await self._send("sub", self.wanted)
                        await self._status("live")
                        async for raw in up:
                            attempt = 0
                            if isinstance(raw, str):
                                continue
                            kind, data = decode(raw)
                            if kind == "ticks":
                                self.last.update(data)
                                self.dirty |= data.keys()
                            else:
                                for ws in list(self.subs):
                                    await self._tell(ws, {"type": "market", "segments": data})
                except AppError as e:
                    if e.code in ("upstox_auth", "upstox_not_connected"):
                        await self._status("off", e.message)
                        return  # retrying cannot fix a bad token
                    log.warning("live feed: %s", e.message)
                except (OSError, websockets.WebSocketException, asyncio.TimeoutError) as e:
                    log.warning("live feed dropped: %s", type(e).__name__)
                finally:
                    self.upstream = None
                attempt += 1
                await self._status("reconnecting")
                await asyncio.sleep(min(60, 2**attempt) * random.uniform(0.7, 1.3))
        finally:
            flusher.cancel()
            self.status = "idle" if self.status != "off" else "off"


hub = LiveHub()
