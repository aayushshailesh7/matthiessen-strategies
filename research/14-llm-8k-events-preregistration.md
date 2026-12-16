# C13: small companies drift after good news that a local model reads from 8-K press releases (pre-registration)

Written and pushed **before any 8-K exhibit was downloaded or classified and before any price
was joined to an event** (2026-12-16). No model on the firm's cluster has seen a document for
this test. The classifier (`mtcx/llm_events.py`, prompt `pr-v1-e8e70cfc27db`) was written in
Phase 3 and has only run against a fake transport in tests.

The model, its training cutoff and so the test window are fixed in the addendum (section 8)
**before** classification. Nothing else below changes after that. Changing a rule after any
return is seen makes it a new trial.

From a discussion of where local AI gives a small fund an edge (DECISIONS.md D-024): the use
that holds up is reading text no free structured feed carries. Forecasting prices or generating
many strategies does not.

## 1. Hypothesis and mechanism

Small companies announce trial results, FDA approvals, licensing deals and guidance raises in
press releases. These are attached to 8-Ks as exhibit 99.1. XBRL has none of this, so
quantitative screens that run on structured data miss it. Analyst coverage is thin. If
investors under-react, as they do to earnings surprises (PEAD, the firm's R0), the stock keeps
drifting up after the news is public. A local model can read every such release at no cost per
document, which a $20k book could not otherwise afford.

The model does no forecasting. It labels **what the release says**, with names masked, and the
rule decides what to trade.

## 2. Expected size (honest prior)

Weak. A pass is unlikely. The test is run for what it measures (section 9), not because it is
expected to win.
- Lopez-Lira and Tang (2023): LLM-scored headlines predict returns mainly on the **next day**,
  mostly in small stocks, and less in later years. Ke, Kelly and Xiu (2019): text signals are
  strongest in the first days. This rule enters after the first day (section 4), so it misses
  most of that reaction.
- C11 (trial 33): FDA clearances moved about 2% in the week of the company's press release,
  then did not drift.
- A drift of 2-4% over the 60-day hold would be a success. Zero is likely.

**Power, stated now:** the clean window (section 5) is short. If 60-day idiosyncratic volatility
is about 30% and there are about 150 non-overlapping events, the standard error of the mean
60-day excess return is about 2.5%. Only a drift of about 5% per 60 days (about 20% a year)
would clear W1. A "dead" verdict therefore says "no large effect", not "no effect".

## 3. Data and point-in-time rules

- **Companies:** SEC's current list of listed companies (NYSE, Nasdaq, NYSE American), with
  CIKs, as in C11 and C12.
  - **Selection bias, stated:** listed today means survivors. Judging against an equal-weight
    universe of the same companies cancels this for W1, but not for the tradable book.
- **Filings:** form 8-K (not 8-K/A) from `data.sec.gov/submissions`, with EDGAR's acceptance
  time and item numbers.
- **Documents:** exhibit EX-99.1 from each filing's index on `www.sec.gov/Archives`. HTML is
  converted to text, and the first 6,000 characters are sent (`MAX_CHARS`).
  - A filing without EX-99.1 is not an event.
  - EX-99.2 and later exhibits are ignored: they are usually slides or transcripts.
- **Masking:** before the model sees the text, `anonymize()` masks the following:
  - the ticker;
  - the company's current and former names from the submissions file;
  - drug and product codes.
- **When it is public:** EDGAR's acceptance time.
  - This is often later than the wire release, which delays the signal. It biases against us
    and leaks nothing about the future.
  - `acceptanceDateTime` is used both as UTC and as US/Eastern, and whichever reading gives
    the **later** New York date counts.
  - Entry is at the close of the first trading day **after** that date. Day 0 is never traded.
- **Pre-filter (to cut classification load, uses only past data):** a filing is classified
  only if the stock passed the eligibility rule (section 4) at the close **before** acceptance.
- **Model:** the cluster's `default` alias through the firm's `mtc.llm.Client`.
  - Temperature 0, JSON schema, prompt `pr-v1-e8e70cfc27db` unchanged.
  - The exact model, quantization and stated training cutoff are recorded in section 8 before
    the first document.
- **Contamination:** every signal stores `contaminated = public_ts <= cutoff` (already in
  `Classifier.to_signals`). Only uncontaminated events are judged.
- **Prices:** Yahoo, research only (D-003). **Hedge ETF:** IWM. **T-bills:** `^IRX`.

## 4. Exact rules

- **Labels traded (fixed now):** `trial_positive`, `fda_approval`, `partnership_or_license`,
  `guidance_raise`.
  - The model's confidence is stored but **not used**: no threshold, so no parameter to tune.
- **Labels not traded (diagnostic only):** `equity_offering`, `trial_negative`,
  `fda_rejection`, `guidance_cut`, `going_concern`, `reverse_split`.
  - Shorting them is not tested: C3 showed borrow fees eat that edge.
- **Eligible at entry:** price at least $2, and 20-day median dollar volume of $200k-$20M
  (as C11 and C12).
- **Book (`mtcx/eventbook.py`, unchanged, as C11 and C12):**
  - $20,000 capital, $1,000 per event, at most 20 positions.
  - A company already held is not topped up. When the book is full, new events are skipped.
  - Hold 60 trading days.
  - Short IWM dollar-for-dollar; short proceeds earn nothing. Cash earns T-bills.
- **Costs:** 10/30/60 bps per side by dollar volume, 100 bps under $200k, and 1 bp for IWM.
  Stress test at double.

## 5. Periods

- **Clean window:** from the first day of the second month after the model's stated training
  cutoff, to 2026-12-11.
  - The one-month buffer is there because models often know a little past their stated cutoff.
  - Events need a full 60-day hold inside the price data. Later events are dropped.
- The whole clean window is out-of-sample. There is **no in-sample period**: nothing is fitted.
- **Contaminated year:** the 12 months before the cutoff are classified too. They are
  diagnostic only, never judged.
- One run.

## 6. Gates checked before any return is computed (not trials if they stop the test)

- **G0, label quality:**
  - The member hand-labels 100 EX-99.1 documents drawn at random from the clean window.
  - They label the masked text the model sees, without the model's answers or any price.
  - The test stops if the model's "traded label vs anything else" agrees with the member on
    fewer than 85 of the 100, or if fewer than 75% of the model's traded labels are correct.
  - If it stops, the prompt may be revised as a new version (`pr-v2`), recorded in DECISIONS
    with a new G0 sample. No returns have been seen, so this is not a trial.
- **G1, enough data:**
  - The clean window must hold at least 12 months of entry dates.
  - It must hold at least 100 eligible traded-label events. Eligibility is section 4's rule at
    the entry close (as C11 and C12), and counting it computes no return.
  - If either fails, no return is computed and nothing is counted. Classification goes on
    forward, and the test is run once the window is long enough.

## 7. Criteria (as C12, at 35 trials)

- **W1:** held positions minus the equal-weight eligible universe, before costs: NW t of at
  least 2.0 over the clean window, with a positive mean.
- **W2:** the hedged book after costs has a Sharpe of at least 0.82 (R0's 2014-2026 value)
  over the clean window.
- **W3:** deflated Sharpe at 35 trials of at least 0.95.
- **Pass:** W1, W2 and W3, leading to paper trading.
- **Dead:** W1's t is under 1.5, or the hedged Sharpe is under 0.3.
- **In between:** "real but not deployable". No variants, no other label sets, and no
  confidence threshold afterwards.
- **Diagnostics (not judged):**
  - the excess return of each label, summed from day -1 to +60 around the acceptance date;
  - day 0 and day +1 shown separately, to measure how much is priced before entry;
  - the same for the contaminated year, to compare with the clean window (memorisation check);
  - earnings releases (item 2.02) against all other items, since earnings overlap with R0;
  - the G0 confusion table.

## 8. Addendum: model and window (filled in and pushed before the first document is classified)

- Model behind `default` on the run date:
- Quantization and server (mlx-lm / Ollama):
- Stated training cutoff (source):
- Clean window:
- Contaminated year:

## 9. What this trial measures even if it is dead

1. Whether the cluster's model labels small-company press releases well enough to use (G0).
2. How much of a press release's move happens before an 8-K-timed entry (day 0 and +1).
3. Whether model labels behave differently before and after the training cutoff. A gap would
   be evidence of memorisation, a firm-wide risk for any LLM backtest.
4. A clean, timestamped signal store that keeps growing forward, whatever the verdict.

## 10. Trials counted

35, including this one. If G0 or G1 stops the test before any return is computed, it is not
counted.

## Who can run it

This container cannot reach the cluster (`research-1:4000`). The member runs classification on
a Mac mini with `MTC_LLM_URL` set. The fetch and test scripts are written and checked here on
synthetic data first, as for C11 and C12 (`tests/test_llm8k.py`).

- **Load:** roughly 2-3 years of EX-99.1 from eligible small companies, after the pre-filter.
- **Estimate:** a few tens of thousands of documents. At 1-3 s each, that is one to two days
  on one mini.

**Run order** (data stays outside git; `D` is the data folder):

1. `python scripts/llm8k_classify.py probe`: the model that answers for `default`.
2. Fill in section 8 from the probe and the model's documentation, and
   `python scripts/llm8k_classify.py windows --cutoff C` for the window. Commit and push.
3. `python scripts/llm8k_fetch.py --companies D/tickers_exchange.json --out D/llm8k --start S`,
   with S = the contaminated year's start from step 2.
4. `python scripts/llm8k_gates.py g0-sample --docs D/llm8k/docs.jsonl --cutoff C --out D/llm8k/g0-sheet.csv`.
   The member fills in `member_label` before looking at any model label.
5. `python scripts/llm8k_classify.py run --docs D/llm8k/docs.jsonl --cutoff C --model-name NAME --out D/llm8k/labels.jsonl`.
   Re-run until nothing fails.
6. `python scripts/llm8k_gates.py g0-score --sheet D/llm8k/g0-sheet.csv --labels D/llm8k/labels.jsonl --out D/llm8k/g0.json`.
7. `python scripts/llm8k_test.py --docs ... --labels ... --raw D/llm8k/raw --cutoff C --g0 D/llm8k/g0.json --out reports/backtest/c13-llm-8k.json`,
   then the same with `--cost-mult 2 --out reports/backtest/c13-llm-8k-cost2x.json`. The script
   refuses without a passed G0, and stops at G1 before computing any return.

**Clarified before any data (2026-12-16, with the scripts):**
- G1's eligibility sentence now matches section 4: eligibility is checked at the entry close.
  The earlier wording ("up to the day before entry") contradicted section 4.
- Implementation details, none of which use prices or labels:
  - Masking also covers each name without its legal suffix or state tag ("ACME BIO" for
    "ACME BIO INC /DE/").
  - A company with several share classes uses SEC's first listed ticker.
