# Backtest report: four small-cap candidates after costs

All four candidates, their parameters, periods and kill rules were fixed in
`research/SUMMARY.md` before any data was loaded (DECISIONS.md D-007). Nothing was tuned
afterwards. Each ran once through the framework's own Engine, gateway, risk checks and ledger,
unchanged, with our `FrictionBroker` for fills.

<!-- RESULTS -->

## How the numbers were made

- **Data:** Yahoo daily bars (adjusted for returns, as-traded for price and liquidity filters)
  for today's NYSE/Nasdaq listings, 2012-2026; SEC EDGAR XBRL facts, filing lists with acceptance
  times, and the firm's `sue` earnings-surprise signals (`mtc edgar-sue`). Prepared by
  `python -m mtcx.prep`, run by `make backtest` (`mtcx.backtest`).
- **Point in time:** every signal is stamped at the EDGAR acceptance time plus 5 minutes, or at
  16:05 for price-based events; balance-sheet values are the first-filed number for each period
  (restatements ignored); entries are at the next session's open. The engine never shows a
  strategy anything stamped after the current bar (`ctx.signals`).
- **Book:** $20,000, whole shares, $500 to $1,000 per name.
- **Periods:** in-sample 2016-2020, out-of-sample 2021 to 11 December 2026, run once.
- **Costs (FrictionBroker, subclass of the framework's realistic SimBroker):**
  - half spread by 20-day dollar volume: 100 bps under $250k, 60 bps under $1M, 30 bps under
    $5M, 10 bps above, never below half a cent; plus the framework's square-root impact
    (coefficient 0.8) and 0.5 bps of fees;
  - fills capped at 10% of the fill bar's volume and **2% of 20-day average volume**; the rest
    of an order waits for the next bar (partial fills);
  - a day order on a stock that does not trade that session (halt, zero volume) is cancelled;
  - shorts only where a borrow is plausible (price >= $2 and $250k ADV), 25%/yr fee charged
    daily (1%/yr for easy names >= $10 and >= $5M ADV); C3 also run at 75%/yr as a stress.
- **Statistics:** Sharpe from daily P&L on the $20,000 book; Newey-West t of mean daily P&L;
  deflated Sharpe (the framework's `mtc.research.stats.deflated_sharpe`) at the trial count;
  "excess" P&L subtracts the benchmark ETF's return on the previous day's gross exposure, so a
  long book is not credited for the market. Capacity: the book size at which the 90th
  percentile fill would reach 2% of ADV, holding the strategy's sizing rules fixed.

## Limits of these results (read before using any number)

1. **Yahoo is an unofficial source.** Its chart endpoint is public but undocumented, can change
   or block without notice, and its terms do not allow redistributing the data. It is used for
   research only; paper runs use Alpaca (framework docs/DATA.md). Vendor errors cannot be
   checked against an official tape here.
2. **Survivorship bias.** Only companies listed today are in the data. Biotech and micro-cap
   names that failed, were delisted or were bought are missing. This flatters every long book
   here (C1, C2, C4) and removes many of the best C3 shorts. Treat long results as upper bounds.
3. **No quotes.** Spreads are a model by liquidity tier, not measured. The framework's
   `mtc spread` estimator (Corwin-Schultz variants from daily highs and lows) is too noisy at
   these sizes to calibrate it (framework docs/DATA.md).
4. **Daily bars only.** Fills at the open plus a half spread. Micro-cap opening prints are thin;
   real fills can be worse. No intraday halts: a halt is only seen as a missing or zero-volume day.
5. **Short borrow is a proxy.** No locate data. Real hard-to-borrow fees on post-offering
   micro-caps can exceed 100%/yr, and many names cannot be borrowed at all.
6. **XBRL coverage.** Small filers' tags vary; C1 drops a company when cash or liabilities cannot
   be read, which can bias which names qualify.

## IEX-only volume (Alpaca's free plan)

Alpaca's free plan gives **IEX-only** data (DECISIONS.md D-008: Alpaca's documentation says the
free plan "consists of data from IEX", and the `sip` feed is "only available to those with a
subscription"). IEX is one exchange among many and prints only a small share of consolidated
volume. This was not measured here: the Alpaca keys were still rejected, so
`make alpaca-check` (which prints each name's IEX share) could not run.

How it affects the volume caps:

- **The backtests are not affected:** they use Yahoo's consolidated volume.
- **Paper or live sizing on IEX bars would be wrong by the inverse of IEX's share.** Average
  daily volume from IEX bars understates the real figure. A 2%-of-ADV cap computed on it is
  correspondingly tighter, so most orders would be cut to a few shares or zero.
- **The candidates' liquidity filters would select different stocks.** C2's band ($100k to $1M
  of daily dollar volume) measured on IEX volume selects stocks that really trade far more than
  $1M a day: a different, larger universe from the one tested. The same holds for C3's and C4's
  volume floors and FrictionBroker's spread tiers.
- **So the paper runner asks for `feed=sip` and refuses to run without it.** Options: Alpaca's
  Unlimited plan ($99/month, the member's call), or delayed SIP history if the free plan allows
  it for bars older than 15 minutes (Alpaca's plan table lists a 15-minute historical delay;
  `make alpaca-check` will show it). Scaling IEX volume by an assumed share is not used: the share
  varies by stock and day.

## Framework gaps that matter for these strategies (founder-owned code, not modified)

1. Market orders only: the gateway never sets a limit, so every trade pays the spread.
2. No borrow model in the framework's simulators (FrictionBroker adds one).
3. No halt model (FrictionBroker cancels orders on no-trade days).
4. The daily-loss halt is held in memory only; a restart clears it.
5. No stale-data check in `alpaca-run` or `pre_open` (the paper runner here has one).
6. No participation check at the gateway; only the simulator caps fills by volume.
7. `max_orders_per_min` counts bar time in backtests, so daily cross-sectional strategies need
   it raised (set to 1000 in `config/research.toml`).
8. `mtc paper` and `mtc alpaca-run` do not pass `signals=` to the Engine, so signal strategies,
   including the house PEAD book, trade nothing there. The paper runner here passes them.
