# Paper trading: success criteria, written before the first paper day

These rules are fixed before any paper result exists. They decide whether a strategy may be
**proposed for a founder's live review**. Passing them does not make anything live: only a
founder can move a strategy to live, in the firm's own `allocations.toml`, after the checks in
DEPLOY.md ("Before live"). Nothing in this repo can trade real money.

## What is being paper traded

**C2 + SPY** (`c2-pead-spy`, D-018): C2 micro-cap PEAD at **$250 a name** (40 names, about
$10,000 gross; D-016), with the rest of the $20,000 held in SPY (re-sized at the close when it
is 5% off). First session 14 December 2026 (`config/paper-runs.toml`).

The book has two sleeves, and **every check below is on the C2 sleeve** (the book's P&L minus
the SPY sleeve's, `mtcx/sleeve.py`), against C2 alone at the same size
(`reports/backtest/c2-micro-pead-250.json`). The C2 sleeve of the book's backtest matches that
file to the cent (same fills, P&L and drawdown), so it is the right baseline. SPY's moves say
nothing about whether C2 works, so they must not end the test or hide a C2 problem. The whole
book is shown in `latest.md` for information, against `reports/backtest/c2-pead-spy-250.json`.

C2 failed the pre-registered backtest bar narrowly (REPORT.md), so this paper run gathers
evidence on costs and fills; passing these criteria is necessary but not sufficient for a live
review (DECISIONS.md D-011). Holding SPY inside a strategy also pays index returns through the
50/50 split, which a founder has to accept before any live review (D-018).

## What "paper" means here

- The framework's Engine runs in `paper` mode on **Alpaca daily bars** (never Yahoo: framework
  docs/DATA.md), one pass per session after the close (`mtcx.daemon`, `make paper`).
- Fills are **simulated** by `FrictionBroker` against the next session's real bar: size-tiered
  half spreads, at most 10% of the bar's volume and 2% of 20-day average volume, no fill on
  halted (no-volume) days, shorts only where borrow is plausible, borrow fees charged.
- No order is sent to any broker, including Alpaca's paper account. Routing to Alpaca paper needs
  the framework's `alpaca-run`, which does not pass signals to strategies today (REPORT.md, gap 8).

## Minimum period

- **At least 60 sessions and at least 30 completed round trips**, whichever comes later. With a
  60-day hold (C2), 60 sessions is one holding cycle; fewer trades than 30 says nothing about the
  edge. The paper period cannot be shortened because results look good.

## Stop rules (any one ends the paper run as a FAIL; restarting needs a written reason in DECISIONS.md)

1. **Drawdown:** the C2 sleeve's paper drawdown beyond **1.5x C2's worst out-of-sample backtest
   drawdown**, or beyond **10% of the $20,000 allocation ($2,000)**, whichever is smaller. The
   SPY sleeve is not counted: a market fall is not a C2 failure.
2. **Stale data traded:** any session where a pass traded on data the guard should have refused
   (found in the log or the daily report). One instance fails the run: it means the guard is broken.
3. **Unexplained divergence:** the replayed history of past sessions changes (data revision flag
   in `latest.md`) and the cause is not found within 5 sessions.

## Drift from the backtest (daily in `latest.md`, weekly by hand)

| Check | Pass band | How it is checked |
|---|---|---|
| Mean daily P&L vs backtest OOS mean (t-stat with backtest OOS sd) | within +/-2 standard errors after 60 sessions | automatic: `latest.md` "tracking z", flagged outside +/-2 |
| Drawdown (stop rule 1) | under the smaller of 1.5x backtest OOS and $2,000 | automatic: `STOP RULE` flag in `latest.md` |
| Fills per session | 50% to 150% of the backtest's 2021+ rate | `latest.md` shows both; judged weekly |
| Positions held (average) | 50% to 150% of the backtest's average over 2021+ | weekly, from `daily.csv` `positions` |
| New signals per week | 50% to 200% of the backtest's 2021+ rate (catches a broken data feed or filter) | weekly, count of `sue_band` events in the signal file |
| Spread cost per dollar traded | at most the backtest's figure x 1.25 | weekly, `spread_cost_total` in `daily.csv` over traded dollars |

A result above the band is a failure to understand the strategy, not a success: investigate
before proposing anything.

## Fill quality (simulated fills are only as good as the cost model)

- **Participation:** 100% of fills at or under 2% of 20-day ADV and 10% of the fill bar's volume.
  Any breach is a bug in FrictionBroker or the volume data.
- **Cost model check:** every 20 sessions, compare the model's half spread for each traded name
  with an estimate from Alpaca quotes (median quoted half spread over the 09:30-10:00 window of
  the fill day, from `/v2/stocks/quotes`, feed per plan). Pass if the model is at or above the
  quoted median for at least 70% of fills. If quotes are IEX-only, say so in the report: IEX
  quotes are not the national best bid and offer.
- **Opening auction:** the model fills at the open price plus a half spread. Micro-cap opens are
  thin; any sign that opens are systematically worse (gap between the open print and the first
  minute's VWAP) is recorded and the cost tier raised for the rest of the paper period.

## Operational checks

- Every session either has an `OK` daily row or a logged reason (`STALE`, `KILLED`, holiday).
- `make status` is healthy (exit 0) on at least 95% of sessions at 18:00 Central.
- Kill switch tested once during the paper period: `make kill`, confirm the next pass reports
  `KILLED` and changes nothing, then `make unkill`.
- Reboot test once: restart the mini, confirm launchd starts the runner and it catches up.

## What gets reported at the end

The daily log (`reports/paper/<strategy>/daily.csv`), the final `latest.md`, the table above
filled in, every flag raised and what was done about it, and a one-paragraph verdict: pass,
fail, or inconclusive (too few trades). Inconclusive is a fail for promotion purposes.
