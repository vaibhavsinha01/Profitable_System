"""Paper broker: same interface as AngelBroker, fills simulated against a quote source, state kept on disk.

Fill model: a BUY limit fills in full at the ask if limit >= ask; a SELL limit at the bid if limit <= bid
(resting orders re-check on every orders() call). Charges = statutory delivery costs + Angel brokerage.
Quote sources: AngelBroker.quote (live market data, needs login) or OfflineQuotes (last NSE close +/- half
the estimated spread), so the whole live pipeline can be exercised before the account is ready."""
from __future__ import annotations

import itertools
import json
from typing import Callable

import pandas as pd

from ps.broker.base import (ROOT, BrokerError, OrderRequest, OrderState, OrderType, Position, Side, Status)
from ps.costs import nse_delivery
from ps.sim import brokerage_rate

STATE = ROOT / "data" / "paper" / "state.json"


class OfflineQuotes:
    """Angel-shaped quotes from the latest bhavcopy close (bid/ask = close -/+ half the Abdi-Ranaldo spread)."""

    def __init__(self):
        from ps.panel import panel
        p = panel()
        self.close, self.spread = p["close"].ffill().iloc[-1], p["spread"].ffill().iloc[-1].fillna(0.01)

    def __call__(self, symbols: list[str]) -> dict[str, dict]:
        out = {}
        for s in symbols:
            c = self.close.get(s)
            if c is None or pd.isna(c):
                continue
            c = float(c)
            h = c * float(min(self.spread.get(s, 0.01), 0.05)) / 2
            out[s] = {"ltp": c, "depth": {"buy": [{"price": round(c - h, 2), "quantity": 0}],
                                          "sell": [{"price": round(c + h, 2), "quantity": 0}]},
                      "lowerCircuit": round(c * 0.8, 2), "upperCircuit": round(c * 1.2, 2)}
        return out


class PaperBroker:
    def __init__(self, quotes: Callable[[list[str]], dict], cash: float = 100_000, path=STATE,
                 series: Callable[[str], str] | None = None, tick: Callable[[str, float], float] | None = None):
        self.quotes, self.path = quotes, path
        self._series, self._tick = series, tick
        if path.exists():
            self.s = json.loads(path.read_text())
        else:
            self.s = {"cash": cash, "holdings": {}, "orders": {}, "day": str(pd.Timestamp.today().date())}
        self._ids = itertools.count(len(self.s["orders"]) + 1)

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.s, indent=1))

    def login(self) -> None:
        today = str(pd.Timestamp.today().date())
        if self.s.get("day") != today:                       # order book is per day, like a real broker
            self.s["orders"], self.s["day"] = {}, today

    def series(self, symbol: str) -> str:
        return self._series(symbol) if self._series else "EQ"

    def round_tick(self, symbol: str, price: float) -> float:
        return self._tick(symbol, price) if self._tick else round(round(price / 0.05) * 0.05, 2)

    # ---------- market data ----------
    def quote(self, symbols: list[str]) -> dict[str, dict]:
        return self.quotes(symbols)

    def ltp(self, symbols: list[str]) -> dict[str, float]:
        return {s: q["ltp"] for s, q in self.quotes(symbols).items()}

    # ---------- orders ----------
    def place(self, req: OrderRequest) -> str:
        if req.qty <= 0 or (req.order_type is not OrderType.MARKET and req.price is None):
            raise BrokerError("invalid order")
        held = self.s["holdings"].get(req.symbol, {}).get("qty", 0)
        if req.side is Side.SELL and req.qty > held:
            raise BrokerError(f"sell {req.qty} > holding {held}")
        oid = f"P{next(self._ids)}"
        self.s["orders"][oid] = {"symbol": req.symbol, "side": req.side.value, "qty": req.qty, "price": req.price,
                                 "type": req.order_type.value, "tag": req.tag, "status": "OPEN", "filled": 0, "avg": 0.0,
                                 "reason": ""}
        self._match(oid)
        self._save()
        return oid

    def _match(self, oid: str) -> None:
        o = self.s["orders"][oid]
        if o["status"] != "OPEN":
            return
        q = self.quotes([o["symbol"]]).get(o["symbol"])
        if q is None:
            return
        bid, ask = q["depth"]["buy"][0]["price"], q["depth"]["sell"][0]["price"]
        side, mkt = Side(o["side"]), o["type"] == "MARKET"
        px = ask if side is Side.BUY else bid
        if not (mkt or (side is Side.BUY and o["price"] >= ask) or (side is Side.SELL and o["price"] <= bid)):
            return
        value = px * o["qty"]
        fees = value * (nse_delivery(value, slip_bps=0) / 2 + brokerage_rate(value))
        h = self.s["holdings"].setdefault(o["symbol"], {"qty": 0, "avg": 0.0})
        if side is Side.BUY:
            if value + fees > self.s["cash"]:
                o.update(status="REJECTED", reason="insufficient funds")
                return
            h["avg"] = (h["avg"] * h["qty"] + value) / (h["qty"] + o["qty"])
            h["qty"] += o["qty"]
            self.s["cash"] -= value + fees
        else:
            h["qty"] -= o["qty"]
            self.s["cash"] += value - fees
            if h["qty"] == 0:
                del self.s["holdings"][o["symbol"]]
        o.update(status="FILLED", filled=o["qty"], avg=px)

    def modify(self, order_id: str, price: float | None = None, qty: int | None = None) -> None:
        o = self.s["orders"].get(order_id)
        if not o or o["status"] != "OPEN":
            raise BrokerError(f"order {order_id} not open")
        o["price"] = price if price is not None else o["price"]
        o["qty"] = qty or o["qty"]
        self._match(order_id)
        self._save()

    def cancel(self, order_id: str) -> None:
        o = self.s["orders"].get(order_id)
        if not o or o["status"] != "OPEN":
            raise BrokerError(f"order {order_id} not open")
        o["status"] = "CANCELLED"
        self._save()

    def orders(self) -> list[OrderState]:
        for oid in self.s["orders"]:
            self._match(oid)
        self._save()
        return [OrderState(oid, o["symbol"], Side(o["side"]), o["qty"], o["filled"], o["avg"], o["price"] or 0,
                           Status(o["status"]), o["tag"], o["reason"], o) for oid, o in self.s["orders"].items()]

    # ---------- portfolio ----------
    def holdings(self) -> list[Position]:
        lt = self.ltp(list(self.s["holdings"]))
        return [Position(s, h["qty"], h["avg"], lt.get(s, h["avg"]), "DELIVERY", h) for s, h in self.s["holdings"].items()]

    def positions(self) -> list[Position]:
        return []

    def cash(self) -> float:
        return self.s["cash"]
