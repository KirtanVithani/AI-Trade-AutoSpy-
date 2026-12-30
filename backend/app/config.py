"""Process configuration. User-editable preferences live in the settings table instead."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.environ.get("ATA_DATA_DIR", ROOT / "data" / "local"))
DB_PATH = DATA_DIR / "autopsy.sqlite3"
FRONTEND_DIST = ROOT / "frontend" / "dist"

# Overridable so tests can point at a mock server; nothing else should change it.
UPSTOX_BASE = os.environ.get("ATA_UPSTOX_BASE", "https://api.upstox.com")
UPSTOX_ASSETS = os.environ.get("ATA_UPSTOX_ASSETS", "https://assets.upstox.com")

ALLOWED_HOSTS = ["127.0.0.1", "localhost"]
ALLOWED_ORIGINS = {f"http://{h}:{p}" for h in ALLOWED_HOSTS for p in (8000, 5173)}
if extra := os.environ.get("ATA_PORT"):
    ALLOWED_ORIGINS |= {f"http://{h}:{int(extra)}" for h in ALLOWED_HOSTS}
