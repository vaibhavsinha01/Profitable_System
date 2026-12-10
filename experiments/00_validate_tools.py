"""Validate the research tools themselves before trusting any result they produce."""
import sys, warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ps.backtest import run, summary
from ps.data import crypto_klines, daily
from ps.stats import bh_fdr, hac_t, t_to_p

rng = np.random.default_rng(1)
checks = {}

# 1. HAC t-stat: false-positive rate on autocorrelated null (overlapping 16-bar sums of noise) must be ~5%
fp = []
for _ in range(300):
    x = pd.Series(rng.standard_normal(30000)).rolling(16).sum().dropna().to_numpy()
    fp.append(abs(hac_t(x, 20)) > 1.96)
checks["hac_false_positive_rate n=30k (want ~0.05)"] = round(float(np.mean(fp)), 3)
naive = [abs(x.mean() / (x.std() / np.sqrt(len(x)))) > 1.96
         for x in (pd.Series(rng.standard_normal(3000)).rolling(16).sum().dropna().to_numpy() for _ in range(300))]
checks["naive_t_false_positive_rate (shows why HAC matters)"] = round(float(np.mean(naive)), 3)

# 2. BH-FDR: on 1000 pure-null p-values it should find ~0 discoveries
checks["bh_discoveries_on_null (want ~0)"] = int(bh_fdr(rng.uniform(size=1000)).sum())

# 3. Backtest honesty
btc = crypto_klines("BTCUSDT")["close"].resample("1D").last().dropna()
bh = summary(run(btc, pd.Series(1.0, index=btc.index)))
raw = summary(btc.pct_change().dropna())
checks["buyhold_cagr_vs_raw (want ~equal)"] = (round(bh["cagr"], 4), round(raw["cagr"], 4))
same_bar = np.sign(btc.pct_change())                  # uses bar t's return -> must NOT earn bar t's return
checks["same_bar_signal_sharpe (run() lags pos: want ~0, NOT huge)"] = round(summary(run(btc, same_bar))["sharpe"], 2)
rand = pd.Series(rng.choice([-1.0, 1.0], len(btc)), index=btc.index)
checks["random_signal_sharpe (want <=0 after costs)"] = round(summary(run(btc, rand))["sharpe"], 2)

# 4. Data cross-check: Binance perp vs Yahoo spot daily returns
y = daily("BTC")["close"]
y.index = pd.to_datetime(y.index).tz_localize(None)
b = btc.copy(); b.index = b.index.tz_localize(None).normalize()
j = pd.concat([b.pct_change(), y.pct_change()], axis=1).dropna()
checks["perp_vs_spot_daily_return_corr (want >0.99)"] = round(float(j.corr().iloc[0, 1]), 4)

for k, v in checks.items():
    print(f"{k:70s} {v}")
