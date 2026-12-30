"""Database schema. See docs/DATABASE.md for the reasoning behind each table."""
from __future__ import annotations

from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from .timeutil import now

SCHEMA_VERSION = 1


class Base(DeclarativeBase):
    pass


class Instrument(Base):
    __tablename__ = "instruments"
    instrument_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    symbol: Mapped[str] = mapped_column(String(64), index=True)
    name: Mapped[str] = mapped_column(String(160), default="")
    exchange: Mapped[str] = mapped_column(String(8))
    segment: Mapped[str] = mapped_column(String(16))
    type: Mapped[str] = mapped_column(String(16), default="EQ")
    lot_size: Mapped[int] = mapped_column(Integer, default=1)
    tick_size: Mapped[float] = mapped_column(Float, default=0.05)
    expiry_ts: Mapped[int | None] = mapped_column(BigInteger)
    strike: Mapped[float | None] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(12), default="upstox")  # upstox | synthetic
    updated_at: Mapped[int] = mapped_column(BigInteger, default=now)


class Trade(Base):
    __tablename__ = "trades"
    __table_args__ = (CheckConstraint("direction IN ('LONG','SHORT')"), Index("ix_trades_opened", "opened_ts"))
    id: Mapped[int] = mapped_column(primary_key=True)
    instrument_key: Mapped[str] = mapped_column(ForeignKey("instruments.instrument_key"))
    direction: Mapped[str] = mapped_column(String(5))
    stop_e4: Mapped[int] = mapped_column(BigInteger, default=0)  # 0 = none
    target_e4: Mapped[int] = mapped_column(BigInteger, default=0)
    strategy: Mapped[str] = mapped_column(String(80), default="", index=True)
    emotion: Mapped[str] = mapped_column(String(20), default="")  # self-reported, before entry
    journal: Mapped[str] = mapped_column(Text, default="")
    is_demo: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[int] = mapped_column(BigInteger, default=now)
    updated_at: Mapped[int] = mapped_column(BigInteger, default=now, onupdate=now)
    # Written only from C++ engine output, so lists and filters need no recomputation.
    status: Mapped[str] = mapped_column(String(6), default="OPEN")
    opened_ts: Mapped[int] = mapped_column(BigInteger, default=0)
    closed_ts: Mapped[int | None] = mapped_column(BigInteger, index=True)
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)

    instrument: Mapped[Instrument] = relationship(lazy="joined")
    fills: Mapped[list[Fill]] = relationship(
        back_populates="trade", cascade="all, delete-orphan", order_by="Fill.ts, Fill.id", lazy="selectin"
    )


class Fill(Base):
    __tablename__ = "fills"
    __table_args__ = (CheckConstraint("kind IN ('ENTRY','EXIT')"), CheckConstraint("price_e4 > 0 AND qty > 0 AND fee_e4 >= 0"))
    id: Mapped[int] = mapped_column(primary_key=True)
    trade_id: Mapped[int] = mapped_column(ForeignKey("trades.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(5))
    ts: Mapped[int] = mapped_column(BigInteger)
    price_e4: Mapped[int] = mapped_column(BigInteger)
    qty: Mapped[int] = mapped_column(BigInteger)
    fee_e4: Mapped[int] = mapped_column(BigInteger, default=0)
    intended_e4: Mapped[int] = mapped_column(BigInteger, default=0)
    trade: Mapped[Trade] = relationship(back_populates="fills")


class Candle(Base):
    __tablename__ = "candles"
    __table_args__ = {"sqlite_with_rowid": False}
    instrument_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    timeframe: Mapped[str] = mapped_column(String(12), primary_key=True)  # e.g. minutes/1, days/1
    ts: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    open: Mapped[float]
    high: Mapped[float]
    low: Mapped[float]
    close: Mapped[float]
    volume: Mapped[float] = mapped_column(default=0)
    oi: Mapped[float] = mapped_column(default=0)


class CandleDay(Base):
    """Which exchange days have been asked for, so holidays are not re-requested forever."""

    __tablename__ = "candle_days"
    __table_args__ = {"sqlite_with_rowid": False}
    instrument_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    timeframe: Mapped[str] = mapped_column(String(12), primary_key=True)
    day: Mapped[int] = mapped_column(Integer, primary_key=True)  # date.toordinal()
    status: Mapped[str] = mapped_column(String(8))  # complete | empty
    fetched_at: Mapped[int] = mapped_column(BigInteger, default=now)


class Autopsy(Base):
    __tablename__ = "autopsies"
    trade_id: Mapped[int] = mapped_column(ForeignKey("trades.id", ondelete="CASCADE"), primary_key=True)
    input_hash: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[int] = mapped_column(BigInteger, default=now)


class Report(Base):
    __tablename__ = "reports"
    id: Mapped[int] = mapped_column(primary_key=True)
    trade_id: Mapped[int | None] = mapped_column(ForeignKey("trades.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(16))
    model: Mapped[str] = mapped_column(String(120))
    content: Mapped[dict] = mapped_column(JSON)
    evidence: Mapped[list] = mapped_column(JSON)
    verification: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[int] = mapped_column(BigInteger, default=now)


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[str] = mapped_column(String(36), index=True)
    role: Mapped[str] = mapped_column(String(10))
    content: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[int] = mapped_column(BigInteger, default=now)


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON)
