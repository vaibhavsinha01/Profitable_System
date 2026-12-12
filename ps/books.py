"""Monthly top-N stock book + exposure overlay + README gate, shared by the stock experiments.
Rules match experiments/08/10: equal weight, keep a holding while its score stays in the top (1 - buffer),
trade at close t+1, costs = nse_delivery per side + half the estimated spread per traded name."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ps.costs import nse_delivery
from ps.data import daily
from ps.panel import forward_returns, panel, rebalance_days
from ps.stats import block_bootstrap

GOLD_SIDE_COST = 0.001


class Universe:
    """Monthly rebalance grid for one liquidity bucket: forward returns, eligibility, bucket index."""

    def __init__(self, bucket: tuple[float, float]):
        p = panel()
        self.p = p
        self.idx = p["close"].index
        self.reb = rebalance_days(self.idx, "M")
        self.fwd = forward_returns(p["logp"], self.reb)
        self.d = self.fwd.index
        self.daily_ok = (p["close"] >= 10) & (p["adv"] >= bucket[0]) & (p["adv"] < bucket[1]) & p["eq"]
        self.ok = self.daily_ok.loc[self.d] & self.fwd.notna()
        r = p["ret"].where(self.daily_ok).mean(axis=1).fillna(0)
        self.index_level = np.exp(np.log1p(r).cumsum())

    def sample(self, daily_signal: pd.DataFrame) -> pd.DataFrame:
        return daily_signal.reindex(self.d).where(self.ok)


def run_book(u: Universe, score: pd.DataFrame, n: int, buffer: float = 0.7) -> tuple[pd.Series, pd.Series]:
    """Returns (monthly net returns indexed by signal date, daily gross returns of the held names)."""
    ret, spread = u.p["ret"], u.p["spread"]
    side_cost = nse_delivery(100_000 / n) / 2
    held, book, parts = [], {}, []
    for k, t in enumerate(u.d):
        s = score.loc[t].dropna()
        if len(s) < 5 * n:
            held = []
            continue
        keep = [h for h in held if h in s.index and s[h] >= s.quantile(buffer)]
        port = keep + [x for x in s.sort_values(ascending=False).index if x not in keep][: n - len(keep)]
        traded = len(set(port) ^ set(held))
        book[t] = u.fwd.loc[t, port].mean() - traded / n * (side_cost + float(spread.loc[t, port].median()) / 2)
        a, b = u.reb[k] + 2, (u.reb[k + 1] + 2 if k + 1 < len(u.reb) else len(u.idx))
        parts.append(ret.iloc[a:b][port].mean(axis=1))
        held = port
    daily_r = pd.concat(parts).groupby(level=0).last().reindex(u.idx).fillna(0) if parts else pd.Series(0.0, index=u.idx)
    return pd.Series(book), daily_r


def overlay_exposure(u: Universe, book_daily: pd.Series, vol_target: float = 0.20, bear_e: float = 0.5) -> pd.Series:
    """R4xR1 from experiments/10: min(1, vol_target / book's 126d realised vol) x (0.5 if bucket index < 200d avg)."""
    vol = book_daily.rolling(126, min_periods=100).std() * np.sqrt(252)
    volscale = (vol_target / vol).clip(upper=1).fillna(1.0)
    regime = pd.Series(np.where(u.index_level < u.index_level.rolling(200).mean(), bear_e, 1.0), index=u.idx)
    return (volscale * regime).reindex(u.d)


def gold_forward(u: Universe) -> pd.Series:
    gold = (daily("GOLD")["close"] * daily("USDINR")["close"]).reindex(u.idx).ffill()
    return pd.Series(gold.iloc[u.reb[1:] + 1].to_numpy() / gold.iloc[u.reb[:-1] + 1].to_numpy() - 1, index=u.d)


def apply_overlay(book: pd.Series, e: pd.Series, alt: pd.Series, side_cost: float) -> pd.Series:
    e = e.reindex(book.index).fillna(1.0)
    switch = e.diff().abs().fillna(0) * (side_cost + GOLD_SIDE_COST)
    return e * book + (1 - e) * alt.reindex(book.index).fillna(0) - switch


def stats(r: pd.Series) -> dict:
    eq = (1 + r).cumprod()
    return {"cagr": round(float(eq.iloc[-1] ** (12 / len(r)) - 1), 3),
            "sharpe": round(float(r.mean() / r.std() * np.sqrt(12)), 2),
            "max_dd": round(float((eq / eq.cummax() - 1).min()), 3), "months": len(r)}


def gate(runs: dict[int, pd.Series], cross: pd.Series, split: str = "2020-01-01", start: str = "2015-01-01") -> dict:
    """README gate on monthly returns: OOS (N picked on data before split), walk-forward N (prior 4y),
    block-bootstrap Monte Carlo (1y), cross-bucket (same rules on another liquidity bucket)."""
    runs = {k: v.loc[start:] for k, v in runs.items()}
    n_best = max(runs, key=lambda n: stats(runs[n].loc[:split])["sharpe"])
    oos = stats(runs[n_best].loc[split:])
    wf = []
    for y in range(int(start[:4]) + 2, 2027):
        n = max(runs, key=lambda k: stats(runs[k].loc[f"{y - 4}":f"{y - 1}"])["sharpe"])
        wf.append(runs[n].loc[f"{y}"])
    wf = pd.concat(wf)
    yearly = (1 + wf).groupby(wf.index.year).prod() - 1
    term = block_bootstrap(wf.to_numpy(), 12, 5000, 3)
    cr = stats(cross.loc[start:])
    out = {
        "oos": {"N": n_best, **oos, "pass": oos["sharpe"] > 0.5 and oos["cagr"] > 0},
        "walk_forward": {**stats(wf), "positive_years": f"{(yearly > 0).sum()}/{len(yearly)}",
                         "pass": stats(wf)["sharpe"] > 0.5 and (yearly > 0).mean() >= 0.6},
        "monte_carlo": {"p_loss_1y": round(float((term < 0).mean()), 3), "p05_1y": round(float(np.percentile(term, 5)), 3),
                        "pass": bool((term < 0).mean() < 0.2 and np.percentile(term, 5) > -0.3)},
        "cross_bucket": {**cr, "pass": cr["sharpe"] > 0.5},
        "yearly_wf": {int(k): round(float(v), 3) for k, v in yearly.items()},
    }
    out["passed"] = sum(out[k]["pass"] for k in ("oos", "walk_forward", "monte_carlo", "cross_bucket"))
    return out
