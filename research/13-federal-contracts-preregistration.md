# C12: small companies drift up after material federal contract awards (pre-registration)

Written and pushed **before any award or price data for this test was downloaded**
(2026-12-15). Before writing it, the only contact with USAspending was a handful of requests
to learn what the API serves:
- field names;
- that award totals include later modifications (so they cannot be used);
- that the amount filter applies to award totals, not to single actions;
- that the name search matches the parent name recorded on each action.

No award was linked to a stock or a return. Nothing below changes after results.

From the member's idea list: "Federal contract award matching: match obscure subcontractor names
to publicly traded small-cap industrial, aerospace, or cybersecurity stocks."

## 1. Hypothesis and mechanism

A contract worth a tenth or more of a small company's annual revenue is material news. Small
government contractors have little analyst coverage. Awards are posted on USAspending, which
few equity investors read. If the market under-reacts, the stock keeps drifting up after the
award is public. Big funds cannot hold enough of these companies for it to matter to them.

## 2. Expected size (honest prior)

Weak.
- C11 found that FDA clearances are priced within a week, at the company's press release.
  Material contract wins are usually press-released too.
- The Department of Defense (DoD) also announces contracts of $7.5M or more on the day.
- A drift of 1-3% over the next quarter would be a success. Zero is likely.

## 3. Data and point-in-time rules

- **Candidates:**
  - USAspending's recipient list (contracts), all recipients with at least $1M in the last 12
    months as of the download.
  - Names matched exactly to SEC's listed companies (NYSE, Nasdaq, NYSE American), with the
    same normalization as C11 (`mtcx/fda.py`).
- **Selection bias, stated:** the candidates are companies that are listed *and* contracting
  today. The signal is judged against an equal-weight portfolio of the same candidates, so the
  bias hits both sides. The tradable book is still exposed to it.
- **Contract actions:**
  - Source: `spending_by_transaction`, award types A-D (contracts and orders), searched by the
    matched name. The search also matches the parent name recorded on each action, which picks
    up subsidiaries as they were at the time.
  - Range: 2008-10-01 to today, largest first, paging until actions are under $500k or 30 pages
    (3,000 actions; only giant contractors reach that).
- **Only original awards count:** the modification number has no digit other than 0 ("0",
  "P00000", empty). Later modifications, which are mostly routine funding, are excluded.
- **When it is public:**
  - DoD actions appear in the public contract data after a 90-day delay, so a DoD action is
    treated as public at action date + 90 days.
  - Other agencies post within days, so their actions are public at action date + 7 days.
  - Entry is at the close of the first trading day on or after that date.
- **Revenue:** SEC XBRL company facts (data.sec.gov).
  - Annual values (10-K, about a 365-day period) of `Revenues`,
    `RevenueFromContractWithCustomerExcludingAssessedTax`,
    `RevenueFromContractWithCustomerIncludingAssessedTax` or `SalesRevenueNet`.
  - The latest one *filed* before the public date. With none, there is no event.
- **Prices:** Yahoo, research only (D-003). **Hedge ETF:** IWM. T-bills: `^IRX`.

## 4. Exact rules

- **Event:** the sum of a company's original-award amounts with the same public date is at
  least 10% of its revenue.
- **Eligible at entry:** price at least $2, and 20-day median dollar volume of $200k-$20M.
- **Book (as C11):**
  - $20,000 capital, $1,000 per event, at most 20 positions.
  - A company already held is not topped up. When the book is full, new events are skipped.
  - Hold 60 trading days.
  - Short IWM dollar-for-dollar; short proceeds earn nothing. Cash earns T-bills.
- **Costs:** 10/30/60 bps per side by dollar volume, 100 bps under $200k, and 1 bp for IWM.
  Stress test at double.
- **Diagnostics (not judged):**
  - return minus the candidate universe, added up from trading day -5 around the action date to
    +120;
  - DoD and non-DoD events separately;
  - results by year.

## 5. Periods

- 2010-2026 is the full test.
- 2010-2017 is in-sample.
- 2018-2026 is out-of-sample.
- 2014-2026 is compared with R0.
- One run.

## 6. Criteria (the same as C11, at 34 trials)

- **W1:** held positions minus the equal-weight candidate universe, before costs: NW t of at
  least 2.0 over 2010-2026, and a positive mean over 2018-2026.
- **W2:** the hedged book after costs has a Sharpe of at least 0.82 (2014-2026), and at least
  0.5 (2018-2026).
- **W3:** deflated Sharpe at 34 trials of at least 0.95.
- **Pass:** W1, W2 and W3, leading to paper trading.
- **Dead:** W1's t is under 1.5, or the hedged Sharpe is under 0.3.
- **In between:** "real but not deployable". No variants.

## 7. Trials counted

34.

## Result (2026-12-15, one run): dead

Reports: `reports/backtest/c12-federal-contracts.json`, `reports/backtest/c12-federal-contracts-cost2x.json`.

**Data**
- 34,567 USAspending recipients with at least $1M in the last 12 months.
  - 400 names matched exactly to 341 listed tickers; 340 have prices.
- 137,026 contract actions of at least $500k; 64,807 of them are original awards.
- 106 material events (awards on one public date of at least 10% of revenue); 48% are DoD.
  - 37,560 company-days of awards were under 10% of revenue.
  - 8,108 had no XBRL revenue yet.
- 42 events were eligible from 2010 (price and volume); 37 positions were taken.
  - On average 0.5 positions were held, so the $20k book was almost all cash.
  - The events are real small contractors: AeroVironment, Bristow, DLH, National Presto,
    Ameresco, Hyliion, Kratos, Cerus, AerSale. The large primes (HII, Leidos, General Dynamics)
    rarely pass the 10% bar, and fail the $20M volume cap when they do.

**Criteria**

| | Full 2010-2026 | In-sample 2010-2017 | Out-of-sample 2018-2026 | 2014-2026 |
|---|---|---|---|---|
| Held minus universe, before costs (%/yr, NW t) | +4.0, t 0.61 | +16.9, t 2.66 | -7.5, t -0.67 | +4.1, t 0.47 |
| Hedged book, Sharpe after costs | -0.24 | 0.82 | -0.73 | -0.31 |
| Hedged book, 2x costs | -0.27 | 0.79 | -0.77 | -0.35 |

- **W1 fails:** t 0.61 (needs 2.0), and the out-of-sample mean is negative.
- **W2 fails:** Sharpe -0.31 against 0.82 needed.
- **W3 fails:** deflated Sharpe 0.001 at 34 trials.
- **Dead** on both rules: W1 t under 1.5, and hedged Sharpe under 0.3.
- Costs were 0.06% of equity a year (turnover 0.18x), so costs are not the reason. The book is
  nearly empty, so its Sharpe mostly measures cash; W1 is the real test, and it fails.
- The in-sample years looked good (t 2.66), then reversed after 2017. This is the usual pattern of
  a small sample, not an edge.

**Diagnostics (not judged): return minus the universe, from the action date**

| Day | All (n 42) | DoD (n 20) | Non-DoD (n 22) |
|---|---|---|---|
| 0 | -1.4% (t -1.8) | -2.5% (t -2.4) | -0.5% (t -0.4) |
| +21 | +1.1% (t 0.4) | +4.2% (t 0.9) | -1.8% (t -0.6) |
| +60 | +0.5% (t 0.1) | +8.0% (t 1.55) | -7.1% (t -1.2) |
| +120 | -3.7% (t -0.8) | +4.7% (t 0.7) | -11.8% (t -1.85) |

- No drift after the public date overall.
- DoD awards (public 90 days late) look better than non-DoD, but with 20 events and t 1.55 at the
  best horizon this is noise by the firm's bar. Per the pre-registration, no variant is tested.

**Caveats**
- Exact name matching misses subsidiaries filed under other names, and links a few foreign parents
  (SOPHiA Genetics). Better matching would add events, but there is no sign of an effect to find.
- Searching by recipient name also returns the parent name recorded on each action. Actions were
  searched largest first, down to $500k or 30 pages, so very active recipients may be cut off.
  Companies where awards are 10% of revenue have few actions, so this rarely binds.
- USAspending is today's copy of the data. Late corrections cannot be dated.
