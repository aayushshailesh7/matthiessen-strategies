# T1: the firm's PEAD book with 300 names instead of 150 (pre-registration)

Written and pushed **before any run of it** (2026-12-13). Trial #30 on this research data.

## Why this tweak and no other

- The member asked to improve the founder's book (`engine/config/pead.toml`, replicated as R0
  in `research/07-round2-results.md`).
- One fact was checked first, on R0's existing ledger (not a result of this tweak): the
  150-name cap is full on 75% of days (median 150 names held), so top-quintile surprises are
  regularly skipped for lack of room.
- The founder's own strongest finding is that breadth is what makes the edge visible
  (docs/EDGE.md: 40 names t 1.1, 150 names t 2.9). T1 extends that one step. It is not a
  signal change: the founder already tested ~20 signal and holding variants on this data.

## Specification (fixed)

R0 exactly (`config/round2.toml`, `r0-pead`): kind `sue`, long_q 0.8, hold 60, enter at the
open, min price $5, min $1M a day, short IWM 0.8x re-sized at 10%, same limits, same
FrictionBroker, same data, 2014-01-02 to 2026-12-11, $80k of long capacity. **Only change:**
max_names 300 and dollars_per_name 267 (300 x $267 = $80k).

Known side effect, accepted in advance: with whole shares (the engine's), a stock above $534
rounds to zero shares and is skipped (above $1,066 for R0). Live on Alpaca, fractional shares
remove this.

## Criteria (decided now)

- **Improves R0:** full-period Sharpe at least 0.10 above R0's (0.82), out-of-sample (2021+)
  Sharpe above R0's (0.82), max drawdown no larger than R0's (11.5% of capacity), NW t >= 2.
- **Promotable by the firm's own bar:** additionally, deflated Sharpe at 30 trials >= 0.95.
- **Worse or equal:** anything else; R0 stays as it is. No further breadth or size variants.
