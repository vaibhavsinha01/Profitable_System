"""Order execution for the monthly rebalance (evidence: experiments/12).

- Spread is the cost that matters: paying 2x the spread cut CAGR by 6.5 points, while the fill time (open vs
  close vs VWAP proxy) barely mattered. So each order starts PASSIVE and only crosses near the deadline.
- The backtest fills at NSE's closing price, which is the VWAP of 15:00-15:30, so buys are worked inside that
  window. Sells run first (14:40-15:00) so their proceeds fund the buys.
- Limit orders only. The crossing price is capped at mid +- max(0.5%, 0.6 x spread), so it can always reach the
  touch, and stays inside the circuit band. Names with spreads > 2% are skipped by ps.live.risk.
- Slicing only when an order is large (> Rs 50k); at Rs 1 lakh every order is a single child, since Angel's per-order
  brokerage makes extra children cost more than they save.
"""
from __future__ import annotations

import datetime as dt
import math
import time
from dataclasses import dataclass, field

from ps.broker.base import OrderRequest, OrderType, Product, Side
from ps.live.oms import OMS

SELL_PHASES = (("14:40", "passive"), ("14:47", "mid"), ("14:53", "touch"), ("14:57", "cross"))
BUY_PHASES = (("15:00", "passive"), ("15:08", "mid"), ("15:15", "touch"), ("15:20", "cross"))
SELL_DEADLINE, BUY_DEADLINE = "15:00", "15:25"
MAX_CROSS = 0.005
SLICE_VALUE = 50_000


@dataclass
class Leg:
    symbol: str
    side: Side
    qty: int
    ref_price: float
    tags: list[str] = field(default_factory=list)
    note: str = ""


class Clock:
    """Real clock in IST market hours; FastClock skips the waits (paper runs outside market hours)."""
    fast = False

    def wait_until(self, hhmm: str) -> None:
        target = dt.datetime.combine(dt.date.today(), dt.time.fromisoformat(hhmm))
        while (left := (target - dt.datetime.now()).total_seconds()) > 0:
            time.sleep(min(left, 30))


class FastClock(Clock):
    fast = True

    def wait_until(self, hhmm: str) -> None:
        return None


def touch(q: dict) -> tuple[float, float]:
    return q["depth"]["buy"][0]["price"] or q["ltp"], q["depth"]["sell"][0]["price"] or q["ltp"]


def limit_price(side: Side, phase: str, q: dict) -> float:
    bid, ask = touch(q)
    mid = (bid + ask) / 2
    cap = max(MAX_CROSS, 0.6 * (ask - bid) / mid)
    lo, hi = q.get("lowerCircuit") or 0, q.get("upperCircuit") or float("inf")
    if side is Side.BUY:
        px = {"passive": bid, "mid": mid, "touch": ask, "cross": ask * 1.002}[phase]
        return min(px, mid * (1 + cap), hi)
    px = {"passive": ask, "mid": mid, "touch": bid, "cross": bid * 0.998}[phase]
    return max(px, mid * (1 - cap), lo)


def filled(oms: OMS, leg: Leg) -> int:
    return sum(oms.get(t)["filled"] or 0 for t in leg.tags)


def work(oms: OMS, legs: list[Leg], run: str, phases, deadline: str, clock: Clock) -> list[Leg]:
    """Work all legs through the phases; returns legs with their unfilled remainder (qty updated)."""
    b = oms.b
    slices = {id(l): min(5, max(1, math.ceil(l.qty * l.ref_price / SLICE_VALUE))) for l in legs}
    for k, (hhmm, phase) in enumerate(phases):
        clock.wait_until(hhmm)
        oms.sync()
        active = [l for l in legs if filled(oms, l) < l.qty]
        if not active:
            break
        quotes = b.quote([l.symbol for l in active])
        for l in active:
            q = quotes.get(l.symbol)
            if q is None:
                continue
            allowed = math.ceil(l.qty * min(1.0, (k + 1) / slices[id(l)])) if slices[id(l)] > 1 else l.qty
            px = b.round_tick(l.symbol, limit_price(l.side, phase, q))
            live = [t for t in l.tags if oms.is_live(t)]
            if live:
                oms.modify(live[0], px)
                continue
            qty = allowed - filled(oms, l)
            if qty > 0:
                req = OrderRequest(l.symbol, l.side, qty, px, OrderType.LIMIT, Product.DELIVERY)
                l.tags.append(oms.submit(req, run))
        if not clock.fast:
            time.sleep(5)
    clock.wait_until(deadline)
    oms.sync()
    for l in legs:
        for t in l.tags:
            if oms.is_live(t):
                oms.cancel(t)
    oms.sync()
    for l in legs:
        l.qty -= filled(oms, l)
    return [l for l in legs if l.qty > 0]
