The sole objective of this repo is to generate profits - anything other then that is a waste 
This is a production level repo with the goal to generate money
The research_papers have the possible research papers that can be read to come up with an idea
This system would generally trade on a 15min candle interval and would trade for hours/days or trade on hours and trade for days/months to generate profit
Before each deployment the following steps would be there 

1) Generate Strategy -> Backtest -> Stress testing(monte-carlo/walk-forward optimization/cross-asset validation/OOS testing) and must survive 3 out of 4 of these to be consider valid at a long term over a year

2) The minimum profits should beat the benchmark of simply investing by a factor of 2x or more

3) The status of these trades should be visible to me on my phone at all times with options to halt the trade and change the variables during execution

4) The code shouldn't be overly engineered but the project should be complicated and able to make profits

Price - Optimal for all trading
Time - Latency should be very low - work on nautilus since it's code works on rust and there is no high latency

My github link - https://www.github.com/vaibhavsinha01/
For stress testing - https://www.github.com/vaibhavsinha01/MultiStrategyGenerator/ - read this for stress testing - specially the evaluator file 
Statistical significance of indicator

Current objective for 12-11-2026

Do research on the best markets to trade - futures/options - forex/crypto/indian/us
Restrictions - can trade using only 1 lakh of initial capital and later raised to more
can't trade on any that require a slip a salary and require dual citizenship and remove any things that are hard to get



Future work
Identify market regimes - chop/trend/volatile to make money - only if they are profitable
Execution system - how exactly are orders handled and what exactly happens to fake orders
Risk management system /Trade management system/ Entry-Exit management system 

These are the only things that needed to be done