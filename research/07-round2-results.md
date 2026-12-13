# Round 2 results: nothing beat the firm's PEAD book

Pre-registration: `research/06-round2-preregistration.md` (pushed before any run; C7 added by
addendum before its run). Scored by `scripts/round2_judge.py`, output
`reports/backtest/round2-verdict.json`; each run's backtest in `reports/backtest/round2-*.json`.
Same data, engine, FrictionBroker costs and book shape for all; 2014-01-02 to 2026-12-11; hedged
daily P&L on $80k of long capacity.

| run | Sharpe | in-sample | out-of-sample | NW t | return/yr | max DD | deflated Sharpe | verdict |
|---|---|---|---|---|---|---|---|---|
| R0 founder's PEAD book (replica) | **0.82** | 0.84 | 0.82 | 3.01 | 5.2% | 11.5% | 0.82 (27 trials) | comparator |
| C5 opportunistic insider buys | -0.09 | -0.20 | 0.09 | -0.36 | -0.3% | 13.9% | 0.01 | dead |
| C6 earnings announcement premium | -0.69 | -0.29 | -1.03 | -2.53 | -4.8% | 65.0% | 0.00 | dead |
| C7 C2 signal, founder-style book, IWC hedge | -0.40 | -0.22 | -0.55 | -1.40 | -2.6% | 45.9% | 0.00 (28) | dead |
| R0 + C5 | 0.61 | | 0.75 | 2.33 | | 19.9% | | worse than R0 |
| R0 + C6 | 0.04 | | -0.23 | 0.16 | | 32.8% | | worse than R0 |
| R0 + C7 | 0.26 | | 0.10 | 0.96 | | 41.7% | | worse than R0 |

None passes B1 (stand-alone win) or B2 (adds to R0); all three meet the pre-registered "dead"
rule. Nothing will be tuned and re-run: a variant would be a new trial with the same data.

## What the numbers say

- **The replica validates the setup.** R0 here (Sharpe 0.82, drawdown 11.5%, 5.2%/yr, 3 loss
  halts) is close to the founder's own run (0.85, 12.4%, 5.3%/yr, 3 halted days) despite the
  harsher cost model. Under 27 counted trials its deflated Sharpe is 0.82, below 0.95; at the
  founder's 20 it was 0.96. It is still weak since 2023 (yearly Sharpe -0.28, -0.30, -0.41 in
  2023, 2025, 2026).
- **C5:** opportunistic insider purchases earn nothing in liquid US stocks here, in either period.
- **C6:** the premium may exist before costs (about +1.9%/yr: net -4.8%/yr plus about 6.7%/yr
  of spread), but a 7-day hold turns the book over 28 times a year and costs eat it.
- **C7:** C2's micro-cap signal with the market hedged out loses 2.6%/yr. Spread costs (57 bps
  per dollar traded, about 2.9%/yr) are larger than what is left of the edge. Round 1's C2
  return was micro-cap market exposure, as the founder's comparison said.

## Conclusion

The founder's PEAD book remains the firm's best candidate on this data. The member's paper run
of C2 + SPY continues as a cost experiment on micro-cap fills (D-018). Trial count is now 28.
