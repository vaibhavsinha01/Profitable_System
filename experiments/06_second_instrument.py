"""Second instrument (non-crypto): gold vs silver vs crude vs EURUSD, priced in INR as MCX/NSE track them.
Hypotheses tested (documented elsewhere -> do they hold for an Indian trader?):
  H1 drift   : gold in INR has a positive premium (global gold + structural INR depreciation)
  H2 hedge   : gold pays off when Nifty crashes (diversifier for an equity-focused book)
  H3 trend   : time-series momentum works as a vol-scaled PORTFOLIO (Moskowitz-Ooi-Pedersen 2012,
               Hurst-Ooi-Pedersen 2017) even if single-asset tests are weak
"""
import json, sys, warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ps.backtest import summary
from ps.data import daily
from ps.stats import block_bootstrap, hac_t

import yfinance as yf

usdinr = daily("USDINR")["close"]
eurusd = yf.download("EURUSD=X", start="2005-01-01", end="2026-12-11", progress=False, auto_adjust=True)["Close"].squeeze()
px = pd.DataFrame({
    "GOLD_INR": daily("GOLD")["close"] * usdinr,
    "SILVER_INR": daily("SILVER")["close"] * usdinr,
    "CRUDE_INR": daily("CRUDE")["close"] * usdinr,
    "EURUSD": eurusd,
    "NIFTY": daily("NIFTY")["close"],
}).ffill().dropna().loc["2008-01-01":]
px = px[px.index.dayofweek < 5]
px.loc[px["CRUDE_INR"] <= 0, "CRUDE_INR"] = np.nan          # Apr-2020 negative WTI print
px = px.ffill()
r = px.pct_change().dropna()
COST = {"GOLD_INR": 0.0010, "SILVER_INR": 0.0010, "CRUDE_INR": 0.0010, "EURUSD": 0.0008}   # MCX ~10 bps rt (ps/costs.py)

out = {}
mid = r.index[len(r) // 2]
for a in COST:
    s = summary(r[a])
    out[a] = {"cagr": round(s["cagr"], 3), "sharpe": round(s["sharpe"], 2), "max_dd": round(s["max_dd"], 2),
              "drift_t_H1": round(hac_t(r[a].loc[:mid].to_numpy(), 5), 2),
              "drift_t_H2": round(hac_t(r[a].loc[mid:].to_numpy(), 5), 2),
              "corr_with_nifty": round(r[a].corr(r["NIFTY"]), 2)}

# H2: crisis hedge - asset return in Nifty's worst 5% months
m = (1 + r).resample("ME").prod() - 1
worst = m["NIFTY"] <= m["NIFTY"].quantile(0.05)
for a in COST:
    out[a]["avg_ret_in_nifty_worst5pct_months"] = round(float(m.loc[worst, a].mean()), 3)
out["NIFTY"] = {**{k: round(v, 3) for k, v in summary(r["NIFTY"]).items()},
                "avg_ret_in_nifty_worst5pct_months": round(float(m.loc[worst, "NIFTY"].mean()), 3)}

# H3: vol-scaled TSMOM, per asset and as an equal-risk portfolio, net of costs
def tsmom(a: str, lb: int) -> pd.Series:
    sig = np.sign(px[a].pct_change(lb))
    vol = r[a].rolling(60).std() * np.sqrt(252)
    pos = (sig * 0.10 / vol).clip(-3, 3).reindex(r.index).shift(1)   # 10% vol per asset
    return (pos * r[a] - pos.diff().abs() * COST[a]).dropna()

for lb in (63, 126, 252):
    legs = pd.DataFrame({a: tsmom(a, lb) for a in ["GOLD_INR", "SILVER_INR", "CRUDE_INR"]}).dropna()
    port = legs.mean(axis=1)
    pm = port.index[len(port) // 2]
    term = block_bootstrap(port.to_numpy(), 252, 5000, 20)
    out[f"TSMOM_{lb}d_commodity_portfolio"] = {
        **{k: round(v, 3) for k, v in summary(port).items()},
        "t_H1": round(hac_t(port.loc[:pm].to_numpy(), 5), 2), "t_H2": round(hac_t(port.loc[pm:].to_numpy(), 5), 2),
        "p_loss_1y": round(float((term < 0).mean()), 3),
        "per_asset_sharpe": {a: round(summary(legs[a])["sharpe"], 2) for a in legs},
        "corr_with_nifty": round(port.corr(r["NIFTY"].reindex(port.index)), 2)}

(ROOT / "results" / "second_instrument.json").write_text(json.dumps(out, indent=2))
print(json.dumps(out, indent=2))
