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


def _bhav_one(day: pd.Timestamp, isin: bool = False) -> pd.DataFrame | None:
    """One day of NSE cash-market bhavcopy (old format < Jul-2024, UDiFF after). isin=True keeps the ISIN column."""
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
            df = df[df["FinInstrmTp"] == "STK"].rename(columns={"ISIN": "isin",
                "TckrSymb": "symbol", "SctySrs": "series", "OpnPric": "open", "HghPric": "high", "LwPric": "low",
                "ClsPric": "close", "PrvsClsgPric": "prevclose", "TtlTradgVol": "volume", "TtlTrfVal": "value"})
        else:
            df = df.rename(columns=str.lower).rename(columns={"tottrdqty": "volume", "tottrdval": "value"})
        df = df[["symbol", "series", "open", "high", "low", "close", "prevclose", "volume", "value"] + ["isin"] * isin]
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


def refresh_bhavcopy() -> int:
    """Append trading days missing since the cached panel's last date (live runs). Returns days added.
    Callers must clear ps.panel.panel's cache afterwards."""
    path = DATA / "nse_bhav_2012_2026.parquet"
    df = pd.read_parquet(path)
    days = pd.bdate_range(df.date.max() + pd.Timedelta(days=1), pd.Timestamp.now().normalize())
    new = [p for p in map(_bhav_one, days) if p is not None]
    if new:
        add = pd.concat(new, ignore_index=True)
        add["symbol"] = add["symbol"].astype(str).str.strip()
        add["series"] = add["series"].astype(str).str.strip()
        pd.concat([df, add], ignore_index=True).to_parquet(path)
    return len(new)


def _mto_one(day: pd.Timestamp) -> pd.DataFrame | None:
    """One day of NSE security-wise delivery position (MTO file)."""
    url = f"https://nsearchives.nseindia.com/archives/equities/mto/MTO_{day:%d%m%Y}.DAT"
    for _ in range(3):
        try:
            r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
            break
        except requests.RequestException:
            continue
    else:
        return None
    if r.status_code != 200 or not r.text.startswith("Security Wise"):
        return None
    rows = [l.split(",") for l in r.text.splitlines() if l.startswith("20,")]
    df = pd.DataFrame([x[2:6] for x in rows if len(x) >= 6], columns=["symbol", "series", "traded", "deliv"])
    df = df[df.series.str.strip() == "EQ"].drop(columns="series")
    df["deliv"] = pd.to_numeric(df.deliv, errors="coerce")
    df["traded"] = pd.to_numeric(df.traded, errors="coerce")
    df["symbol"] = df.symbol.str.strip()
    df.insert(0, "date", day)
    return df


def nse_delivery(start: str = "2012-01-01", end: str = "2026-12-10") -> pd.DataFrame:
    """Daily delivered vs traded quantity for every NSE EQ stock (free MTO archive). Point-in-time: published
    the same evening, so usable for decisions from the next session."""
    path = DATA / f"nse_mto_{start[:4]}_{end[:4]}.parquet"
    if path.exists():
        return pd.read_parquet(path)
    days = pd.DatetimeIndex(nse_bhavcopy()["date"].unique()).sort_values()
    days = days[(days >= start) & (days <= end)]
    with ThreadPoolExecutor(8) as ex:
        parts = [p for p in ex.map(_mto_one, days) if p is not None]
    df = pd.concat(parts, ignore_index=True)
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


def nse_etf_symbols(start: str = "2012-01", end: str = "2026-12") -> set[str]:
    """Symbols whose ISIN is a fund unit (INF...: ETFs, incl. gold/liquid ETFs) rather than a company share (INE...).
    Built from the first bhavcopy of every month 2012-26, so ETFs that later closed are included too.
    An ISIN prefix never changes, so using it on past dates is not lookahead."""
    path = DATA / "nse_isin_2012_2026.parquet"
    if not path.exists():
        def first_of_month(m: str) -> pd.DataFrame | None:
            for d in pd.date_range(f"{m}-01", periods=7):
                if d.weekday() < 5 and (df := _bhav_one(d, isin=True)) is not None:
                    return df[["symbol", "isin"]]
            return None
        with ThreadPoolExecutor(8) as ex:
            parts = [x for x in ex.map(first_of_month, _months(start, end)) if x is not None]
        m = pd.concat(parts).dropna().astype(str).drop_duplicates()
        m.to_parquet(path)
    m = pd.read_parquet(path)
    return set(m.loc[m["isin"].str.upper().str.startswith("INF"), "symbol"])
