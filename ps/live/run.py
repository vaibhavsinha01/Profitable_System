"""Live / paper runner for S1-B.

  python -m ps.live.run plan                 # today's target and the orders it would send (no orders)
  python -m ps.live.run rebalance [--fast]   # paper rebalance (default). --fast skips the 14:40-15:25 schedule
  python -m ps.live.run rebalance --live     # real orders: also needs LIVE_TRADING=yes in .env
  python -m ps.live.run status | halt | resume

Rebalance window: the first 3 sessions of a month. Retries just re-run `rebalance`: the plan is always
target minus current holdings. Paper mode uses Angel live quotes when the login keys are in .env, else the last close.
"""
from __future__ import annotations

import argparse
import math
import sys
from dataclasses import replace

import pandas as pd
import requests

from ps.broker.angel import AngelBroker
from ps.broker.base import Side, env
from ps.broker.paper import OfflineQuotes, PaperBroker
from ps.live import risk
from ps.live.execution import BUY_DEADLINE, BUY_PHASES, SELL_DEADLINE, SELL_PHASES, Clock, FastClock, Leg, work
from ps.live.oms import OMS
from ps.live.signal import GOLD, Target, build_target

CASH_BUFFER = 0.01           # keep 1% of equity in cash for charges
MIN_REBAL = 0.25             # don't trade a held name's drift unless it's > 25% of its target value


class Ringfenced:
    """Live view of the account: only the shares this strategy bought (from its own fills in the OMS) and only
    the capital it was given (STRATEGY_CAPITAL + its sales - its buys). Your other holdings and cash are invisible,
    so they are never sold or spent."""

    def __init__(self, b, oms: OMS, capital: float):
        self.b, self.oms, self.capital = b, oms, capital

    def holdings(self):
        self.oms.sync()
        own = self.oms.owned()
        return [replace(h, qty=min(h.qty, own[h.symbol])) for h in self.b.holdings() if own.get(h.symbol, 0) > 0]

    def cash(self) -> float:
        self.oms.sync()
        return max(0.0, min(self.oms.strategy_cash(self.capital), self.b.cash()))

    def __getattr__(self, k):
        return getattr(self.b, k)


def notify(msg: str) -> None:
    """Print, and send to Telegram when TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are in .env."""
    print(msg)
    try:
        token, chat = env("TELEGRAM_BOT_TOKEN"), env("TELEGRAM_CHAT_ID")
        requests.post(f"https://api.telegram.org/bot{token}/sendMessage", data={"chat_id": chat, "text": msg[:4000]},
                      timeout=10)
    except RuntimeError:
        pass
    except requests.RequestException as e:
        print(f"(telegram failed: {e})")


def strategy_capital(live: bool) -> float:
    v = env_or_blank("STRATEGY_CAPITAL")
    if not v and live:
        sys.exit("--live needs STRATEGY_CAPITAL in .env (rupees this strategy may use, e.g. 10000)")
    return float(v) if v else 100_000


def make_broker(live: bool):
    """Returns (broker, oms, mode). Live trading goes through the ring-fenced view."""
    cap = strategy_capital(live)
    angel = None
    try:
        angel = AngelBroker()
        angel.login()
    except RuntimeError as e:                    # login keys missing / login failed
        print(f"Angel login unavailable ({e}); paper mode uses the last NSE close as quotes.")
        angel = None
    if live:
        if angel is None or env_or_blank("LIVE_TRADING") != "yes":
            sys.exit("--live needs a working Angel login and LIVE_TRADING=yes in .env")
        oms = OMS(angel, "live")
        return Ringfenced(angel, oms, cap), oms, "live"
    if angel:
        b = PaperBroker(angel.quote, cash=cap, series=angel.series, tick=angel.round_tick)
    else:
        from ps.panel import panel
        eq_last = panel()["eq"].iloc[-1]
        b = PaperBroker(OfflineQuotes(), cash=cap, series=lambda s: "EQ" if s == GOLD or bool(eq_last.get(s, False)) else "BE")
    return b, OMS(b, "paper"), "paper"


def env_or_blank(key: str) -> str:
    try:
        return env(key)
    except RuntimeError:
        return ""


def in_rebalance_window(asof: pd.Timestamp, today: pd.Timestamp) -> bool:
    from ps.panel import panel
    sessions_this_month = (panel()["close"].index.to_period("M") == today.to_period("M")).sum()
    return asof.to_period("M") <= today.to_period("M") and sessions_this_month <= 2


def make_plan(b, oms: OMS, t: Target) -> tuple[list[Leg], list[Leg], dict]:
    """Target minus holdings. Kept names stay; new slots go to the best-ranked names that pass the risk checks
    (a skipped name falls through to the next rank, so the book stays fully invested like the backtest)."""
    cash = b.cash()
    hold = {h.symbol: h.qty for h in b.holdings() if h.qty > 0}
    keep = [s for s in t.stocks if s in hold]
    candidates = [s for s in t.ranks.index[: 4 * t.n] if s not in hold]
    quotes = b.quote(sorted(set(hold) | set(candidates) | {GOLD}))
    px = {s: q["ltp"] for s, q in quotes.items() if q.get("ltp")}
    equity = cash + sum(q * px.get(s, 0) for s, q in hold.items())
    mult, dd = risk.drawdown_multiplier(oms, equity)
    e = t.exposure * mult
    per_name = equity * (1 - CASH_BUFFER) * e / t.n
    sells, buys, skipped, new = [], [], [], []
    for s in candidates:
        if len(new) >= t.n - len(keep):
            break
        qty = math.floor(per_name / px[s]) if s in px else 0
        why = "price above one slot" if s in px and qty == 0 else risk.check_leg(
            Side.BUY, s, qty * px.get(s, 0), quotes.get(s), b.series(s), t.adv.get(s), equity, t.n)
        if why:
            skipped.append(f"{s}: {why}")
        else:
            new.append(s)
    want = {s: math.floor(per_name / px[s]) for s in keep + new if s in px}
    want[GOLD] = math.floor(equity * (1 - CASH_BUFFER) * (1 - e) / px[GOLD]) if GOLD in px else 0
    for s in sorted(set(hold) | set(want)):
        d = want.get(s, 0) - hold.get(s, 0)
        if d == 0 or s not in px:
            continue
        resize = s in hold and want.get(s, 0) > 0
        if resize and abs(d) < MIN_REBAL * want[s]:                  # small drift: not worth the charges
            continue
        side = Side.BUY if d > 0 else Side.SELL
        if side is Side.SELL and s != GOLD and (why := risk.check_leg(side, s, abs(d) * px[s], quotes.get(s),
                                                                       b.series(s), t.adv.get(s), equity, t.n)):
            skipped.append(f"SELL {s}: {why}")
            continue
        (buys if d > 0 else sells).append(Leg(s, side, abs(d), px[s]))
    info = {"asof": t.asof.date(), "equity": round(equity), "cash": round(cash), "drawdown": round(dd, 3),
            "exposure": round(e, 2), "n": t.n, "skipped": skipped}
    return sells, buys, info


def fmt_plan(sells: list[Leg], buys: list[Leg], info: dict) -> str:
    lines = [f"S1-B plan (signal {info['asof']}): equity Rs {info['equity']:,}, cash Rs {info['cash']:,}, "
             f"drawdown {info['drawdown']:.1%}, equity exposure {info['exposure']:.0%}, N={info['n']}"]
    lines += [f"  SELL {l.qty:>5} {l.symbol:<12} ~Rs {l.qty * l.ref_price:>9,.0f}" for l in sells]
    lines += [f"  BUY  {l.qty:>5} {l.symbol:<12} ~Rs {l.qty * l.ref_price:>9,.0f}" for l in buys]
    lines += [f"  skipped: {x}" for x in info["skipped"]]
    return "\n".join(lines)


def cmd_plan(args) -> None:
    b, oms, mode = make_broker(args.live)
    held = [h.symbol for h in b.holdings()]
    t = build_target(held)
    print(fmt_plan(*make_plan(b, oms, t)))
    print("\nTop 15 by score:", ", ".join(t.ranks.index[:15]))
    if not in_rebalance_window(t.asof, pd.Timestamp.today()):
        print("(Not a rebalance window: rebalance runs in the first 3 sessions of a month.)")


def cmd_rebalance(args) -> None:
    if risk.halted():
        sys.exit("HALTED (data/live/HALT exists). Review, then `python -m ps.live.run resume`.")
    b, oms, mode = make_broker(args.live)
    t = build_target([h.symbol for h in b.holdings()])
    today = pd.Timestamp.today().normalize()
    if not (args.force or in_rebalance_window(t.asof, today)):
        sys.exit("Not in the rebalance window (first 3 sessions of the month). Use --force to override.")
    clock = FastClock() if args.fast else Clock()
    run = f"S1B{today:%y%m}"
    sells, buys, info = make_plan(b, oms, t)
    if risk.halted():                                               # the plan's drawdown check may have halted
        notify(f"S1-B HALTED at drawdown {info['drawdown']:.1%}: no orders sent. Review, then resume.")
        return
    notify(fmt_plan(sells, buys, info))
    left = work(oms, sells, run, SELL_PHASES, SELL_DEADLINE, clock) if sells else []
    # size buys to the cash actually available after the sells
    budget = b.cash() * (1 - CASH_BUFFER)
    funded = []
    for l in sorted(buys, key=lambda l: l.symbol != GOLD):          # stocks first, gold takes what is left
        qty = min(l.qty, math.floor(budget / (l.ref_price * 1.006)))
        if qty > 0:
            l.qty, budget = qty, budget - qty * l.ref_price * 1.006
            funded.append(l)
    left += work(oms, funded, run, BUY_PHASES, BUY_DEADLINE, clock) if funded else []
    equity = b.cash() + sum(h.qty * h.ltp for h in b.holdings())
    oms.record_equity(equity, b.cash(), info["exposure"])
    msg = f"S1-B {mode} rebalance done: equity Rs {equity:,.0f}"
    if left:
        msg += "\nUnfilled (re-run tomorrow): " + ", ".join(f"{l.side.value} {l.qty} {l.symbol}" for l in left)
    notify(msg)


def cmd_status(args) -> None:
    b, oms, mode = make_broker(args.live)
    hs = b.holdings()
    equity = b.cash() + sum(h.qty * h.ltp for h in hs)
    peak = max(oms.peak_equity() or equity, equity)
    print(f"[{mode}] equity Rs {equity:,.0f} | cash Rs {b.cash():,.0f} | drawdown {equity / peak - 1:.1%} | "
          f"{'HALTED' if risk.halted() else 'active'}")
    for h in sorted(hs, key=lambda h: -h.qty * h.ltp):
        print(f"  {h.symbol:<12} {h.qty:>6} @ {h.avg_price:>9.2f}  ltp {h.ltp:>9.2f}  P&L {h.ltp / h.avg_price - 1:+.1%}")


def cmd_halt(args) -> None:
    risk.HALT_FILE.parent.mkdir(parents=True, exist_ok=True)
    risk.HALT_FILE.touch()
    b, oms, mode = make_broker(args.live)
    oms.sync()
    for row in oms.db.execute("select tag from orders where status in ('SENT','PENDING','OPEN','PARTIAL')").fetchall():
        oms.cancel(row[0])
    notify(f"S1-B [{mode}] HALTED: open orders cancelled, no new orders until resume.")


def cmd_resume(args) -> None:
    risk.HALT_FILE.unlink(missing_ok=True)
    notify("S1-B resumed.")


def main() -> None:
    ap = argparse.ArgumentParser(prog="python -m ps.live.run")
    ap.add_argument("cmd", choices=["plan", "rebalance", "status", "halt", "resume"])
    ap.add_argument("--live", action="store_true", help="real orders via Angel One (default: paper)")
    ap.add_argument("--fast", action="store_true", help="paper only: run the schedule without waiting")
    ap.add_argument("--force", action="store_true", help="rebalance outside the window")
    args = ap.parse_args()
    if args.live and args.fast:
        sys.exit("--fast is for paper runs only")
    {"plan": cmd_plan, "rebalance": cmd_rebalance, "status": cmd_status, "halt": cmd_halt, "resume": cmd_resume}[args.cmd](args)


if __name__ == "__main__":
    main()
