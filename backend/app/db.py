from __future__ import annotations

import os
from collections.abc import Iterator

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from . import config
from .models import SCHEMA_VERSION, Base, Setting

config.DATA_DIR.mkdir(parents=True, exist_ok=True)
os.chmod(config.DATA_DIR, 0o700)

engine = create_engine(f"sqlite:///{config.DB_PATH}", connect_args={"check_same_thread": False, "timeout": 15})


@event.listens_for(engine, "connect")
def _pragmas(conn, _):
    cur = conn.cursor()
    cur.execute("PRAGMA journal_mode=WAL")
    cur.execute("PRAGMA synchronous=NORMAL")
    cur.execute("PRAGMA foreign_keys=ON")
    cur.close()


SessionLocal = sessionmaker(engine, expire_on_commit=False)


def init_db() -> None:
    Base.metadata.create_all(engine)
    with engine.begin() as c:
        found = c.execute(text("PRAGMA user_version")).scalar_one()
        if found > SCHEMA_VERSION:
            raise RuntimeError(f"Database schema v{found} is newer than this app (v{SCHEMA_VERSION}). Update the app.")
        # Future migrations go here, one step per version, before stamping.
        c.execute(text(f"PRAGMA user_version={SCHEMA_VERSION}"))


def get_db() -> Iterator[Session]:
    with SessionLocal() as s:
        yield s


DEFAULTS: dict[str, dict] = {
    "risk": {"capital": 500000.0, "risk_pct": 1.0, "max_trades_per_day": None},
    "ai": {
        "provider": "ollama",
        "models": {"ollama": "", "openai": "", "anthropic": "", "gemini": ""},
        "ollama_url": "http://127.0.0.1:11434",
        "allow_cloud": False,
        "share_journal": False,
    },
}


def get_setting(db: Session, key: str) -> dict:
    row = db.get(Setting, key)
    return {**DEFAULTS.get(key, {}), **(row.value if row else {})}


def put_setting(db: Session, key: str, value: dict) -> dict:
    merged = {**get_setting(db, key), **value}
    db.merge(Setting(key=key, value=merged))
    db.commit()
    return merged
