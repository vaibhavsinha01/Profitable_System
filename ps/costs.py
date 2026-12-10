"""All-in cost model per venue for a Rs 1 lakh account. Rates as of Dec-2026 (sources in work_done.md).
Variable costs are in % of traded notional per ROUND TRIP; fixed costs in Rs per year."""
from __future__ import annotations

GST = 0.18


def nse_intraday(notional: float, slip_bps: float = 3) -> float:
    brokerage = 2 * min(20, 0.0003 * notional)
    exch = 2 * 0.0000307 * notional
    stt = 0.00025 * notional                      # sell side
    stamp = 0.00003 * notional                    # buy side
    sebi = 2 * notional * 10 / 1e7
    gst = GST * (brokerage + exch + sebi)
    return (brokerage + exch + stt + stamp + sebi + gst) / notional + 2 * slip_bps / 1e4


def nse_delivery(notional: float, slip_bps: float = 5, dp_charge: float = 15.34) -> float:
    exch = 2 * 0.0000307 * notional
    stt = 2 * 0.001 * notional                    # both sides
    stamp = 0.00015 * notional
    sebi = 2 * notional * 10 / 1e7
    gst = GST * (exch + sebi)
    return (exch + stt + stamp + sebi + gst + dp_charge) / notional + 2 * slip_bps / 1e4


def nse_futures(notional: float, slip_bps: float = 2) -> float:
    brokerage = 2 * 20
    exch = 2 * 0.0000183 * notional
    stt = 0.0005 * notional                       # sell side, 0.05% from 1-Apr-2026
    stamp = 0.00002 * notional
    gst = GST * (brokerage + exch)
    return (brokerage + exch + stt + stamp + gst) / notional + 2 * slip_bps / 1e4


def nse_options(premium: float, slip_pct_of_premium: float = 1.0) -> float:
    """Round trip as % of PREMIUM (options costs are levied on premium)."""
    brokerage = 2 * 20
    exch = 2 * 0.0003553 * premium
    stt = 0.0015 * premium                        # sell side, 0.15% from 1-Apr-2026
    stamp = 0.00003 * premium
    gst = GST * (brokerage + exch)
    return (brokerage + exch + stt + stamp + gst) / premium + 2 * slip_pct_of_premium / 100


def mcx_futures(notional: float, slip_bps: float = 3) -> float:
    brokerage = 2 * min(20, 0.0003 * notional)
    exch = 2 * 0.000021 * notional
    ctt = 0.0001 * notional                       # sell side, non-agri
    stamp = 0.00002 * notional
    gst = GST * (brokerage + exch)
    return (brokerage + exch + ctt + stamp + gst) / notional + 2 * slip_bps / 1e4


def delta_perp(notional: float, maker: bool = False, slip_bps: float = 3) -> float:
    fee = 0.0002 if maker else 0.0005
    return 2 * fee * (1 + GST) + (0 if maker else 2 * slip_bps / 1e4)


# Fixed yearly costs (Rs). Choose the cheapest compliant stack.
FIXED = {
    "broker_api_angel_or_fyers": 0,           # orders + historical/live data free
    "broker_api_zerodha_connect": 6000,       # Rs 500/mo for data (Personal API is free but has no data)
    "broker_api_dhan_data": 5988,             # Rs 499/mo unless 25 F&O trades/month
    "delta_india_api": 0,
    "server_aws_mumbai_t4g_small+ipv4": 13000,  # ~$9 + $3.65/mo IPv4 static IP
    "server_oracle_free_tier_mumbai": 0,      # Always-Free ARM VM + reserved IP (capacity not guaranteed)
    "server_home_pc+isp_static_ip": 3000,     # ISP static-IP add-on, approx; NSE needs a registered static IP
    "data_vendor_paid": 0,                     # not needed: broker APIs + Binance archive + NSE bhavcopy are free
    "phone_dashboard_telegram_bot": 0,
    "demat_amc": 350,
}

TAX = {  # how profits are taxed (confirm with a CA)
    "nse_intraday": "speculative business income @ slab; new-regime 87A rebate can make it ~0% if total income <= Rs 12L",
    "nse_fno_mcx": "non-speculative business income @ slab (same rebate logic); losses carry forward 8 yrs",
    "nse_delivery": "STCG 20% (<1y) / LTCG 12.5% above Rs 1.25L; rebate NOT available on STCG",
    "crypto_perp_delta": "UNSETTLED: 30% flat VDA (no rebate, no loss set-off) vs business income @ slab",
}


if __name__ == "__main__":
    rows = [
        ("NSE intraday equity, Rs 5L (MIS 5x)", nse_intraday(5e5)),
        ("NSE intraday equity, Rs 1L (no lev)", nse_intraday(1e5)),
        ("NSE delivery equity, Rs 10k/stock", nse_delivery(1e4)),
        ("NSE delivery equity, Rs 1L/stock", nse_delivery(1e5)),
        ("NSE index futures, 1 lot ~Rs 16L", nse_futures(16e5)),
        ("NSE options, Rs 10k premium (% of PREMIUM)", nse_options(1e4)),
        ("MCX futures, Rs 2L notional", mcx_futures(2e5)),
        ("Delta perp, taker", delta_perp(1e5)),
        ("Delta perp, maker (limit orders)", delta_perp(1e5, maker=True)),
    ]
    print(f"{'venue':48s} round-trip cost")
    for name, c in rows:
        print(f"{name:48s} {c*100:6.3f}%  ({c*1e4:5.1f} bps)")
    print("\nCheapest compliant fixed stack: Angel/Fyers API (0) + Oracle free VM or home static IP (0-3k) "
          "+ Telegram (0) + AMC 350 => Rs 350-3,350/yr = 0.35-3.4% of Rs 1L capital")
    print("Expensive stack: Zerodha Connect 6k + AWS 13k + AMC => ~Rs 19,350/yr = 19% of capital (kills any edge)")
