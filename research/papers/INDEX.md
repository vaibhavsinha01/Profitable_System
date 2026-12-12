# Research papers: 20 chosen for this system

Each paper maps to a sleeve or management layer in `CLAUDE.md` (S1–S6, L1–L5).
Titles, years and links were checked against OpenAlex and arXiv on 2026-12-12.
**✅ = PDF already in this folder.** For the others, open the link in a browser and save the PDF here with the filename shown.

Priority: **P1** = read now (affects the S1 book or the gate), **P2** = next sleeves, **P3** = execution/risk build.

## A. Guardrails: stop fooling ourselves
| # | Paper | Core idea | Use here | Pri | Get it |
|---|---|---|---|---|---|
| 01 | Bailey & López de Prado (2014), *The Deflated Sharpe Ratio* (JPM) | The best Sharpe out of N trials is inflated. DSR corrects for the number of trials, skew and kurtosis | Gate step 5: DSR > 0.95 counting every config tried | P1 | [SSRN 2460551](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2460551) → `01_bailey_lopezdeprado_2014_deflated_sharpe.pdf` |
| 02 | Novy-Marx & Velikov (2016), *A Taxonomy of Anomalies and Their Trading Costs* (RFS) | Most high-turnover anomalies die after costs. Buy/hold bands cut costs a lot | Add hold bands to S1 (we already keep names while in the top 30%). Sets the cost-check discipline | P1 | [doi 10.1093/rfs/hhv063](https://doi.org/10.1093/rfs/hhv063) (or the NBER w20721 version) → `02_novymarx_velikov_2016_anomaly_costs.pdf` |

## B. Core book S1: small-cap momentum
| # | Paper | Core idea | Use here | Pri | Get it |
|---|---|---|---|---|---|
| 03 | Hong, Lim & Stein (2000), *Bad News Travels Slowly* (JF) | Momentum is strongest in small stocks with low analyst coverage, because information spreads slowly | The theory behind retail advantages A1/A5: why the ₹1–10 cr bucket works | P1 | [doi 10.1111/0022-1082.00206](https://doi.org/10.1111/0022-1082.00206) → `03_hong_lim_stein_2000_bad_news.pdf` |
| 04 | George & Hwang (2004), *The 52-Week High and Momentum Investing* (JF) | Nearness to the 52-week high predicts returns better than past return. Anchoring bias | Already one of S1's two ranks | P1 | [SSRN 1104491](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=1104491) → `04_george_hwang_2004_52week_high.pdf` |
| 05 | Da, Gurun & Warachka (2014), *Frog in the Pan* (RFS) | Momentum built from many small moves ("continuous information") persists. Momentum from a few jumps reverses | **S1a**: information-discreteness filter `ID = sign(PRET)·(%neg − %pos days)` | P1 | [Chapman repository PDF](https://digitalcommons.chapman.edu/context/business_articles/article/1115/viewcontent/Frog_in_the_Pan.pdf) → `05_da_gurun_warachka_2014_frog_in_pan.pdf` |
| 06 | Barroso & Santa-Clara (2015), *Momentum Has Its Moments* (JFE) | Scale momentum by its own 6-month realised volatility. Sharpe roughly doubles and crashes shrink | **S1b**: our Monte Carlo test failed on P(loss), and this targets exactly that | P1 | [SSRN 2041429](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2041429) → `06_barroso_santaclara_2015_momentum_moments.pdf` |
| 07 | Daniel & Moskowitz (2016), *Momentum Crashes* (JFE) | Momentum crashes in market rebounds after bear markets (high volatility + past market loss) | **S1b**: cut exposure when the market is below its 2-year return and volatility is high | P1 | [ScienceDirect open-access PDF](https://www.sciencedirect.com/science/article/pii/S0304405X16301490/pdf) → `07_daniel_moskowitz_2016_momentum_crashes.pdf` |
| 08 | Poh, Lim, Zohren & Roberts (2021), *Learning to Rank for cross-sectional strategies* (JFDS) | LambdaMART/ListNet rank stocks directly, about 3× the Sharpe of hand-ranked momentum on US data | **S1d**: replace the hand rank only after S1a–c pass | P2 | ✅ `08_poh_2021_learning_to_rank.pdf` |
| 09 | Shu, Yu & Mulvey (2024), *Statistical Jump Model regimes* (J. Asset Mgmt) | Jump models (k-means with a penalty on switching) find persistent bull/bear regimes better than HMMs, cutting drawdowns | **S1c**: regime switch from small-cap momentum to cash or gold | P1 | ✅ `09_shu_yu_mulvey_2024_jump_model_regimes.pdf` |
| 10 | Moreira & Muir (2017), *Volatility-Managed Portfolios* (JF) | Scaling exposure by 1/variance raises Sharpe for most factors and the market | Book-level vol target (L2) + gold sleeve S6 | P1 | [Wiley open-access PDF](https://onlinelibrary.wiley.com/doi/pdfdirect/10.1111/jofi.12513) → `10_moreira_muir_2017_vol_managed.pdf` |

## C. Events, news and text (S2)
| # | Paper | Core idea | Use here | Pri | Get it |
|---|---|---|---|---|---|
| 11 | Bernard & Thomas (1989), *Post-Earnings-Announcement Drift* (JAR) | Prices drift in the direction of an earnings surprise for ~60 days, most strongly in small firms | **S2**: surprise = YoY quarterly profit change from NSE/BSE results filings (no analyst estimates needed) | P2 | [doi 10.2307/2491062](https://doi.org/10.2307/2491062) (JSTOR) → `11_bernard_thomas_1989_pead.pdf` |
| 12 | Lopez-Lira & Tang (2023, JFE 2026), *Can ChatGPT Forecast Stock Price Movements?* | GPT-4 headline scores get ~90% hit rates on the *untradable* initial reaction. The *tradable* edge is the later drift, strongest for **small stocks** and bad news, and it shrinks as LLM adoption rises | **S2**: LLM scores of NSE/BSE announcements in the ₹1–10 cr bucket (retail advantage A5). Trade the drift from the next bar onward, never the announcement bar | P2 | ✅ `12_lopezlira_tang_2023_chatgpt_forecast.pdf` |

## D. Intraday 15m (S3)
| # | Paper | Core idea | Use here | Pri | Get it |
|---|---|---|---|---|---|
| 13 | Gao, Han, Li & Zhou (2018), *Market Intraday Momentum* (JFE) | The first 30-minute return (plus the overnight gap) predicts the last 30-minute return. Driven by hedging and late-informed flows | **S3a**: test on Nifty via NIFTYBEES or liquid stocks, MIS, flat by 15:30 | P2 | [SSRN 2440866](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2440866) → `13_gao_2018_market_intraday_momentum.pdf` |
| 14 | Zarattini & Aziz (2023), *Can Day Trading Really Be Profitable? Opening Range Breakout* (SSRN) | 5-minute ORB on "stocks in play" (relative volume > 100%) with an ATR stop. Large edge after costs in US data | **S3b**: ORB on NSE stocks with high relative volume. Doubles as the template for intraday entry/exit/stop rules | P2 | [Google Scholar search](https://scholar.google.com/scholar?q=Can+Day+Trading+Really+Be+Profitable+Opening+Range+Breakout+Zarattini) → `14_zarattini_aziz_2023_orb.pdf` |

## E. Stat arb and mean reversion, including the optimal-stopping math (S4)
| # | Paper | Core idea | Use here | Pri | Get it |
|---|---|---|---|---|---|
| 15 | Avellaneda & Lee (2010), *Statistical Arbitrage in the US Equities Market* (QF) | Regress returns on PCA/sector-ETF factors, model the residual as an OU process, trade its s-score (enter ±1.25σ, exit ±0.5σ) | **S4**: intraday on mid/large caps (no overnight shorts in cash) | P2 | [SSRN 1153505](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=1153505) → `15_avellaneda_lee_2010_stat_arb.pdf` |
| 16 | Leung & Li (2015), *Optimal Mean Reversion Trading with Transaction Costs and Stop-Loss Exit* (IJTAF) | Solves an optimal double-stopping problem for an OU spread with costs: optimal entry interval, exit level and how a stop-loss shifts them | **S4** exits, and the general L4 rule for mean-reversion entry/exit bands | P2 | ✅ `16_leung_li_2015_optimal_mean_reversion.pdf` |

## F. Execution, sizing and exits (L3–L5)
| # | Paper | Core idea | Use here | Pri | Get it |
|---|---|---|---|---|---|
| 17 | Cont, Kukanov & Stoikov (2014), *The Price Impact of Order Book Events* (JFEc) | Order-flow imbalance (OFI) at the best bid/ask explains short-horizon price changes linearly, with slope ∝ 1/depth | **S5**: decide when to cross the spread vs post passively. Needs depth recorded from day 1 | P3 | ✅ `17_cont_kukanov_stoikov_2014_order_book_events.pdf` |
| 18 | Gârleanu & Pedersen (2013), *Dynamic Trading with Predictable Returns and Transaction Costs* (JF) | Trade partially toward an "aim" portfolio, weighting slow signals more. Never jump to the target | Rebalancing rule for S1/S6 and the cost-aware portfolio layer (L2) | P3 | [Wiley open-access PDF](https://onlinelibrary.wiley.com/doi/pdfdirect/10.1111/jofi.12080) → `18_garleanu_pedersen_2013_dynamic_trading.pdf` |
| 19 | Kaminski & Lo (2014), *When Do Stop-Loss Rules Stop Losses?* (JFM) | Stops cost money under a random walk, and add value when returns are serially correlated (momentum/regimes) | Decides **if** each sleeve gets a catastrophic stop (L4). Test, don't assume | P3 | [SSRN 968338](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=968338) → `19_kaminski_lo_2014_stop_loss.pdf` |
| 20 | Thorp (2006/2008), *The Kelly Criterion in Blackjack, Sports Betting and the Stock Market* | Growth-optimal sizing f* = μ/σ². Fractional Kelly trades a little growth for much lower drawdown | `kelly_cap` in L3 (¼ Kelly) | P3 | [Google Scholar search](https://scholar.google.com/scholar?q=Thorp+The+Kelly+criterion+in+blackjack+sports+betting+and+the+stock+market) → `20_thorp_kelly_criterion.pdf` |

## G. Supplementary (all ✅ downloaded from arXiv; summaries checked against the abstracts)
| # | Paper | Core idea | Use here | Pri |
|---|---|---|---|---|
| 21 | Heston, Korajczyk & Sadka (2010), *Intraday Patterns in the Cross-section of Stock Returns* (JF) | Returns persist at the **same half-hour of the day** for at least 40 days. Very short-term reversal is just bid-ask bounce and liquidity imbalance lasting under an hour. Timing trades saves about one effective spread | **S3c** time-of-day seasonality on NSE 15m/30m bars. Also an **L5** rule: schedule entries for the cheap half-hours | P2 |
| 22 | Wood, Roberts & Zohren (2021), *Slow Momentum with Fast Reversion* | Online changepoint detection (Gaussian-process CPD) fixes momentum's bad bets right after trend turning points, blending slow momentum with fast reversion | **S1c** alternative to the jump model: a changepoint score as a regime/exposure filter | P2 |
| 23 | Lim, Zohren & Roberts (2019), *Deep Momentum Networks* | An LSTM learns trend estimation *and* position sizing by directly maximising Sharpe, inside a volatility-scaling framework. It beats classic TSMOM only at ≤ 2–3 bps costs, and adds turnover regularisation for illiquid assets | Pattern to copy: **train on Sharpe with a turnover penalty**, not on return accuracy. Our small-cap costs are far above 3 bps, so the turnover penalty is essential | P3 |
| 24 | Guijarro-Ordonez, Pelger & Zanotti (2021), *Deep Learning Statistical Arbitrage* | Three steps: (1) residual portfolios from factor models, (2) a CNN+transformer extracts signals from residual price paths, (3) an optimal policy maximises Sharpe under constraints | **S4** advanced version, only after the simple Avellaneda-Lee s-score (15) works on NSE | P3 |
| 25 | Cont, Cucuringu & Zhang (2023), *Cross-Impact of Order Flow Imbalance* (QF) | Combining OFI across the top book levels explains impact better than best-level OFI. *Lagged* OFI of **other** stocks forecasts returns, but only very short-term | **S5**: use multi-level OFI from the 5-level depth we will record. An execution-timing input, not standalone alpha (the effect decays in seconds to minutes) | P3 |
| 26 | Araci (2019), *FinBERT* | BERT fine-tuned for financial sentiment beats generic models even with small labelled sets | **S2** cheap baseline: score announcements with FinBERT locally (free) before paying for LLM calls. Keep the LLM only if it beats FinBERT out of sample | P2 |
| 27 | Kakushadze (2016), *101 Formulaic Alphas* | 101 explicit OHLCV-based alpha formulas, holding periods 0.6–6.4 days, average pairwise correlation 16% | **Feature library** for S1d/S3 ranking models. Test them cross-sectionally on the ₹1–10 cr bucket with BH-FDR, the same way `experiments/02` tested the indicators | P2 |

## Read order
1. **This week (S1 improvements, gate):** 06, 07, 05, 09, 10, 01. These directly attack the failed Monte Carlo test and the 2018/2022 drawdowns.
2. **Next (new sleeves):** 03, 04 (theory you already rely on), 11, 12, 13, 14.
3. **When building execution/risk:** 17, 18, 19, 20, 15, 16, 02.
4. **Supplementary, for sleeve design:** 27 and 21 (cheap feature and time-of-day tests on data we already have or will soon have), then 22, 26, 25, 23, 24.

## Dropped from the longer 57-paper list (read later if a sleeve needs them)
Jegadeesh-Titman 1993 · Harvey-Liu-Zhu 2016 · McLean-Pontiff 2016 · Asness-Moskowitz-Pedersen 2013 · Gu-Kelly-Xiu 2020 · Agarwalla-Jacob-Varma (IIMA India factors) · Da-Engelberg-Gao 2011 (attention) · Barber-Odean 2008 · Heston-Sadka 2008 · Lou-Polk-Skouras 2019 · Baltussen et al. 2021 · Gatev et al. 2006 · Krauss 2017 · Bertram 2010 · Moskowitz-Ooi-Pedersen 2012 · Momentum Transformer (arXiv 2112.08534) · Corsi HAR-RV 2009 · Gatheral et al. "Volatility is rough" (arXiv 1410.3394) · DeepLOB (arXiv 1808.03668) · Sirignano-Cont (arXiv 1803.06917) · VPIN (Easley et al. 2012) · Tetlock 2007 · Ke-Kelly-Xiu · Almgren-Chriss 2001 · Avellaneda-Stoikov 2008 · HRP (López de Prado 2016) · Barber-Lee-Liu-Odean 2014 (day-trader skill).
