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