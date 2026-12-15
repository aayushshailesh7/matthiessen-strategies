# C10: closed-end fund discounts, traded slowly (pre-registration)

Written and pushed **before any C10 code was written or run** (2026-12-15), but **after** C9's
result on the same data. So this is not a clean out-of-sample test. It is counted as trial 32,
and its deflated Sharpe uses 32. C9 stays dead whatever happens here.

## 1. Hypothesis and mechanism

Same as C9 (research/10-cef-discount-preregistration.md): retail selling pushes CEF discounts
wider than each fund's own norm, and they drift back. C9 showed the effect is real before costs
(+9.1% a year over the average CEF, t 6.47). It also showed that the effect lasts past the first
days after the signal. C9 died because it rebuilt the book weekly: 34 times its capital a year.

C10 is the same signal, traded the way a patient holder would. It buys only big discounts and
holds each one until its discount is back to normal. The changes come from the mechanism (a
discount takes weeks to months to close), not from searching C9's parameters. None was varied
or tried on the data.

## 2. Expected size

- Gross: below C9's +9.1% a year, because the first fast days are partly missed.
- Turnover: roughly 3-6 times capital a year instead of 34.
- Costs: roughly 1.5-3% a year.
- If the gross edge holds at 4-6% a year, a hedged book of about 3-4% a year at 5-7% volatility
  is plausible: a Sharpe around 0.5-0.8. That would be near R0, not clearly above it.

## 3. Data

Identical to C9: same files, universe, point-in-time rules and costs.

## 4. Exact rules (only the differences from C9)

- **Rebalance:** every 21st trading day (SPY's calendar), from the first trading day of 2010.
  The signal is taken at day s's close; trades fill at day s+1's close, as in C9.
- **Exit:** at a rebalance, sell a held fund if any of these is true:
  - its z is 0 or higher (the discount is back to its 1-year mean);
  - it has been held 126 trading days or more;
  - it is no longer eligible.
- **Entry:** fill the empty slots, up to 20 funds, with eligible funds not already held. Take the
  lowest z first, and only funds with z <= -1.5.
- **Size:**
  - Each new position gets 1/20 of the book's equity at the trade.
  - Positions already held are **not** resized, so no trades are spent on reweighting.
- **Hedge:** the same regression as C9, on the holdings after each rebalance, reset monthly.
- **Costs:** the same tiers as C9 (10/30/60 bps, 100 bps under $200k, 1 bp for ETFs). The
  doubled-cost stress test is reported.

## 5. Periods

The same as C9: 2010-2026 full, 2010-2017 IS, 2018-2026 OOS, and 2014-2026 against R0.

## 6. Criteria (the same as C9, at 32 trials)

- **W1:** the holdings' daily return before costs minus the equal-weight eligible universe has a
  NW t of at least 2.0 (2010-2026), and a positive mean over 2018-2026.
- **W2:** the hedged book after costs has a Sharpe over T-bills of at least 0.82 (2014-2026), and
  at least 0.5 (2018-2026).
- **W3:** deflated Sharpe at 32 trials of at least 0.95 (2010-2026).
- **Pass:** W1, W2 and W3. A pass leads to an engine strategy and paper trading, and needs a
  NAV source the firm may use (C9, Section 8).
- **Dead:** W1's t is under 1.5, or the hedged Sharpe (2010-2026) is under 0.3.
- **In between:** "real but not deployable". It gets no further variants on this data.

## 7. Trials counted

32.

## Result (run once, 2026-12-15): dead

`scripts/cef_test.py --spec c10`; output in `reports/backtest/c10-cef-discount-slow.json`
(stress test and checks in `c10-*.json`).

| | 2010-2026 | 2010-2017 (IS) | 2018-2026 (OOS) | 2014-2026 |
|---|---|---|---|---|
| Holdings minus equal-weight CEFs, before costs | +2.4%/yr, t 1.93 | | +2.5%/yr | |
| **Hedged book after costs, Sharpe** | **-0.25** | 0.15 | -0.50 | -0.41 |
| Long-only book after costs: Sharpe, return | 0.41, 5.4%/yr (max DD 32%) | | | |

- Turnover fell to 3.9 times capital a year, and costs to 1.7% a year (from C9's 14.3%).
- But the edge fell from +9.1% to +2.4% a year.
- The deflated Sharpe at 32 trials is 0.00.
- W1 fails (t 1.93 < 2.0), as do W2 and W3. **Dead:** the hedged Sharpe is under 0.3.

**What C9 and C10 together say:**
- CEF discount reversion is real, but most of it happens within days of the discount blowing
  out.
- Trading fast enough to catch it costs more than it earns under the framework's cost tiers
  (10/30/60 bps by dollar volume).
- Holding long enough to keep costs low misses most of it.

**Open question, and the only honest way back in:** the tiers were built for micro-cap stocks.
CEF quotes are anchored by a published NAV, so their real spreads may be tighter than a stock
with the same volume. Measuring actual CEF bid/ask spreads (Alpaca quotes, once the paper keys
work) would settle it.
- If real half-spreads are around 10 bps, C9's rules would cost about 3-4% a year against a 9%
  edge.
- That would be a new, pre-registered trial, with costs from measured quotes. C9 and C10 stay
  dead on this data.
