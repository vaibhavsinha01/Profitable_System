"""Data download + loading. All sources are free/public and cached as parquet in data/.

Crypto : Binance USD-M perpetual klines + funding (data.binance.vision archive).
         Used as the price proxy for Delta Exchange India perps (same underlying, arbitraged).
Daily  : Yahoo Finance (Nifty, Bank Nifty, gold, silver, crude, S&P 500, USD/INR).
"""
from __future__ import annotations

import io
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import requests

DATA = Path(__file__).resolve().parent.parent / "data"
DATA.mkdir(exist_ok=True)

BINANCE = "https://data.binance.vision/data/futures/um/monthly"
KLINE_COLS = ["open_time", "open", "high", "low", "close", "volume", "close_time",
              "quote_volume", "count", "taker_buy_volume", "taker_buy_quote_volume", "ignore"]

CRYPTO = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "BNBUSDT"]
DAILY = {"NIFTY": "^NSEI", "BANKNIFTY": "^NSEBANK", "GOLD": "GC=F", "SILVER": "SI=F",
         "CRUDE": "CL=F", "SPX": "^GSPC", "USDINR": "INR=X", "BTC": "BTC-USD", "INDIAVIX": "^INDIAVIX"}


def _months(start: str, end: str) -> list[str]:
    return [p.strftime("%Y-%m") for p in pd.period_range(start, end, freq="M")]


def _fetch_zip_csv(url: str) -> pd.DataFrame | None:
    r = requests.get(url, timeout=60)
    if r.status_code != 200:
        return None
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        raw = z.read(z.namelist()[0]).decode()
    has_header = not raw[:1].isdigit()
    return pd.read_csv(io.StringIO(raw), header=0 if has_header else None)


def crypto_klines(symbol: str, interval: str = "15m", start: str = "2020-01", end: str = "2026-11") -> pd.DataFrame:
    path = DATA / f"{symbol}_{interval}.parquet"
    if path.exists():
        return pd.read_parquet(path)
    urls = [f"{BINANCE}/klines/{symbol}/{interval}/{symbol}-{interval}-{m}.zip" for m in _months(start, end)]
    with ThreadPoolExecutor(8) as ex:
        parts = [p for p in ex.map(_fetch_zip_csv, urls) if p is not None]
    df = pd.concat([p.set_axis(KLINE_COLS, axis=1) for p in parts], ignore_index=True)
    df["time"] = pd.to_datetime(df["open_time"].astype("int64"), unit="ms", utc=True)
    df = df.drop_duplicates("time").set_index("time").sort_index()
    df = df[["open", "high", "low", "close", "volume", "taker_buy_volume"]].astype(float)
    df.to_parquet(path)
    return df


def crypto_funding(symbol: str, start: str = "2020-01", end: str = "2026-11") -> pd.Series:
    path = DATA / f"{symbol}_funding.parquet"
    if path.exists():
        return pd.read_parquet(path)["funding"]
    urls = [f"{BINANCE}/fundingRate/{symbol}/{symbol}-fundingRate-{m}.zip" for m in _months(start, end)]
    with ThreadPoolExecutor(8) as ex:
        parts = [p for p in ex.map(_fetch_zip_csv, urls) if p is not None]
    df = pd.concat(parts, ignore_index=True)
    df.columns = ["calc_time", "interval_h", "funding"][: len(df.columns)] if len(df.columns) == 3 else df.columns
    tcol = [c for c in df.columns if "time" in str(c).lower()][0]
    fcol = [c for c in df.columns if "rate" in str(c).lower() or c == "funding"][0]
    s = pd.Series(df[fcol].astype(float).values,
                  index=pd.to_datetime(df[tcol].astype("int64"), unit="ms", utc=True), name="funding")
    s = s[~s.index.duplicated()].sort_index()
    s.to_frame().to_parquet(path)
    return s


def daily(name: str) -> pd.DataFrame:
    path = DATA / f"{name}_1d.parquet"
    if path.exists():
        return pd.read_parquet(path)
    import yfinance as yf
    df = yf.download(DAILY[name], start="2005-01-01", end="2026-12-11", auto_adjust=True, progress=False)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df.columns = [c.lower() for c in df.columns]
    df = df[["open", "high", "low", "close", "volume"]].dropna(subset=["close"])
    df.to_parquet(path)
    return df


def nse_universe(index: str) -> list[str]:
    """Current constituents (NSE archive CSV). NOTE: using today's list on past data = survivorship bias."""
    path = DATA / f"{index}.csv"
    if not path.exists():
        r = requests.get(f"https://nsearchives.nseindia.com/content/indices/{index}.csv",
                         headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
        path.write_bytes(r.content)
    return pd.read_csv(path)["Symbol"].tolist()


def nse_closes(index: str) -> pd.DataFrame:
    """Daily adjusted closes for an NSE index's current constituents (Yahoo .NS tickers)."""
    path = DATA / f"{index}_closes.parquet"
    if path.exists():
        return pd.read_parquet(path)
    import yfinance as yf
    tick = [f"{s}.NS" for s in nse_universe(index)]
    px = yf.download(tick, start="2008-01-01", end="2026-12-11", auto_adjust=True, progress=False)["Close"]
    px.columns = [c.replace(".NS", "") for c in px.columns]
    px.to_parquet(path)
    return px


def _bhav_one(day: pd.Timestamp) -> pd.DataFrame | None:
    """One day of NSE cash-market bhavcopy (old format < Jul-2024, UDiFF after)."""
    mon = day.strftime("%b").upper()
    old = f"https://nsearchives.nseindia.com/content/historical/EQUITIES/{day:%Y}/{mon}/cm{day:%d}{mon}{day:%Y}bhav.csv.zip"
    new = f"https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_{day:%Y%m%d}_F_0000.csv.zip"
    for url in ([new, old] if day >= pd.Timestamp("2024-07-01") else [old, new]):
        for _ in range(3):
            try:
                r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
                break
            except requests.RequestException:
                continue
        else:
            continue
        if r.status_code != 200 or r.content[:2] != b"PK":
            continue
        with zipfile.ZipFile(io.BytesIO(r.content)) as z:
            df = pd.read_csv(z.open(z.namelist()[0]))
        if "TckrSymb" in df.columns:
            df = df[df["FinInstrmTp"] == "STK"].rename(columns={
                "TckrSymb": "symbol", "SctySrs": "series", "OpnPric": "open", "HghPric": "high", "LwPric": "low",
                "ClsPric": "close", "PrvsClsgPric": "prevclose", "TtlTradgVol": "volume", "TtlTrfVal": "value"})
        else:
            df = df.rename(columns=str.lower).rename(columns={"tottrdqty": "volume", "tottrdval": "value"})
        df = df[["symbol", "series", "open", "high", "low", "close", "prevclose", "volume", "value"]]
        df.insert(0, "date", day)
        return df
    return None


def nse_bhavcopy(start: str = "2012-01-01", end: str = "2026-12-10") -> pd.DataFrame:
    """Survivorship-free daily panel of every NSE stock (incl. later-delisted). close/prevclose is
    corporate-action adjusted on ex-date (NSE adjusts prevclose), so it gives clean daily returns."""
    path = DATA / f"nse_bhav_{start[:4]}_{end[:4]}.parquet"
    if path.exists():
        return pd.read_parquet(path)
    days = pd.bdate_range(start, end)
    with ThreadPoolExecutor(8) as ex:
        parts = [p for p in ex.map(_bhav_one, days) if p is not None]
    df = pd.concat(parts, ignore_index=True)
    df["symbol"] = df["symbol"].astype(str).str.strip()
    df["series"] = df["series"].astype(str).str.strip()
    df.to_parquet(path)
    return df


if __name__ == "__main__":
    for s in CRYPTO:
        k = crypto_klines(s)
        f = crypto_funding(s)
        print(f"{s}: {len(k):>7} bars {k.index[0]:%Y-%m-%d} -> {k.index[-1]:%Y-%m-%d} | funding {len(f)}")
    for n in DAILY:
        d = daily(n)
        print(f"{n}: {len(d)} days {d.index[0]:%Y-%m-%d} -> {d.index[-1]:%Y-%m-%d}")
