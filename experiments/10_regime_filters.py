"""Regime / exposure filters on the S1 small-cap momentum book (pre-registered 2026-12-12).

Book: experiments/08 rules (Rs 1-10 cr bucket, price >= 10, top-10 by avg rank(MOM12_1, HI52), keep while in
the top 30%), but executed at close t+1, valued through BE/BZ series moves, true delistings at last price -10% (ps.panel).
Each month-end t the filter sets equity exposure E (using data <= t); 1-E sits in CASH (0%) or GOLD (INR).

  R0  none                     E = 1
  R1  MA200                    bucket EW index below its 200d average -> E = 0.5
  R2  HMM                      2-state Gaussian HMM on daily bucket-index returns, refit every January on all
                               prior data; FILTERED (not smoothed) P(low-mean state) > 0.5 -> E = 0.5
  R3  JUMP                     statistical jump model (paper 09): features = EWM mean and downside deviation of
                               bucket-index returns at half-lives 5/20/60d, jump penalty 50 (fixed, not tuned),
                               refit every January; online last-state decode; bear centroid -> E = 0.5
  R4  VOLSCALE                 E = min(1, 20% / realised vol of the S1 book's last 126 daily returns) (paper 06)
  R5  DM_BEAR                  bucket index 24-month return < 0 -> E = 0.5 (paper 07)
  R4xR1, R4xR2, R4xR3          product of the two
Common evaluation window 2015-26 (HMM / jump model need 3 years to fit).
"""
import json, sys, warnings
from pathlib import Path

import numpy as np
import pandas as pd
from hmmlearn.hmm import GaussianHMM

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ps.costs import nse_delivery
from ps.data import daily
from ps.panel import SMALL, forward_returns, panel, rebalance_days
from ps.stats import block_bootstrap

N, BUFFER, JUMP_PENALTY, VOL_TARGET, BEAR_E = 10, 0.7, 50.0, 0.20, 0.5
START = "2015-01-01"

p = panel()
close, ret, logp, adv, spread = (p[k] for k in ("close", "ret", "logp", "adv", "spread"))
idx = close.index
reb = rebalance_days(idx, "M")
fwd = forward_returns(logp, reb)
d = fwd.index
inb_daily = (close >= 10) & (adv >= SMALL[0]) & (adv < SMALL[1]) & p["eq"]      # entries only in EQ series
inb = inb_daily.loc[d] & fwd.notna()
mom = (logp.shift(21) - logp.shift(252)).loc[d].where(inb)
hi52 = (logp - logp.rolling(250, min_periods=200).max()).loc[d].where(inb)
score = (mom.rank(axis=1, pct=True) + hi52.rank(axis=1, pct=True)) / 2

# ---------------- S1 book: monthly period returns + daily returns (for vol / regime estimation) ----------------
side_cost = nse_delivery(100_000 / N) / 2
held, book, daily_parts, holdings = [], {}, [], {}
for k, t in enumerate(d):
    s = score.loc[t].dropna()
    if len(s) < 5 * N:
        held = []
        continue
    keep = [h for h in held if h in s.index and s[h] >= s.quantile(BUFFER)]
    port = keep + [x for x in s.sort_values(ascending=False).index if x not in keep][: N - len(keep)]
    traded = len(set(port) ^ set(held))
    book[t] = fwd.loc[t, port].mean() - traded / N * (side_cost + float(spread.loc[t, port].median()) / 2)
    a, b = reb[k] + 2, (reb[k + 1] + 2 if k + 1 < len(reb) else len(idx))
    daily_parts.append(ret.iloc[a:b][port].mean(axis=1))
    holdings[t], held = port, port
book = pd.Series(book)
book_daily = pd.concat(daily_parts).groupby(level=0).last().reindex(idx).fillna(0)

# ---------------- regime inputs ----------------
bucket_ret = ret.where(inb_daily).mean(axis=1).fillna(0)
bucket_idx = np.exp(np.log1p(bucket_ret).cumsum())
gold = (daily("GOLD")["close"] * daily("USDINR")["close"]).reindex(idx).ffill()
gold_fwd = pd.Series(gold.iloc[reb[1:] + 1].to_numpy() / gold.iloc[reb[:-1] + 1].to_numpy() - 1, index=d)

E = {"R0": pd.Series(1.0, index=d)}
E["R1"] = pd.Series(np.where(bucket_idx < bucket_idx.rolling(200).mean(), BEAR_E, 1.0), index=idx).loc[d]
E["R5"] = pd.Series(np.where(bucket_idx / bucket_idx.shift(504) - 1 < 0, BEAR_E, 1.0), index=idx).loc[d]
vol = book_daily.rolling(126, min_periods=100).std() * np.sqrt(252)
E["R4"] = (VOL_TARGET / vol).clip(upper=1).loc[d].fillna(1.0)

# R2: HMM, refit yearly, filtered probability at each month-end
X = bucket_ret.to_numpy()[:, None] * 100
first = idx.searchsorted(pd.Timestamp("2012-07-01"))
hmm_e = pd.Series(1.0, index=d)
for year in range(2015, 2027):
    fit_end = idx.searchsorted(pd.Timestamp(f"{year}-01-01"))
    m = GaussianHMM(2, covariance_type="full", n_iter=300, random_state=0).fit(X[first:fit_end])
    bear = int(np.argmin(m.means_[:, 0]))
    for t in d[(d.year == year)]:
        hmm_e[t] = BEAR_E if m.predict_proba(X[first: idx.get_loc(t) + 1])[-1, bear] > 0.5 else 1.0
E["R2"] = hmm_e

# R3: statistical jump model (Nystrup et al. / paper 09)
feat = pd.concat({f"{k}{h}": f(h) for h in (5, 20, 60) for k, f in {
    "mu": lambda h: bucket_ret.ewm(halflife=h).mean(),
    "dd": lambda h: np.sqrt((bucket_ret.clip(upper=0) ** 2).ewm(halflife=h).mean())}.items()}, axis=1)


def decode(Z: np.ndarray, C: np.ndarray, lam: float) -> np.ndarray:
    """Viterbi-style DP: min sum ||z_t - C_s||^2 + lam * #switches. Last state uses only data <= t."""
    cost = ((Z[:, None, :] - C[None, :, :]) ** 2).sum(-1)
    T, K = cost.shape
    v, back = cost[0].copy(), np.zeros((T, K), int)
    pen = lam * (1 - np.eye(K))
    for i in range(1, T):
        tot = v[:, None] + pen
        back[i] = tot.argmin(0)
        v = tot.min(0) + cost[i]
    s = np.empty(T, int)
    s[-1] = v.argmin()
    for i in range(T - 1, 0, -1):
        s[i - 1] = back[i, s[i]]
    return s


jump_e = pd.Series(1.0, index=d)
for year in range(2015, 2027):
    fit_end = idx.searchsorted(pd.Timestamp(f"{year}-01-01"))
    F_fit = feat.iloc[first:fit_end]
    mu, sd = F_fit.mean(), F_fit.std()
    Z = ((F_fit - mu) / sd).to_numpy()
    s = (Z[:, 2] < 0).astype(int)                                       # init: sign of 20d EWM mean
    for _ in range(30):
        C = np.vstack([Z[s == k].mean(0) if (s == k).any() else Z.mean(0) for k in range(2)])
        s_new = decode(Z, C, JUMP_PENALTY)
        if (s_new == s).all():
            break
        s = s_new
    bear = int(np.argmin(C[:, 2]))
    Z_all = ((feat - mu) / sd).to_numpy()
    for t in d[(d.year == year)]:
        jump_e[t] = BEAR_E if decode(Z_all[first: idx.get_loc(t) + 1], C, JUMP_PENALTY)[-1] == bear else 1.0
E["R3"] = jump_e
for r in ("R1", "R2", "R3"):
    E[f"R4x{r}"] = E["R4"] * E[r]

# ---------------- evaluate ----------------
def stats(r: pd.Series) -> dict:
    eq = (1 + r).cumprod()
    term = block_bootstrap(r.to_numpy(), 12, 5000, 3)
    yr = (1 + r).groupby(r.index.year).prod() - 1
    return {"cagr": round(float(eq.iloc[-1] ** (12 / len(r)) - 1), 3), "sharpe": round(float(r.mean() / r.std() * np.sqrt(12)), 2),
            "max_dd": round(float((eq / eq.cummax() - 1).min()), 3), "worst_month": round(float(r.min()), 3),
            "p_loss_1y": round(float((term < 0).mean()), 3), "p05_1y": round(float(np.percentile(term, 5)), 3),
            "oos_2020_sharpe": round(float(r.loc["2020":].mean() / r.loc["2020":].std() * np.sqrt(12)), 2),
            **{f"y{y}": round(float(yr.get(y, np.nan)), 3) for y in (2018, 2020, 2022, 2024, 2025)}}


out = {}
for name, e in E.items():
    e = e.reindex(book.index).fillna(1.0)
    switch = e.diff().abs().fillna(0) * (side_cost + 0.001)              # trim/add equity + move gold
    for alt_name, alt in (("cash", 0.0), ("gold", gold_fwd.reindex(book.index).fillna(0))):
        r = (e * book + (1 - e) * alt - switch).loc[START:]
        out[f"{name}_{alt_name}"] = {"avg_exposure": round(float(e.loc[START:].mean()), 2), **stats(r)}
        print(f"{name:<7} {alt_name:<4} E {out[f'{name}_{alt_name}']['avg_exposure']:.2f}  " +
              "  ".join(f"{k} {v}" for k, v in stats(r).items()), flush=True)

regimes = pd.DataFrame({k: v.reindex(d) for k, v in E.items() if k in ("R1", "R2", "R3", "R5")}).loc[START:]
out["_agreement_bear_months"] = {k: int((regimes[k] < 1).sum()) for k in regimes}
out["_bear_overlap"] = (regimes.lt(1).astype(int).T @ regimes.lt(1).astype(int)).to_dict()
(ROOT / "results" / "regime_filters.json").write_text(json.dumps(out, indent=1))
