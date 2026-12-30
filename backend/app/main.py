from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import config
from .db import init_db
from .errors import AppError
from .routers import api, trades
from .upstox.client import client, set_client


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield
    await client().close()
    set_client(None)


app = FastAPI(title="AI Trade Autopsy", version="1.0.0", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)


def problem(status: int, code: str, message: str, **extra) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message, **extra}}, status)


@app.middleware("http")
async def local_only(request: Request, call_next):
    """The API has no login because it only listens on this computer, so other websites open
    in the same browser must not be able to use it. Host checking (below) stops DNS rebinding;
    this stops cross-site requests."""
    origin = request.headers.get("origin")
    if origin and origin not in config.ALLOWED_ORIGINS or request.headers.get("sec-fetch-site") == "cross-site" and request.url.path.startswith("/api"):
        return problem(403, "forbidden_origin", "Requests from other sites are not allowed.")
    r = await call_next(request)
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["X-Frame-Options"] = "DENY"
    r.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/api"):
        r.headers["Cache-Control"] = "no-store"
    if not request.url.path.startswith("/api/docs"):
        # Plotly injects styles; scripts, connections and images stay on this machine.
        r.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; "
            "connect-src 'self' ws://127.0.0.1:* ws://localhost:*; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
    return r


app.add_middleware(TrustedHostMiddleware, allowed_hosts=config.ALLOWED_HOSTS)


@app.exception_handler(AppError)
async def app_error(_, e: AppError):
    return problem(e.status, e.code, e.message)


@app.exception_handler(RequestValidationError)
async def bad_input(_, e: RequestValidationError):
    fields = [{"path": ".".join(str(p) for p in x["loc"][1:]), "message": x["msg"].removeprefix("Value error, ")} for x in e.errors()]
    first = fields[0]
    return problem(422, "invalid_input", f"{first['path'] + ': ' if first['path'] else ''}{first['message']}", fields=fields)


app.include_router(trades.router)
app.include_router(api.router)

if config.FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=config.FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            return problem(404, "not_found", "No such endpoint.")
        f = (config.FRONTEND_DIST / path).resolve()
        ok = path and f.is_relative_to(config.FRONTEND_DIST.resolve()) and f.is_file()
        return FileResponse(f if ok else config.FRONTEND_DIST / "index.html")
