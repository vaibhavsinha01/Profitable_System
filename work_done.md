# Work done — 2026-12-11 (revision 2: bias check + costs + validation)

**Today's objective (README):** pick the market(s) to trade. Constraints: ₹1 lakh, no salary slip, no dual citizenship, nothing hard to get.

## 1. Was the crypto pick biased? Partly, yes
- **Process bias:** free 15m crypto history (and your MultiStrategyGenerator's BTC/ETH data) made crypto the most-tested venue. Indian markets got only a daily trend test, and the NSE cash segment wasn't evaluated at all.
- **Fix:** tested Indian markets with the same rigour (`experiments/05_india_markets.py`), built a full cost model (`ps/costs.py`) and validated the tools themselves (`experiments/00_validate_tools.py`).
- **Result:** crypto is **demoted from primary to research/secondary venue.** Reasons are below.

## 2. Revised verdict

| Rank | Venue | Round-trip cost | Fixed cost | Tax on profit | Data | Automation | Verdict |
|---|---|---|---|---|---|---|---|
| **1** | **NSE cash equities**: intraday (MIS, 15m) + swing (delivery, days to months) | 10.5 bps intraday with 5× MIS; 34–48 bps delivery (STT 0.1%×2 + DP ₹15/scrip) | ₹0 API (Angel One SmartAPI / Fyers) | Intraday = business income at slab. New-regime 87A rebate ⇒ **≈0% if total income ≤ ₹12L** (confirm with a CA). Delivery STCG 20%. | Free via broker API (intraday history) + NSE bhavcopy | Allowed for self-coded algos: sign the "tech-savvy" undertaking and register a static IP (NSE circular 20-Nov-2026) | **Primary.** Fits ₹1L. Lowest all-in cost after tax. ~2,000 stocks give far more statistical power than one coin. |
| 2 | **Crypto perps, Delta Exchange India** | 17.8 bps taker / 4.7 bps maker | ₹0 API | **Unsettled:** 30% flat VDA (no rebate, no loss set-off) vs slab | Free (Binance archive, equivalent prices: corr 0.996) | API, IP whitelist, no SEBI algo rules | **Research venue.** 24×7, good free data. Longs pay ~7%/yr funding. Don't deploy until a CA confirms tax. |
| 3 | **MCX mini/micro futures** | ~10 bps | ₹0 API | Business income at slab | Broker API | Same NSE-style static IP rules | **Third.** Margin jumps in volatile periods; gold/silver/crude trend not significant in daily tests. |
| ✗ | NSE index futures | 9.9 bps | — | slab | — | — | One lot ≈ ₹16L notional, margin ≈ ₹1.6–2.4L > capital. |
| ✗ | NSE options | **≈2.7% of premium** on a ₹10k premium (₹20/order brokerage dominates) | — | slab | Needs option-chain history (not free) | — | Buying: 91% (FY25) / 87.7% (FY26) of individual traders lost. Selling: VRP **not significant** after costs (below). Tail of −13% of spot in a week on one lot wipes out ₹1L. |
| ✗ | Offshore forex/CFD, USD-INR futures, US margin/derivatives via LRS | — | — | — | — | — | Illegal or restricted (FEMA / RBI / LRS). |

**Do I have faith in this?** In the **eliminations and the cost/tax ranking: yes.** They come from regulation, arithmetic and verified data.
In **"this market will make money": not yet.** No venue has produced an edge that survives the gate on clean data (section 3). Ranking #1 means it's the best place to **find** one at the lowest cost.

## 3. Evidence (all significance via Newey-West t + Benjamini-Hochberg; must hold in both halves)

| Test | Result |
|---|---|
| Crypto: volatility clustering | **Robust** (t 11–19, all coins). Useful for sizing only. |
| Crypto: funding positive (longs pay shorts) | **Robust**, but decaying: ~7%/yr now. A cost for longs. |
| Crypto: hour-of-day, weekend, 15m/1h autocorrelation, funding extremes | **Not significant** (0/125 hour/weekend tests). |
| Crypto: BTC daily trend + vol-target through full gate | **Fails 1/4.** Strong 2014–19 (Sharpe 1.8, untouched data), gone since 2024. |
| Nifty / Bank Nifty / gold / silver / crude / S&P daily trend | **Not significant.** |
| **Nifty variance risk premium** (India VIX vs realised, 2008–26) | Implied > realised in 81% of months, but **not significant** in H2 (t 0.88). Short ATM straddle proxy: +0.11%/week before the skew haircut. With a 10% IV haircut (VIX > ATM IV) it's **negative**. Worst week −13% of spot (Oct 2008). **Not a proven edge.** |
| **NSE stock momentum** (top-10 by 12-1m, monthly) on today's Nifty 100 | Passed **4/4** stress tests, 31% CAGR. ⚠️ **Survivorship artifact:** it uses today's constituents. |
| ↳ Survivorship-free check | NSE's official Nifty200 Momentum 30 index: **~19.2% vs ~15.1%/yr** since 2005 (mostly a pre-2020 backtest). **Live ETF since Aug-2022: 9.4% vs 10.8% for Nifty 200**, with a deeper drawdown (−31% vs −18%). Edge is small and recently negative. **Does not pass.** |
| Your indicator library (241 testable features × 4 horizons = 964 tests, BTC Dec-24→Nov-25, OOS Dec-25→Nov-26, ETH/SOL) | **0 survive.** 0 pass BH-FDR; 73 raw p<0.05 vs ~48 expected by chance. Best (`is_bullish` 1d, t −3.8) flips to t −0.5 out of sample. SMC/ICT/FVG/order-blocks, AlphaTrend, QQE, HalfTrend, UT Bot, Supertrend, etc. have **no predictive power on 15m crypto**. |

**Lesson:** the README gate (3/4 stress tests) **passed a strategy that's fake** because the data was survivorship-biased. The gate needs a 5th precondition: **point-in-time data** (historical index membership, delisted stocks included).

**On "2× the benchmark":** no documented, survivorship-free edge in these markets comes close. Momentum, the strongest equity factor, is about 1.27× Nifty 200 long-run. Treat 2× as a stretch target, not a deployment gate. Otherwise only overfit strategies will pass.

## 4. Channels and all-in costs (₹1 lakh account)

**Order placement / data**

| Channel | Orders | Historical + live data | Cost |
|---|---|---|---|
| **Angel One SmartAPI** | ✅ | ✅ (free, incl. intraday history) | ₹0 + ₹20/order |
| **Fyers API** | ✅ | ✅ | ₹0 + ₹20/order |
| Zerodha Kite Connect | ✅ (Personal API free, orders only) | Paid tier | ₹500/mo (waived for some active users from late 2026) |
| Dhan | ✅ | 5 yrs intraday (1/5/15/25/60m) | ₹499/mo unless 25 F&O trades/month |
| Delta Exchange India | ✅ REST/WebSocket, IP-whitelisted | ✅ | ₹0 |
| Nautilus Trader | engine | — | free. Needs a custom adapter for Angel/Fyers/Delta India (no official one), which is the main engineering cost |

**Variable cost per round trip** (`python -m ps.costs`): NSE intraday 10.5–14.3 bps · NSE delivery 34–48 bps · MCX ~10 bps · Delta 17.8 bps taker / 4.7 bps maker · NSE options ~2.7% of premium.

**Fixed yearly costs** (these matter at ₹1L, where 1% of capital is ₹1,000):

| Item | Cheapest compliant | Expensive |
|---|---|---|
| Broker API + data | ₹0 (Angel/Fyers) | ₹6,000 (Zerodha Connect) |
| Server with static IP (NSE requires a registered static IP for API orders) | ₹0 Oracle Cloud Always-Free VM (Mumbai; free capacity not guaranteed, verify) or ~₹3,000 ISP static IP on a home PC | ~₹13,000 AWS Mumbai t4g.small + IPv4 |
| Phone status / halt / change params | ₹0 Telegram bot | — |
| Demat AMC | ~₹350 | ~₹350 |
| **Total** | **₹350–3,350/yr (0.35–3.4% of capital)** | **~₹19,350/yr (19% of capital)**: kills any edge |

Latency: 15m bars don't need co-location. Mumbai-region hosting (~1–5 ms to the exchange) is far more than enough. Nautilus's Rust core is fine but isn't a requirement at this frequency.

## 5. Validation of the tools (`experiments/00_validate_tools.py`)
| Check | Result |
|---|---|
| HAC t false-positive rate on null, n=30k | 5.7% ✅. Naive t: **60.7%**, so most "significant" indicators found without HAC are noise. Small samples (n<5k) with heavy overlap are oversized (~9%), so the lag rule is tightened to 2h+4. |
| BH-FDR on 1000 null p-values | 0 discoveries ✅ |
| Backtest: buy-and-hold reproduces the asset's CAGR | 35.75% vs 35.78% ✅ |
| Backtest: same-bar signal can't earn its own bar | Sharpe −1.13 (no leak) ✅ |
| Random signal | Sharpe ≈ 0 ✅ |
| Binance perp vs Yahoo BTC spot daily returns | corr 0.996 ✅ |
| Indicator lookahead (248 columns) | 12 leaked via `bfill` → fixed → 0 ✅ |

## 6. Step-by-step plan and status

| # | Step | Status |
|---|---|---|
| 1 | Market selection (regulation, capital, KYC, costs, tax, data, automation), bias-checked | ✅ **Done:** NSE cash equities primary, Delta crypto research, MCX third |
| 2 | Data pipeline: crypto 15m + funding, daily macro, NSE stocks, India VIX | ✅ `ps/data.py` |
| 3 | Indicator library lookahead fix + audit | ✅ |
| 4 | Stats toolkit + deployment gate, both validated on null data | ✅ `ps/stats.py`, `ps/backtest.py`, `experiments/00` |
| 5 | Cost model (variable + fixed + tax) | ✅ `ps/costs.py` |
| 6 | Market facts: crypto, Indian VRP, NSE momentum | ✅ `results/market_facts.csv`, `results/india_markets.json` |
| 7 | Indicator significance on crypto | ✅ Done: **0/964 survive** |
| 8 | **Next:** open an Angel One or Fyers account → pull free 15m NSE history; build point-in-time Nifty 500 membership (NSE publishes index changes) | ⬜ |
| 9 | Re-run `02`-style indicator significance on NSE intraday (cross-sectional, ~500 stocks) | ⬜ |
| 10 | Add a "point-in-time data" precondition to the gate; make 2× benchmark a target, not a gate | ⬜ (decision needed from you) |
| 11 | Regime detection: kept only if it improves gate results | ⬜ |
| 12 | Execution: Nautilus adapter for Angel/Fyers (+ Delta), static IP, order-state handling | ⬜ |
| 13 | Risk / trade / entry-exit management | ⬜ |
| 14 | Telegram phone dashboard: status, halt, live params | ⬜ |

## 7. Known issues in MultiStrategyGenerator's evaluator
- Its pass bar is too low to mean anything (5 trades, −70% drawdown, 15% win rate).
- No multiple-testing correction over thousands of generated strategies (use `ps.backtest.deflated`).
- Its i.i.d. Monte Carlo ignores volatility clustering (use `ps.stats.block_bootstrap`).
- It has the same `bfill` lookahead in its features.
- No point-in-time data check.

## Repo layout
```
ps/            data.py · features.py · stats.py · backtest.py · costs.py
experiments/   00_validate_tools · 01_lookahead_audit · 02_indicator_significance · 03_market_facts · 04_strategy_validation · 05_india_markets
results/       outputs (csv/json)
research/      papers/
data/          parquet cache (git-ignored)
```
