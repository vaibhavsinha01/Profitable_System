"""Broker-agnostic types and interface. Strategy, OMS and risk code depend only on this file,
so switching brokers means writing one new adapter (see Master.md §7)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Protocol

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]


def env(key: str) -> str:
    """Read a secret from the environment, falling back to the repo's .env (KEY=VALUE lines)."""
    if key not in os.environ and (ROOT / ".env").exists():
        for line in (ROOT / ".env").read_text().splitlines():
            k, sep, v = line.partition("=")
            if sep and not k.strip().startswith("#"):
                os.environ.setdefault(k.strip(), v.strip().strip("'\""))
    if not os.environ.get(key):
        raise RuntimeError(f"{key} is missing: add it to .env")
    return os.environ[key]


class BrokerError(RuntimeError):
    pass


class Side(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class OrderType(str, Enum):
    LIMIT = "LIMIT"
    MARKET = "MARKET"
    STOP_LIMIT = "STOP_LIMIT"


class Product(str, Enum):
    DELIVERY = "DELIVERY"      # CNC: swing / monthly books
    INTRADAY = "INTRADAY"      # MIS: auto-squared off by the broker near 15:20


class Status(str, Enum):
    PENDING = "PENDING"        # sent, not yet live at the exchange
    OPEN = "OPEN"
    PARTIAL = "PARTIAL"
    FILLED = "FILLED"
    CANCELLED = "CANCELLED"
    REJECTED = "REJECTED"

    @property
    def done(self) -> bool:
        return self in (Status.FILLED, Status.CANCELLED, Status.REJECTED)


@dataclass(frozen=True)
class OrderRequest:
    symbol: str                # NSE symbol, e.g. "SBIN"
    side: Side
    qty: int
    price: float | None = None
    order_type: OrderType = OrderType.LIMIT
    product: Product = Product.DELIVERY
    trigger: float | None = None
    tag: str = ""              # idempotent client tag, ≤ 20 chars, e.g. "H1-2612-0007-1" (OMS reconciles on it)


@dataclass(frozen=True)
class OrderState:
    order_id: str
    symbol: str
    side: Side
    qty: int
    filled: int
    avg_price: float
    price: float
    status: Status
    tag: str
    reason: str
    raw: dict = field(repr=False)


@dataclass(frozen=True)
class Position:
    symbol: str
    qty: int
    avg_price: float
    ltp: float
    product: str
    raw: dict = field(repr=False)


class Broker(Protocol):
    def login(self) -> None: ...
    def ltp(self, symbols: list[str]) -> dict[str, float]: ...
    def quote(self, symbols: list[str]) -> dict[str, dict]: ...   # ltp, OHLC, volume, circuits, 5-level depth
    def candles(self, symbol: str, interval: str, start: str, end: str) -> pd.DataFrame: ...
    def place(self, req: OrderRequest) -> str: ...
    def modify(self, order_id: str, price: float | None = None, qty: int | None = None) -> None: ...
    def cancel(self, order_id: str) -> None: ...
    def orders(self) -> list[OrderState]: ...
    def positions(self) -> list[Position]: ...
    def holdings(self) -> list[Position]: ...
    def cash(self) -> float: ...
    def gtt_place(self, req: OrderRequest, days: int = 365) -> str: ...
    def gtt_cancel(self, gtt_id: str, symbol: str) -> None: ...
