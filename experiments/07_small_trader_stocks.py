"""Where does a Rs 1 lakh trader have an edge over institutions in NSE stocks?

Core hypothesis (capacity): a fund cannot build a position worth >~10-20% of a stock's daily traded value
without moving the price, so stocks with Rs 1-10 cr/day traded value are uninvestable for a Rs 5,000 cr fund
but trivially tradable for Rs 1 lakh (<1% of a day's volume). Anomalies that institutions would arbitrage
away should therefore survive longer in this 'small-trader zone'.

Data: NSE bhavcopy 2012-2026, EVERY EQ-series stock incl. later-delisted (survivorship-free).
Daily return = close / prevclose - 1 (NSE adjusts prevclose for splits/bonuses on ex-date).
Signals use only data up to month-end t; returns are month t+1. Costs per bucket = delivery charges
(ps/costs.py) + spread estimated from daily high/low/close (Abdi-Ranaldo 2017).

Hypotheses (all published, all expected stronger where arbitrage is limited):
  MOM    12-1m momentum              Jegadeesh-Titman 1993; stronger in small/low-coverage (Hong-Lim-Stein 2000)
  HIGH52 nearness to 52-week high    George-Hwang 2004 (anchoring)
  REV    1-month reversal            Jegadeesh 1990 (liquidity provision)  -> we LONG past losers
  LOWVOL low 3m volatility           Blitz-van Vliet 2007; leverage constraints (Frazzini-Pedersen 2014)
  VOLSHK high-volume return premium  Gervais-Kaniel-Mingelgrin 2001 (attention/visibility)
  SIZE   bucket EW vs institutional  Amihud 2002 illiquidity premium
"""
import json, sys, warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ps.data import nse_bhavcopy, daily
from ps.stats import bh_fdr, hac_t, t_to_p

BUCKETS = {"institutional (>100cr/day)": (100e7, np.inf), "mid (10-100cr)": (10e7, 100e7),
           "small-trader (1-10cr)": (1e7, 10e7), "illiquid (<1cr)": (0, 1e7)}
DELIVERY_RT = 0.0025          # STT 0.2% + stamp + exch + DP on ~Rs 20k positions (ps/costs.nse_delivery)

# ── panel ──────────────────────────────────────────────────────────────────
b = nse_bhavcopy()
b = b[(b.series == "EQ") & (b.prevclose > 0) & (b.close > 0)].drop_duplicates(["date", "symbol"])
P = lambda c: b.pivot(index="date", columns="symbol", values=c).sort_index()
close, prev, high, low, value = P("close"), P("prevclose"), P("high"), P("low"), P("value")
ret = close / prev - 1
ret = ret.where(ret.abs() <= 0.25)                       # beyond max 20% band = data error / corp action
adv = value.rolling(60, min_periods=40).median()         # Rs traded value, 60d median
logp = np.log(1 + ret.fillna(0)).cumsum().where(close.notna())   # adjusted log-price index

# Abdi-Ranaldo spread (per stock, 60d)
eta = (np.log(high) + np.log(low)) / 2
c = np.log(close)
s2 = 4 * ((c - eta) * (c - eta.shift(-1))).shift(1)      # uses t-1 close and t-1,t mid -> lag by 1 to stay causal
spread = np.sqrt(s2.clip(lower=0).rolling(60, min_periods=40).mean())

# ── monthly signals (computed at month-end, causal) ────────────────────────
me = close.groupby(close.index.to_period("M")).apply(lambda x: x.index[-1]).tolist()
lp_me = logp.loc[me]
sig = {
    "MOM": lp_me.shift(1) - lp_me.shift(12),                                    # 12-1 month
    "HIGH52": (logp - logp.rolling(250, min_periods=200).max()).loc[me],
    "REV": -(lp_me - lp_me.shift(1)),                                           # long last month's losers
    "LOWVOL": -ret.rolling(63, min_periods=50).std().loc[me],
    "VOLSHK": (np.log(value.rolling(5).mean()) - np.log(value.rolling(250, min_periods=200).mean())).loc[me],
}
fwd = (lp_me.shift(-1) - lp_me)                                                 # next-month log return
fwd = np.exp(fwd) - 1
alive = close.loc[me].notna() & (close.loc[me] >= 10)                         # tradable today, no penny stocks
adv_me, spr_me = adv.loc[me], spread.loc[me]

rows, series = [], {}
for bname, (lo, hi) in BUCKETS.items():
    inb = alive & (adv_me >= lo) & (adv_me < hi)
    ew = fwd.where(inb).mean(axis=1)
    series[(bname, "EW")] = ew
    cost_side = DELIVERY_RT / 2 + spr_me.where(inb).median(axis=1).fillna(0.01) / 2
    for h, s in sig.items():
        s = s.where(inb & fwd.notna())
        q = s.rank(axis=1, pct=True)
        top, bot = fwd.where(q > 0.8), fwd.where(q <= 0.2)
        ls = (top.mean(axis=1) - bot.mean(axis=1)).dropna()
        # long-only top quintile, net of turnover costs
        w = (q > 0.8).astype(float)
        w = w.div(w.sum(axis=1).replace(0, np.nan), axis=0).fillna(0)
        turn = w.diff().abs().sum(axis=1)
        lo_net = (top.mean(axis=1) - turn * cost_side).dropna()
        series[(bname, h)] = lo_net
        mid = ls.index[len(ls) // 2]
        rows.append({"bucket": bname, "hyp": h, "n_months": len(ls),
                     "avg_stocks_per_quintile": round(float((q > 0.8).sum(axis=1).loc[ls.index].mean()), 1),
                     "LS_monthly_%": round(ls.mean() * 100, 2), "t": hac_t(ls.to_numpy(), 3),
                     "t_H1": hac_t(ls.loc[:mid].to_numpy(), 3), "t_H2": hac_t(ls.loc[mid:].to_numpy(), 3),
                     "longonly_net_ann_%": round(((1 + lo_net).prod() ** (12 / len(lo_net)) - 1) * 100, 1),
                     "bucket_EW_ann_%": round(((1 + ew.dropna()).prod() ** (12 / ew.dropna().size) - 1) * 100, 1),
                     "excess_t": hac_t((lo_net - ew.reindex(lo_net.index)).dropna().to_numpy(), 3),
                     "spread_cost_side_%": round(float(cost_side.median()) * 100, 2)})

res = pd.DataFrame(rows)
res["p"] = t_to_p(res["t"])
res["bh"] = bh_fdr(res["p"].fillna(1).to_numpy())
res["robust"] = res["bh"] & (np.sign(res["t_H1"]) == np.sign(res["t"])) & (np.sign(res["t_H2"]) == np.sign(res["t"])) \
                & (res["t_H1"].abs() > 1.5) & (res["t_H2"].abs() > 1.5)
for c_ in ["t", "t_H1", "t_H2", "excess_t"]:
    res[c_] = res[c_].round(2)
res.to_csv(ROOT / "results" / "small_trader_stocks.csv", index=False)

nifty = daily("NIFTY")["close"].resample("ME").last().pct_change().dropna()
nifty_ann = ((1 + nifty.loc["2013":]).prod() ** (12 / len(nifty.loc["2013":])) - 1) * 100
print(f"panel: {close.shape[1]} symbols ever traded (EQ), {len(me)} months | Nifty 50 price CAGR 2013+: {nifty_ann:.1f}%\n")
print(res.drop(columns=["p"]).to_string(index=False))

# Is the edge bigger where institutions can't trade? (small-trader minus institutional, per hypothesis)
print("\nSmall-trader zone vs institutional zone (difference of L/S spreads):")
for h in sig:
    st = series[("small-trader (1-10cr)", h)]; ins = series[("institutional (>100cr/day)", h)]
    d = (st - ins.reindex(st.index)).dropna()
    print(f"  {h:7s} long-only net diff {d.mean()*1200:6.1f}%/yr  t={hac_t(d.to_numpy(), 3):.2f}")
