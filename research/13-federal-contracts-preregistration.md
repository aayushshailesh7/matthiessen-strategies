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
