# Round 2: can anything beat the firm's PEAD book? (pre-registration)

Written and pushed **before any backtest of these candidates was run** (2026-12-13). Nothing
below may change after results exist. A later variant is a new trial and needs its own entry.

## Why a round 2

The member asked for a strategy that beats the founder's PEAD book (`engine/config/pead.toml`,
docs/EDGE.md: long-only post-earnings drift, 150 names x $533, short IWM at 0.8x, hedged Sharpe
0.85, max drawdown 12.4%, deflated Sharpe 0.96 at 20 trials; 2023-26 Sharpe 0.31). Any size and
universe is allowed. C2 (round 1) does not beat it and is not tuned further: its test years have
been seen (DECISIONS.md D-017).

The founder's docs already rule out, on similar data: other PEAD variants (~20 trials), revenue
surprises, the earnings-day return, ten price factors, short-term reversal, raw insider
purchases/clusters/net buying, and PCA stat arb. So round 2 tests only ideas that are **not** in
that list, each with a published mechanism, one fixed specification each.

## Common to every run

- **Data:** the same research data as round 1 (Yahoo daily bars, research only; SEC EDGAR).
  Survivorship bias applies to all runs equally, the comparator included.
- **Engine:** the framework's Engine, gateway and risk checks, unchanged; fills by
  `mtcx.friction.FrictionBroker` (tiered half spreads: 10 bps above $5M/day, 30 bps $1-5M;
  2% of ADV and 10% of bar volume caps). This is harsher than the founder's 10 bps flat, and it
  applies to the comparator too.
- **Period:** 2014-01-02 to 2026-12-11. In-sample 2014-2020, out-of-sample 2021 onwards.
- **Book (all runs, same as the founder's):** long-only, at most 150 names x $533 ($80k long
  capacity), min price $5, min 20-day dollar volume $1M, entry at the open after the signal
  (`pre_open`), short IWM at 0.8x the long book re-sized when 10% off. All runs use the
  framework's `strategies.pead:PEAD` class, so the only thing that differs is the signal.
- **Measures:** daily P&L of the hedged book (no further benchmark), Sharpe, Newey-West t,
  max drawdown, by year, deflated Sharpe.
- **Trials counted:** 27 = the founder's ~20 PEAD trials + 3 insider trials + 4 here
  (C5, C6, R0+C5, R0+C6). Every deflated Sharpe here uses 27.

## R0: the comparator (founder's book, replicated)

`engine/config/pead.toml` params exactly: kind `sue` (EDGAR, stamped at the 8-K release),
long_q 0.8, hold 60, the book above. Run on this data and cost model so the comparison is like
for like. Not a trial of ours.

## C5: opportunistic insider purchases (Cohen, Malloy and Pomorski 2012)

**Mechanism.** Insiders who trade in the same calendar month every year (routine: bonuses, plans)
carry no information; the others (opportunistic) do. The founder's insider test used all
purchases, which mixes the two (docs/EDGE.md names this as the untested revival).

- **Data:** SEC Insider Transactions Data Sets 2009Q1-2026Q3, parsed by the framework
  (`mtc.edgar.insider_bulk`: Forms 4 and 4/A, codes P and S, amendment rules, ticker mapping).
- **Classification** at 1 January of year Y, per reporting owner CIK, from transaction dates of
  P and S lines at any issuer: *eligible* if the owner traded in each of Y-1, Y-2 and Y-3;
  *routine* if eligible and some calendar month has a trade in all three years;
  *opportunistic* if eligible and not routine. Others are unclassified and give no signal.
- **Signal** `insider_opp`: each Form 4 filed in year Y with P dollars > 0, by an officer or
  director (not a 10%-only holder), where at least one reporting owner is opportunistic.
  Timestamp = filing date 22:00 ET (the bulk data has no acceptance time). Value = P dollars.
- **Strategy:** PEAD class, kind `insider_opp`, long_q 0.0 (every signal qualifies; bigger
  purchases first when the book is full), hold 21 sessions (CMP's one-month horizon).

## C6: earnings announcement premium (Frazzini and Lamont 2007; Barber et al. 2013)

**Mechanism.** Stocks earn higher returns in the days around scheduled earnings announcements
(attention and risk around the event). The date is predictable from the same quarter a year
earlier, so no look-ahead. Positions are held *before* the news, where PEAD holds after it.

- **Signal** `eap`: for every `sue` event of a symbol at time t, a signal at 16:05 ET on
  (date of t + 364 days - 7 calendar days), moved back to the previous weekday if needed.
  Value = a deterministic pseudo-random number from (symbol, date) in (0, 1), so that when the
  book is full the names kept are an arbitrary, unbiased choice (not alphabetical).
- **Strategy:** PEAD class, kind `eap`, long_q 0.0, hold 7 sessions (spans the expected date).

## What counts as beating R0 (decided now)

- **B1, stand-alone win:** the candidate's full-period Sharpe and out-of-sample Sharpe are both
  higher than R0's, its max drawdown is no larger, its Newey-West t is at least 2, and its
  deflated Sharpe at 27 trials is at least 0.95.
- **B2, adds to R0:** R0 + candidate (daily P&L summed, each at its own $80k capacity) has a
  Sharpe at least 0.10 above R0 alone over the full period and higher than R0 out of sample,
  and the candidate's own Newey-West t is at least 2.
- **Dead:** full-period Sharpe under 0.3 or Newey-West t under 1.5. Not paper-traded.
- If nothing passes B1 or B2, the result is reported as a failure and R0 stays the firm's best
  candidate. Passing is necessary, not sufficient, for a paper run; live is a founder decision.

## References

- Cohen, L., Malloy, C. and Pomorski, L. (2012). Decoding inside information. *Journal of Finance* 67.
- Frazzini, A. and Lamont, O. (2007). The earnings announcement premium and trading volume. NBER working paper 13090.
- Barber, B., De George, E., Lehavy, R. and Trueman, B. (2013). The earnings announcement premium around the globe. *Journal of Financial Economics* 108.

Details of these papers are from memory; check them before quoting outside the firm.

## Addendum (2026-12-13, before C7 was run): C7, C2 built like the founder's book

The member asked for C2 built the way R0 is. Written and pushed before any run of it. C5 and R0
results already existed at this point (C5 failed); C6 was still running. Nothing above changes.

- **Signal:** C2's `sue_band` (EDGAR earnings surprise, micro-caps trading $100k-$1M a day),
  long_q 0.8, hold 60, enter at the open: exactly as in config/research.toml.
- **Book, as R0's:** at most 150 names x $533, long-only, plus a short hedge at 0.8x the long
  book re-sized when 10% off. The hedge is **IWC** (micro-cap index) instead of IWM, because
  the book is micro-caps. C2's own filters stay (min price 0, no extra volume floor: the band
  defines the universe). Same period, cost model, measures and criteria B1/B2/dead as above.
- **Trials counted:** 28 (27 + this one). C2's test years were seen in round 1 (D-017), so a
  pass here is weaker evidence than a pass by C5 or C6 would be; it will be reported that way.
