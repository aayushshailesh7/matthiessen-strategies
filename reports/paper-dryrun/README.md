# Paper runner dry run (mechanics only)

C2 replayed through `mtcx.paper` (framework Engine in paper mode, FrictionBroker fills) from
2 November to 11 December 2026 on the **research** data (Yahoo prices, SEC EDGAR), because the
Alpaca keys were rejected. Yahoo data may not be used for paper trading (framework
docs/DATA.md), so this is a test of the pipeline, not a paper result.

- `latest.md`, `daily.csv`: the report and daily row for the 11 December pass.
- `stale-refusal.txt`: the same runner dated Monday 14 December with no new data: it refuses to
  trade and names each reason.
