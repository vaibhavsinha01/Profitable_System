"""Idea screen (pre-registered 2026-12-12). Which OHLCV / delivery signals predict returns in the small-trader
bucket (Rs 1-10 cr/day median traded value, price >= Rs 10) of the survivorship-free NSE panel 2012-26?

18 candidates = papers (# = research/papers/INDEX.md) + classic indicators as traders use them + derived ideas.
Each has a pre-registered expected sign; the signal is oriented so "high = expected winner".
Tested at a monthly and a weekly rebalance (SEAS monthly only) = 35 tests.

  standalone : long-only top quintile minus bucket equal-weight, net of turnover x round-trip cost
               (nse_delivery + estimated spread): what a long-only cash trader can actually earn
  incremental: Fama-MacBeth slope on the candidate's rank controlling for the S1 score rank (does it add
               anything to the momentum book we already have?)
  KEEP       : BH-FDR q=0.05 over all 35 standalone tests AND net excess > 0 in both halves (2013-19, 2020-26)
  ADDS-TO-S1 : incremental HAC t > 2 and positive in both halves
Execution: signal at close of day t, trade at close of t+1. Entries only in EQ series; holdings valued through BE/BZ moves; true delistings exit at last price -10% (ps.panel.forward_returns).
Order-book and 15m ideas are not here: no free history exists (order book) / needs broker login (15m).
"""
import json, sys, warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ps.costs import nse_delivery
from ps.panel import SMALL, F, delivery_pct, forward_returns, panel, rebalance_days
from ps.stats import bh_fdr, hac_t, t_to_p

p = panel()
close, ret, logp, value, adv, spread = (p[k] for k in ("close", "ret", "logp", "value", "adv", "spread"))
high, low, open_, prev = p["high"], p["low"], p["open"], p["prev"]
r0 = ret.fillna(0)

# ---------------- candidate signals (daily, using data up to and including day t) ----------------
mom = logp.shift(21) - logp.shift(252)
hi52 = logp - logp.rolling(250, min_periods=200).max()
pos, neg = (ret > 0).astype(F).where(ret.notna()), (ret < 0).astype(F).where(ret.notna())
pct_pos = pos.shift(21).rolling(231, min_periods=150).mean()
pct_neg = neg.shift(21).rolling(231, min_periods=150).mean()

liquid = adv >= SMALL[0]
mkt = ret.where(liquid).mean(axis=1).astype(F)                       # EW index of all >= Rs 1 cr/day stocks
mx, mm = ret.rolling(252, min_periods=200).mean(), mkt.rolling(252, min_periods=200).mean()
beta = (ret.mul(mkt, axis=0).rolling(252, min_periods=200).mean() - mx.mul(mm, axis=0)).div(
    mkt.rolling(252, min_periods=200).var(), axis=0)
resid = ret - beta.mul(mkt, axis=0)

adj = np.exp(logp)
gain, loss = r0.clip(lower=0).where(ret.notna()), (-r0.clip(upper=0)).where(ret.notna())
rsi = 100 - 100 / (1 + gain.ewm(alpha=1 / 14, adjust=False).mean() / loss.ewm(alpha=1 / 14, adjust=False).mean())
lo55, hi55 = adj.rolling(55, min_periods=40).min(), adj.rolling(55, min_periods=40).max()
clv = ((2 * close - high - low) / (high - low)).where(high > low)
abn_val = value / value.rolling(120, min_periods=60).median().shift(1)
dp = delivery_pct()

SIG = {   # name: (daily signal oriented high = expected winner, source, monthly-only?)
    "MOM12_1":   (mom, "paper 03 / Jegadeesh-Titman", False),
    "HI52":      (hi52, "paper 04 George-Hwang", False),
    "FIP":       (-np.sign(mom) * (pct_neg - pct_pos), "paper 05 Da-Gurun-Warachka (continuous > jumpy)", False),
    "RESMOM":    (resid.shift(21).rolling(231, min_periods=150).sum() / resid.rolling(252, min_periods=200).std(),
                  "derived: residual momentum vs EW market (Blitz-Huij-Martens)", False),
    "MA200":     (np.log(adj / adj.rolling(200, min_periods=150).mean()), "indicator: above 200DMA = bullish", False),
    "RSI14":     (-rsi, "indicator: RSI used contrarian (oversold = buy)", False),
    "DONCH55":   ((adj - lo55) / (hi55 - lo55), "indicator: Donchian-55 position (breakout = bullish)", False),
    "CLV20":     (clv.rolling(20, min_periods=15).mean(), "derived: close-location value = daily buying-pressure / order-flow proxy (101 alphas #101 style)", False),
    "OVN20":     (-np.log(open_ / prev).rolling(20, min_periods=15).sum(), "paper-adjacent: overnight gaps (retail attention) reverse", False),
    "INTRA20":   (np.log(close / open_).rolling(20, min_periods=15).sum(), "paper-adjacent: intraday (institutional) returns persist", False),
    "MAX21":     (-ret.rolling(21, min_periods=15).max(), "derived: lottery stocks underperform (Bali-Cakici-Whitelaw)", False),
    "VOLTREND":  (np.log(value.rolling(20, min_periods=15).mean() / value.rolling(120, min_periods=60).mean()),
                  "derived: rising attention/liquidity (Gervais et al.)", False),
    "SEAS":      (None, "paper 19-adjacent Heston-Sadka: same calendar month in past years", True),
    "REV1M":     (-(logp - logp.shift(21)), "classic 1-month reversal (failed before; re-test)", False),
    "ABN_DELIV": (dp.rolling(20, min_periods=10).mean() - dp.rolling(120, min_periods=60).mean(),
                  "derived (India): abnormal delivery % = conviction buying", False),
    "ACCUM60":   (r0.where(dp > dp.rolling(120, min_periods=60).median(), 0).where(ret.notna()).rolling(60, min_periods=30).sum(),
                  "derived (India): return earned on high-delivery days (accumulation)", False),
    "EVENT":     (ret.where(abn_val >= 3, 0).where(ret.notna()).rolling(21, min_periods=10).sum(),
                  "paper 11-adjacent: drift after big-volume days (PEAD proxy w/o earnings data)", False),
    "S1":        (None, "current S1 score = avg rank(MOM12_1, HI52)", False),
}

COST_RT = nse_delivery(10_000)                    # statutory + DP + 5 bps slip per side, round trip at Rs 10k


def rank(df: pd.DataFrame) -> pd.DataFrame:
    return df.rank(axis=1, pct=True) - 0.5


def evaluate(freq: str) -> list[dict]:
    reb = rebalance_days(close.index, freq)
    fwd = forward_returns(logp, reb)
    d = fwd.index
    inb = (close.loc[d] >= 10) & (adv.loc[d] >= SMALL[0]) & (adv.loc[d] < SMALL[1]) & p["eq"].loc[d] & fwd.notna()
    samp = {k: (v.loc[d].where(inb) if v is not None else None) for k, (v, _, _) in SIG.items()}
    samp["S1"] = (samp["MOM12_1"].rank(axis=1, pct=True) + samp["HI52"].rank(axis=1, pct=True)) / 2
    if freq == "M":
        m = logp.iloc[reb].diff()
        samp["SEAS"] = pd.concat([m.shift(k) for k in (11, 23, 35, 47, 59)]).groupby(level=0).mean().where(
            pd.concat([m.shift(k) for k in (11, 23, 35, 47, 59)]).notna().groupby(level=0).sum() >= 3).reindex(d).where(inb)
    s1r = rank(samp["S1"])
    bucket = fwd.where(inb).mean(axis=1)
    spr = spread.loc[d]
    lags, per_yr = (4, 12) if freq == "M" else (8, 52)
    out = []
    for name, (_, src, monthly_only) in SIG.items():
        if monthly_only and freq != "M":
            continue
        s = samp[name]
        n_ok = s.notna().sum(axis=1)
        top = s.ge(s.quantile(0.8, axis=1), axis=0) & s.notna()
        top = top & (n_ok >= 50).to_numpy()[:, None]
        gross = fwd.where(top).mean(axis=1) - bucket
        held = top.to_numpy()
        turn = np.r_[1.0, (held[1:] & ~held[:-1]).sum(1) / np.maximum(held[1:].sum(1), 1)]
        cost = turn * (COST_RT + spr.where(top).median(axis=1).fillna(0.01).to_numpy())
        net = (gross - cost)[n_ok >= 50]
        ic = rank(s).corrwith(rank(fwd.where(s.notna())), axis=1, method="pearson")[n_ok >= 50]
        # Fama-MacBeth incremental slope over S1
        slopes = []
        if name not in ("S1", "MOM12_1", "HI52"):
            for t in net.index:
                x1, x2, y = s1r.loc[t], rank(s.loc[[t]]).iloc[0], fwd.loc[t]
                ok = x1.notna() & x2.notna() & y.notna()
                if ok.sum() < 50:
                    continue
                yv = y[ok].clip(*y[ok].quantile([0.01, 0.99]))
                X = np.c_[np.ones(ok.sum()), x1[ok], x2[ok]]
                slopes.append((t, np.linalg.lstsq(X, yv.to_numpy(), rcond=None)[0][2]))
        fm = pd.Series(dict(slopes))
        h1, h2 = net.loc[:"2019"], net.loc["2020":]
        out.append({
            "signal": name, "freq": freq, "source": src, "periods": len(net),
            "ic": round(float(ic.mean()), 4), "ic_t": round(hac_t(ic.dropna().to_numpy(), lags), 2),
            "gross_excess_ann": round(float(gross[n_ok >= 50].mean() * per_yr), 4),
            "turnover": round(float(turn[(n_ok >= 50).to_numpy()].mean()), 2),
            "net_excess_ann": round(float(net.mean() * per_yr), 4), "net_t": round(hac_t(net.to_numpy(), lags), 2),
            "net_h1_ann": round(float(h1.mean() * per_yr), 4), "net_h2_ann": round(float(h2.mean() * per_yr), 4),
            "fm_incr_t": round(hac_t(fm.to_numpy(), lags), 2) if len(fm) else None,
            "fm_incr_h1": round(float(fm.loc[:"2019"].mean()), 4) if len(fm) else None,
            "fm_incr_h2": round(float(fm.loc["2020":].mean()), 4) if len(fm) else None,
        })
        print(f"{freq} {name:<10} IC {out[-1]['ic']:+.3f} (t {out[-1]['ic_t']:+.1f})  net {out[-1]['net_excess_ann']:+.1%} "
              f"(t {out[-1]['net_t']:+.1f}; H1 {out[-1]['net_h1_ann']:+.1%} H2 {out[-1]['net_h2_ann']:+.1%})  "
              f"turn {out[-1]['turnover']:.2f}  incr t {out[-1]['fm_incr_t']}", flush=True)
    return out


rows = evaluate("M") + evaluate("W")
res = pd.DataFrame(rows)
res["p"] = t_to_p(res.net_t.to_numpy())
res["bh_pass"] = bh_fdr(res.p.to_numpy(), 0.05)
res["keep"] = res.bh_pass & (res.net_h1_ann > 0) & (res.net_h2_ann > 0)
res["adds_to_s1"] = (res.fm_incr_t.fillna(0) > 2) & (res.fm_incr_h1.fillna(0) > 0) & (res.fm_incr_h2.fillna(0) > 0)
res = res.sort_values(["freq", "net_t"], ascending=[True, False])
print(res[["freq", "signal", "ic", "ic_t", "net_excess_ann", "net_t", "net_h1_ann", "net_h2_ann", "turnover",
           "fm_incr_t", "bh_pass", "keep", "adds_to_s1"]].to_string(index=False))
(ROOT / "results" / "idea_screen.json").write_text(res.to_json(orient="records", indent=1))
