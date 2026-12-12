# Master.md: what the bot does, how well it did, how to run it

**Status (2026-12-12):** strategy **S1-B** passes all 4 backtest checks (deflated Sharpe 0.992, counting all 111 versions tried). The bot is built and runs on paper. **Next:** Angel login keys and DDPI, 2 months of paper trading, then live at ₹10k (test) → ₹25k.
**Other files:** `CLAUDE.md` (overall plan), `work_done.md` (evidence log), `research/papers/INDEX.md` (papers, cited as [#]).

---

## 1. The bot in plain words

**What it buys.** Small Indian companies that have gone up steadily over the past year and are close to their 52-week high. The idea, from published research, is that winners keep winning for a few more months, and the effect is strongest in small stocks that big funds can't buy.

**Which stocks it looks at.** NSE company shares (not ETFs) that:
- cost at least ₹10,
- trade ₹1–10 crore a day: big enough to buy and sell easily, too small for mutual funds to bother with,
- are in the normal "EQ" series, not under NSE surveillance.

**How it picks.** Each stock gets two scores:
1. how much it rose over the last 12 months, ignoring the latest month,
2. how close it is to its 52-week high.

It averages the two. Then it throws out the 20% of stocks with the biggest single-day jump in the last month. Those are "lottery" stocks: a one-day spike usually fades.

**How many it holds.** The top **20** stocks (the choice for 2027), with the same rupee amount in each. Every January it re-checks whether 10, 15 or 20 worked best over the previous 4 years.

**When it trades.** Once a month only: the first trading day of the month, near the close.
- Sells run from 14:40 to 15:00; buys run from 15:00 to 15:25.
- A stock you already hold is kept as long as it is still in the top 30%. It isn't sold just because it slipped from #3 to #12. This cuts trading costs.
- If an order doesn't fill, it tries again the next day, for up to 3 days.

**How much goes into stocks vs gold.** Not always 100% stocks:
- If the stock book has been swinging wildly lately (yearly volatility above 20%), it buys less, in proportion.
- If small caps as a group are below their 200-day average (a falling market), it halves the stock part.
- Whatever isn't in stocks goes into **GOLDBEES** (the gold ETF). Gold tends to hold up when small caps crash.

**What it does NOT do.** There are no stop-losses, take-profits or trailing stops. Each of these was tested and each one *lowered* returns: momentum makes its money from the few big winners, and stops cut them early or get shaken out by noise. The protection comes from the monthly re-ranking, the gold switch and the account-level safety switches below.

**Safety switches.**
| What happens | What the bot does |
|---|---|
| Account falls 15% from its peak | Halves the stock part |
| Account falls 25% from its peak | **Stops completely** until you type `resume` |
| Stock is at its upper circuit, its bid-ask spread is over 2%, or it moved to surveillance (BE/BZ) | Doesn't buy it; takes the next stock in the ranking |
| Order would be more than 1% of the stock's daily trading | Doesn't buy it |
| Stock is stuck at its lower circuit | Can't sell; marks it "stuck" and retries next run |
| You run `halt` | Cancels all open orders, sends nothing new |
| Your other holdings and cash in the Angel account | **Never touched.** The bot only sees the money in `STRATEGY_CAPITAL` and the shares it bought itself |

**How it places orders.** It never sends market orders. It starts with a patient limit price (bid when buying), then moves step by step to mid, to the touch, and finally a small cross, about 7 minutes per step. Anything not filled by 15:25 is cancelled and retried the next day. Every order is saved to a local database *before* it is sent, so a crash or restart can't send it twice.

**What you do.** Keep the PC on and online at 14:35 on weekdays; Task Scheduler starts the bot. Check the Telegram message or run `status`. Nothing else, unless a halt alert arrives.

---

## 2. How well it did (backtest, all costs included, before tax)

| | S1-B (this bot) | Same stocks, no gold/regime switch | Nifty 50 |
|---|---|---|---|
| Yearly return, 2020–26 (never used to design it) | **32.2%** | 22.5% | 11.4% |
| Sharpe (return per unit of risk; >1 is good) | **1.29** | 0.83 | 0.69 |
| Worst fall from a peak | **−22%** | −39% | −28% |
| Walk-forward 2017–26 (each year chosen only from earlier data) | **26.4%/yr, worst fall −24%, 8 of 10 years up** | 17.4%, −46% | — |
| Chance of losing money over any 1 year (Monte Carlo) | **14%**; a bad year (1-in-20) is about −12% | 28%, −30% | — |
| Same rules on bigger stocks (₹10–100 cr/day) | Sharpe 0.97 (still works) | 0.88 | — |

**Year by year (walk-forward):** 2017 +60% · 2018 −13% · 2019 +18% · 2020 +40% · 2021 +124% · 2022 −20% · 2023 +78% · 2024 +18% · 2025 +14% · 2026 +3%.

**Second, independent engine (Nautilus Trader, 4-month windows, `experiments/13`):**
- 2017-01 → 2026-12: **23.6%/yr** (Nifty 12.3%), Sharpe 1.38, worst fall **−26.5%** (March 2020).
- 22 of 30 windows up; 17 of 30 beat Nifty.
- ₹1L → ₹8.2L, after ₹3.7L of fees and spread.
- Worst windows: May–Aug 2018 −11.4%, Jan–Apr 2025 −7.8%, and **the latest one, Sep–Dec 2026: −15.2%** (Nifty +7.8%). The book is in a drawdown right now.

This engine uses whole shares, cash-only buying and next-day-open fills, so it's slightly stricter than the table above.

**What to expect, honestly:**
1. **Bumpy.** Losing years of −13% and −20% happen, and most of the gain came from a few big years (2021, 2023). Expect 1 losing year in 4 or 5.
2. **Before tax.** Most gains are short-term (under 1 year), taxed at 20%. Expect about 4–5 points less per year.
3. **Gold helped a lot recently.** Gold rose ~18%/yr in rupees over 2020–26, against ~12% over the long run. Future returns from the gold part will probably be lower.
4. **Real fills cost more than the model.** Paying twice the modelled spread cuts about 6.5% a year. That's why paper trading checks fill quality first.
5. **Chosen as the best of many tries.** The deflated Sharpe (0.992 over 111 trials) corrects for that, but live results are the real test.

---

## 3. Running it (Angel One)

**`.env` in the repo folder** (git-ignored; never share it):
```
ANGEL_API_KEY=...          # SmartAPI app key
ANGEL_CLIENT_CODE=...      # Angel client ID
ANGEL_PIN=...              # 4-digit login PIN
ANGEL_TOTP_SECRET=...      # base32 text under the TOTP QR code (not the 6-digit code)
STRATEGY_CAPITAL=25000     # rupees the bot may use
# LIVE_TRADING=yes         # only when going live
# TELEGRAM_BOT_TOKEN=...   # optional phone alerts
# TELEGRAM_CHAT_ID=...
```
**Commands:**
```
python -m ps.broker.angel                   # check the login (read-only)
python -m ps.live.run plan                  # show what it would buy/sell; sends nothing
python -m ps.live.run rebalance             # PAPER (default)
python -m ps.live.run rebalance --live      # REAL orders (also needs LIVE_TRADING=yes)
python -m ps.live.run status | halt | resume
```
**Checklist before real money:**
1. Run from the PC whose static IP is registered on the SmartAPI app.
2. **Submit DDPI** in the Angel app. Without it every automatic sell needs a manual TPIN and will fail.
3. Paper trade for 2 monthly rebalances. Fill prices should be within about half a spread of the NSE close.
4. Windows Task Scheduler: weekdays 14:35, `python -m ps.live.run rebalance`, start in the repo folder. Outside the first 3 sessions of a month it exits straight away.
5. Check Angel's current delivery brokerage (the model assumes min(₹20, 0.1%) per order).

## 4. How much money

| Stage | Capital | Purpose |
|---|---|---|
| Paper | ₹0 | 2 rebalances: does it run unattended, are fills good |
| Plumbing test | ₹10k | real orders, DDPI sells, reconciliation. Too small to judge returns: at ₹10k and N = 15, 8 of the top 15 stocks cost more than one slot, and fixed charges eat ~12–15%/yr |
| First real stage | **₹25k** (about ₹1,240 per stock at N = 20) | ≥ 6 months. Fills within 1.5× of modelled cost, returns inside the backtest range |
| Scale | ₹1L → ₹5L → ₹20L | step up every 6–12 months while live results keep matching |
| Above ₹20L | — | needs changes first. At ₹1 Cr only 25% of picks stay under the 1%-of-daily-trading limit (₹20L: 93%) |

---

## 5. Technical details (for checking the code)

### Exact rules (`ps/s1b.py`)
| Step | Rule | Source |
|---|---|---|
| Universe | EQ-series company shares (ISIN `INE…`; ETFs/fund units `INF…` excluded), close ≥ ₹10, 60-day median traded value ₹1–10 cr | capacity edge A1 [03] |
| Score | `½·pct_rank(MOM 12-1m) + ½·pct_rank(HI52)`, HI52 = log(price / 250-day high) | Jegadeesh-Titman, [04] |
| Lottery filter | drop the top 20% by MAX21 (largest daily return in 21 days) | Bali-Cakici-Whitelaw |
| Holdings | top N equal weight; keep while in the top 30%; N ∈ {10, 15, 20} by walk-forward (N = 15 chosen on 2015–19; N = 20 for 2027) | [02] |
| Exposure | `E = min(1, 20% / σ126) × R`, R = 0.5 if the bucket equal-weight index < its 200-day average | [06] |
| Gold | `1 − E` in GOLDBEES | [10] |

### Idea screen (`experiments/09`, `10`)
**Kept (all inside S1-B):** 12-1 momentum, 52-week-high nearness, MAX21 lottery filter, 200-day regime on the bucket index, volatility scaling into gold.

| Idea | Result | Verdict |
|---|---|---|
| Rising delivery %, same-calendar-month seasonality, RSI14 pullbacks | Significant on their own (t 5.2 / 4.7 / 2.5–5.9) but didn't beat B inside the book after turnover | watchlist |
| HMM regime | Sharpe 0.62 → 0.63; the 200-day rule is better (0.81) | killed |
| Jump-model regime, Daniel-Moskowitz bear filter, frog-in-the-pan | worse or marginal | killed |
| Donchian-55, intraday return, big-volume-day drift | significantly negative | killed |
| Residual momentum, CLV, overnight gaps, volume trend, 1-month reversal, 241 TA indicators | nothing added | killed |
| Any signal traded alone, long-only | net-negative after costs | killed |

Order-book data: live depth is free from Angel, but there is no free history. It is therefore used only for execution timing, and recording starts on day 1.

### ML
None in S1-B. LightGBM ranking [08] is a challenger, only if it beats S1-B out of sample with every trial counted. Transformers are for text and intraday, not for monthly picks (too few samples).

### Trade-management tests (`experiments/12`, daily simulator `ps/sim.py`, N = 20)
| Variant | CAGR / Sharpe / max DD 2015–26 | Decision |
|---|---|---|
| **Equal weight, exit only at the monthly rebalance** | **19.7% / 1.00 / −24%** | used |
| Inverse-volatility sizing | 17.9% / 0.96 / −25% | no |
| Fixed stop 3×ATR | 18.3% / 0.93 / −30% | no |
| Trailing stop 3×ATR | 14.0% / 0.74 / −32% | no |
| Take-profit 6×ATR | 15.1% / 0.85 / −24% | no |
| Weekly exit on score < 50th pct | 15.4% / 0.88 / −26% | no |
| Overlay checked daily | 21.1% / 1.04 / −27% | no (mixed across halves) |
| Paying 2× the spread | 13.2% / 0.72 / −28% | warning: execution quality is worth ~6.5%/yr |

The adopt rule was fixed in advance: better Sharpe **and** better drawdown in both halves. (Run before the ETF fix.)

### Code map
- `ps/live/signal.py`: builds the target. It refreshes bhavcopy, picks N, computes scores and E.
- `ps/live/run.py`: the planner. It works out target minus holdings, falls through to the next-ranked stock when one is skipped, and ring-fences live trading to `STRATEGY_CAPITAL` and its own fills. It also has the CLI and Telegram.
- `ps/live/risk.py`: per-order checks, the −15% / −25% drawdown rules, and the HALT file.
- `ps/live/execution.py`: the passive → mid → touch → cross schedule, with a cap of mid ± max(0.5%, 0.6×spread) inside the circuit band. Orders are sliced only above ₹50k.
- `ps/live/oms.py`: the SQLite order log, written before each send. The tag `S1B2612-0007` is the idempotency key. A timeout becomes UNKNOWN and is then either adopted or LOST. Tested against a fake broker.
- `ps/broker/angel.py` / `paper.py`: the Angel SmartAPI adapter and the paper broker (same interface).

### Changes after pre-registration (logged as deviations)
1. **BE/BZ series:** NSE moves surveillance stocks out of EQ. They were treated as delisted, which was wrong. Holdings are now valued through series moves, and a true delisting exits at the last price −10% (the pre-registered rule was −30%).
2. **ETFs excluded (2026-12-12):** ETFs trade in the EQ series and were being ranked as stocks (HEALTHIETF showed up in a live plan). They are now excluded by ISIN prefix (`INF…`, 626 symbols across 2012–26). Re-run as a new trial: walk-forward 25.7% → 26.4%, Sharpe 1.21 → 1.19, worst fall −23% → −24%, OOS N 20 → 15. Still 4/4.
3. **Ring-fence (2026-12-12):** live mode only uses `STRATEGY_CAPITAL` and the bot's own shares.

### Pre-registered success criteria (`experiments/09`–`11`)
Gate 4/4 (OOS 2020–26, walk-forward, Monte Carlo P(loss) < 20% and 5th percentile > −30%, cross-bucket), deflated Sharpe > 0.95, OOS CAGR ≥ 1.5× Nifty, max drawdown better than −25%. **All met.**

### Next hypotheses (not pre-registered yet)
- **H2 intraday:** same-half-hour seasonality [21] + opening-range breakout on high-relative-volume stocks [14], ₹10–100 cr bucket. Needs 15m history.
- **H3 events:** earnings drift [11] scored by FinBERT [26] / LLM [12] on NSE/BSE announcements.