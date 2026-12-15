# Trials (every run, failures included)

All numbers below are what the code printed; the JSON outputs are in `reports/backtest/`.
Data: Yahoo daily bars (research only; current tickers, so survivorship flatters long books)
and SEC EDGAR / SEC insider data sets. Fills: `mtcx.friction.FrictionBroker` (tiered half
spreads 10-100 bps by liquidity, 2% of ADV and 10% of bar volume caps, halts, borrow).
Setup: `PYTHONPATH=engine:. python -m mtcx.backtest --prices DATA/prices --signals SIGNALS ...`

## Round 1 ($20,000 book, 2016-01-04 to 2026-12-11; IS 2016-2020, OOS 2021+) — 4 trials

Command: `make backtest` (config/research.toml, `--start 2016-01-01 --trials 4`).

| # | run | params (config/research.toml) | OOS Sharpe (excess) | OOS NW t | max DD | deflated Sharpe | verdict |
|---|---|---|---|---|---|---|---|
| 1 | c1-below-cash vs XBI | below_cash <= 1.0, $1,000 x 20 | 0.10 | 0.21 | $18,521 | 0.33 | fail |
| 2 | c2-micro-pead vs IWC | sue_band top 20%, hold 60, $500 x 40 | 0.31 | 0.90 | $9,556 | 0.65 | fail (narrow) |
| 3 | c3-dilution-short | short after offering | 0.33 (absolute) | 0.80 | $10,705 | 0.08 | fail; at 75% borrow -0.38 |
| 4 | c4-micro-overreaction vs IWC | buy crashes | -1.05 | -2.25 | $25,881 | 0.00 | dead |

Not trials: C3 borrow-75% stress (pre-registered stress); diagnostic reruns with `--ledger`
(identical numbers); C2 at $250 a name (`reports/backtest/c2-micro-pead-250.json`, a sizing
baseline: OOS excess Sharpe 0.37, deflated 0.68).

## Construction checks (not new signals)

| run | command / script | result |
|---|---|---|
| C2 vs holding SPY | `scripts/vs_spy.py` | C2 $250 alone 7.0%/yr OOS vs SPY 12.8%; with idle cash in SPY 14.2%/yr, gap t 0.38 |
| C2 + SPY book | `-s c2-pead-spy --config config/paper.toml --benchmark SPY --trials 5` | +0.9%/yr over SPY OOS (t 0.26); C2 sleeve identical to C2 alone |

## Round 2 (hedged books, 150 x $533 + short IWM 0.8x, 2014-01-02 to 2026-12-11) — trials 24-28

Command: `python -m mtcx.backtest --config config/round2.toml -s <run> --start 2014-01-01
--capital 80000 --trials 27` (28 for C7); scored by `scripts/round2_judge.py`.

| # | run | Sharpe | IS | OOS | NW t | return/yr | max DD | deflated | verdict |
|---|---|---|---|---|---|---|---|---|---|
| R0 | r0-pead (founder's book) | **0.82** | 0.84 | 0.82 | 3.01 | 5.2% | 11.5% | 0.82 | comparator (his own run: 0.85, 12.4%) |
| 24 | c5-insider-opp | -0.09 | -0.20 | 0.09 | -0.36 | -0.3% | 13.9% | 0.01 | dead |
| 25 | c6-eap | -0.69 | -0.29 | -1.03 | -2.53 | -4.8% | 65.0% | 0.00 | dead (28x turnover) |
| 26 | R0+C5 | 0.61 | | 0.75 | 2.33 | | 19.9% | | worse than R0 |
| 27 | R0+C6 | 0.04 | | -0.23 | 0.16 | | 32.8% | | worse than R0 |
| 28 | c7-c2-hedged | -0.40 | -0.22 | -0.55 | -1.40 | -2.6% | 45.9% | 0.00 | dead (costs > edge) |

## Trial 29: C8 turn of the month (`scripts/tom_test.py`)

Judged 2006-2026: window minus other days +0.4 bps/day, t 0.12; Sharpe 0.21 vs SPY 0.54;
deflated 0.13. In 1993-2005 (the published samples) it was +8.9 bps/day, t 1.84. Dead.

## Trial 30: T1, R0 with 300 x $267

Sharpe 0.78 (R0 0.82), OOS 0.90 (R0 0.82), t 2.83, 3.9%/yr, max DD 12.1% (R0 11.5%),
deflated 0.76. Fails the improvement rule. Steadier since 2023 (noted, not claimed).

## Trial 31: C9 closed-end fund discounts (`scripts/cef_test.py`)

273 CEFs with Yahoo NAVs, 20 lowest discount z-scores (z <= -1), rebuilt weekly, ETF-hedged.
Basket minus equal-weight CEFs before costs +9.1%/yr, t 6.47 (OOS +10.7%, t 5.28): the signal
is real. Hedged book after costs Sharpe -1.14: 34x turnover a year at ~42 bps = 14.3%/yr of
costs. Dead. First run had a bug (costs not in returns), fixed before judging; see
research/10-cef-discount-preregistration.md.

## Trial 32: C10, C9's signal traded slowly (`scripts/cef_test.py --spec c10`)

Monthly; enter z <= -1.5, exit at z >= 0 or 126 days; no resizing. Turnover 3.9x, costs 1.7%/yr,
but holdings minus equal-weight CEFs only +2.4%/yr (t 1.93). Hedged Sharpe -0.25; long-only 0.41.
Dead. The CEF edge is fast: catching it costs more than it pays at the framework's cost tiers.
Next step, if any: measure real CEF spreads from quotes (new trial).

## Trial 33: C11 FDA 510(k) clearance drift (`scripts/fda_test.py`)

558 eligible clearances of small listed device makers, 2010-2026. Entered 30 days after the
decision, held 60 days, IHI-hedged. Held minus matched universe -4.9%/yr, t -1.05; hedged Sharpe
-0.05. Dead. Diagnostic: +1.9% in the first week after the decision (t 2.5), no drift after:
priced at the company's press release, before FDA posts it.

## Trial 34: C12 federal contract awards (`scripts/contracts_test.py`)

Original federal contract awards worth at least 10% of revenue, for small listed companies
matched by exact name (USAspending, 2010-2026). Entered on the public date (DoD +90 days), held
60 days, IWM-hedged. 42 eligible events. Held minus universe +4.0%/yr, t 0.61; in-sample t 2.66,
out-of-sample negative; hedged Sharpe -0.24. Dead. DoD events alone: +8% at day 60, t 1.55,
n 20 (noise, not tested further).

## Paper

C2 + SPY (`config/paper-runs.toml`), first session 2026-12-14; blocked until Alpaca keys work.
