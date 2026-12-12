"""Strategy S1-B, defined once and used by both the backtests and the live runner (Master.md §1).

Universe : NSE EQ series, close >= Rs 10, 60d median traded value Rs 1-10 cr
Score    : average pct-rank of 12-1m momentum and nearness to the 52-week high
Filter   : drop the 20% of the universe with the largest single-day return in the last 21 days (lottery)
Book     : top N equal weight, monthly, keep a holding while its score stays in the top 30%
Overlay  : equity exposure E = min(1, 20% / book's 126d vol) x (0.5 if bucket EW index < its 200d average);
           1 - E in gold (GOLDBEES)
"""
from __future__ import annotations

import numpy as np
import pandas as pd

LOOKBACK_MOM, SKIP, HI_WIN, MAX_WIN = 252, 21, 250, 21
LOTTERY_PCT, BUFFER, VOL_TARGET, BEAR_E, REGIME_MA, VOL_WIN = 0.2, 0.7, 0.20, 0.5, 200, 126
PRICE_MIN, BUCKET = 10.0, (1e7, 10e7)
N_CHOICES = (10, 15, 20)


def daily_components(p: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    logp, ret = p["logp"], p["ret"]
    return {"mom": logp.shift(SKIP) - logp.shift(LOOKBACK_MOM),
            "hi52": logp - logp.rolling(HI_WIN, min_periods=200).max(),
            "max": ret.rolling(MAX_WIN, min_periods=15).max()}


def eligible(p: dict[str, pd.DataFrame], bucket: tuple[float, float] = BUCKET) -> pd.DataFrame:
    return (p["close"] >= PRICE_MIN) & (p["adv"] >= bucket[0]) & (p["adv"] < bucket[1]) & p["eq"]


def score(comp: dict[str, pd.DataFrame], ok: pd.DataFrame) -> pd.DataFrame:
    """S1-B score on the rows of `ok` (any date grid); NaN = not eligible or filtered as lottery."""
    rk = lambda df: df.reindex(ok.index).where(ok).rank(axis=1, pct=True)
    s = (rk(comp["mom"]) + rk(comp["hi52"])) / 2
    lottery = rk(comp["max"]) > 1 - LOTTERY_PCT
    return s.where(~lottery)


def exposure(book_daily: pd.Series, bucket_index: pd.Series) -> pd.Series:
    """Daily exposure decided at each close (apply from the next session)."""
    vol = book_daily.rolling(VOL_WIN, min_periods=100).std() * np.sqrt(252)
    volscale = (VOL_TARGET / vol).clip(upper=1).fillna(1.0)
    regime = np.where(bucket_index < bucket_index.rolling(REGIME_MA).mean(), BEAR_E, 1.0)
    return pd.Series(volscale.to_numpy() * regime, index=book_daily.index)
