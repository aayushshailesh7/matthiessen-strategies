# How firms avoid fooling themselves

The single biggest risk for a small research group is not a bad idea, it is a good-looking
backtest of a bad idea. These are the controls that the literature and practitioners agree on.

## 1. Multiple testing: the best of many tries looks good by luck

- **Harvey, Liu and Zhu (2016)**, "...and the Cross-Section of Expected Returns", *Review of
  Financial Studies* 29(1). Hundreds of published factors; after adjusting for how many were
  tried, a new factor needs a t-statistic above about 3.0, not 2.0.
  https://doi.org/10.1093/rfs/hhv059
- **Hou, Xue and Zhang (2020)**, "Replicating Anomalies", *RFS* 33(5). Most of 452 published
  anomalies fail to replicate once microcaps are controlled for (NYSE breakpoints,
  value-weighting). Many "anomalies" live only in tiny, untradeable stocks.
  https://doi.org/10.1093/rfs/hhy131
- **McLean and Pontiff (2016)**, "Does Academic Research Destroy Stock Return
  Predictability?", *Journal of Finance* 71(1). Anomaly returns are about 26% lower out of
  sample and about 58% lower after publication. Budget for decay.
  https://doi.org/10.1111/jofi.12365
- **White (2000)** "A Reality Check for Data Snooping" (*Econometrica* 68(5)) and **Hansen
  (2005)** "A Test for Superior Predictive Ability": formal tests for the best of many models.
  https://doi.org/10.1111/1468-0262.00152

**Practice:** count every variant (signal definition, horizon, filter, universe), write the
count down, and judge results against it.

## 2. Deflated Sharpe ratio and probability of backtest overfitting

- **Bailey and López de Prado (2014)**, "The Deflated Sharpe Ratio", *Journal of Portfolio
  Management* 40(5): the probability that an observed Sharpe beats the best of N worthless
  strategies, correcting for skew, fat tails and track length.
  https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2460551
- **Bailey, Borwein, López de Prado and Zhu (2017)**, "The Probability of Backtest
  Overfitting", *Journal of Computational Finance*: combinatorially symmetric cross-validation
  (CSCV). PBO near 50% means picking the in-sample winner is no better than random.
  https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2326253
- **Lo (2002)**, "The Statistics of Sharpe Ratios", *Financial Analysts Journal* 58(4): the
  standard error of a Sharpe ratio is large: about sqrt((1 + SR²/2) / years). A Sharpe of 1 over
  2 years has a standard error near 0.8.
  https://doi.org/10.2469/faj.v58.n4.2453

The framework implements all three (`mtc sweep`, `mtc review`, `mtc stats`).

## 3. Walk-forward and out-of-sample discipline

- Choose parameters on past data only, trade them on the next block, roll forward (Pardo, *The
  Evaluation and Optimization of Trading Strategies*, Wiley 2008). `mtc walkforward` does this.
- **Better still: don't tune.** Take parameters from the literature or from a pre-registration,
  and use the out-of-sample period once. Re-running on the holdout after seeing it turns it into
  training data.
- **Purged and embargoed cross-validation** for labels that overlap in time (López de Prado,
  *Advances in Financial Machine Learning*, Wiley 2018, ch. 7). `mtc.research.cv.purged_kfold`.

## 4. Lookahead bias

The most common ways a backtest sees the future:

| Source | Fix |
|---|---|
| Trading at the close of the day the news came out | Enter at the first open after the information was public (the framework stamps signals with availability time) |
| Restated fundamentals | Use the first-filed value (EDGAR facts carry a `filed` date; the firm's EDGAR code keeps the first) |
| Universe chosen with today's knowledge (today's index members, today's liquidity) | Point-in-time universe from data before each date (`mtc universe-build`) |
| Volume or volatility from the trade day itself | Size and filter with data through the previous day |
| An LLM that was trained after the event | See [05-ai-and-llms.md](05-ai-and-llms.md): memorisation is lookahead |

## 5. Survivorship bias

- **Shumway (1997)**, "The Delisting Bias in CRSP Data", *Journal of Finance* 52(1): delisting
  returns for performance-related delistings average around -30% and are often missing.
  https://doi.org/10.1111/j.1540-6261.1997.tb03818.x
- **Brown, Goetzmann, Ibbotson and Ross (1992)**, "Survivorship Bias in Performance Studies",
  *RFS* 5(4). https://doi.org/10.1093/rfs/5.4.553
- It hurts **small-cap, value, distressed and reversal** strategies most, because the stocks
  that went to zero are exactly the ones those strategies buy. The firm measured that our free
  price data misses roughly half of the companies that existed in 2014 (docs/EDGE.md).

**Our position:** Yahoo and SEC data only include today's listed companies, so every backtest
in this repo is an upper bound. See DECISIONS.md D-006 and REPORT.md.

## 6. Costs and capacity, honestly

- **Novy-Marx and Velikov (2016)**, "A Taxonomy of Anomalies and Their Trading Costs", *RFS*
  29(1): most high-turnover anomalies do not survive realistic costs; low-turnover ones mostly
  do. https://doi.org/10.1093/rfs/hhv063
- **Square-root impact**: cost grows with the square root of trade size relative to daily volume
  (Almgren, Thum, Hauptmann and Li 2005, "Direct Estimation of Equity Market Impact", *Risk*;
  Tóth et al. 2011, https://arxiv.org/abs/1105.1694).
- For illiquid stocks the spread is the dominant cost at our size. We have no quote history, so
  spreads are estimated from daily high/low/close (Corwin and Schultz 2012,
  https://doi.org/10.1111/j.1540-6261.2012.01729.x; Abdi and Ranaldo 2017,
  https://doi.org/10.1093/rfs/hhx084), with floors by price level.

## Checklist used in Phase 3

1. Written hypothesis, mechanism and counterparty before any run.
2. Parameters fixed in advance from the literature; trial count recorded.
3. Signals stamped at public-availability time; entry at the next open.
4. Universe and sizing from data before the decision date.
5. Costs: estimated spread with price floors, square-root impact, participation cap, halts,
   borrow on shorts.
6. In-sample (2016-2020) and out-of-sample (2021-2026) reported separately; out-of-sample run
   once.
7. Deflated Sharpe at the cumulative trial count.
8. Kill rules decided in advance; failures stay in the log.
