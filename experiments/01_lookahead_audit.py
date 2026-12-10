"""Lookahead audit: a feature is causal iff its value at bar t does not change when bars > t are removed.
Computes features on the full sample and on several truncated prefixes and compares the overlap."""
import sys, time, warnings; warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent))
from ps.data import crypto_klines
from ps.features import feature_engineer

N = 12000
raw = crypto_klines("BTCUSDT").iloc[-N:].reset_index()
raw["time"] = raw["time"].dt.tz_localize(None).dt.as_unit("ms").astype("int64")
t0 = time.time()
full = feature_engineer(raw).set_index("time")
print(f"feature_engineer on {N} bars: {time.time()-t0:.1f}s, {full.shape[1]} columns")

leaky = {}
for cut in (N - 1500, N - 900, N - 300, N - 37):
    part = feature_engineer(raw.iloc[:cut]).set_index("time")
    idx = part.index[-1000:]
    a, b = full.loc[idx], part.loc[idx]
    for c in part.columns:
        if not pd.api.types.is_numeric_dtype(part[c]):
            diff = (a[c].astype(str) != b[c].astype(str)).mean()
        else:
            x, y = a[c].astype(float).to_numpy(), b[c].astype(float).to_numpy()
            both_nan = np.isnan(x) & np.isnan(y)
            diff = (~both_nan & ~np.isclose(x, y, rtol=1e-7, atol=1e-9, equal_nan=True)).mean()
        if diff > 0:
            leaky[c] = max(leaky.get(c, 0), diff)

out = pd.Series(leaky, name="share_of_bars_changed").sort_values(ascending=False)
out.to_csv(__import__("pathlib").Path(__file__).resolve().parent.parent / "results" / "lookahead_audit.csv")
print(f"\n{len(out)} of {full.shape[1]} columns use future data:")
print(out.to_string())
