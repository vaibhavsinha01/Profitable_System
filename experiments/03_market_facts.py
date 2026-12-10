"""Market-level 'facts' that traders assume. Each is tested with HAC t-stats, multiple-testing corrected,
and must hold in BOTH halves of the sample to count. Crypto 15m 2020-2026, daily assets 2007-2026."""
import sys, warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ps.data import CRYPTO, DAILY, crypto_funding, crypto_klines, daily
from ps.stats import bh_fdr, hac_t, t_to_p

rows = []  # (fact, asset, half, effect, t)


def halves(s: pd.Series):
    mid = s.index[len(s) // 2]
    return {"H1": s.loc[:mid], "H2": s.loc[mid:]}


def add(fact, asset, x: pd.Series, lags, scale=1e4):
    """x: per-observation series whose mean is the effect. Tested per half."""
    for half, xs in halves(x.dropna()).items():
        rows.append((fact, asset, half, xs.mean() * scale, hac_t(xs.to_numpy(), lags)))


for sym in CRYPTO:
    k = crypto_klines(sym)
    r = np.log(k["close"]).diff().dropna()
    rz = r / r.rolling(96 * 30, min_periods=500).std()            # vol-normalised
    a = sym[:3]
    # 1. 15m return autocorrelation (lag-1): mean reversion if negative
    add("autocorr_15m_lag1 (x1e4)", a, rz * rz.shift(1), 10)
    # 2. 1h-past -> next 1h (intraday momentum/reversal)
    r4 = np.log(k["close"]).diff(4)
    add("past1h_sign -> next1h ret bps", a, np.sign(r4.shift(4)) * r4, 8)
    # 3. Volatility clustering: |r| autocorr (should be hugely positive)
    az = (r.abs() - r.abs().rolling(2000).mean()) / r.abs().rolling(2000).std()
    add("abs_return_autocorr (x1e4)", a, az * az.shift(1), 20)
    # 4. Hour-of-day effect (UTC) - 24 tests per asset
    for h in range(24):
        add(f"hour_{h:02d}UTC mean ret bps", a, r[r.index.hour == h], 2)
    # 5. Weekend vs weekday
    add("weekend mean 15m ret bps", a, r[r.index.dayofweek >= 5], 4)
    # 6. Funding: high funding -> next 8h return (crowded longs get squeezed?)
    f = crypto_funding(sym)
    p8 = np.log(k["close"]).resample("8h").last()
    fwd8 = (p8.shift(-3) - p8).reindex(f.index, method="ffill")    # next 24h return
    fz = (f - f.rolling(90).mean()) / f.rolling(90).std()
    add("funding_z -> next24h ret (x1e4)", a, fz * fwd8, 6)
    add("mean funding per 8h bps (carry for shorts)", a, f, 30)

# 7. Daily time-series momentum (Moskowitz-Ooi-Pedersen) and 1-day reversal, multi-asset
for name in DAILY:
    d = daily(name)["close"]
    r = np.log(d).diff()
    for lb in (20, 60, 120, 250):
        sig = np.sign(np.log(d).diff(lb)).shift(1)
        add(f"TSMOM {lb}d sign -> next-day ret bps", name, sig * r, 5)
    add("daily lag1 autocorr sign -> ret bps", name, np.sign(r.shift(1)) * r, 5)

df = pd.DataFrame(rows, columns=["fact", "asset", "half", "effect", "t"])
df["p"] = t_to_p(df["t"])
df["bh"] = bh_fdr(df["p"].fillna(1).to_numpy())
w = df.pivot_table(index=["fact", "asset"], columns="half", values=["effect", "t", "bh"], aggfunc="first")
w.columns = [f"{a}_{b}" for a, b in w.columns]
w["holds_both_halves"] = (w["bh_H1"].astype(bool) & w["bh_H2"].astype(bool) & (np.sign(w["t_H1"]) == np.sign(w["t_H2"])))
w = w.reset_index()
w.to_csv(ROOT / "results" / "market_facts.csv", index=False)

print(f"{len(df)} tests; BH-significant: {df.bh.sum()}; facts holding in both halves: {w.holds_both_halves.sum()}\n")
summ = (w.assign(fam=w.fact.str.replace(r"hour_\d\dUTC", "hour_XX", regex=True))
          .groupby("fam").agg(n=("asset", "size"), robust=("holds_both_halves", "sum")))
print(summ.to_string(), "\n")
print(w[w.holds_both_halves][["fact", "asset", "effect_H1", "t_H1", "effect_H2", "t_H2"]].round(2).to_string(index=False))
