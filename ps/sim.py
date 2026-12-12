"""Daily position-level simulator for monthly stock books: lets us test sizing, stops, take-profits, mid-month
signal exits and execution price, which the monthly-return backtest (ps.books.run_book) can't.

Timing (no lookahead): signals and exit checks use the close of day i; trades execute on day i+1 at the chosen
price ('close' = NSE closing price, which is the VWAP of 15:00-15:30; 'open'; 'typical' = (H+L+C)/3 ~ day VWAP).
Costs per side = statutory (ps.costs.nse_delivery / 2, incl. 5 bps slip) + spread/2 x slip_mult + brokerage.
Exited capital sits in cash until the next monthly rebalance."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from ps.books import Universe
from ps.costs import nse_delivery


@dataclass(frozen=True)
class Rules:
    n: int = 20
    sizing: str = "ew"            # 'ew' | 'invvol' (1/60d vol, capped at 2x equal weight)
    stop_atr: float | None = None  # fixed stop: close < entry - k * ATR20(entry)
    trail_atr: float | None = None  # trailing stop: close < highest close since entry - k * ATR20(entry)
    tp_atr: float | None = None   # take profit: close > entry + k * ATR20(entry)
    signal_exit: float | None = None  # weekly: exit if score percentile < this (momentum gone)
    exec_px: str = "close"
    slip_mult: float = 1.0
    capital: float = 100_000
    buffer: float = 0.7


def brokerage_rate(notional: float) -> float:
    """Angel One equity delivery: min(Rs 20, 0.1%) per executed order (verify on the current tariff page)."""
    return min(20.0, 0.001 * notional) / notional


def simulate(u: Universe, score_m: pd.DataFrame, score_w: pd.DataFrame | None, r: Rules) -> pd.Series:
    """Daily book returns (fully invested in stocks; cash from exits earns 0)."""
    p = u.p
    cols = {c: j for j, c in enumerate(p["close"].columns)}
    ret = p["ret"].fillna(0).to_numpy()
    has = p["ret"].notna().to_numpy()
    close, high, low, prev, open_ = (p[k].to_numpy() for k in ("close", "high", "low", "prev", "open"))
    exec_px = {"close": close, "open": np.where(np.isnan(open_), close, open_), "typical": (high + low + close) / 3}[r.exec_px]
    gap = np.nan_to_num(exec_px / prev - 1)                       # prev close -> execution price (adjusted prev)
    rest = np.nan_to_num((1 + ret) / (1 + gap) - 1)                # execution price -> close
    tr = np.fmax(high, prev) - np.fmin(low, prev)
    atr = pd.DataFrame(tr / close).rolling(20, min_periods=10).mean().to_numpy()   # ATR as a fraction of price
    vol60 = p["ret"].rolling(60, min_periods=40).std().to_numpy()
    spread = np.nan_to_num(p["spread"].to_numpy(), nan=0.01)
    last_trade = p["logp"].notna().to_numpy()[::-1].argmax(0)
    last_trade = len(ret) - 1 - last_trade                         # last row each stock ever traded
    side_stat = nse_delivery(r.capital / r.n) / 2
    cost = lambda j, i, val: abs(val) * (side_stat + r.slip_mult * spread[i, j] / 2 + brokerage_rate(max(abs(val) * r.capital, 1)))

    exec_day = {int(k) + 1: t for k, t in zip(u.reb[:-1], u.d)}
    weekly = set() if score_w is None else {u.idx.get_loc(t) for t in score_w.index}
    pos: dict[int, dict] = {}                                      # col -> {v, entry, peak, atr}
    cash, out, pending_exit, held_names = 1.0, np.zeros(len(ret)), set(), []
    start = min(exec_day)
    for i in range(start, len(ret)):
        v0 = cash + sum(x["v"] for x in pos.values())
        # 1) pending stop / signal exits execute today at the execution price
        for j in list(pending_exit & pos.keys()):
            x = pos.pop(j)
            val = x["v"] * (1 + gap[i, j])
            cash += val - cost(j, i, val)
        pending_exit.clear()
        # 2) monthly rebalance
        if i in exec_day:
            s = score_m.loc[exec_day[i]].dropna()
            if len(s) >= 5 * r.n:
                keep = [h for h in held_names if h in s.index and s[h] >= s.quantile(r.buffer)]
                port = keep + [x for x in s.sort_values(ascending=False).index if x not in keep][: r.n - len(keep)]
                held_names = port
                tgt = {cols[c]: 1.0 for c in port}
                if r.sizing == "invvol":
                    iv = {j: 1 / vol60[i - 1, j] if vol60[i - 1, j] > 0 else 0 for j in tgt}
                    tot = sum(iv.values()) or 1
                    tgt = {j: min(iv[j] / tot * len(tgt), 2.0) for j in tgt}
                # value everything at today's execution price, then trade to target weights
                for j, x in pos.items():
                    x["v"] *= 1 + gap[i, j]
                equity = cash + sum(x["v"] for x in pos.values())
                for j in list(pos):
                    if j not in tgt:
                        x = pos.pop(j)
                        if not has[i, j] and last_trade[j] < i:            # never trades again: delisting haircut
                            cash += x["v"] * 0.9
                        elif not has[i, j]:                                # suspended today: can't sell, keep it
                            pos[j] = x
                        else:
                            cash += x["v"] - cost(j, i, x["v"])
                norm = sum(tgt.values())
                for j, w in tgt.items():
                    want = equity * w / norm
                    have = pos[j]["v"] if j in pos else 0.0
                    delta = want - have
                    if not has[i, j] and j not in pos:
                        continue
                    cash -= delta + cost(j, i, delta)
                    if j not in pos:
                        pos[j] = {"v": 0.0, "entry": exec_px[i, j], "peak": exec_px[i, j], "atr": atr[i - 1, j]}
                    pos[j]["v"] += delta
                for j, x in pos.items():                                    # rest of today's move
                    x["v"] *= 1 + rest[i, j]
            else:
                for j, x in pos.items():
                    x["v"] *= 1 + ret[i, j]
        else:
            for j, x in pos.items():
                x["v"] *= 1 + ret[i, j]
        # 3) exit checks at today's close -> execute tomorrow
        for j, x in pos.items():
            c, a = close[i, j], x["atr"]
            if np.isnan(c) or np.isnan(a):
                continue
            x["peak"] = max(x["peak"], c)
            if (r.stop_atr and c < x["entry"] * (1 - r.stop_atr * a)) or \
               (r.trail_atr and c < x["peak"] * (1 - r.trail_atr * a)) or \
               (r.tp_atr and c > x["entry"] * (1 + r.tp_atr * a)):
                pending_exit.add(j)
        if r.signal_exit is not None and i in weekly:
            s = score_w.loc[u.idx[i]]
            for j in pos:
                name = u.p["close"].columns[j]
                if not (s.get(name, 0) >= r.signal_exit):                  # below threshold or left the universe
                    pending_exit.add(j)
        v1 = cash + sum(x["v"] for x in pos.values())
        out[i] = v1 / v0 - 1 if v0 > 0 else 0.0
    return pd.Series(out[start:], index=u.idx[start:])


def to_monthly(u: Universe, daily_r: pd.Series) -> pd.Series:
    """Compound daily returns into the exec-to-exec periods used by ps.books (indexed by signal date)."""
    ex = u.reb + 1
    lvl = (1 + daily_r.reindex(u.idx).fillna(0)).cumprod().to_numpy()
    m = lvl[ex[1:]] / lvl[ex[:-1]] - 1
    return pd.Series(m, index=u.d)
