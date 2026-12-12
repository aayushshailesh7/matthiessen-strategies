# Backtest report: four small-cap candidates after costs

All four candidates, their parameters, periods and kill rules were fixed in
`research/SUMMARY.md` before any data was loaded (DECISIONS.md D-007). Nothing was tuned
afterwards. Each ran once through the framework's own Engine, gateway, risk checks and ledger,
unchanged, with our `FrictionBroker` for fills.

## Verdict

**All four candidates fail the pre-registered kill rule.** None is a paper candidate under the
rule we wrote before testing. Ranked by out-of-sample evidence after costs:

1. **C2 micro-cap PEAD**: best, and the only one whose result is spread across many names, but
   it fails narrowly (out-of-sample Sharpe vs IWC 0.31 < 0.5 and deflated Sharpe 0.65 < 0.95),
   and its excess return was negative in 2025 and 2026. **Selected for paper as an
   evidence-gathering run only** (DECISIONS.md D-011): it cannot go to a live review on paper
   results alone.
2. **C1 below-cash biotech**: positive, but the out-of-sample Sharpe vs XBI is 0.10, the
   drawdown is twice its average exposure, and 64% of its P&L comes from five names (one, SPRB,
   is 32%). Dropped.
3. **C3 dilution short**: loses money 2016-2020, makes a little after; the gross edge exists
   (+$11.5k before costs) but borrow fees and spreads eat all of it. At a 75%/yr borrow fee it
   loses $19.7k. Dropped.
4. **C4 micro-cap overreaction**: there is no reversal to buy. Crashed micro-caps without news
   keep falling (1,903 round trips: median -6.0%, mean -2.3%, 62% losers, all after costs); it
   loses money even before costs. Dropped.

## Results after costs ($20,000 book, 2016-01-04 to 2026-12-11)

In-sample (IS) 2016-2020; out-of-sample (OOS) 2021-01-04 to 2026-12-11, run once. Sharpe,
t and deflated Sharpe are on excess P&L where there is a benchmark (absolute for C3).

| strategy | measured vs | IS Sharpe | OOS Sharpe | OOS NW t | IS P&L | OOS P&L | OOS P&L vs bench | max DD (full, absolute) | turnover/yr | deflated Sharpe | book at 2% ADV (p90) | fills |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| c1-below-cash | XBI (excess) | 0.70 | 0.10 | 0.21 | $13,609 | $21,113 | $5,114 | $18,521 | 4.3x | 0.33 | $30,908 | 816 |
| c2-micro-pead | IWC (excess) | 0.63 | 0.31 | 0.90 | $24,194 | $15,859 | $6,489 | $9,556 | 4.0x | 0.65 | $102,635 | 3219 |
| c3-dilution-short | none (absolute) | -0.83 | 0.33 | 0.80 | $-7,125 | $4,662 | $4,662 | $10,705 | 9.1x | 0.08 | $887,430 | 5372 |
| c3 stress: borrow 75%/yr | none (absolute) | -1.64 | -0.38 | -0.93 | $-14,236 | $-5,442 | $-5,442 | $24,727 | 9.1x | 0.00 | $887,430 | 5372 |
| c4-micro-overreaction | IWC (excess) | -0.44 | -1.05 | -2.25 | $-3,287 | $-21,801 | $-24,952 | $25,881 | 50.8x | 0.00 | $285,559 | 3818 |

Absolute (not benchmark-adjusted) out-of-sample Sharpe: C1 0.37, C2 0.64, C3 0.33, C4 -0.89.
"Book at 2% ADV (p90)" is the book size at which the 90th-percentile fill would reach 2% of
average daily volume. The largest single fill was 3.0% of the 20-day mean dollar volume (C1):
the cap uses the simulator's own share-volume average, which differs slightly from this measure.

### Kill rule, applied as written

Dead if the OOS result after costs is <= 0 vs the benchmark (C3: absolute), **or** the
full-period deflated Sharpe at 4 trials is under 0.95 **and** the OOS Sharpe is under 0.5.

| | OOS vs benchmark | deflated Sharpe | OOS Sharpe | verdict |
|---|---|---|---|---|
| C1 | +$5,114 | 0.33 | 0.10 | dead (second clause) |
| C2 | +$6,489 | 0.65 | 0.31 | dead (second clause) |
| C3 | +$4,662 (absolute) | 0.08 | 0.33 | dead (second clause) |
| C4 | -$24,952 | 0.00 | -1.05 | dead (both clauses) |

The rule does not say whether "OOS Sharpe" is on excess or absolute P&L. We read it on the same
basis as the first clause and the deflated Sharpe (excess). On absolute P&L, C2's OOS Sharpe is
0.64 and it would pass; we do not switch readings after seeing results, and most of C2's
absolute return is micro-cap market exposure that IWC would have given for free.

### What the costs did

| | P&L before spread and fees | spread + fees (+ borrow) | P&L after | costs as share of gross |
|---|---|---|---|---|
| C1 | $39,778 | $5,056 | $34,722 | 13% |
| C2 | $51,597 | $11,545 | $40,052 | 22% |
| C3 | $11,514 | $13,977 (borrow $9,245) | -$2,463 | 121% |
| C4 | -$18,104 | $6,983 | -$25,087 | n/a |

Square-root impact is inside the fill prices and not separated here. C2 pays about 68 bps of half
spread per dollar traded (most of its names sit in the 60 bps tier), C1 about 61 bps.

### What drives each result (P&L by symbol, `scripts/attribution.py`)

| | names traded | best name | top 5 share of P&L | P&L without the best 5 |
|---|---|---|---|---|
| C1 | 154 | SPRB +$11,008 (a +1,378% day, 6 Oct 2025) | 64% | $12,522 |
| C2 | 673 | ROOT +$2,942 | 25% | $30,055 |
| C4 | 1,127 | DFNS +$8,434 (a +755% day) | n/a (loss) | -$42,214 |

C2 is the only candidate whose result does not hang on a few outliers. C1's is mostly a handful
of biotech jumps, which is what a below-cash basket is (cheap options on trial news), but 154
names over 11 years is too few to tell skill from luck. C4's winners include at least one data
error: MI shows a +9,543% day on 18 May 2026, almost certainly a reverse split Yahoo did not
adjust; it added $1,859 to a strategy that loses anyway.

### C2 by year (return on the $20,000 book; excess = vs IWC on the same exposure)

| | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| return | 34.0% | 33.3% | -5.1% | 13.9% | 44.9% | 35.7% | -4.9% | 12.4% | 19.4% | 11.1% | 5.7% |
| excess | 5.4% | 20.6% | 4.0% | -5.1% | 19.0% | 14.4% | 22.8% | 0.2% | 7.8% | -10.6% | -2.1% |

The edge over IWC was concentrated in 2017 and 2020-2022. Since 2023 it has been +0.2%, +7.8%,
-10.6% and -2.1% (about -5% in total), the same weakening the firm saw in its own PEAD book (docs/EDGE.md: Sharpe 0.85 for 2014-26, 0.31
for 2023-26).

### Capacity

At $500 a name C2's median fill is 0.13% of ADV and the 90th percentile 0.39%: the book could
grow to about $100,000 before its 90th-percentile fill reaches 2% of ADV. That is the capacity
argument in numbers, and also its ceiling: this is a strategy for a five- or low-six-figure
book, not more. C1's capacity is about $31,000 (its names are thinner). C3's and C4's volume
capacity is large, but they do not make money.

### Configurations tried (all counted)

| run | what | used for |
|---|---|---|
| C1, C2, C3, C4 | the four pre-registered configurations, once each | results above; 4 trials in the deflated Sharpe |
| C3 borrow 75%/yr | the pre-registered stress, same configuration | stress row above (not a new trial) |
| C1 on partial data | pipeline check while data was still downloading (2,651 symbols) | timing only; output not used |
| C1, C2, C4 again | identical configurations with the ledger saved to disk | the attribution table; same numbers |

No parameter was changed after any result was seen.

### Paper dry run (mechanics only, research data)

Alpaca rejected the keys (HTTP 401), so there was no live-data paper run. To test the pipeline
end to end, C2 was replayed through the paper runner (`mtcx.paper`, engine `paper` mode) on the
research data from 2 November to 11 December 2026: 30 sessions,
40 names held, -$1,735 (drawdown $2,427), 1.33 fills a day vs 1.17 in the backtest, tracking
z -1.41 (inside +/-2). The drawdown is past PAPER.md's $2,000 stop: at full size C2 is too
volatile for that stop (DECISIONS.md D-014); paper therefore runs at $250 a name (D-016). A second run dated Monday
14 December, with no new data, refused to
trade and named all three reasons (stale prices, 0% coverage, old signals). Files:
`reports/paper-dryrun/`. This is not a paper result: Yahoo data may not be used for paper
trading (framework docs/DATA.md).

### C2 against simply holding the S&P 500 (`scripts/vs_spy.py`)

Asked after the fact: does C2 beat holding SPY? Nothing was re-fitted. The ledgers are the
same backtests (rerun with `--ledger`; results match the committed reports exactly). Each
book is reset to $20,000 every 1 January, as with yearly payouts. "Core" is C2 with every
dollar it is not using held in SPY: no leverage, and SPY trades cost 1 bp.

| $20,000 book, 2021-2026 (out of sample) | CAGR | Vol | Max DD | vs SPY, Newey-West t |
|---|---|---|---|---|
| SPY | 12.8% | 16.9% | 24.5% | |
| C2 at $250, idle cash earns nothing | 7.0% | 10.3% | 14.3% | |
| **C2 at $250 + idle cash in SPY (core)** | **14.2%** | 16.8% | 21.4% | **0.38** |
| C2 at $500 (about fully invested) | 12.7% | 20.5% | 28.7% | |
| C2 at $500 + idle cash in SPY | 14.7% | 21.2% | 28.7% | 0.37 |

Over 2016-2026: SPY 14.0%/yr, $250 core 16.4%/yr (t 0.97, max drawdown 38.2% vs 33.7%). The
$250 core beat SPY in 6 of 11 calendar years. Files: `reports/backtest/vs-spy-c2-{250,500}.json`.

Read it this way: with the idle half in SPY, the book's return is SPY's plus whatever C2's
positions earn above SPY. In this backtest that is about +1.4 points a year out of sample,
a t of 0.38, so it cannot be told apart from luck. Survivorship bias (below) also flatters
the C2 half. It is not evidence that C2 beats the S&P. And SPY's share of the return is not
an edge: under a 50/50 profit split the firm would be paying for beta it can hold for free.
Whether a strategy may hold an index for its idle cash is a founder decision.

**The paper book (D-018).** The member chose to paper-trade this version: `c2-pead-spy`
(`mtcx/strategies/pead_core.py`, C2 unchanged plus SPY with the unused cash, re-sized at the
close when 5% off). Its full engine backtest with FrictionBroker
(`reports/backtest/c2-pead-spy-250.json`, 5 trials counted) confirms the table above:

| c2-pead-spy, $20,000 | P&L | Simple return/yr | Sharpe | Max DD | vs SPY on the same money | NW t |
|---|---|---|---|---|---|---|
| 2016-2026 | $35,899 | 16.4% | 0.89 | $9,290 | +2.1%/yr | 0.88 |
| 2021-2026 (out of sample) | $17,023 | 14.4% | 0.84 | $4,669 | +0.9%/yr | 0.26 |

Deflated Sharpe of the excess over SPY: 0.36. The C2 sleeve is identical to C2 alone at $250
(same 3,213 fills, $20,305 P&L, $2,944 out-of-sample drawdown); SPY added 739 fills and
$15,595. SPY is costed at the broker's top liquidity tier (10 bps half spread), far above its
real spread, so the SPY sleeve is slightly understated. Reproduce:
`python -m mtcx.backtest --config config/paper.toml -s c2-pead-spy --prices DATA/prices
--signals DATA/mtcx_signals.pkl.gz --signal-symbols sue_band --benchmark SPY --trials 5`.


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
