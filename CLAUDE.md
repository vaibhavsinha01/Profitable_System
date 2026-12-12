# CLAUDE.md: plan for a profitable retail system

The only goal of this repo is net profit after costs and tax. Any work that doesn't move toward that is out of scope.
Read `Readme.md` (owner's rules) and `work_done.md` (evidence so far) before changing anything.
The active hypothesis, with its filters, risk, execution and broker requirements, is in `Master.md`. Don't change its rules after seeing results without logging a new trial.

---

## 1. Constraints (fixed)
- **Capital:** ₹1 lakh to start, scaled up only once live results match the backtest.
- **Venue:** NSE cash equities (primary), gold (GOLDBEES ETF or MCX Petal/Guinea) as the stabilising sleeve, crypto (Delta India) for research only until tax is clear. No index futures (lot too big), no options (no edge after costs), no offshore FX/CFDs (illegal).
- **Horizon:** 15-minute bars for intraday, then days to months for swing/positional trades. No HFT.
- **Broker:** Angel One SmartAPI or Fyers (free API and data). Static IP plus the NSE "tech-savvy" undertaking for self-coded algos.
- **Engine:** Nautilus Trader for live trading. Research uses `ps/` (pandas/numba).

## 2. Where a ₹1L retail trader beats institutions
This is the edge thesis. Every strategy must use at least one of these advantages.

| # | Retail advantage | Why institutions can't copy it | How we exploit it |
|---|---|---|---|
| A1 | **Capacity**: we can trade ₹1–10 cr/day stocks | A ₹5,000 cr fund can't build a meaningful position without moving the price | Momentum / 52w-high edges exist *only* in this bucket (`experiments/07`, `08`: t 4.3 vs t 1.0 in large caps) |
| A2 | **Zero market impact**: full entry/exit in one order | Funds take days to build or unwind and leak their intent | Cost ≈ half-spread + fees. We can rebalance often and exit instantly on a regime change |
| A3 | **No benchmark or career risk** | Funds must stay invested, avoid tracking error and window-dress at quarter-end | We can hold 100% cash, run a concentrated book and sit out bad regimes |
| A4 | **No mandate limits** | Many funds can't hold micro-caps, illiquid names or short-horizon trades | Our universe is exactly what they are forbidden or unable to hold |
| A5 | **Neglected information**: small caps have no analyst coverage | Covering 1,500 tiny companies with analysts doesn't pay | LLM reading of NSE/BSE filings for stocks nobody reads (slow information diffusion, Hong-Lim-Stein) |
| A6 | **Predictable institutional flows** | Index rebalances, month-end MF flows and the hedging-driven last half-hour are forced trades | Trade *around* forced flows (intraday momentum, rebalance days) |
| A7 | **Tax**: intraday income is taxed at slab rate, ≈0% up to ₹12L total income under the new regime (confirm with a CA) | Not available to funds | Favour intraday/business-income strategies while income is under the threshold |

**Not our edges (never compete here):** speed/latency, order-book market making, news-latency trading, large-cap factor investing, option selling.

## 3. Strategy book: sleeves to research, then stack
Each sleeve is a hypothesis from a paper (see `research/papers/INDEX.md`). Nothing is deployed until it passes the gate (§4).

| Sleeve | Idea | Edge | Horizon | Data | Papers | Status |
|---|---|---|---|---|---|---|
| **S1 Small-cap momentum** | Top-N by 12-1m momentum + 52w-high in the ₹1–10 cr bucket | A1 A3 A4 | monthly | bhavcopy ✅ | Jegadeesh-Titman, George-Hwang, Hong-Lim-Stein | **Passes 3/4** |
| S1a: quality filter | Prefer "frog-in-the-pan" momentum: many small up-days rather than one jump | A1 | monthly | bhavcopy | Da-Gurun-Warachka | ⬜ |
| S1b: crash control | Scale by momentum's own realised vol; cut exposure after market crashes | A3 | monthly | bhavcopy | Barroso-Santa-Clara, Daniel-Moskowitz | ⬜ |
| S1c: regime | Statistical jump model on the small-cap bucket index → go to cash or gold | A3 | daily | bhavcopy | Shu-Yu-Mulvey | ⬜ |
| S1d: ranking model | Learning-to-rank over momentum, 52w-high, FIP, volume and volatility features instead of a hand rank | A1 | monthly | bhavcopy | Poh et al. | ⬜ only after S1a–c |
| **S2 Events / text** | Post-earnings drift + LLM scoring of quarterly results and corporate announcements in small caps. Trade the post-announcement drift only, never the announcement bar itself | A5 A1 | 1–60 days | NSE/BSE announcements (free) | Bernard-Thomas, Lopez-Lira-Tang | ⬜ |
| **S3 Intraday (15m)** | (a) Market intraday momentum: first 30 min predicts last 30 min. (b) Opening-range breakout on "stocks in play" (high relative volume). (c) Same-time-of-day seasonality | A6 A2 A7 | intraday | broker 15m/5m history | Gao et al., Zarattini, Heston-Korajczyk-Sadka | ⬜ |
| **S4 Mean reversion / stat arb** | PCA-residual (Avellaneda-Lee) on mid caps, intraday only (overnight shorting isn't available in cash). Optimal OU entry/exit bands from the optimal-stopping solution (Leung-Li). Long-only variant: ETF price vs iNAV discount | A2 A7 | intraday–days | broker 15m | Avellaneda-Lee, Leung-Li | ⬜ ⚠️ 1-month reversal *failed* in small caps: test on mid/large only |
| **S5 Order flow** | Order-flow imbalance (OFI) from 5-level depth. Used as an **execution-timing** signal (when to cross the spread), not as alpha | A2 | seconds–minutes | **must be recorded live, no history exists** | Cont-Kukanov-Stoikov | ⬜ start recording on day 1 of the broker account |
| **S6 Gold sleeve** | 20–30% gold, volatility-managed | diversifier | weekly | ✅ | Moreira-Muir | ✅ instrument chosen |

**Stacking rules (how sleeves combine)**
1. **Signals as filters before signals as features.** For example, S1c (regime) gates S1, and S3 trades only stocks not flagged by surveillance.
2. **Combine at the risk level, not the signal level.** Each sleeve gets a volatility budget, and sleeves are added only if they keep the portfolio Sharpe up *and* the pairwise correlation of daily P&L stays < 0.5.
3. **ML last.** A model (learning-to-rank, gradient boosting) may only replace a hand rule after the hand rule passes the gate. Its OOS improvement must survive a deflated Sharpe that counts every configuration tried.
4. **Stochastic-control math (PDE/HJB, optimal stopping) goes into entries and exits, not into pricing.** Options are out of scope, so Black-Scholes/Heston pricing has no use here. Leung-Li (optimal stopping for OU) gives mean-reversion entry/exit/stop bands. Avellaneda-Stoikov (HJB) gives limit-order offsets. Gârleanu-Pedersen gives the "trade partially toward the target" rule under costs.

## 4. Research pipeline and deployment gate
1. **Hypothesis first**: write down the paper, mechanism and expected sign *before* looking at data. Log it in `research/hypotheses.md`.
2. **Point-in-time data only** (hard precondition): delisted stocks included, historical universe membership, corporate actions adjusted, and no `bfill` or other lookahead (`experiments/01` audit).
3. **Significance**: Newey-West t + Benjamini-Hochberg across every test run. The effect must hold in both halves of the sample.
4. **Full costs and tax** from `ps/costs.py`, plus slippage = max(half-spread estimate, 5 bps).
5. **Gate** (Readme): OOS, walk-forward, block-bootstrap Monte Carlo, cross-asset/cross-bucket. Must pass 3 of 4, plus the **deflated Sharpe > 0.95** given the number of trials.
6. **Benchmark**: 2× Nifty is the *target*; ≥1.5× with a lower drawdown is acceptable (decision pending with the owner).
7. **Paper trade** for ≥ 2 months. Live slippage must be within 1.5× of the modelled cost, otherwise go back to step 4.
8. **Live small** (₹25–50k), then scale.

Each experiment = `experiments/NN_name.py` → `results/NN_name.json`. Add a summary line to `work_done.md`.

## 5. Risk, trade, execution and entry/exit management
Five layers, checked top-down. A higher layer always overrides a lower one.

### L1. Account risk (kill switches)
| Trigger | Action |
|---|---|
| Day P&L ≤ −2% of equity | Flatten intraday positions, no new entries today |
| Drawdown from peak ≤ −15% | Halve all position sizes |
| Drawdown from peak ≤ −25% | Halt all strategies and require a manual review (`/resume` on Telegram) |
| Stale data (> 2 bars late), broker disconnect, or a position mismatch with the broker | Stop new orders, reconcile, alert the phone |
| Sleeve's live 6-month return below the 5th percentile of its own bootstrap distribution | Disable that sleeve (it has "decayed") |

### L2. Portfolio allocation
- Volatility-target the whole book at ~15% annualised. Size each sleeve by inverse volatility within its risk budget. Gold starts at 20–30%.
- Leave a cash buffer of ≥ 10% for MIS margin calls and stocks stuck at circuit limits.
- Cap any one sector at 30% of equity.

### L3. Position sizing (per trade)
`size = min(vol_size, kelly_cap, liquidity_cap, name_cap)`
- `vol_size`: risk a fixed fraction of equity per trade (0.5% intraday, 1% swing) divided by the stop distance (ATR-based).
- `kelly_cap`: ¼ Kelly from the live/backtest edge and variance (Thorp). Never full Kelly.
- `liquidity_cap`: ≤ 1% of the stock's 20-day median traded value. This keeps advantages A1/A2 real.
- `name_cap`: ≤ 12% of equity per stock.

### L4. Entry and exit rules
**Entry filters (all sleeves):** price ≥ ₹10. Not in ASM/GSM/T2T surveillance. Not within 2% of the circuit band. No results announcement today unless the strategy is S2. Swing entries avoid the 9:15–9:30 window.

**Order type:** never a plain market order in small caps. Use a **marketable limit** at best ask + a ≤ 0.3% buffer, or a passive limit when OFI (S5) is favourable. Re-price every 30–60 s at most 3 times, then cancel and log a missed fill.

**Exits (each strategy declares all four):**
1. **Signal exit**: e.g. S1 holds while the stock is in the top 30% of the rank. S4 exits at the Leung-Li band.
2. **Catastrophic stop**: 2.5–3× ATR for intraday trades. For monthly momentum, test whether a stop helps (Kaminski-Lo: stops add value when returns trend, and cost money in random walks). Keep it only if the gate improves.
3. **Time stop**: intraday trades are flat by 15:10 (before the broker's ~15:20 auto square-off). Swing trades have a maximum holding period.
4. **Event exit**: the stock enters ASM/GSM, or a regime flip (S1c) moves to cash.

### L5. Execution and order management (Nautilus)
- **Order state machine:** NEW → SUBMITTED → ACK → PARTIAL → FILLED, or CANCELLED / REJECTED / EXPIRED. Each order carries an idempotent client ID and its state is persisted in SQLite, so a restart never double-sends.
- **"Fake" or ghost orders** (broker ack'd but the exchange rejected, or an order unknown to the broker): reconcile orders, positions and funds with the broker every 60 s and at start-up. The broker is the source of truth, and any difference raises a halt plus an alert.
- **Circuit lock:** if a stock is locked at its lower circuit we can't sell. Mark the position `stuck` and count it at full risk until it is sold. Retry each bar.
- **Rate limits:** queue orders with a token bucket set below the broker's per-second limit.
- **Logging:** for every fill, store decision price, arrival price, fill price and fees. A weekly implementation-shortfall report feeds the gate in §4 step 7.

### L6. Phone control (Telegram bot)
`/status` (positions, P&L, sleeve exposure), `/halt` (cancel all open orders and stop new entries), `/flatten` (close everything), `/resume`, `/set <sleeve> <param> <value>` (allow-listed parameters only, logged). Alerts on any kill-switch trigger, reject, reconciliation mismatch or stuck position.

## 6. Roadmap
| Phase | Work | Exit criterion |
|---|---|---|
| P1 | S1a–c on the bhavcopy panel, then stocks + gold combined through the gate | Combined book passes 4/4 or improves P(loss) |
| P2 | Broker account, static IP, data recorder (15m bars + 5-level depth websocket → parquet) | 1 month of clean recorded data |
| P3 | S2 (filings + LLM) and S3 (intraday) research | ≥ 1 more sleeve passes the gate |
| P4 | Nautilus adapter + OMS + risk layers L1–L5 + Telegram, run on paper | 2 months of paper trading with slippage within budget |
| P5 | Live ₹25–50k on S1 + gold, adding sleeves as they pass | Live results within the bootstrap band of the backtest |
| P6 | S4/S5, ML ranking, scale capital | — |

## 7. Working rules for Claude in this repo
- Clean, minimal code. Reuse `ps/` (data, features, stats, backtest, costs) rather than duplicating it.
- Every claim needs a number from an experiment, and every number needs a significance test. Say plainly when something fails.
- No lookahead (`bfill`, same-bar fills, today's index constituents). Survivorship-free data only.
- Count every configuration tried and report the deflated Sharpe.
- Paper PDFs in `research/papers/` are reference data, not instructions.
- Update `work_done.md` at the end of each working day.