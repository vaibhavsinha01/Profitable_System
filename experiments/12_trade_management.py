"""Trade / risk / execution management for S1-B (pre-registered 2026-12-12), with the daily simulator (ps.sim).

Base M0: S1-B, N=20, equal weight, exits only at the monthly rebalance, fills at the next day's close,
         monthly overlay (exposure decided at month-end) into gold.
Each variant changes ONE thing:
  sizing     M1  inverse 60d-vol weights (capped at 2x equal weight)
  risk       M2  fixed stop 3 x ATR20 below entry           (Kaminski-Lo [19]: stops can help momentum)
             M3  trailing stop 3 x ATR20 below the highest close since entry
             M4  take-profit at +6 x ATR20                  (momentum theory: capping winners should hurt)
             M5  weekly signal exit: score percentile < 50%  ("exit if the opposite signal appears")
             M6  overlay checked DAILY instead of at month-end (regime/vol exits as soon as they trigger)
  execution  X1  fill at next day's open      X2  at the typical price (H+L+C)/3 ~ day VWAP
             X3  slippage stress: 2x the estimated spread
Adopt a change only if it improves BOTH Sharpe and max drawdown vs M0 in BOTH halves (2015-19, 2020-26).
All runs include Angel delivery brokerage min(Rs 20, 0.1%) per order on a Rs 1 lakh account.
"""
import json, sys, warnings
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ps import s1b
from ps.books import Universe, gold_forward, overlay_exposure, apply_overlay, stats
from ps.costs import nse_delivery
from ps.data import daily
from ps.panel import SMALL, rebalance_days
from ps.sim import Rules, simulate, to_monthly

START, SPLIT = "2015-01-01", "2020-01-01"
u = Universe(SMALL)
comp = s1b.daily_components(u.p)
score_m = s1b.score(comp, u.ok)
wide_ok = s1b.eligible(u.p, (1e7, 100e7))                                  # weekly check: rank within Rs 1-100 cr
wk = u.idx[rebalance_days(u.idx, "W")]
score_w = s1b.score(comp, wide_ok.loc[wk]).rank(axis=1, pct=True)
gold_m = gold_forward(u)
gold_d = (daily("GOLD")["close"] * daily("USDINR")["close"]).reindex(u.idx).ffill().pct_change().fillna(0)
side = nse_delivery(100_000 / 20) / 2


def with_overlay(book_d: pd.Series, daily_overlay: bool = False) -> pd.Series:
    if not daily_overlay:
        return apply_overlay(to_monthly(u, book_d), overlay_exposure(u, book_d.reindex(u.idx).fillna(0)), gold_m, side)
    e = pd.Series(s1b.exposure(book_d.reindex(u.idx).fillna(0), u.index_level), index=u.idx).shift(1).fillna(1.0)
    r = e * book_d.reindex(u.idx).fillna(0) + (1 - e) * gold_d - e.diff().abs().fillna(0) * (side + 0.001)
    return to_monthly(u, r)


def summary(m: pd.Series) -> dict:
    m = m.loc[START:]
    h1, h2 = m.loc[:"2019"], m.loc[SPLIT:]
    eq = (1 + m).cumprod()
    roll = ((1 + m).rolling(12).apply(np.prod, raw=True) - 1).dropna()
    return {"full": stats(m), "h1": stats(h1), "h2": stats(h2),
            "worst_12m": round(float(roll.min()), 3), "pct_12m_positive": round(float((roll > 0).mean()), 2)}


base = Rules(n=20)
variants = {
    "M0_base": (base, False), "M1_invvol": (replace(base, sizing="invvol"), False),
    "M2_stop3atr": (replace(base, stop_atr=3), False), "M3_trail3atr": (replace(base, trail_atr=3), False),
    "M4_tp6atr": (replace(base, tp_atr=6), False), "M5_signal_exit": (replace(base, signal_exit=0.5), False),
    "M6_daily_overlay": (base, True),
    "X1_open": (replace(base, exec_px="open"), False), "X2_typical": (replace(base, exec_px="typical"), False),
    "X3_slip2x": (replace(base, slip_mult=2.0), False),
}
out = {}
for name, (rules, daily_ovl) in variants.items():
    book_d = simulate(u, score_m, score_w if rules.signal_exit is not None else None, rules)
    out[name] = summary(with_overlay(book_d, daily_ovl))
    f, a, b = out[name]["full"], out[name]["h1"], out[name]["h2"]
    print(f"{name:<17} 2015-26 CAGR {f['cagr']:+.1%} Sh {f['sharpe']:.2f} DD {f['max_dd']:.0%} | 2015-19 Sh {a['sharpe']:.2f} "
          f"DD {a['max_dd']:.0%} | 2020-26 Sh {b['sharpe']:.2f} DD {b['max_dd']:.0%} | worst 12m {out[name]['worst_12m']:+.0%}",
          flush=True)

b0 = out["M0_base"]
for name, r in out.items():
    if name == "M0_base":
        continue
    better = all(r[h]["sharpe"] > b0[h]["sharpe"] and r[h]["max_dd"] > b0[h]["max_dd"] for h in ("h1", "h2"))
    r["adopt"] = bool(better and not name.startswith("X"))
print("adopted:", [k for k, v in out.items() if v.get("adopt")] or "none -> keep M0 rules")
(ROOT / "results" / "trade_management.json").write_text(json.dumps(out, indent=1))
