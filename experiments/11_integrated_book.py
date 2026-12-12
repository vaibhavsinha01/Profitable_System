"""Integrate the survivors of experiments/09 (idea screen) and 10 (regime filters) into the S1 book, then run
the README gate (pre-registered 2026-12-12, equal-weight ranks, nothing fitted).

Survivors (incremental over S1, BH-FDR, positive in both halves):
  ABN_DELIV  20d minus 120d average delivery %          (derived, India)          monthly incr t 5.2
  SEAS       same-calendar-month return, past 5 years    (Heston-Sadka)            monthly incr t 4.7
  RSI14      low RSI(14) among candidates (pullback)     (classic indicator, used contrarian) incr t 2.5 / 5.9 weekly
  MAX21      exclude top-20% max daily return, last 21d  (lottery filter)          weekly incr t 3.0
Overlay: R4xR1 + gold (experiments/10): exposure = min(1, 20%/book vol) x (0.5 if bucket < 200d avg).

Variants: A = S1 (MOM12_1 + HI52) | B = A + MAX filter | C = rank-average of MOM, HI52, ABN_DELIV, SEAS, RSI14
          | D = C + MAX filter. Each with N in {10, 15, 20}, with and without the overlay.
Gate on 2015-26 (overlay needs history). Cross-bucket = same rules on Rs 10-100 cr/day stocks.
Deflated Sharpe counts every trial run in experiments 09-11.
"""
import json, sys, warnings
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats as sst

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ps.books import Universe, apply_overlay, gate, gold_forward, overlay_exposure, run_book, stats
from ps.costs import nse_delivery
from ps.panel import MID, SMALL, delivery_pct
from ps.stats import deflated_sharpe

TRIALS_BEFORE = 35 + 18 + 24 + 10  # exp 09 tests + exp 10 overlay x alt + first exp 11 run (pre ETF fix) + exp 12 variants
START = "2015-01-01"


def signals(u: Universe) -> dict[str, pd.DataFrame]:
    p = u.p
    logp, ret = p["logp"], p["ret"]
    r0 = ret.fillna(0)
    gain, loss = r0.clip(lower=0).where(ret.notna()), (-r0.clip(upper=0)).where(ret.notna())
    rsi = 100 - 100 / (1 + gain.ewm(alpha=1 / 14, adjust=False).mean() / loss.ewm(alpha=1 / 14, adjust=False).mean())
    dp = delivery_pct()
    m = logp.iloc[u.reb].diff()
    lags = pd.concat([m.shift(k) for k in (11, 23, 35, 47, 59)])
    seas = lags.groupby(level=0).mean().where(lags.notna().groupby(level=0).sum() >= 3)
    return {
        "MOM": u.sample(logp.shift(21) - logp.shift(252)),
        "HI52": u.sample(logp - logp.rolling(250, min_periods=200).max()),
        "ABN_DELIV": u.sample(dp.rolling(20, min_periods=10).mean() - dp.rolling(120, min_periods=60).mean()),
        "SEAS": seas.reindex(u.d).where(u.ok),
        "RSI": u.sample(-rsi),
        "MAX": u.sample(-ret.rolling(21, min_periods=15).max()),
    }


def scores(sig: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    rk = {k: v.rank(axis=1, pct=True) for k, v in sig.items()}
    base = (rk["MOM"] + rk["HI52"]) / 2
    # missing components (e.g. no delivery row, < 3 years for SEAS) are skipped in the average, not penalised
    comp = pd.concat([rk[k] for k in ("MOM", "HI52", "ABN_DELIV", "SEAS", "RSI")], keys=range(5)).groupby(level=1).mean()
    comp = comp.reindex(base.index).where(base.notna())
    lottery = rk["MAX"] <= 0.2
    return {"A": base, "B": base.where(~lottery), "C": comp, "D": comp.where(~lottery)}


small, mid = Universe(SMALL), Universe(MID)
gold_s, gold_m = gold_forward(small), gold_forward(mid)
sc_small, sc_mid = scores(signals(small)), scores(signals(mid))
out, sharpe_trials, wf_series = {}, [], {}
for v in ("A", "B", "C", "D"):
    raw, ovl = {}, {}
    for n in (10, 15, 20):
        book, bd = run_book(small, sc_small[v], n)
        raw[n] = book
        ovl[n] = apply_overlay(book, overlay_exposure(small, bd), gold_s, nse_delivery(100_000 / n) / 2)
        for r in (raw[n], ovl[n]):
            r = r.loc[START:]
            sharpe_trials.append(r.mean() / r.std())
    res = {}
    for label, runs in (("no_overlay", raw), ("overlay_gold", ovl)):
        n_pick = max(runs, key=lambda n: stats(runs[n].loc[START:"2019"])["sharpe"])
        mbook, mbd = run_book(mid, sc_mid[v], n_pick)
        cross = mbook if label == "no_overlay" else apply_overlay(
            mbook, overlay_exposure(mid, mbd), gold_m, nse_delivery(100_000 / n_pick) / 2)
        g = gate(runs, cross, start=START)
        res[label] = {"full_2015_26_N10": stats(runs[10].loc[START:]), **g}
        print(f"{v} {label:<12} gate {g['passed']}/4 | OOS N{g['oos']['N']} CAGR {g['oos']['cagr']:+.1%} Sh {g['oos']['sharpe']} "
              f"DD {g['oos']['max_dd']:.0%} | WF CAGR {g['walk_forward']['cagr']:+.1%} Sh {g['walk_forward']['sharpe']} "
              f"DD {g['walk_forward']['max_dd']:.0%} yrs+ {g['walk_forward']['positive_years']} | MC P(loss) "
              f"{g['monte_carlo']['p_loss_1y']:.0%} p5 {g['monte_carlo']['p05_1y']:+.0%} | cross Sh {g['cross_bucket']['sharpe']}",
              flush=True)
        wf_series[(v, label)] = g
    out[v] = res

# Deflated Sharpe of the best walk-forward result against every trial run in experiments 09-11
best = max(out, key=lambda v: out[v]["overlay_gold"]["walk_forward"]["sharpe"])
n_trials = TRIALS_BEFORE + len(sharpe_trials)
sr_m = out[best]["overlay_gold"]["walk_forward"]["sharpe"] / np.sqrt(12)
months = out[best]["overlay_gold"]["walk_forward"]["months"]
dsr = deflated_sharpe(sr_m, months, n_trials, sr_var_trials=float(np.var(sharpe_trials)))
nifty = __import__("ps.data", fromlist=["daily"]).daily("NIFTY")["close"].resample("ME").last().pct_change().loc["2020":]
out["summary"] = {"best_variant": best, "n_trials_total": n_trials, "deflated_sharpe_best_wf": round(dsr, 3),
                  "sr_trial_std_monthly": round(float(np.std(sharpe_trials)), 3),
                  "nifty50_2020_26": stats(nifty.dropna())}
print(json.dumps(out["summary"], indent=1))
(ROOT / "results" / "integrated_book.json").write_text(json.dumps(out, indent=1, default=float))
