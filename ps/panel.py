"""Wide daily NSE panel (survivorship-free bhavcopy 2012-26, incl. delisted) shared by the stock experiments.
Same construction as experiments/08: corporate-action-safe returns from NSE's prevclose, 60d median traded
value, Abdi-Ranaldo spread. float32 to keep ~4k stocks x 3.7k days in memory."""
from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from ps.data import nse_bhavcopy, nse_delivery, nse_etf_symbols

F = np.float32
SMALL, MID = (1e7, 10e7), (10e7, 100e7)       # Rs 1-10 cr/day (small-trader zone), Rs 10-100 cr/day


@lru_cache(1)
def panel() -> dict[str, pd.DataFrame]:
    """Prices come from EQ, else BE/BZ (trade-for-trade, where NSE moves stocks under surveillance), so a holding
    keeps a real price after a series switch. 'eq' marks EQ-series days of company shares: new entries are allowed
    only there. ETFs/fund units (ISIN INF...) trade in the EQ series too and are excluded from 'eq'."""
    b = nse_bhavcopy()
    b = b[b.series.isin(["EQ", "BE", "BZ"]) & (b.prevclose > 0) & (b.close > 0)]
    b = b.assign(_pri=b.series.map({"EQ": 0, "BE": 1, "BZ": 2})).sort_values("_pri").drop_duplicates(["date", "symbol"])
    P = lambda c: b.pivot(index="date", columns="symbol", values=c).sort_index().astype(F)
    eq = b.assign(e=(b.series == "EQ")).pivot(index="date", columns="symbol", values="e").sort_index()
    eq = eq.fillna(False).astype(bool)
    eq.loc[:, eq.columns.isin(list(nse_etf_symbols()))] = False
    close, prev, high, low, value = P("close"), P("prevclose"), P("high"), P("low"), P("value")
    open_ = P("open").where(lambda x: x > 0)
    ret = (close / prev - 1).where(lambda x: x.abs() <= 0.25)
    logp = np.log1p(ret.fillna(0)).cumsum().where(close.notna())
    eta = (np.log(high) + np.log(low)) / 2
    c = np.log(close)
    spread = np.sqrt((4 * ((c - eta) * (c - eta.shift(-1))).shift(1)).clip(lower=0).rolling(60, min_periods=40).mean())
    return {"close": close, "prev": prev, "open": open_, "high": high, "low": low, "value": value, "ret": ret,
            "logp": logp, "adv": value.rolling(60, min_periods=40).median(), "spread": spread, "eq": eq}


def delivery_pct() -> pd.DataFrame:
    """Delivered / traded quantity, aligned to the panel (NaN where the MTO file has no row)."""
    d = nse_delivery()
    d = d[d.traded > 0].drop_duplicates(["date", "symbol"])
    dp = (d.deliv / d.traded).clip(0, 1).astype(F)
    wide = pd.Series(dp.values, index=pd.MultiIndex.from_arrays([d.date, d.symbol])).unstack()
    p = panel()["close"]
    return wide.reindex(index=p.index, columns=p.columns)


def rebalance_days(index: pd.DatetimeIndex, freq: str) -> np.ndarray:
    """Positions of the last trading day of each month ('M') or week ('W') in the daily index."""
    key = index.to_period("M" if freq == "M" else "W-FRI")
    last = pd.Series(np.arange(len(index)), index=index).groupby(key).last().to_numpy()
    return last[last < len(index) - 1]          # need a next day to execute on


def forward_returns(logp: pd.DataFrame, reb: np.ndarray, delist_haircut: float = -0.10) -> pd.DataFrame:
    """Return from close of t+1 (execution) to close of the next rebalance's t+1.
    No price at exit: if the stock trades again later (suspension / data gap) it exits at its next traded price;
    if it never trades again (true delisting) it exits at its last price plus delist_haircut. The 4 real delistings
    hit by the S1 book (2012-26) were mergers / delisting offers at flat-or-better, so -10% is conservative."""
    ex = reb + 1
    entry = logp.iloc[ex[:-1]].to_numpy()
    nxt = logp.bfill().iloc[ex[1:]].to_numpy()                       # price at exit, else next traded price
    dead = logp.ffill().iloc[ex[1:]].to_numpy() + np.log1p(delist_haircut)
    exit_ = np.where(np.isnan(nxt), dead, nxt)
    return pd.DataFrame(np.expm1(exit_ - entry), index=logp.index[reb[:-1]], columns=logp.columns)
