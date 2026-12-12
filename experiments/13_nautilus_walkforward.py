"""S1-B on Nautilus Trader: 4-month walk-forward, 2017-01 -> 2026-12, Rs 1 lakh cash account.

Signals : point-in-time S1-B scores and overlay exposure from ps.s1b / ps.books (same code as the live runner).
Nautilus: execution + accounting. Daily adjusted OHLC bars per stock (EQ/BE/BZ prices), INR cash account,
          integer shares, market orders filled by the matching engine at the next bar (next day's open),
          fees = per-instrument taker fee (statutory delivery charges + Angel brokerage 0.1% + half the
          estimated spread). Rules inside the strategy mirror ps.live.run.make_plan (buffer, 1% cash, no
          resize under 25% of target, gold = 1 - E).
Walk-forward: at the start of each window (Jan / May / Sep) N in {10, 15, 20} is chosen by the Sharpe of the
          fast monthly backtest over the 4 years ending 2 months before the window (no overlap with the
          window's data). Each window is reported separately.
"""
import json, math, re, sys, warnings
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from nautilus_trader.backtest.engine import BacktestEngine
from nautilus_trader.backtest.models import MakerTakerFeeModel
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig, StrategyConfig
from nautilus_trader.model.currencies import INR
from nautilus_trader.model.data import BarSpecification, BarType
from nautilus_trader.model.enums import AccountType, AggregationSource, BarAggregation, OmsType, OrderSide, PriceType
from nautilus_trader.model.identifiers import InstrumentId, Symbol, Venue
from nautilus_trader.model.instruments import Equity
from nautilus_trader.model.objects import Money, Price, Quantity
from nautilus_trader.persistence.wranglers import BarDataWrangler
from nautilus_trader.trading.strategy import Strategy

from ps import s1b
from ps.books import Universe, apply_overlay, gold_forward, overlay_exposure, run_book, stats
from ps.costs import nse_delivery
from ps.data import daily

CAPITAL, GOLD, NSE = 100_000, "GOLDBEES", Venue("NSE")
CASH_BUFFER, MIN_REBAL = 0.01, 0.25                     # same as ps.live.run
BARS_FROM, WF_START, WF_END = "2016-11-01", "2017-01-01", "2026-12-31"

# ---------------- point-in-time signals + walk-forward N ----------------
u = Universe(s1b.BUCKET)
p = u.p
comp = s1b.daily_components(p)
score_m = s1b.score(comp, u.ok)
gold_m = gold_forward(u)
ovl, expo = {}, {}
for n in s1b.N_CHOICES:
    book, bd = run_book(u, score_m, n)
    expo[n] = overlay_exposure(u, bd)
    ovl[n] = apply_overlay(book, expo[n], gold_m, nse_delivery(CAPITAL / n) / 2)

windows = pd.date_range(WF_START, WF_END, freq="4MS")
window_n = {}
for ws in windows:
    train = lambda n: ovl[n].loc[ws - pd.DateOffset(years=4): ws - pd.DateOffset(months=2)]
    window_n[ws] = max(s1b.N_CHOICES, key=lambda n: stats(train(n))["sharpe"])

schedule = {}                                            # signal date -> (N, E, scores)
for t in u.d[(u.d >= pd.Timestamp(WF_START) - pd.DateOffset(months=1)) & (u.d <= WF_END)]:
    ws = windows[windows <= t + pd.DateOffset(days=5)].max()          # window in which this signal trades
    ws = ws if pd.notna(ws) else windows[0]
    n = window_n[ws]
    s = score_m.loc[t].dropna()
    schedule[t] = (n, float(expo[n].get(t, 1.0)), s)
names = sorted({x for (_, _, s) in schedule.values() for x in s.sort_values(ascending=False).index[:80]} | {GOLD})
print(f"walk-forward windows: {len(windows)}, rebalances: {len(schedule)}, instruments: {len(names)}", flush=True)

# ---------------- Nautilus engine: venue, instruments, bars ----------------
engine = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR"), run_analysis=False))
engine.add_venue(NSE, OmsType.NETTING, AccountType.CASH, [Money(CAPITAL, INR)], base_currency=INR,
                 fee_model=MakerTakerFeeModel(), allow_cash_borrowing=True, bar_execution=True)
spec = BarSpecification(1, BarAggregation.DAY, PriceType.LAST)
side_stat = nse_delivery(CAPITAL / 15) / 2
adj_close = np.exp(p["logp"])
ids, bar_types = {}, {}
for sym in names:
    raw = p["close"][sym].loc[BARS_FROM:]
    ok = raw.notna()
    if ok.sum() < 5:
        continue
    k = (adj_close[sym] / p["close"][sym]).loc[BARS_FROM:][ok]                 # corporate-action adjustment factor
    k = k / k.iloc[-1]
    df = pd.DataFrame({c: (p[c][sym].loc[BARS_FROM:][ok] * k).astype(float) for c in ("open", "high", "low", "close")})
    df["open"] = df["open"].fillna(df["close"])
    df["high"], df["low"] = df[["open", "high", "close"]].max(axis=1), df[["open", "low", "close"]].min(axis=1)
    df["volume"] = (p["value"][sym].loc[BARS_FROM:][ok] / raw[ok]).fillna(1).clip(lower=1).round().astype(float)
    df.index = df.index.tz_localize("UTC") + pd.Timedelta(hours=10)          # 15:30 IST close
    half_spread = float(np.clip(p["spread"][sym].loc[BARS_FROM:].median(), 0.001, 0.03)) / 2
    safe = re.sub(r"[^A-Z0-9-]", "", sym.upper().replace("&", "AND"))     # Nautilus reads '_' as a spread leg
    iid = InstrumentId(Symbol(safe), NSE)
    inst = Equity(iid, Symbol(safe), INR, 4, Price.from_str("0.0001"), Quantity.from_int(1), 0, 0,
                  maker_fee=Decimal(str(round(side_stat + 0.001 + half_spread, 6))),
                  taker_fee=Decimal(str(round(side_stat + 0.001 + half_spread, 6))))
    bt = BarType(iid, spec, AggregationSource.EXTERNAL)
    engine.add_instrument(inst)
    engine.add_data(BarDataWrangler(bt, inst).process(df.round(4)))
    ids[sym], bar_types[sym] = iid, bt
print(f"bars loaded for {len(ids)} instruments", flush=True)


# ---------------- the strategy ----------------
class S1BNautilus(Strategy):
    def __init__(self):
        super().__init__(StrategyConfig(strategy_id="S1B-001"))
        self.equity, self.fees, self.fills, self.exposure, self.big = {}, 0.0, 0, {}, []

    def on_start(self):
        for bt in bar_types.values():
            self.subscribe_bars(bt)
        for t in schedule:
            self.clock.set_time_alert(f"rebal-{t:%Y%m%d}", (t.tz_localize("UTC") + pd.Timedelta(hours=10, seconds=1)),
                                      self.rebalance)
        for d in u.idx[(u.idx >= pd.Timestamp(WF_START) - pd.DateOffset(months=1)) & (u.idx <= WF_END)]:
            self.clock.set_time_alert(f"eq-{d:%Y%m%d}", d.tz_localize("UTC") + pd.Timedelta(hours=10, seconds=2),
                                      self.mark)

    def _px(self, sym, fresh_on=None):
        """Last close; with fresh_on, only if the stock traded that day (stale prices mis-size market orders)."""
        bar = self.cache.bar(bar_types[sym]) if sym in bar_types else None
        if bar is None:
            return None
        if fresh_on is not None and pd.Timestamp(bar.ts_event, unit="ns").normalize().tz_localize(None) != fresh_on:
            return None
        return bar.close.as_double()

    def _qty(self, sym):
        return int(self.portfolio.net_position(ids[sym])) if sym in ids else 0

    def _equity(self):
        cash = self.portfolio.account(NSE).balance_total(INR).as_double()
        return cash + sum(q * (self._px(s) or 0) for s in ids if (q := self._qty(s)))

    def mark(self, event):
        self.equity[pd.Timestamp(event.ts_event, unit="ns").normalize().tz_localize(None)] = self._equity()

    def rebalance(self, event):
        t = pd.Timestamp(event.ts_event, unit="ns").normalize().tz_localize(None)
        n, e, s = schedule[t]
        self.exposure[t] = e
        equity = self._equity()
        held = [x for x in ids if x != GOLD and self._qty(x) > 0]
        keep = [h for h in held if h in s.index and s[h] >= s.quantile(s1b.BUFFER)]
        port = keep + [x for x in s.sort_values(ascending=False).index if x not in keep and x in ids][: n - len(keep)]
        per = equity * (1 - CASH_BUFFER) * e / n
        fresh = {x: px for x in set(port) | set(held) | {GOLD} if (px := self._px(x, fresh_on=t))}
        want = {x: math.floor(per / fresh[x]) for x in port if x in fresh}
        if GOLD in fresh:
            want[GOLD] = math.floor(equity * (1 - CASH_BUFFER) * (1 - e) / fresh[GOLD])
        sells, buys = [], []
        for sym in sorted(set(want) | {x for x in ids if self._qty(x) > 0}):
            if sym not in fresh:                                  # didn't trade today: no reliable price, skip
                continue
            have, tgt = self._qty(sym), want.get(sym, 0)
            d = tgt - have
            if d == 0 or (have > 0 and tgt > 0 and abs(d) < MIN_REBAL * tgt):
                continue
            (buys if d > 0 else sells).append((sym, abs(d)))
        cash = self.portfolio.account(NSE).balance_total(INR).as_double()
        budget = (cash + sum(q * fresh[x] for x, q in sells)) * (1 - CASH_BUFFER)    # buys funded by cash + sells
        for sym, q in sells:
            self.submit_order(self.order_factory.market(ids[sym], OrderSide.SELL, Quantity.from_int(q)))
        for sym, q in sorted(buys, key=lambda b: b[0] == GOLD):                   # stocks first, gold last
            q = min(q, math.floor(budget / (fresh[sym] * 1.03)))                   # 3% headroom for the open gap
            if q > 0:
                budget -= q * fresh[sym] * 1.03
                self.submit_order(self.order_factory.market(ids[sym], OrderSide.BUY, Quantity.from_int(q)))

    def on_order_filled(self, event):
        self.fills += 1
        self.fees += event.commission.as_double()
        self.big.append((event.last_qty.as_double() * event.last_px.as_double(), str(event.instrument_id),
                         pd.Timestamp(event.ts_event, unit="ns").date()))


strat = S1BNautilus()
engine.add_strategy(strat)
engine.run()

# ---------------- report ----------------
eq = pd.Series(strat.equity).sort_index()
eq = eq.loc[WF_START:]
ret = eq.pct_change().dropna()
nifty = daily("NIFTY")["close"].reindex(eq.index).ffill()
rows = []
for ws in windows:
    we = ws + pd.DateOffset(months=4)
    e_w = eq.loc[(eq.index >= ws) & (eq.index < we)]
    if len(e_w) < 10:
        continue
    prev = eq.loc[:ws - pd.Timedelta(days=1)]
    start_val = prev.iloc[-1] if len(prev) else e_w.iloc[0]
    r_w = e_w.pct_change().dropna()
    path = pd.concat([pd.Series([start_val]), e_w.reset_index(drop=True)])
    nf = nifty.loc[(nifty.index >= ws) & (nifty.index < we)]
    nprev = nifty.loc[:ws - pd.Timedelta(days=1)]
    rows.append({
        "window": f"{ws:%Y-%m} to {(we - pd.Timedelta(days=1)):%Y-%m}", "N": window_n[ws],
        "return": round(float(e_w.iloc[-1] / start_val - 1), 4),
        "nifty": round(float(nf.iloc[-1] / (nprev.iloc[-1] if len(nprev) else nf.iloc[0]) - 1), 4),
        "max_dd": round(float((path / path.cummax() - 1).min()), 4),
        "sharpe_ann": round(float(r_w.mean() / r_w.std() * np.sqrt(252)), 2) if r_w.std() > 0 else None,
        "avg_exposure": round(float(np.mean([v for k, v in strat.exposure.items() if ws - pd.DateOffset(months=1) <= k < we - pd.DateOffset(months=1)] or [np.nan])), 2),
        "end_equity": round(float(e_w.iloc[-1])),
    })
tab = pd.DataFrame(rows)
years = (eq.index[-1] - eq.index[0]).days / 365.25
dd = eq / eq.cummax() - 1
summary = {
    "engine": "nautilus_trader " + __import__("nautilus_trader").__version__,
    "period": f"{eq.index[0]:%Y-%m-%d} to {eq.index[-1]:%Y-%m-%d}", "start_equity": CAPITAL, "end_equity": round(float(eq.iloc[-1])),
    "cagr": round(float((eq.iloc[-1] / CAPITAL) ** (1 / years) - 1), 4),
    "sharpe_daily_ann": round(float(ret.mean() / ret.std() * np.sqrt(252)), 2),
    "max_dd": round(float(dd.min()), 4), "max_dd_date": f"{dd.idxmin():%Y-%m-%d}",
    "nifty_cagr": round(float((nifty.iloc[-1] / nifty.iloc[0]) ** (1 / years) - 1), 4),
    "windows_positive": f"{(tab['return'] > 0).sum()}/{len(tab)}", "windows_beat_nifty": f"{(tab['return'] > tab['nifty']).sum()}/{len(tab)}",
    "fills": strat.fills, "fees_total_inr": round(strat.fees), "rebalances": len(schedule),
}
print("largest fills (Rs, instrument, date):", sorted(strat.big, reverse=True)[:5])
pd.set_option("display.width", 200)
print(tab.to_string(index=False))
print(json.dumps(summary, indent=1))
(ROOT / "results" / "nautilus_walkforward.json").write_text(json.dumps({"summary": summary, "windows": rows}, indent=1))
