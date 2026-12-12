# Work done — 2026-12-11 (revision 3: which stocks + second instrument)

**Today's objective (README):** pick the market(s) to trade. Constraints: ₹1 lakh, no salary slip, no dual citizenship, nothing hard to get.

## 0. Latest answers (revision 3)

### Which stocks should a small trader trade? → NSE stocks with ₹1–10 cr/day traded value, ranked by momentum
**Hypothesis (capacity edge):** a ₹5,000 cr fund can't build a meaningful position in a stock that trades ₹1–10 cr a day without moving the price. A ₹10k position is <1% of one day's volume. So anomalies institutions would normally arbitrage away should survive in this zone. This is the only structural advantage a small trader has over institutions. Speed, information and cost advantages all belong to them.

**Data:** NSE bhavcopy 2012–2026, every EQ stock, **including delisted ones (survivorship-free)**. 4,094 stocks, 3,685 days. Corporate-action-adjusted returns via NSE's `prevclose`. Costs = delivery charges + bid-ask spread estimated from high/low (Abdi-Ranaldo). (`experiments/07`, `08`)

| Hypothesis (published) | Institutional (>₹100 cr/day) | Mid (₹10–100 cr) | **Small-trader (₹1–10 cr)** |
|---|---|---|---|
| 12-1m momentum (Jegadeesh-Titman 1993; stronger with low coverage, Hong-Lim-Stein 2000) | 0.59%/mo, t 1.0 ✗ | 1.40%/mo, t 3.3 | **1.69%/mo, t 4.3, both halves ✓** |
| Near 52-week high (George-Hwang 2004) | t 0.5 ✗ | t 2.7 ✓ | **t 3.5, both halves ✓** |
| 1-month reversal (Jegadeesh 1990) | ✗ | ✗ | **Opposite:** recent losers keep losing. Never buy dips here. |
| Low volatility (Blitz-van Vliet 2007) | ✗ | ✗ | ✗ |
| Volume shock (Gervais et al. 2001) | ✗ | ✗ | spread t 3.2, but long-only after costs ≈ 0 ✗ |

The momentum and 52-week-high edges **grow as liquidity falls**: not significant where institutions trade, significant where they can't. That's exactly what the capacity hypothesis predicts. Small-trader minus institutional, 52-week high: +13%/yr, t 3.7.

**Deployable rule → README gate** (`experiments/08`): each month hold the top-10 stocks by (momentum rank + 52w-high rank) from the ₹1–10 cr bucket, price ≥ ₹10. Keep a holding while it's in the top 30%. ₹10k per stock, all costs included.

| Test | Result | Pass |
|---|---|---|
| OOS 2020–26 | 20.5% CAGR, Sharpe 0.82, max DD −33% | ✅ |
| Walk-forward (N chosen yearly) | 19.1% CAGR, positive 8/10 years | ✅ |
| Monte Carlo (block bootstrap, 1y) | P(loss) 25%, 5th pct −22% | ❌ |
| Cross-asset (same rules, ₹10–100 cr bucket) | 26% CAGR, Sharpe 1.08 | ✅ |
| **Gate** | **3/4 → valid** | ✅ |
| Benchmark | OOS **1.75× Nifty 50** (20.5% vs 11.7%), not 2× | ⚠️ |

**Honest caveats:**
1. Excess over simply holding *all* ₹1–10 cr stocks is +9.1%/yr with t 1.9, which is borderline. Part of the return is the small-cap premium itself.
2. 2021 (+130%) is a big contributor. The last 3 years were weak (+11%, +1%, +7%).
3. Delisted stocks are assumed to exit flat, which is optimistic.
4. STCG 20% applies (monthly turnover).
5. Small-cap-specific risks: ASM/GSM surveillance (100% margin, trade-to-trade), lower-circuit lock-ins and pump-and-dump names.
6. I tested 5 hypotheses and kept 2, but both were chosen in advance from the literature.

**Verdict:** the best evidence-backed stock edge found, and it fits ₹1 lakh. **Paper-trade or run small** before scaling. Next improvement to test: a regime filter (e.g. go to cash when the small-cap bucket is below its 200d average) aimed at the 2018/2022 drawdowns. Keep it only if it improves the gate.

### Second instrument (non-crypto) → **Gold** (MCX Gold Petal/Guinea, or a Gold ETF on NSE)
Tested in INR, 2008–2026 (`experiments/06`):

| | CAGR | Sharpe | Max DD | Corr w/ Nifty | Avg return in Nifty's worst 5% months |
|---|---|---|---|---|---|
| **Gold (INR)** | **13.2%** | **0.72** | −33% | **−0.02** | **+3.5%** |
| Silver (INR) | 10.7% | 0.47 | −65% | 0.10 | −2.9% |
| Crude (INR) | 3.7% | 0.31 | −90% | 0.11 | −0.1% |
| EUR-USD | −1.6% | −0.08 | −40% | 0.12 | −1.0% |
| Nifty 50 (price) | 7.9% | 0.48 | −60% | — | −13.1% |

**Why gold:**
- **Positive drift:** global gold plus structural INR depreciation. t 3.1 in the recent half.
- **Zero correlation with stocks** and it **pays off in equity crashes**, so it offsets the small-cap momentum book's worst months.
- **Most liquid small contract on MCX** (Gold Petal 1g, Guinea 8g).
- **Gold ETFs** (e.g. GOLDBEES) trade in the cash segment **with no STT** and need no F&O activation.

**Why not the others:**
- **Crude:** no drift, a 90% drawdown, and no trend edge.
- **Silver:** a noisier version of gold.
- **Forex:** cross pairs are legal without exposure, but NSE currency turnover has collapsed (~₹5k cr/day) and EUR-USD shows nothing.
- **Trend-following** on gold, silver and crude, even as a portfolio, is **not significant** (needs 50+ markets).

**Honest caveat:** gold's edge is a *risk premium and diversifier*, not an advantage over institutions. Nobody small has an edge in gold. Use it as the stabilising sleeve (e.g. 20–30% of capital), traded with simple rules. Don't expect alpha.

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
| 7b | Survivorship-free NSE panel (bhavcopy 2012–26) + small-trader stock hypotheses + deployable gate | ✅ `experiments/07`, `08`: **momentum + 52w-high in the ₹1–10 cr bucket passes 3/4** |
| 7c | Second instrument (gold/silver/crude/forex) | ✅ `experiments/06`: **Gold** |
| 8 | **Next:** regime filter on the small-cap momentum book; open an Angel One or Fyers account → paper-trade it monthly; 15m NSE history for intraday work | ⬜ |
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
experiments/   00_validate_tools · 01_lookahead_audit · 02_indicator_significance · 03_market_facts · 04_strategy_validation · 05_india_markets · 06_second_instrument · 07_small_trader_stocks · 08_small_cap_momentum_gate
results/       outputs (csv/json)
research/      papers/
data/          parquet cache (git-ignored)
```

## Daily log

### 2026-12-11 — summary
1. Restructured the repo (`ps/`, `experiments/`, `results/`). Fixed a lookahead bug (`bfill`) that leaked future data into 12 indicator columns. Built statistics tools and checked them on pure-noise data.
2. Market selection: NSE cash equities are primary, **gold** (MCX Petal/Guinea or a Gold ETF) is the second instrument, and crypto is research-only. Ruled out Nifty futures (capital), option buying/selling (no edge after costs), and offshore forex/USD-INR/US derivatives (illegal or restricted). The cheapest automation setup costs about ₹350–3,350/yr.
3. Disproved: all 241 indicators on 15m crypto (0 of 964 tests survive), crypto time-of-day/autocorrelation effects, BTC/commodity trend-following, and the Nifty option-selling premium. A survivorship-biased momentum "pass" was exposed as fake.
4. Found on survivorship-free NSE data (2012–26, 4,094 stocks incl. delisted): momentum and 52-week-high edges exist **only where institutions can't trade** (₹1–10 cr/day stocks). A monthly top-10 rule passes the gate 3/4: 20.5% CAGR out of sample vs Nifty 11.7% (1.75×), with caveats.

## What remains to be done
1. **Regime filter** on the small-cap momentum book (e.g. go to cash when the ₹1–10 cr bucket is below its 200d average). Keep it only if it fixes the failed Monte Carlo test and the 2018/2022 drawdowns.
2. **Combine stocks + gold** (e.g. 70/30) and re-run the gate on the combined portfolio. Gold's zero correlation should cut drawdown and P(loss).
3. **Robustness:** realistic delisting returns, ASM/GSM/T2T and circuit-lock filters, and a deflated Sharpe for the hypotheses tried.
4. **Decide the gate rules:** add "point-in-time data only" as a hard rule and make 2× benchmark a target, not a gate (your call).
5. **Broker account:** open Angel One or Fyers (free API + data), sign the NSE "tech-savvy" undertaking, set up a static IP (Oracle free VM or ISP static IP).
6. **Paper-trade** the monthly stock book and the gold sleeve for 2–3 months. Compare live fills and slippage to the backtest's cost assumptions.
7. **15m NSE intraday research:** pull 5 years of 15m history via the broker API and run the same significance pipeline cross-sectionally on the small-trader bucket.
8. **Execution system:** Nautilus adapter for the broker, order lifecycle (rejects, partial fills, circuit-locked orders, unfilled "fake" orders), and reconciliation with the broker's positions.
9. **Risk, trade and entry/exit management:** position sizing (volatility clustering is the one robust crypto fact), max drawdown kill-switch, per-stock caps, rebalance-day rules.
10. **Phone dashboard:** Telegram bot showing positions/P&L, with a halt button and live parameter changes.
11. **Go live small** (₹25–50k) only after paper results match the backtest. Scale toward ₹1L and beyond as live performance confirms.
12. **Crypto (later):** revisit only after a CA confirms the tax treatment. Use it as a 24×7 research venue for execution testing.

### 2026-12-12 — summary
1. **Papers:** 12 PDFs in `research/papers/` (8 more to download manually); `INDEX.md` maps each to a sleeve. `CLAUDE.md` (full plan) and `Master.md` (active strategy) written.
2. **Broker:** Angel One SmartAPI adapter `ps/broker/angel.py` behind a broker-agnostic interface (`ps/broker/base.py`). Tested offline; live login pending `ANGEL_CLIENT_CODE / ANGEL_PIN / ANGEL_TOTP_SECRET` in `.env`. `.env` and `logs/` now git-ignored.
3. **New free data:** NSE delivery % 2012–26 (`ps.data.nse_delivery`).
4. **Data bug fixed:** EQ-only panel treated EQ→BE/BZ surveillance moves as delistings (14 of 18 "delistings" in the S1 book). `ps/panel.py` now values through series moves; entries EQ-only; true delistings at last price −10%.
5. **Idea screen** (`experiments/09`, 35 tests, BH-FDR): no signal survives as a standalone long-only strategy after costs. Incremental over S1: delivery %, seasonality, RSI-pullback, MAX-lottery significant.
6. **Regime filters** (`experiments/10`): 200d-average regime × momentum-vol scaling into gold is best; HMM barely helps, jump model hurts.
7. **Strategy S1-B** (`experiments/11`): S1 + MAX21 lottery filter + overlay → **gate 4/4**, OOS 2020–26 CAGR 27.5% / Sharpe 1.22 / DD −23% (2.4× Nifty), walk-forward Sharpe 1.21, P(loss 1y) 13%, deflated Sharpe 0.994 over 77 trials. Pre-tax; gold's strong 2020–26 flatters the overlay.

**Next:** finalise trade/execution/risk management for S1-B (Master.md §5–7), STCG-after-tax check, Angel login smoke test, then 2 months of paper trading.
8. **Trade / risk / execution management** (`experiments/12`, daily simulator `ps/sim.py`): stops, trailing stops, take-profits, weekly opposite-signal exits and inverse-vol sizing all failed the adopt rule. Equal weight with monthly exits stays (19.7% CAGR / Sharpe 1.00 / DD −24% at N=20, all costs incl. brokerage). Paying 2× the spread costs 6.5%/yr, so execution focuses on spread: passive → mid → touch → cross inside NSE's 15:00–15:30 closing VWAP window.
9. **Live system** `ps/live/` (signal → risk → OMS → execution) on the Angel adapter + `ps/broker/paper.py`. Paper by default; live needs `--live` and `LIVE_TRADING=yes`. Tested end to end in paper mode (offline quotes), OMS ghost-order handling tested with a fake broker, halt/resume tested. Strategy defined once in `ps/s1b.py`.
10. **Nautilus** walk-forward backtest (`experiments/13`, 4-month windows, ₹1L cash account, integer shares): CAGR 21.1% vs Nifty 12.3%, Sharpe 1.29, max DD −25.1%, 22/30 windows positive. The first run exposed a stale-price sizing bug in the backtest strategy (fixed with the live runner's fresh-price + cash guards).
11. **ETF bug fixed (new trial):** ETFs trade in the EQ series and were being ranked as stocks (HEALTHIETF appeared in a live plan). They are now excluded by ISIN prefix `INF…` (`ps.data.nse_etf_symbols`, 626 symbols across 2012–26, built from the first bhavcopy of each month; `ps/panel.py` drops them from `eq`). Re-run, with the deflated Sharpe now counting 111 trials (the earlier exp 11 run and exp 12 included):
   - `experiments/11` S1-B: still **4/4**. OOS N=15 32.2% / Sharpe 1.29 / DD −22%; walk-forward 26.4% / 1.19 / −24%, 8/10 years up; P(loss) 14%; cross-bucket Sharpe 0.97; DSR 0.992.
   - `experiments/13` Nautilus: 23.6% CAGR / Sharpe 1.38 / max DD −26.5% (Mar 2020); latest window Sep–Dec 2026 −15.2%.
12. **Ring-fenced live mode:** `--live` needs `STRATEGY_CAPITAL`. The bot only sees its own OMS fills and `STRATEGY_CAPITAL` + sales − buys − estimated charges, never the rest of the Angel account. Tested with a fake account.
13. **Capital and capacity:** below ₹25k the book is distorted (whole shares, fixed DP charges: ~12–15%/yr drag at ₹10k). Capacity is fine up to ~₹20L (93% of picks under 1% ADV), but only 25% of picks qualify at ₹1 Cr. Plan: paper → ₹10k plumbing → ₹25k → scale. Master.md rewritten in plain language.
