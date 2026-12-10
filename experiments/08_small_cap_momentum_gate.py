"""Deployable version of the 07 finding for a Rs 1 lakh account, through the README gate.

Rules (fixed in advance, no optimisation beyond N in {10, 15, 20}):
  universe : EQ stocks, price >= Rs 10, 60d median traded value Rs 1-10 cr  (small-trader zone)
  score    : average rank of 12-1m momentum and nearness to 52-week high
  hold     : top-N equal weight, monthly; keep a holding while it stays in the top 30% (buffer cuts turnover)
  costs    : Rs 1L / N per position -> nse_delivery(position) + estimated spread per side
Gate: OOS (2013-19 pick N, 2020-26 test), walk-forward on N, block-bootstrap Monte Carlo,
      cross-asset = same rules on the mid bucket (Rs 10-100 cr). Benchmark: Nifty 50 (price) and bucket EW.
"""
import json, sys, warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ps.costs import nse_delivery
from ps.data import daily, nse_bhavcopy
from ps.stats import block_bootstrap, hac_t

b = nse_bhavcopy()
b = b[(b.series == "EQ") & (b.prevclose > 0) & (b.close > 0)].drop_duplicates(["date", "symbol"])
P = lambda c: b.pivot(index="date", columns="symbol", values=c).sort_index()
close, prev, high, low, value = P("close"), P("prevclose"), P("high"), P("low"), P("value")
ret = (close / prev - 1).where(lambda x: x.abs() <= 0.25)
logp = np.log(1 + ret.fillna(0)).cumsum().where(close.notna())
adv = value.rolling(60, min_periods=40).median()
eta = (np.log(high) + np.log(low)) / 2
c = np.log(close)
spread = np.sqrt((4 * ((c - eta) * (c - eta.shift(-1))).shift(1)).clip(lower=0).rolling(60, min_periods=40).mean())

me = close.groupby(close.index.to_period("M")).apply(lambda x: x.index[-1]).tolist()
lp = logp.loc[me]
mom = lp.shift(1) - lp.shift(12)
hi52 = (logp - logp.rolling(250, min_periods=200).max()).loc[me]
fwd = np.exp(lp.shift(-1) - lp) - 1
fwd = fwd.where(fwd.notna() | close.loc[me].isna(), 0.0)      # traded at t but no t+1 price (delisted/suspended): assume exit flat
px_ok = close.loc[me] >= 10
adv_me, spr_me = adv.loc[me], spread.loc[me]


def backtest(lo: float, hi: float, n: int) -> tuple[pd.Series, pd.Series]:
    inb = px_ok & (adv_me >= lo) & (adv_me < hi)
    score = (mom.where(inb).rank(axis=1, pct=True) + hi52.where(inb).rank(axis=1, pct=True)) / 2
    held, out, ew = [], [], []
    pos_cost = nse_delivery(100_000 / n) / 2                           # per side, statutory + DP at Rs 1L/N
    for t in score.index[12:-1]:
        s = score.loc[t].dropna()
        if len(s) < 5 * n:
            continue
        keep = [h for h in held if h in s.index and s[h] >= s.quantile(0.7)]
        new = [x for x in s.sort_values(ascending=False).index if x not in keep][: n - len(keep)]
        port = keep + new
        traded = len(set(port) ^ set(held))                            # buys + sells
        cost = traded / n * (pos_cost + spr_me.loc[t, port].median() / 2)
        out.append((t, fwd.loc[t, port].mean() - cost))
        ew.append((t, fwd.loc[t].where(inb.loc[t]).mean()))
        held = port
    return pd.Series(dict(out)), pd.Series(dict(ew))


def stats(r: pd.Series) -> dict:
    cagr = (1 + r).prod() ** (12 / len(r)) - 1
    eq = (1 + r).cumprod()
    return {"cagr": round(cagr, 3), "sharpe": round(r.mean() / r.std() * np.sqrt(12), 2),
            "max_dd": round(float((eq / eq.cummax() - 1).min()), 3), "months": len(r)}


SMALL, MID = (1e7, 10e7), (10e7, 100e7)
GRID = (10, 15, 20)
runs = {n: backtest(*SMALL, n) for n in GRID}
nifty_m = daily("NIFTY")["close"].resample("ME").last().pct_change()
out = {}

# 1. OOS
SPLIT = pd.Timestamp("2020-01-01")
n_best = max(GRID, key=lambda n: stats(runs[n][0].loc[:SPLIT])["sharpe"])
oos = runs[n_best][0].loc[SPLIT:]
oos_s = stats(oos)
out["oos"] = {"N": n_best, **oos_s, "pass": oos_s["sharpe"] > 0.5 and oos_s["cagr"] > 0}

# 2. Walk-forward: each year pick N on prior 4 years
wf = []
for y in range(2017, 2027):
    tr = lambda n: runs[n][0].loc[f"{y-4}-01-01":f"{y-1}-12-31"]
    n = max(GRID, key=lambda k: stats(tr(k))["sharpe"])
    wf.append(runs[n][0].loc[f"{y}-01-01":f"{y}-12-31"])
wf_r = pd.concat(wf)
yearly = (1 + wf_r).groupby(wf_r.index.year).prod() - 1
out["walk_forward"] = {**stats(wf_r), "positive_years": f"{(yearly > 0).sum()}/{len(yearly)}",
                       "pass": stats(wf_r)["sharpe"] > 0.5 and (yearly > 0).mean() >= 0.6}

# 3. Monte Carlo (block bootstrap of monthly returns, 12-month horizon)
term = block_bootstrap(wf_r.to_numpy(), 12, 5000, 3)
out["monte_carlo"] = {"p_loss_1y": round(float((term < 0).mean()), 3), "p05_1y": round(float(np.percentile(term, 5)), 3),
                      "pass": bool((term < 0).mean() < 0.2 and np.percentile(term, 5) > -0.3)}

# 4. Cross-asset: same rules on mid-liquidity bucket
mid_r, _ = backtest(*MID, n_best)
out["cross_asset_mid_bucket"] = {**stats(mid_r), "pass": stats(mid_r)["sharpe"] > 0.5}

passed = sum(out[k]["pass"] for k in ("oos", "walk_forward", "monte_carlo", "cross_asset_mid_bucket"))
r_all, ew_all = runs[n_best]
ex = (r_all - ew_all).dropna()
nf = nifty_m.reindex(oos.index, method="nearest")
out["summary"] = {
    "gate": f"{passed}/4", "gate_ok": passed >= 3,
    "full_2013_2026": stats(r_all), "bucket_EW_full": stats(ew_all.dropna()),
    "excess_vs_bucket_EW_ann": round(ex.mean() * 12, 3), "excess_t": round(hac_t(ex.to_numpy(), 3), 2),
    "nifty50_price_oos": stats(nf.dropna()),
    "oos_multiple_of_nifty_cagr": round(oos_s["cagr"] / stats(nf.dropna())["cagr"], 2),
    "yearly_walk_forward": {int(k): round(v, 3) for k, v in yearly.items()},
}
(ROOT / "results" / "small_cap_momentum_gate.json").write_text(json.dumps(out, indent=2, default=lambda o: bool(o) if isinstance(o, np.bool_) else float(o)))
print(json.dumps(out, indent=2, default=lambda o: bool(o) if isinstance(o, np.bool_) else float(o)))
