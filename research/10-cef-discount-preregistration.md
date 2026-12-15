# C9: closed-end fund discounts that widen too far (pre-registration)

Written and pushed **before any price or NAV data for this test was downloaded** (2026-12-15).
Before writing it, the only check was that Yahoo serves NAV histories under `X<ticker>X`
symbols (for example XPDIX for PDI): their existence and start dates, not their values.
Nothing below changes after results. It is the member's pick from the idea list
("Closed-End Fund & Niche ETF NAV arbitrage"), done at daily rather than intraday frequency.

## 1. Hypothesis and mechanism

A closed-end fund (CEF) has a fixed number of shares, so its price can sit away from the value
of what it holds (its NAV). Its owners are mostly retail investors: they sell after losses, near
year-end for tax reasons, and when distributions are cut. That pushes the discount wider than the
fund's own history justifies, and it drifts back over the following weeks to months. Big funds
cannot exploit this: a typical CEF trades $0.5-5M a day, so a $1B fund cannot build a position
that matters, and the ones that try (Saba, Karpus) must turn activist. That is the firm's capacity
thesis exactly.

Who is on the other side: retail holders selling for reasons unrelated to value (losses, taxes,
distribution cuts), and nobody large enough who can absorb it.

## 2. Expected size (from memory; check before quoting outside the firm)

- Thompson (1978) and Pontiff (1995): funds with wide discounts outperform those with narrow ones
  by several percent a year, and discounts mean-revert.
- Lee, Shleifer and Thaler (1991): discounts move with retail sentiment.
- Practitioners commonly use a discount z-score against each fund's own one-year history.
- A reasonable prior after publication, costs and survivorship: 2-4% a year over the CEF
  average, with moderate volatility once the market exposure of the NAV is hedged.

## 3. Data and point-in-time rules

- **Universe source:** SEC's `company_tickers_exchange.json` (listed tickers) joined to CIKs that
  filed Form N-CSR (the shareholder report every registered fund files twice a year) in the
  EDGAR full index, 2025Q1-2026Q3. A ticker is kept if Yahoo calls it `EQUITY` (ETFs are `ETF`)
  and `X<ticker>X` has NAV history. **Survivorship:** this is today's CEFs only. Funds that left
  mostly merged, liquidated, opened up or tendered at or near NAV, which closes the discount,
  which is the outcome this strategy bets on. So the bias most likely works *against* C9.
  That is not proved.
- **Prices:** Yahoo daily bars for the CEF: as-traded close for the discount, dividend-adjusted
  close for returns, dividends for the NAV's total return. Volume from Yahoo.
- **NAV:** Yahoo `X<ticker>X` close. NAVs are struck at the 4pm close and published in the
  evening. **The signal uses NAV dated t and trades at the close of t+1**, so a NAV stamped
  one day early by Yahoo still cannot leak the future.
- **Hedge ETFs:** SPY, EFA, IEF, HYG and MUB (dividend-adjusted). T-bills: `^IRX`.
- **Research only:** Yahoo is unofficial (DECISIONS.md D-003). Paper and live would need NAVs
  from another source; see Section 8.

## 4. Exact rules

- **Discount:** D = close / NAV - 1, both as-traded.
- **Eligible on day t:**
  - price at least $5;
  - 20-day median dollar volume at least $200k;
  - at least 252 days with a valid discount in the last 300 trading days;
  - |D| at most 50% (bad data);
  - NAV not unchanged for 3 or more trading days in a row (stale or weekly NAVs).
- **Signal:** z = (D_t - mean(D over the last 252 valid days)) / std(same days).
- **Rebalance:** every 5th trading day (SPY's calendar), from the first trading day of 2010.
  The signal is taken at day s's close. Trades fill at day s+1's close (market-on-close).
- **Longs:** the 20 eligible funds with the lowest z, and only those with z <= -1.0. Equal
  weight, 1/20 of capital each ($1,000 of a $20,000 book). Fewer than 20 qualifying leaves
  the rest in T-bills. Holdings are rebuilt in full at every rebalance (no hysteresis).
- **Hedge:**
  - At each rebalance, regress the long basket's weekly NAV total returns (equal-weighted over
    the members) over the last 104 weeks on the weekly returns of SPY, EFA, IEF, HYG and MUB,
    with an intercept.
  - Short beta_k x (long dollars) of each ETF whose beta is positive. Negative betas are set
    to zero, with no refit.
  - Short proceeds earn nothing (retail broker).
- **Costs, per side, on dollars traded:**
  - CEFs by 20-day median dollar volume: 10 bps at $5M or more, 30 bps at $1-5M, 60 bps at
    $0.2-1M.
  - Hedge ETFs: 1 bp.
  - Stress test: double the CEF costs.
- **Book return each day:**
  - long dollar returns
  - plus T-bill interest on undeployed capital
  - minus hedge ETF returns
  - minus costs.
- **Diagnostics (reported, not judged):**
  - the long basket unhedged;
  - the long basket minus the equal-weight eligible universe;
  - bottom-decile-z minus top-decile-z;
  - results by year.

## 5. Periods

- 2010-2026 is the full test.
- 2010-2017 is in-sample.
- 2018-2026 is out-of-sample.
- No parameter above was chosen by looking at either; there is one run.
- 2014-2026 is reported to compare with the firm's PEAD book (R0).

## 6. Criteria (decided now)

- **W1, the signal is real:** the daily return of the long basket (before costs) minus the
  equal-weight eligible universe has a Newey-West t of at least 2.0 over 2010-2026, and a
  positive mean over 2018-2026.
- **W2, the tradable book is good:** the hedged book after costs has a Sharpe over T-bills of
  at least 0.82 (R0's) over 2014-2026, and at least 0.5 over 2018-2026.
- **W3, it survives the trial count:** deflated Sharpe at 31 trials of at least 0.95, over
  2010-2026.
- **Pass:** W1, W2 and W3. A pass leads to an engine strategy and paper trading. It is
  never live without the founders.
- **Dead:** W1's t is under 1.5, or the hedged book's Sharpe after costs (2010-2026) is under
  0.3.
- **Anything in between:** written up as "real but not deployable". It is not re-tuned on
  this data; a changed rule is a new trial.

## 7. Trials counted

31 (30 before, plus this one).

## 8. If it passes: what paper and live need

- Daily NAVs from a source the firm may use. Fund sponsors publish them free on their sites,
  and CEFA / Nasdaq's fund data are other options. This needs a founder decision and must
  not be scraped.
- A strategy module in `mtcx/strategies/` that returns targets only.

## References (from memory)

- Thompson, R. (1978). The information content of discounts and premiums on closed-end fund shares. *Journal of Financial Economics* 6.
- Lee, C., Shleifer, A. and Thaler, R. (1991). Investor sentiment and the closed-end fund puzzle. *Journal of Finance* 46.
- Pontiff, J. (1995). Closed-end fund premia and returns: implications for financial market equilibrium. *Journal of Financial Economics* 37.
- Cherkes, M., Sagi, J. and Stanton, R. (2009). A liquidity-based theory of closed-end funds. *Review of Financial Studies* 22.
