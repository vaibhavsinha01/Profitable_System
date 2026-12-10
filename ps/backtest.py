"""Vectorised daily backtest + the README's deployment gate:
4 stress tests (OOS, walk-forward, Monte Carlo, cross-asset) -> must pass 3 of 4; CAGR >= 2x benchmark."""
from __future__ import annotations

from typing import Callable

import numpy as np
import pandas as pd

from ps.stats import block_bootstrap, deflated_sharpe, sharpe

COST = 0.0009          # per unit turnover: 0.05% taker * 1.18 GST + 0.03% slippage (Delta Exchange India)
DAYS = 365             # crypto trades every day

Signal = Callable[[pd.Series, int], pd.Series]   # (close, param) -> target position in [-x, x]


def run(close: pd.Series, pos: pd.Series, funding: pd.Series | None = None) -> pd.Series:
    """Daily net returns. pos decided at close t earns return t->t+1; pays cost on change; longs pay funding."""
    pos = pos.reindex(close.index).fillna(0).shift(1).fillna(0)
    ret = close.pct_change().fillna(0)
    net = pos * ret - pos.diff().abs().fillna(pos.abs()) * COST
    if funding is not None:
        net -= pos * funding.reindex(close.index).fillna(0)
    return net


def cagr(r: pd.Series, periods: int = DAYS) -> float:
    eq = (1 + r).prod()
    return eq ** (periods / max(len(r), 1)) - 1 if eq > 0 else -1.0


def max_dd(r: pd.Series) -> float:
    eq = (1 + r).cumprod()
    return float((eq / eq.cummax() - 1).min())


def per_year(r: pd.Series) -> float:
    """Observations per year inferred from the index (365 for crypto, ~250 for NSE/COMEX)."""
    return len(r) / max((r.index[-1] - r.index[0]).days / 365.25, 1e-9)


def summary(r: pd.Series) -> dict:
    n = per_year(r)
    return {"cagr": cagr(r, n), "sharpe": sharpe(r, n), "max_dd": max_dd(r), "days": len(r)}


def best_param(close, signal: Signal, grid, funding=None) -> int:
    return max(grid, key=lambda p: sharpe(run(close, signal(close, p), funding), DAYS))


def oos_test(close, signal, grid, split, funding=None) -> dict:
    p = best_param(close.loc[:split], signal, grid, funding)
    r = run(close, signal(close, p), funding).loc[split:]
    s = summary(r)
    return {**s, "param": p, "pass": s["sharpe"] > 0.5 and s["cagr"] > 0}


def walk_forward(close, signal, grid, train_days=730, test_days=180, funding=None) -> tuple[dict, pd.Series]:
    out, folds, start = [], [], close.index[0] + pd.Timedelta(days=train_days)
    while start < close.index[-1]:
        end = start + pd.Timedelta(days=test_days)
        p = best_param(close.loc[start - pd.Timedelta(days=train_days):start], signal, grid, funding)
        r = run(close, signal(close, p), funding).loc[start:end].iloc[1:]
        out.append(r); folds.append(r.sum() > 0)
        start = end
    stitched = pd.concat(out)
    s = summary(stitched)
    return {**s, "folds": len(folds), "pos_folds": float(np.mean(folds)),
            "pass": s["sharpe"] > 0.5 and np.mean(folds) >= 0.6}, stitched


def monte_carlo(r: pd.Series) -> dict:
    term = block_bootstrap(r.to_numpy(), horizon=DAYS, n_paths=5000, block=20)
    p_loss, p05 = float((term < 0).mean()), float(np.percentile(term, 5))
    return {"p_loss_1y": p_loss, "p05_1y": p05, "median_1y": float(np.median(term)),
            "pass": p_loss < 0.2 and p05 > -0.3}


def cross_asset(assets: dict[str, tuple[pd.Series, pd.Series | None]], signal, param) -> dict:
    res = {k: summary(run(c, signal(c, param), f)) for k, (c, f) in assets.items()}
    hit = np.mean([v["sharpe"] > 0.3 for v in res.values()])
    return {"per_asset": {k: round(v["sharpe"], 2) for k, v in res.items()}, "hit_rate": float(hit), "pass": hit >= 0.6}


def deflated(r: pd.Series, trial_srs: list[float]) -> float:
    """P(true Sharpe > 0) given we picked r out of len(trial_srs) tried variants (per-period SRs)."""
    x = r.dropna()
    return deflated_sharpe(x.mean() / x.std(), len(x), len(trial_srs), float(x.skew()), float(x.kurt() + 3),
                           sr_var_trials=float(np.var(trial_srs)))
