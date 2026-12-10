"""Indian markets, tested with the same rigour as crypto (removes the 'free crypto data' bias).

A. Nifty variance risk premium: is option *selling* structurally paid? (India VIX vs realised vol, 2008-2026)
   + short ATM straddle proxy, weekly and monthly, net of costs, with VIX haircut (VIX > ATM IV due to skew).
B. NSE cash-segment cross-sectional momentum (delivery, swing days-months, fits Rs 1 lakh).
   Universe = current Nifty 100 (survivorship-biased) -> compared against equal-weight of the SAME universe,
   so the bias cancels in the excess return. Cross-asset check on Nifty Midcap 100.
"""
import json, sys, warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ps.backtest import summary
from ps.data import daily, nse_closes
from ps.stats import block_bootstrap, hac_t

out = {}

# ───────────────────────── A. Variance risk premium ─────────────────────────
nifty = daily("NIFTY")["close"]
vix = daily("INDIAVIX")["close"].reindex(nifty.index).ffill()
lr = np.log(nifty).diff()


def straddle_pnl(days: int, haircut: float) -> pd.Series:
    """Sell ATM straddle at close, hold `days` trading days. P&L as fraction of spot (non-overlapping)."""
    t = days / 252
    iv = vix / 100 * (1 - haircut)
    premium = 0.8 * iv * np.sqrt(t)                      # ATM straddle ~ 0.8 * sigma * sqrt(T) * S
    move = (nifty.shift(-days) / nifty - 1).abs()
    cost = premium * 0.02 + 0.0004                       # 2% of premium (spread+STT 0.15%+exch) + brokerage/slip
    pnl = (premium - move - cost).iloc[::days].dropna()  # non-overlapping entries
    return pnl


implied_var = (vix / 100) ** 2 * 21 / 252
realised_var = (lr ** 2).rolling(21).sum().shift(-21)
vrp = (implied_var - realised_var).dropna()
mid = vrp.index[len(vrp) // 2]
out["vrp_var_units"] = {
    "share_of_months_implied>realised": round(float((vrp.iloc[::21] > 0).mean()), 3),
    "t_H1": round(hac_t(vrp.loc[:mid].to_numpy(), 25), 2),
    "t_H2": round(hac_t(vrp.loc[mid:].to_numpy(), 25), 2),
}
for days, label in [(5, "weekly"), (21, "monthly")]:
    for hc in (0.0, 0.10, 0.20):
        p = straddle_pnl(days, hc)
        m = p.index[len(p) // 2]
        per_yr = 252 / days
        out[f"short_straddle_{label}_ivhaircut{int(hc*100)}"] = {
            "mean_pnl_pct_spot": round(p.mean() * 100, 3),
            "win_rate": round(float((p > 0).mean()), 3),
            "t_H1": round(hac_t(p.loc[:m].to_numpy(), 2), 2), "t_H2": round(hac_t(p.loc[m:].to_numpy(), 2), 2),
            "worst_pct_spot": round(p.min() * 100, 2), "worst_date": str(p.idxmin().date()),
            "sharpe_ann": round(p.mean() / p.std() * np.sqrt(per_yr), 2), "n": len(p),
        }

# ───────────────────────── B. NSE cross-sectional momentum ─────────────────────────
COST = 0.002          # per unit turnover: STT 0.1% + stamp 0.015% + exch/SEBI/GST ~0.005% + DP ~Rs15/scrip + slippage
TOP_N = 10


def momentum_portfolio(px: pd.DataFrame, lookback: int, skip: int = 21) -> tuple[pd.Series, pd.Series]:
    """Monthly rebalance into top-N by (lookback, skip) momentum. Returns (strategy, equal-weight universe)."""
    ret = px.pct_change(fill_method=None)
    score = px.shift(skip) / px.shift(lookback) - 1
    month_ends = px.resample("ME").last().index
    rebal = [px.index[px.index.get_indexer([d], method="ffill")[0]] for d in month_ends if d >= px.index[0]]
    w = pd.DataFrame(np.nan, index=px.index, columns=px.columns)
    for d in rebal:
        s = score.loc[d].dropna()
        if len(s) >= 3 * TOP_N:
            w.loc[d] = 0.0
            w.loc[d, s.nlargest(TOP_N).index] = 1.0 / TOP_N
    w = w.ffill().fillna(0)
    turnover = w.diff().abs().sum(axis=1)
    strat = (w.shift(1) * ret).sum(axis=1) - turnover * COST
    ew = ret.where(px.shift(lookback).notna()).mean(axis=1)
    start = w.index[w.sum(axis=1) > 0][0]
    return strat.loc[start:], ew.loc[start:]


GRID = [63, 126, 189, 252]
large, mid_px = nse_closes("ind_nifty100list"), nse_closes("ind_niftymidcap100list")


def sharpe_of(r):
    return r.mean() / r.std() * np.sqrt(252)


# OOS: pick lookback on 2010-2018, test 2019-2026
SPLIT = "2019-01-01"
best = max(GRID, key=lambda lb: sharpe_of(momentum_portfolio(large.loc[:SPLIT], lb)[0]))
s_all, ew_all = momentum_portfolio(large, best)
oos, oos_ew = s_all.loc[SPLIT:], ew_all.loc[SPLIT:]
ex = (oos - oos_ew)
oos_sum = summary(oos)
out["momentum_oos"] = {"lookback": best, **{k: round(v, 3) for k, v in oos_sum.items()},
                       "excess_vs_EW_ann": round(ex.mean() * 252, 3), "excess_t": round(hac_t(ex.to_numpy(), 10), 2),
                       "pass": oos_sum["sharpe"] > 0.5 and oos_sum["cagr"] > 0}

# Walk-forward: 3y train / 1y test
folds, pieces = [], []
for y in range(2012, 2027):
    tr = large.loc[f"{y-3}-01-01":f"{y}-01-01"]
    lb = max(GRID, key=lambda g: sharpe_of(momentum_portfolio(tr, g)[0]))
    s, _ = momentum_portfolio(large.loc[f"{y-2}-01-01":f"{y}-12-31"], lb)
    piece = s.loc[f"{y}-01-01":]
    pieces.append(piece); folds.append(piece.sum() > 0)
wf = pd.concat(pieces)
wf_sum = summary(wf)
out["momentum_walk_forward"] = {**{k: round(v, 3) for k, v in wf_sum.items()}, "pos_folds": round(float(np.mean(folds)), 2),
                                "pass": wf_sum["sharpe"] > 0.5 and np.mean(folds) >= 0.6}

term = block_bootstrap(wf.to_numpy(), 252, 5000, 20)
out["momentum_monte_carlo"] = {"p_loss_1y": round(float((term < 0).mean()), 3), "p05_1y": round(float(np.percentile(term, 5)), 3),
                               "pass": bool((term < 0).mean() < 0.2 and np.percentile(term, 5) > -0.3)}

ms, mew = momentum_portfolio(mid_px, best)
mex = ms - mew
out["momentum_cross_asset_midcap"] = {**{k: round(v, 3) for k, v in summary(ms).items()},
                                      "excess_vs_EW_ann": round(mex.mean() * 252, 3), "excess_t": round(hac_t(mex.to_numpy(), 10), 2),
                                      "pass": summary(ms)["sharpe"] > 0.5}
gate = sum(out[k]["pass"] for k in ["momentum_oos", "momentum_walk_forward", "momentum_monte_carlo", "momentum_cross_asset_midcap"])
nifty_oos = summary(nifty.loc[SPLIT:].pct_change().dropna())
out["momentum_gate"] = {"passed": f"{gate}/4", "ok": gate >= 3,
                        "nifty50_buyhold_oos_cagr": round(nifty_oos["cagr"], 3),
                        "beats_2x_nifty": oos_sum["cagr"] >= 2 * nifty_oos["cagr"]}

(ROOT / "results" / "india_markets.json").write_text(json.dumps(out, indent=2, default=lambda o: bool(o) if isinstance(o, np.bool_) else float(o)))
print(json.dumps(out, indent=2, default=lambda o: bool(o) if isinstance(o, np.bool_) else float(o)))
