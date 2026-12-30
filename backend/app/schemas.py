from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Price = Annotated[Decimal, Field(gt=0, lt=Decimal("10000000"), decimal_places=4)]
Money = Annotated[Decimal, Field(ge=0, lt=Decimal("100000000"), decimal_places=4)]
Mood = Literal["", "calm", "confident", "anxious", "frustrated", "excited", "bored", "tired"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class FillIn(Strict):
    kind: Literal["ENTRY", "EXIT"]
    time: datetime  # no offset means IST
    price: Price
    qty: Annotated[int, Field(gt=0, le=1_000_000_000)]
    fees: Money = Decimal(0)
    intended_price: Price | None = None


class TradeIn(Strict):
    instrument_key: Annotated[str, Field(min_length=3, max_length=64)]
    direction: Literal["LONG", "SHORT"]
    fills: Annotated[list[FillIn], Field(min_length=1, max_length=200)]
    stop_loss: Price | None = None
    target: Price | None = None
    strategy: Annotated[str, Field(max_length=80)] = ""
    emotion: Mood = ""
    journal: Annotated[str, Field(max_length=20_000)] = ""

    @field_validator("fills")
    @classmethod
    def has_entry(cls, v):
        if not any(f.kind == "ENTRY" for f in v):
            raise ValueError("Add at least one entry.")
        return v

    @model_validator(mode="after")
    def target_side(self):
        if self.stop_loss and self.target:
            up = self.target > self.stop_loss
            if up != (self.direction == "LONG"):
                raise ValueError("For a long trade the target must be above the stop-loss. For a short trade it must be below.")
        return self


class InstrumentIn(Strict):
    """For instruments Upstox does not list, or before a token is connected."""

    symbol: Annotated[str, Field(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9&._ -]+$")]
    exchange: Literal["NSE", "BSE", "MCX"]
    lot_size: Annotated[int, Field(ge=1, le=1_000_000)] = 1


class TokenIn(Strict):
    token: Annotated[str, Field(min_length=8, max_length=4096, pattern=r"^\S+$")]


class RiskIn(Strict):
    capital: Annotated[float, Field(gt=0, le=1e12)]
    risk_pct: Annotated[float, Field(gt=0, le=100)]
    max_trades_per_day: Annotated[int, Field(ge=1, le=1000)] | None = None


class AiSettingsIn(Strict):
    provider: Literal["ollama", "openai", "anthropic", "gemini"] | None = None
    models: dict[Literal["ollama", "openai", "anthropic", "gemini"], Annotated[str, Field(max_length=120)]] | None = None
    ollama_url: Annotated[str, Field(pattern=r"^https?://[^\s/@]+$", max_length=200)] | None = None
    allow_cloud: bool | None = None
    share_journal: bool | None = None


class ChatIn(Strict):
    message: Annotated[str, Field(min_length=1, max_length=2000)]
    session_id: Annotated[str, Field(max_length=36)] | None = None
    trade_id: int | None = None


class SizeIn(Strict):
    entry: Price
    stop: Price
    lot_size: Annotated[int, Field(ge=1, le=1_000_000)] = 1
