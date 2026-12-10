"""Significance tools. Every claim in research/FINDINGS.md goes through one of these."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats


def hac_t(x: np.ndarray, lags: int) -> float:
    """Newey-West t-stat of mean(x). Needed because overlapping forward returns are autocorrelated.
    Oversized (~9-10% at 5%) when n < ~5k with heavy overlap; correctly sized for n >= 30k (see experiments/00)."""
    x = np.asarray(x, float)
    x = x[~np.isnan(x)]
    n = len(x)
    if n < 30:
        return np.nan
    e = x - x.mean()
    var = e @ e / n
    for k in range(1, lags + 1):
        var += 2 * (1 - k / (lags + 1)) * (e[k:] @ e[:-k]) / n
    return x.mean() / np.sqrt(var / n) if var > 0 else np.nan


def ic_test(feature: pd.Series, fwd: pd.Series, horizon: int) -> tuple[float, float]:
    """Information coefficient: corr(z-scored feature, fwd return), HAC t-stat. Returns (ic, t)."""
    d = pd.concat([feature, fwd], axis=1).dropna()
    if len(d) < 500 or d.iloc[:, 0].std() == 0:
        return np.nan, np.nan
    f = (d.iloc[:, 0] - d.iloc[:, 0].mean()) / d.iloc[:, 0].std()
    r = (d.iloc[:, 1] - d.iloc[:, 1].mean()) / d.iloc[:, 1].std()
    prod = (f * r).to_numpy()
    return prod.mean(), hac_t(prod, lags=2 * max(horizon, 1) + 4)  # 2h+4: calibrated ~5% size on null (experiments/00)


def bh_fdr(p: np.ndarray, q: float = 0.05) -> np.ndarray:
    """Benjamini-Hochberg: boolean mask of discoveries at false-discovery-rate q."""
    p = np.asarray(p, float)
    order = np.argsort(p)
    m = np.sum(~np.isnan(p))
    thresh = q * np.arange(1, len(p) + 1) / max(m, 1)
    passed = p[order] <= thresh
    k = np.max(np.where(passed)[0]) + 1 if passed.any() else 0
    mask = np.zeros(len(p), bool)
    mask[order[:k]] = True
    return mask


def t_to_p(t: np.ndarray) -> np.ndarray:
    return 2 * stats.norm.sf(np.abs(np.asarray(t, float)))


def sharpe(r: pd.Series, periods: float) -> float:
    r = r.dropna()
    return r.mean() / r.std() * np.sqrt(periods) if r.std() > 0 else 0.0


def deflated_sharpe(sr: float, n_obs: int, n_trials: int, skew: float = 0.0, kurt: float = 3.0,
                    sr_var_trials: float = 1.0) -> float:
    """Bailey & Lopez de Prado (2014): P(true SR > 0) after picking the best of n_trials. sr per-period."""
    emc = 0.5772156649
    sr0 = np.sqrt(sr_var_trials) * ((1 - emc) * stats.norm.ppf(1 - 1 / n_trials)
                                    + emc * stats.norm.ppf(1 - 1 / (n_trials * np.e)))
    denom = np.sqrt(1 - skew * sr + (kurt - 1) / 4 * sr ** 2)
    return float(stats.norm.cdf((sr - sr0) * np.sqrt(n_obs - 1) / denom))


def block_bootstrap(r: np.ndarray, horizon: int, n_paths: int = 2000, block: int = 20, seed: int = 0) -> np.ndarray:
    """Stationary-ish block bootstrap (keeps vol clustering). Returns terminal compounded returns."""
    rng = np.random.default_rng(seed)
    r = np.asarray(r, float)
    n_blocks = int(np.ceil(horizon / block))
    starts = rng.integers(0, len(r) - block, size=(n_paths, n_blocks))
    idx = (starts[..., None] + np.arange(block)).reshape(n_paths, -1)[:, :horizon]
    return np.prod(1 + r[idx], axis=1) - 1
