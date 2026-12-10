"""Candidate from 03_market_facts: daily trend (time-series momentum) on crypto perps + vol targeting.
Run through the README gate: 4 stress tests (need 3/4) and CAGR >= 2x benchmark.
Pre-2020 BTC (spot, Yahoo) is never used for parameter choice -> a genuinely untouched holdout."""
import json, sys, warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ps.backtest import (cross_asset, deflated, monte_carlo, oos_test, run, summary, walk_forward)
from ps.data import CRYPTO, crypto_funding, crypto_klines, daily

GRID = [10, 20, 30, 60, 90, 120, 180]
SPLIT = "2024-01-01"
TARGET_VOL, MAX_LEV = 0.6, 2.0


def vol_scale(close):
    vol = np.log(close).diff().rolling(30).std() * np.sqrt(365)
    return (TARGET_VOL / vol).clip(upper=MAX_LEV)


def long_flat(close, lb):
    return (np.log(close).diff(lb) > 0).astype(float) * vol_scale(close)


def long_short(close, lb):
    return np.sign(np.log(close).diff(lb)) * vol_scale(close)


def perp_daily(sym):
    c = crypto_klines(sym)["close"].resample("1D").last().dropna()
    f = crypto_funding(sym).resample("1D").sum().reindex(c.index).fillna(0)
    return c.tz_localize(None), f.tz_localize(None)


btc, btc_f = perp_daily("BTCUSDT")
others = {s[:3]: perp_daily(s) for s in CRYPTO if s != "BTCUSDT"}
nifty = daily("NIFTY")["close"]
btc_spot_pre = daily("BTC")["close"].loc[:"2019-12-31"]

report = {}
for name, sig in [("long_flat", long_flat), ("long_short", long_short)]:
    oos = oos_test(btc, sig, GRID, SPLIT, btc_f)
    wf, wf_r = walk_forward(btc, sig, GRID, funding=btc_f)
    mc = monte_carlo(wf_r)
    xa = cross_asset(others, sig, oos["param"])
    pre = summary(run(btc_spot_pre, sig(btc_spot_pre, oos["param"])))
    passed = sum(t["pass"] for t in (oos, wf, mc, xa))

    trial_srs = [run(btc, s(btc, p), btc_f).pipe(lambda r: r.mean() / r.std())
                 for s in (long_flat, long_short) for p in GRID]
    oos_r = run(btc, sig(btc, oos["param"]), btc_f).loc[SPLIT:]
    bh_btc = summary(btc.loc[SPLIT:].pct_change().dropna())
    bh_nifty = summary(nifty.loc[SPLIT:].pct_change().dropna())
    report[name] = {
        "oos": oos, "walk_forward": wf, "monte_carlo": mc, "cross_asset": xa,
        "untouched_2014_2019_btc": pre,
        "stress_tests_passed": f"{passed}/4", "gate_3_of_4": passed >= 3,
        "deflated_sharpe_prob": deflated(oos_r, trial_srs),
        "benchmark_btc_buyhold_oos": bh_btc, "benchmark_nifty_buyhold_oos": bh_nifty,
        "beats_2x_btc": oos["cagr"] >= 2 * bh_btc["cagr"], "beats_2x_nifty": oos["cagr"] >= 2 * bh_nifty["cagr"],
    }

rnd = lambda o: {k: rnd(v) for k, v in o.items()} if isinstance(o, dict) else bool(o) if isinstance(o, (bool, np.bool_)) else round(float(o), 3) if isinstance(o, (float, np.floating)) else o
out = rnd(report)
(ROOT / "results" / "strategy_validation.json").write_text(json.dumps(out, indent=2, default=str))
print(json.dumps(out, indent=2, default=str))
