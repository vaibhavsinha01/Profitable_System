"""Builds today's S1-B target from the latest NSE close, using the same code as the backtests (ps.s1b, ps.books)."""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from ps import s1b
from ps.books import Universe, apply_overlay, gold_forward, overlay_exposure, run_book, stats
from ps.costs import nse_delivery
from ps.data import refresh_bhavcopy
from ps.panel import panel

GOLD = "GOLDBEES"


@dataclass(frozen=True)
class Target:
    asof: pd.Timestamp            # signal date (last NSE close in the data)
    n: int
    exposure: float               # equity exposure from the overlay, before the drawdown multiplier
    stocks: list[str]
    ranks: pd.Series              # full score ranking (for the report)
    adv: pd.Series                # 60d median traded value per stock (risk check)


def is_rebalance_day(asof: pd.Timestamp, today: pd.Timestamp) -> bool:
    """Trade on the first session after the month's last close."""
    return asof.to_period("M") < today.to_period("M")


def walk_forward_n(u: Universe, score_m: pd.DataFrame, year: int) -> int:
    """Same rule as the gate: the N in {10, 15, 20} with the best Sharpe over the prior 4 calendar years."""
    gold = gold_forward(u)
    best, best_sr = s1b.N_CHOICES[0], -9.0
    for n in s1b.N_CHOICES:
        book, bd = run_book(u, score_m, n)
        r = apply_overlay(book, overlay_exposure(u, bd), gold, nse_delivery(100_000 / n) / 2)
        sr = stats(r.loc[f"{year - 4}":f"{year - 1}"])["sharpe"]
        if sr > best_sr:
            best, best_sr = n, sr
    return best


def build_target(held: list[str], refresh: bool = True) -> Target:
    if refresh and refresh_bhavcopy():
        panel.cache_clear()
    p = panel()
    u = Universe(s1b.BUCKET)
    comp = s1b.daily_components(p)
    asof = p["close"].index[-1]
    trade_year = (asof + pd.offsets.MonthBegin(1)).year           # a December signal trades in January
    n = walk_forward_n(u, s1b.score(comp, u.ok), trade_year)
    _, book_daily = run_book(u, s1b.score(comp, u.ok), n)
    e = float(s1b.exposure(book_daily, u.index_level).iloc[-1])
    today_ok = s1b.eligible(p).iloc[[-1]]
    sc = s1b.score(comp, today_ok).iloc[0].dropna().sort_values(ascending=False)
    keep = [h for h in held if h in sc.index and sc[h] >= sc.quantile(s1b.BUFFER)]
    stocks = keep + [x for x in sc.index if x not in keep][: n - len(keep)]
    return Target(asof, n, e, stocks, sc, p["adv"].iloc[-1])
