# One-page summary: what fits a small, capacity-constrained fund

**Setup:** low five figures of capital, long-only in practice (micro-cap borrow is scarce),
daily bars (avoids the pattern-day-trader rule under $25k), free data (Alpaca, SEC EDGAR, Yahoo
for research), local LLMs up to ~70B, every strategy through paper before live.

## What the evidence says

1. **Capacity is a real edge, but a small one.** The best-documented anomalies that survive are
   concentrated in small, illiquid stocks (Hou-Xue-Zhang 2020; Martineau 2022) because large
   funds cannot trade them at size. We can: $1-2k per name is under 1% of a day's volume even in
   stocks trading $250k a day. Big firms reach those names only at a size that is days of
   volume. ([01](01-idea-to-production.md), [03](03-risk-and-sizing.md))
2. **Costs decide everything in micro-caps.** Half spreads of 50-150 bps make anything with
   weekly turnover unprofitable (Novy-Marx-Velikov 2016; Avramov-Chordia-Goyal 2006; the firm's
   own reversal and stat-arb tests). Low-turnover, event-driven trades are what survive.
   ([02](02-not-fooling-ourselves.md))
3. **Most backtests lie through survivorship and lookahead.** Free data has no delisted
   companies; that inflates small-cap, distressed and reversal results the most. Every number
   in this repo is an upper bound until rerun on point-in-time data with delistings.
4. **Size small and wide.** Quarter-Kelly or less, many names, a participation cap of 1-2% of
   ADV, a pre-set drawdown stop per strategy. Breadth is how a weak edge becomes a usable
   Sharpe.
5. **LLMs are most valuable as readers, not forecasters:** turning timestamped filings and press
   releases into structured events. Backtests of LLM signals before the model's training cutoff
   are contaminated by memorisation. ([05](05-ai-and-llms.md))

## Best ideas for us, ranked before testing

| # | Idea | Why it fits | Main risk |
|---|---|---|---|
| 1 | **Below-cash biotech:** buy small biotechs whose market value is below net cash; monthly | Low turnover; forced selling after failed trials; too small for funds; free EDGAR data | Cash burn; survivorship (failures missing) |
| 2 | **Micro-cap PEAD:** the house drift signal, but in the band below the house book ($100k-$1M ADV) | The drift survives mainly in microcaps; reuses tested firm code | Spreads of 60-100 bps |
| 3 | **Dilution short:** short after 424B4/424B5 offerings | Robust literature | Borrow cost/availability; firm is long-only |
| 4 | **Micro-cap overreaction:** buy one-day crashes with no SEC filing, hold 5 days | Liquidity provision is paid most in illiquid names | Turnover costs; firm already found reversal dead |

Not tested now: biotech run-ups into PDUFA dates (no free point-in-time calendar), low-float
momentum (no float or borrow data; the profitable side is hard-to-borrow shorts).

## Pre-registered test plan (written before any data was loaded, 2026-12-12)

- **Data:** Yahoo adjusted and raw daily bars for today's NYSE/Nasdaq listings (no delisted
  names); EDGAR XBRL facts, filing lists and the firm's `sue` signals. Signals are stamped at
  EDGAR acceptance time + 5 minutes; entries at the next open.
- **Periods:** in-sample 2016-01-01 to 2020-12-31; out-of-sample 2021-01-01 to the end of data,
  run once. No parameter tuning: the parameters below are fixed.
- **Execution model (all candidates):** `mtcx.friction.FrictionBroker` (subclass of the
  framework's realistic `SimBroker`): half spread by liquidity tier (100 bps under $250k ADV,
  60 bps under $1M, 30 bps under $5M, 10 bps above; never below half a cent), square-root impact
  (coefficient 0.8), fills capped at 2% of trailing ADV and 10% of the bar's volume, partial
  fills, day orders cancelled when the stock does not trade (halts, zero volume), shorts only
  where a borrow proxy allows (price >= $2, ADV >= $250k) with a fee of 25%/yr (stress: 75%/yr).
- **Book:** $20,000, whole shares, $500-$1,000 per name.
- **Parameters:**
  - **C1** biotech (SIC 2834/2835/2836/8731), price >= $1, 20-day median dollar volume >= $50k,
    market cap < (cash + short-term investments - total liabilities) from the latest 10-Q/10-K
    filed within 135 days of its period end; monthly rebalance; up to 20 names x $1,000, most
    negative EV first. Benchmark XBI.
  - **C2** firm `sue` signal, top quintile against the trailing 365 days of in-band events;
    price >= $1; 20-day average dollar volume $100k-$1M; enter at the open after the
    announcement; hold 60 days; 40 names x $500. Benchmark IWC (micro-cap ETF).
  - **C3** short at the open after a 424B4/424B5 filing; price >= $2, ADV >= $250k; hold 20
    days; 20 names x $500. Benchmark: none (absolute short P&L).
  - **C4** close-to-close return <= -20%, no EDGAR filing from the company that day or the 3
    days before; price >= $1; ADV $100k-$5M; buy next open; hold 5 days; 20 names x $500.
    Benchmark IWC.
- **Kill rule (each):** dead if the out-of-sample result after costs is <= 0 relative to its
  benchmark (C3: absolute), or the full-period deflated Sharpe at the cumulative trial count is
  under 0.95 **and** the out-of-sample Sharpe is under 0.5. A candidate that passes is a paper
  candidate, not a live one.
- **Trials:** 4 (one per candidate) plus any variant, each labelled and counted in REPORT.md.

## Results (added after testing; the plan above was not changed)

All four candidates failed the kill rule; C2 came closest and goes to paper for evidence on
costs only. See REPORT.md and DECISIONS.md D-011.
