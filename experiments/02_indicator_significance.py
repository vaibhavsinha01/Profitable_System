"""Does any indicator in ps/features.py predict 15m crypto returns?

Protocol (pre-registered before looking at results):
  discovery  : BTC, Dec-2024 -> Nov-2025      -> HAC t-stat per (feature, horizon), Benjamini-Hochberg q=5%
  replicate  : BTC, Dec-2025 -> Nov-2026 (OOS) -> same sign, |t| > 2
  cross-asset: ETH and SOL, both years          -> same sign, |t| > 2 in >= 3 of 4
  economics  : top-minus-bottom decile forward return must exceed round-trip cost (~15 bps on Delta)
"""
import sys, warnings
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ps.data import DATA, crypto_klines
from ps.stats import bh_fdr, ic_test, t_to_p

SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
START, SPLIT = "2024-12-01", "2025-12-01"
HORIZONS = [1, 4, 16, 96]          # 15m, 1h, 4h, 1d
COST_BPS = 15                      # 2 x (0.05% taker + 18% GST) + slippage


def features_for(symbol: str) -> pd.DataFrame:
    path = DATA / f"{symbol}_features_{START}.parquet"
    if path.exists():
        return pd.read_parquet(path)
    from ps.features import feature_engineer
    raw = crypto_klines(symbol).loc[pd.Timestamp(START, tz="UTC") - pd.Timedelta(days=30):].reset_index()
    raw["time"] = raw["time"].dt.tz_localize(None).dt.as_unit("ms").astype("int64")
    f = feature_engineer(raw.drop(columns="taker_buy_volume")).set_index("time")
    f.to_parquet(path)
    return f


def stationarize(f: pd.DataFrame) -> pd.DataFrame:
    """Price-level columns -> distance from close; everything continuous -> causal rolling z-score."""
    out = {}
    close = f["close"]
    for c in f.columns:
        s = f[c]
        if not pd.api.types.is_numeric_dtype(s) or c in ("open", "high", "low", "close", "volume"):
            continue
        s = s.astype(float)
        if s.nunique() <= 7:                       # binary / categorical state -> keep
            out[c] = s
            continue
        ratio = (s / close).median()
        if 0.7 < ratio < 1.3 and s.corr(close) > 0.9:
            s = s / close - 1                        # price level -> relative distance
        mu, sd = s.rolling(2000, min_periods=500).mean(), s.rolling(2000, min_periods=500).std()
        out[c] = (s - mu) / sd
    return pd.DataFrame(out, index=f.index).loc[START:]


def test_block(feats: pd.DataFrame, close: pd.Series) -> pd.DataFrame:
    rows = []
    logp = np.log(close)
    for h in HORIZONS:
        fwd = (logp.shift(-h) - logp).reindex(feats.index)
        for c in feats.columns:
            ic, t = ic_test(feats[c], fwd, h)
            x = pd.concat([feats[c], fwd], axis=1).dropna()
            spread = np.nan
            if len(x) > 1000:
                if x.iloc[:, 0].nunique() <= 7:     # state variable: on vs off
                    on = x.iloc[:, 0] > 0
                    spread = x.iloc[:, 1][on].mean() - x.iloc[:, 1][~on].mean() if 50 < on.sum() < len(x) - 50 else np.nan
                else:
                    q = x.iloc[:, 0].rank(pct=True)
                    spread = x.iloc[:, 1][q > .9].mean() - x.iloc[:, 1][q < .1].mean()
            rows.append((c, h, ic, t, spread * 1e4))
    return pd.DataFrame(rows, columns=["feature", "h", "ic", "t", "spread_bps"])


def run_symbol(symbol: str) -> dict:
    f = features_for(symbol)
    z = stationarize(f)
    close = f["close"]
    return {"y1": test_block(z.loc[:SPLIT], close), "y2": test_block(z.loc[SPLIT:], close)}


if __name__ == "__main__":
    with Pool(len(SYMBOLS)) as pool:
        res = dict(zip(SYMBOLS, pool.map(run_symbol, SYMBOLS)))

    key = ["feature", "h"]
    disc = res["BTCUSDT"]["y1"].copy()
    disc["p"] = t_to_p(disc["t"])
    disc["bh_pass"] = bh_fdr(disc["p"].fillna(1).to_numpy())
    tbl = disc.rename(columns={"ic": "ic_disc", "t": "t_disc", "spread_bps": "spread_disc"})
    for s, yr in [("BTCUSDT", "y2"), ("ETHUSDT", "y1"), ("ETHUSDT", "y2"), ("SOLUSDT", "y1"), ("SOLUSDT", "y2")]:
        tag = f"{s[:3]}_{yr}"
        tbl = tbl.merge(res[s][yr][key + ["t", "spread_bps"]].rename(columns={"t": f"t_{tag}", "spread_bps": f"sp_{tag}"}), on=key, how="left")

    sign = np.sign(tbl["t_disc"])
    tbl["oos_ok"] = (np.sign(tbl["t_BTC_y2"]) == sign) & (tbl["t_BTC_y2"].abs() > 2)
    xcols = ["t_ETH_y1", "t_ETH_y2", "t_SOL_y1", "t_SOL_y2"]
    tbl["xasset_hits"] = sum(((np.sign(tbl[c]) == sign) & (tbl[c].abs() > 2)).astype(int) for c in xcols)
    tbl["robust"] = tbl["bh_pass"] & tbl["oos_ok"] & (tbl["xasset_hits"] >= 3)
    tbl["beats_cost"] = (tbl["spread_disc"].abs() > COST_BPS) & (np.sign(tbl["sp_BTC_y2"]) == np.sign(tbl["spread_disc"])) & (tbl["sp_BTC_y2"].abs() > COST_BPS)
    tbl = tbl.sort_values("t_disc", key=np.abs, ascending=False)
    tbl.to_csv(ROOT / "results" / "indicator_significance.csv", index=False)

    n = len(tbl)
    print(f"tests: {n} ({tbl.feature.nunique()} features x {len(HORIZONS)} horizons)")
    print(f"BH-significant on discovery (BTC y1): {tbl.bh_pass.sum()}")
    print(f"... and replicated OOS on BTC y2:     {(tbl.bh_pass & tbl.oos_ok).sum()}")
    print(f"... and >=3/4 cross-asset:            {tbl.robust.sum()}")
    print(f"... and spread > {COST_BPS} bps cost both yrs: {(tbl.robust & tbl.beats_cost).sum()}")
    cols = ["feature", "h", "ic_disc", "t_disc", "t_BTC_y2", "xasset_hits", "spread_disc", "sp_BTC_y2", "beats_cost"]
    print("\nROBUST (all statistical gates):")
    print(tbl[tbl.robust][cols].head(40).round(3).to_string(index=False))
