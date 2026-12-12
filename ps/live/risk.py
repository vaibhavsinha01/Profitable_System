"""Risk management for S1-B (evidence: experiments/12).

Per-stock stop-losses, trailing stops, take-profits and weekly opposite-signal exits all REDUCED Sharpe and
WORSENED drawdown in the backtest, so they are not used. Risk is controlled at the book level instead:
  1. exposure overlay (vol target x 200d regime, ps.s1b.exposure) -> the rest in gold
  2. account kill switches on drawdown from the equity peak
  3. pre-trade checks that the backtest couldn't model (circuits, surveillance series, liquidity, size)
"""
from __future__ import annotations

from ps.broker.base import Side
from ps.live.oms import LIVE_DIR, OMS

DD_HALVE, DD_HALT = -0.15, -0.25
HALT_FILE = LIVE_DIR / "HALT"                 # created by `run halt` (or the phone bot); blocks all new orders
MAX_ADV_SHARE = 0.01                          # order value <= 1% of 60d median traded value
MAX_WEIGHT_MULT = 1.5                         # a single buy <= 1.5 x (equity / N)
MAX_SPREAD = 0.02                             # skip buys whose bid-ask spread is > 2% of mid


def halted() -> bool:
    return HALT_FILE.exists()


def drawdown_multiplier(oms: OMS, equity: float) -> tuple[float, float]:
    """(multiplier for equity exposure, drawdown). -15% from peak -> halve; -25% -> stop (manual resume)."""
    peak = max(oms.peak_equity() or equity, equity)
    dd = equity / peak - 1
    if dd <= DD_HALT:
        HALT_FILE.touch()
        oms.log("error", f"drawdown {dd:.1%} <= {DD_HALT:.0%}: HALTED, manual review needed")
        return 0.0, dd
    return (0.5 if dd <= DD_HALVE else 1.0), dd


def check_leg(side: Side, symbol: str, value: float, quote: dict | None, series: str, adv: float | None,
              equity: float, n: int) -> str | None:
    """Reason to skip this leg, or None if it may trade."""
    if quote is None:
        return "no quote"
    ltp, lo, hi = quote.get("ltp") or 0, quote.get("lowerCircuit") or 0, quote.get("upperCircuit") or 0
    if side is Side.BUY:
        if series != "EQ":
            return f"in {series} series (surveillance / trade-for-trade)"
        if hi and ltp >= hi * 0.995:
            return "at upper circuit"
        bid, ask = quote["depth"]["buy"][0]["price"], quote["depth"]["sell"][0]["price"]
        if bid and ask and (ask - bid) / ((ask + bid) / 2) > MAX_SPREAD:
            return f"spread {(ask - bid) / ((ask + bid) / 2):.1%} > {MAX_SPREAD:.0%}"
        if adv and value > MAX_ADV_SHARE * adv:
            return f"order {value:,.0f} > 1% of daily traded value"
        if value > MAX_WEIGHT_MULT * equity / n:
            return "order larger than 1.5x target weight"
    elif lo and ltp <= lo * 1.005:
        return "at lower circuit: STUCK, retry tomorrow"
    return None
