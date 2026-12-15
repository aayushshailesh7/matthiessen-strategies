# C11: small device makers drift up after FDA 510(k) clearances (pre-registration)

Written and pushed **before any openFDA or price data for this test was downloaded**
(2026-12-15). The only earlier contact with openFDA was one request for a single record, to
confirm the host answers. Nothing below changes after results.

The member picked it from the idea list ("FDA 510(k) ... parsing ... mapping them to micro-cap
suppliers before sell-side analysts cover the catalyst"). The first choice, trial-registry
diffing, needs past registry snapshots; the only official archive (AACT) needs an account, and
possibly money (DECISIONS.md D-023).

## 1. Hypothesis and mechanism

A 510(k) clearance lets a company sell a medical device in the US. For a large company it is
routine. For a small one with few products, it can be a large share of its future revenue.

Small device makers have little or no analyst coverage, so the news is absorbed slowly: by retail
holders reading a press release, and by the FDA database a few weeks later. Big funds cannot
hold enough of a $50-500M company for this to matter to them. If the market under-reacts, the
stock keeps drifting up for weeks after the clearance is public.

Who is on the other side: holders who do not read the FDA database or price the clearance in,
and no large arbitrageur.

## 2. Expected size (honest prior)

Weak. Many clearances are minor (a new size, a new accessory), and the announcement-day move,
where most of the information lands, cannot be captured here because the public date is
uncertain (Section 3). A drift of 1-3% over the following quarter for the smallest firms would
be a plausible success. Zero is just as plausible.

## 3. Data and point-in-time rules

- **Clearances:** openFDA `device/510k` (api.fda.gov): `k_number`, `applicant`,
  `decision_date`, `decision_code`. Only "substantially equivalent" decisions (codes starting
  `SE`) count.
- **When it is public:** the decision letter is dated `decision_date`, but FDA posts its database
  with a lag, and openFDA keeps no posting date. So **a clearance is treated as public 30
  calendar days after its decision date**, which covers FDA's slower releases.
  - Entry: the close of the first trading day on or after decision date + 30 days.
  - Whatever the market did in those 30 days is lost. That is conservative.
- **Company match:** applicant names are matched to SEC's `company_tickers_exchange.json`
  (NYSE, Nasdaq, NYSE American).
  - Both names are normalized: upper case, punctuation removed, and company suffixes dropped
    (INC, INCORPORATED, CORP, CORPORATION, CO, COMPANY, LTD, LIMITED, LLC, LP, PLC, HOLDINGS,
    HOLDING, GROUP, SA, AG, NV, GMBH, THE).
  - Exact matches only: precision over recall.
- **Prices:** Yahoo daily bars (unofficial, research only, D-003). Dividend-adjusted closes for
  returns; as-traded close and volume for filters.
- **Survivorship:** SEC's list and Yahoo hold today's companies only. A long strategy on
  survivors is biased upward.
  - The control: the signal is judged against an equal-weight portfolio of the same matched
    survivors (every matched device company), so the bias hits both sides.
  - The tradable book is still exposed to it; that is a stated weakness.
- **Hedge ETF:** IHI (iShares US Medical Devices). T-bills: `^IRX`.

## 4. Exact rules

- **Event eligible** if, at the entry close:
  - price at least $2;
  - 20-day median dollar volume of $200k-$20M (small, but tradable);
  - the company had at most 5 SE clearances in the 365 days before this decision (so one
    clearance is material for it).
- **Book:** $20,000 capital, $1,000 per event, at most 20 positions.
  - An event for a company already held is ignored (no top-ups or extensions).
  - When the book is full, new events are skipped.
  - Uninvested cash earns T-bills.
- **Hold:** sell at the close 60 trading days after entry.
- **Hedge:** short IHI dollar-for-dollar against the long positions, reset each day positions
  change. Short proceeds earn nothing.
- **Costs per side:** 10 bps at $5M+ dollar volume, 30 bps at $1-5M, 60 bps at $0.2-1M; 1 bp
  for IHI. Stress test at double.
- **Diagnostics (not judged):**
  - the long book unhedged;
  - mean cumulative returns around decision dates (days -5 to +90) for all eligible events,
    minus the matched universe, to show where any move happens;
  - results by year.

## 5. Periods

- 2010-2026 is the full test.
- 2010-2017 is in-sample.
- 2018-2026 is out-of-sample.
- 2014-2026 is compared with R0.
- One run.

## 6. Criteria (decided now)

- **W1, the signal is real:** the daily return of the held positions (equal-weight, before
  costs) minus the equal-weight matched universe (eligible by price and volume that day) has a
  NW t of at least 2.0 over 2010-2026, and a positive mean over 2018-2026.
- **W2, the tradable book is good:** the hedged book after costs has a Sharpe over T-bills of
  at least 0.82 (2014-2026), and at least 0.5 (2018-2026).
- **W3:** deflated Sharpe at 33 trials of at least 0.95 (2010-2026).
- **Pass:** W1, W2 and W3. That leads to an engine strategy and paper trading.
- **Dead:** W1's t is under 1.5, or the hedged Sharpe (2010-2026) is under 0.3.
- **In between:** "real but not deployable". No variants on this data.

## 7. Trials counted

33.
