"""Read-only Upstox client.

Only GET requests to an explicit list of market-data paths can leave this module, so the
application is structurally unable to place, change or cancel an order.
"""
from __future__ import annotations

import asyncio
import base64
import json
import random
import re
from dataclasses import dataclass
from datetime import date, datetime
from urllib.parse import quote

import httpx

from .. import config, credentials
from ..errors import AppError
from .limiter import SlidingWindowLimiter

READ_ONLY_PATHS = re.compile(
    r"^/(v3/historical-candle/|v3/market-quote/ltp$|v2/instruments/search$|v3/feed/market-data-feed/authorize$)"
)


@dataclass(frozen=True)
class RawCandle:
    ts: int
    open: float
    high: float
    low: float
    close: float
    volume: float
    oi: float


def token_expiry(token: str) -> int | None:
    """Reads `exp` from the JWT for display only. The signature is not checked, so nothing trusts it."""
    try:
        body = token.split(".")[1]
        return int(json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))["exp"])
    except Exception:
        return None


class UpstoxClient:
    def __init__(self, transport: httpx.AsyncBaseTransport | None = None):
        self.http = httpx.AsyncClient(base_url=config.UPSTOX_BASE, timeout=20, transport=transport, follow_redirects=False)
        # Upstox counts limits per API, so each family gets its own budget.
        self.limiters: dict[str, SlidingWindowLimiter] = {}
        self.slots = asyncio.Semaphore(4)
        self.max_attempts = 5

    async def close(self):
        await self.http.aclose()

    async def _get(self, path: str, family: str, params: dict | None = None, token: str | None = None) -> dict:
        if not READ_ONLY_PATHS.match(path):
            raise RuntimeError(f"blocked non-market-data path: {path}")
        token = token or credentials.get("upstox")
        if not token:
            raise AppError("upstox_not_connected", "Add your Upstox Analytics Token in Settings to download market data.", 409)
        limiter = self.limiters.setdefault(family, SlidingWindowLimiter())
        last = "no response"
        for attempt in range(self.max_attempts):
            await limiter.acquire()
            try:
                async with self.slots:
                    r = await self.http.get(
                        path, params=params, headers={"Authorization": f"Bearer {token}", "Accept": "application/json"}
                    )
            except httpx.HTTPError as e:
                last = f"network error ({type(e).__name__})"
                await asyncio.sleep(self._backoff(attempt))
                continue
            if r.status_code == 200:
                try:
                    return r.json()
                except ValueError:
                    raise AppError("upstox_bad_response", "Upstox returned something that is not JSON. Try again shortly.", 502) from None
            code, message = self._error(r)
            if r.status_code in (401, 403):
                raise AppError(
                    "upstox_auth",
                    f"Upstox rejected the token ({code or r.status_code}). Generate a new Analytics Token and update it in Settings.",
                    401 if r.status_code == 401 else 403,
                )
            if r.status_code == 429:
                wait = self._retry_after(r) or self._backoff(attempt, base=2.0)
                limiter.penalise(wait)
                last = "rate limit reached"
                await asyncio.sleep(wait)
                continue
            if r.status_code >= 500:
                last = f"server error {r.status_code}"
                await asyncio.sleep(self._backoff(attempt))
                continue
            raise AppError("upstox_request", f"Upstox refused the request: {message or r.status_code} ({code or 'no code'}).", 502)
        raise AppError("upstox_unavailable", f"Upstox did not answer after {self.max_attempts} tries: {last}. Saved data is still usable.", 503)

    @staticmethod
    def _backoff(attempt: int, base: float = 0.5) -> float:
        return min(30.0, base * 2**attempt) * random.uniform(0.75, 1.25)

    @staticmethod
    def _retry_after(r: httpx.Response) -> float | None:
        try:
            return min(120.0, float(r.headers["Retry-After"]))
        except (KeyError, ValueError):
            return None

    @staticmethod
    def _error(r: httpx.Response) -> tuple[str | None, str | None]:
        try:
            e = r.json()["errors"][0]
            return e.get("errorCode") or e.get("error_code"), e.get("message")
        except Exception:
            return None, None

    # -- endpoints -----------------------------------------------------------------
    async def validate(self, token: str) -> dict:
        """Uses the quote API: the profile API needs a whitelisted static IP with an Analytics
        Token, and the candle API may answer without checking the token at all."""
        data = await self._get("/v3/market-quote/ltp", "quote", {"instrument_key": "NSE_INDEX|Nifty 50"}, token)
        if data.get("status") != "success":
            raise AppError("upstox_auth", "Upstox did not accept this token.", 401)
        return {"valid": True, "expires_at": token_expiry(token)}

    async def candles(self, key: str, unit: str, interval: int, start: date, end: date) -> list[RawCandle]:
        path = f"/v3/historical-candle/{quote(key, safe='')}/{unit}/{interval}/{end.isoformat()}/{start.isoformat()}"
        return self._parse(await self._get(path, "candles"))

    async def intraday(self, key: str, unit: str, interval: int) -> list[RawCandle]:
        return self._parse(await self._get(f"/v3/historical-candle/intraday/{quote(key, safe='')}/{unit}/{interval}", "intraday"))

    @staticmethod
    def _parse(body: dict) -> list[RawCandle]:
        """Sorts ascending, removes duplicates and drops bars that cannot be real."""
        out: dict[int, RawCandle] = {}
        for row in (body.get("data") or {}).get("candles") or []:
            try:
                t = row[0]
                ts = int(datetime.fromisoformat(t).timestamp()) if isinstance(t, str) else int(t / 1000 if t > 1e11 else t)
                o, h, lo, c = (float(x) for x in row[1:5])
                v = float(row[5] or 0) if len(row) > 5 else 0.0
                oi = float(row[6] or 0) if len(row) > 6 else 0.0
            except (TypeError, ValueError, IndexError):
                continue
            if lo > 0 and lo <= min(o, c) and h >= max(o, c) and h < float("inf") and v >= 0:
                out[ts] = RawCandle(ts, o, h, lo, c, v, oi)
        return [out[k] for k in sorted(out)]

    async def search(self, query: str, exchange: str | None = None) -> list[dict]:
        params = {"query": query, "page_number": 1, "records": 20}
        if exchange:
            params["exchanges"] = exchange
        return (await self._get("/v2/instruments/search", "search", params)).get("data") or []

    async def feed_url(self) -> str:
        d = (await self._get("/v3/feed/market-data-feed/authorize", "feed")).get("data") or {}
        url = d.get("authorized_redirect_uri") or d.get("authorizedRedirectUri")
        if not url or not url.startswith(("wss://", "ws://127.0.0.1")):
            raise AppError("upstox_feed", "Upstox did not provide a live feed address.", 502)
        return url


_client: UpstoxClient | None = None


def client() -> UpstoxClient:
    global _client
    if _client is None:
        _client = UpstoxClient()
    return _client


def set_client(c: UpstoxClient | None) -> None:
    global _client
    _client = c
