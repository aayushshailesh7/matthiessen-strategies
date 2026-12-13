# C8: turn of the month in SPY (pre-registration)

Written and pushed **before any data for this test was downloaded or looked at** (2026-12-13).
The member's last requested idea after round 2 (D-019). Nothing below changes after results.

## Idea and mechanism

US stock returns have historically bunched around month ends: the last trading day of a month
and the first three of the next (Ariel 1987; Lakonishok and Smidt 1988; McConnell and Xu 2008,
who find it through 2005 and across countries). Proposed causes: month-end pay and pension
flows, institutional window dressing. It needs one liquid ETF, so costs are tiny, unlike C6.

## Specification (fixed)

- **Instrument:** SPY. Cash earns the 3-month T-bill yield (Yahoo `^IRX`, yield/100/252 per
  trading day) whenever SPY is not held.
- **Window:** trading days -1 (last trading day of the month) to +3 (third trading day of the
  next month), as in McConnell and Xu. Trading days come from SPY's own bar dates.
- **Timing (as the engine trades, fills at the open):** buy at the open of day -1, sell at the
  open of day +4. The decision needs only the calendar, so there is no look-ahead. The
  close-to-close version (close of -2 to close of +3) is reported as a diagnostic, not judged.
- **Costs:** judged at 2 bps per side of SPY traded (SPY's quoted spread is about 0.2 bp;
  Alpaca charges no commission). 5 bps per side is shown as a stress test.
- **Data:** SPY daily bars split- and dividend-adjusted (Yahoo, research only), February 1993 to
  11 December 2026, and `^IRX`.
- **Periods:** 1993-2005 overlaps the published studies (not judged). **2006-2026 is held out**
  from them and is what is judged. 2014-2026 is the window of the firm's PEAD book (R0).
- **Trials counted:** 29 (round 2's 28 + this one).

## Criteria (decided now)

- **W1, the effect is real after publication:** in 2006-2026, SPY's mean daily return over
  T-bills inside the window minus outside it has a Newey-West t of at least 2.
- **W2, better than holding SPY per unit of risk:** the book's Sharpe (return over T-bills) is
  above buy-and-hold SPY's in both 2006-2026 and 2014-2026.
- **W3, better than the firm's PEAD book:** Sharpe over 2014-2026 above R0's 0.82, and deflated
  Sharpe at 29 trials of at least 0.95 over 2006-2026.
- **Dead:** W1's t under 1.5.
- **Not claimed either way:** beating SPY's raw return. The book holds SPY about a fifth of the
  time, so it cannot, unleveraged; leverage would be a founder decision.

## References

- Ariel, R. (1987). A monthly effect in stock returns. *Journal of Financial Economics* 18.
- Lakonishok, J. and Smidt, S. (1988). Are seasonal anomalies real? A ninety-year perspective. *Review of Financial Studies* 1.
- McConnell, J. and Xu, W. (2008). Equity returns at the turn of the month. *Financial Analysts Journal* 64.

Details of these papers are from memory; check them before quoting outside the firm.

## Result (run once, 2026-12-13): dead

`scripts/tom_test.py`, output `reports/backtest/c8-turn-of-month.json`. SPY held 19% of days.

| period | window minus other days | NW t | TOM CAGR / Sharpe | SPY CAGR / Sharpe |
|---|---|---|---|---|
| 1993-2005 (published samples) | +8.9 bps/day | 1.84 | 8.2% / 0.57 | 10.3% / 0.43 |
| **2006-2026 (judged)** | **+0.4 bps/day** | **0.12** | 3.1% / 0.21 | 10.6% / 0.54 |
| 2014-2026 | +1.7 bps/day | 0.37 | 4.1% / 0.33 | 12.8% / 0.69 |
| 2021-2026 | +3.2 bps/day | 0.50 | 5.9% / 0.36 | 12.6% / 0.60 |

W1, W2 and W3 all fail; W1's t (0.12) is under the 1.5 dead line. Deflated Sharpe 2006-2026 at
29 trials: 0.13. The effect was there in the years the papers studied and has been gone since:
the textbook pattern of an anomaly that disappears after publication.
