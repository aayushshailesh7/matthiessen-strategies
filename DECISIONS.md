# Decisions log

One entry per decision, newest last. Each says what was decided, why, and what would change it.

## D-001 (2026-12-12) Data sources: free route
- **Decision:** Alpaca (paper account) for daily bars and news; SEC EDGAR for filings and
  fundamentals; Yahoo's chart API only as a research cross-check, never for paper or live trading
  (per the framework's docs/DATA.md).
- **Why:** chosen by the member. No cost. Paid point-in-time data with delisted companies
  (Sharadar, Polygon, EODHD, Norgate) or CRSP was not bought; CRSP via a university WRDS licence
  may not permit commercial use and must be checked before anyone uses it here.
- **Known cost of this choice:** survivorship bias wherever delisted companies are missing;
  see the data notes in REPORT.md.

## D-002 (2026-12-12) Cloud research environment
- This repo's research ran in a cloud session whose network allows only SEC EDGAR, Alpaca's
  **paper** and market-data hosts, Yahoo's chart API and GitHub. Alpaca's live-trading host
  (`api.alpaca.markets`) is deliberately not allowed there.
- No key, account number or contact email is stored in this repo. Credentials come from the
  environment (see `.env.example`).

## D-003 (2026-12-12) Git workflow
- Work is pushed to branch `claude/strategies-v1`, not straight to `main`; a founder or the
  member merges it after review.

## D-004 (2026-12-12) Access check: Alpaca failed, push worked
- `git push` to this repo: **works**.
- Alpaca `GET /v2/account` and `GET /v2/stocks/bars`: **HTTP 401**. The proxy adds the saved
  secret key, but the key ID header (`APCA-API-KEY-ID`) is not attached, and the
  `ALPACA_API_KEY_ID` / `MTC_SEC_USER_AGENT` environment variables are not loaded in the running
  session (environment variables load when a session starts). Work stopped here as instructed.

## D-005 (2026-12-12) Access check, second try
- **SEC EDGAR: works** with a declared contact in the User-Agent (kept outside git, in
  `/home/user/.sec_user_agent` for this cloud session; `MTC_SEC_USER_AGENT` on the minis).
- **Alpaca: still HTTP 401** (`{"message": "unauthorized."}` on `GET /v2/account`; nginx 401 on
  `GET /v2/stocks/bars`) with the key ID sent in `APCA-API-KEY-ID` and the saved secret injected
  under `APCA-API-SECRET-KEY` on both hosts. The pair is being rejected by Alpaca. Stopped again.

## D-006 (2026-12-12) Research runs on Yahoo + SEC while Alpaca is fixed
- **Decision (member's call):** Phases 2 and 3 use Yahoo daily prices and SEC EDGAR; Alpaca is
  verified later for the Phase 4 paper smoke test and the volume check.
- **Yahoo is an unofficial source.** Its chart endpoint is public but undocumented, can change
  or block without notice, and its terms do not allow redistributing the data. Data stays on the
  machine that downloaded it (`data/` is gitignored) and is never used for paper or live trading
  (framework docs/DATA.md).
- **How it limits the backtests:**
  1. **Survivorship:** only companies listed today are available. Companies that failed,
     were delisted or were acquired are missing. This flatters long books in small caps and
     biotech the most, and removes the best short candidates. Results are upper bounds.
  2. **Adjusted prices:** total-return adjusted bars are used for returns; raw bars (as traded)
     for price and liquidity filters. Reverse splits make adjusted prices meaningless as levels.
  3. **Volume:** Yahoo reports consolidated volume, so participation caps are realistic in
     level, but there is no quote data: spreads are estimated, not measured.
  4. **No intraday data and no halts feed:** halts are inferred from missing or zero-volume
     days only.

## D-007 (2026-12-12) Phase 3 candidates and parameters fixed before testing
- Four candidates (C1-C4) and their parameters, execution model, periods and kill rules are
  written in research/SUMMARY.md before any data was loaded. They are not tuned afterwards.

## D-008 (2026-12-12) Alpaca free plan: IEX-only volume
- **Question (member's):** does Alpaca's free plan give full-market or IEX-only volume?
- **Answer: IEX-only.** Alpaca's documentation (repository `alpacahq/alpaca-docs`, last change
  2025-04-10, file `content/market-data/_index.md`): "The **Free plan** consists of data from IEX
  (Investors Exchange LLC)", real-time coverage "IEX" for Free vs "All US Stock Exchanges" for
  Unlimited ($99/mo), and only the SIP feeds "combined offer 100% market volume". The bars
  endpoint's `feed` parameter: "`sip` and `otc` are only available to those with a subscription.
  Default is `iex` for free plans". The framework says the same (`mtc/feeds/alpaca.py`: "sip
  (all exchanges) needs a paid data plan"). The same table lists a "15 minutes" historical delay
  for Free, which may mean delayed SIP history is allowed; that is unverified.
- **Not verified against the live API:** the key pair is still rejected (HTTP 401 on
  `/v2/account` and on `/v2/stocks/bars`). Alpaca's docs site was not reachable from this
  container, so the docs repo on GitHub was used. `make alpaca-check` (scripts/alpaca_check.py)
  settles it as soon as the keys work: it requests the same past window with `feed=iex` and
  `feed=sip` and prints each name's IEX share of volume.
- **Consequence:** the paper runner asks for `feed=sip` by default and refuses to trade if it
  does not get it (REPORT.md, "IEX-only volume"). Paying $99/mo for Unlimited is the member's
  decision; nothing was bought.

## D-009 (2026-12-12) Paper design: Alpaca bars, simulated fills, deterministic daily replay
- **Data:** Alpaca daily bars only. Framework docs/DATA.md: "Never run paper or live trading on
  [Yahoo]. Use Alpaca."
- **Fills:** simulated by FrictionBroker (same cost model as the backtests), not routed to
  Alpaca's paper account. Reasons: the framework's `alpaca-run` does not pass `signals=` to the
  Engine (gap 8), so signal strategies would trade nothing there, and changing the framework is
  a founder's call. Alpaca's paper fills are themselves simulated at the quote and are no better
  a test of micro-cap execution.
- **Replay:** each pass rebuilds the paper ledger from the paper start date, then swaps it in with
  one rename. A crash, stop or reboot cannot leave half-written state, open orders are never lost
  between runs, and re-running a day gives the same answer. The daily log keeps what each day
  reported, and the report flags any past day whose replayed result changed (vendor revisions).
- **Guard:** no trading unless the calendar symbol has the last complete session's bar, at least
  90% of recently active names have it too, and the signal file was rebuilt after that close.
  Partial-day data (a bar dated after the last complete session) is also refused.
- Success criteria were written first, in PAPER.md.

## D-010 (2026-12-12) Deployment layout
- Own checkout (suggested `/opt/mtc-strategies`), own venv with Python 3.12 and the framework
  pinned to commit 42ecab8 (`requirements.lock`), so the prod box's `/opt/mtc` checkout can move
  on without changing these results. The framework's runtime has no third-party dependencies.
- One launchd daemon (`com.matthiessen.strategies`, RunAtLoad + KeepAlive) runs `mtcx.daemon`,
  which does one pass per session at `MTCX_RUN_AT` (17:15 Central) and catches up after downtime.
  Logs rotate in Python (10 MB x 10). Secrets only in `.env` (gitignored, mode 600).
- Nothing in this repo reads `MTC_ALLOW_LIVE`, builds a live broker or runs the engine in live
  mode; a unit test (tests/test_daemon.py) fails if that changes.

## D-011 (2026-12-12) Ranking and what goes to paper (decided after seeing results)
- **All four candidates fail the pre-registered kill rule** (REPORT.md). Ranking by
  out-of-sample evidence after costs: C2 > C1 > C3 > C4. C1, C3 and C4 are dropped.
- **Rule reading:** "OOS Sharpe" in the kill rule is read on excess P&L (the same basis as its
  first clause and the deflated Sharpe). On that reading C2 fails (0.31 < 0.5, deflated Sharpe
  0.65 < 0.95). On absolute P&L it would pass (0.64). The reading was fixed by consistency, not by
  which answer it gives, and it is the stricter one.
- **C2 goes to paper anyway, as an evidence-gathering run, labelled as such.** This is a
  decision made after seeing results, so it carries no weight as evidence. Reasons: C2 is the only
  candidate whose result is spread over many names (673 names; $30k of $40k without the best 5),
  its biggest unknown is execution cost in micro-caps, which only paper and real quotes can
  measure, and the paper pipeline needs one real strategy to prove it works. One strategy, not
  two: C1 fails on every measure.
- **What C2 would need before any live review:** pass PAPER.md in full, **and** pass the same
  kill rule (excess basis) on a survivorship-free data set (delisted names included) in a new
  pre-registered test. A good paper period alone is not enough.

## D-012 (2026-12-12) Result checks
- P&L by symbol (`scripts/attribution.py`) to make sure no result is a data error: C1 is 64%
  five names (SPRB alone 32%, a +1,378% day in October 2025); C4's winners include a Yahoo
  reverse-split error (MI, +9,543% in a day), which flatters a strategy that loses anyway.
  C2's best name is 7% of its P&L.
- The C3 borrow stress (75%/yr) was the pre-registered stress, not a new trial.
- C1, C2 and C4 were run a second time with identical configurations only to save the ledgers
  for the attribution; the numbers matched.

## D-013 (2026-12-12) Alpaca still rejected with the third key ID; what was and was not done
- With key ID `PKII...` (the third; file `/home/user/.alpaca_key_id`, mode 600, outside git) and
  the secret injected by the session proxy under `APCA-API-SECRET-KEY` on both hosts:
  `GET https://paper-api.alpaca.markets/v2/account` -> HTTP 401 `{"message": "unauthorized."}`;
  `GET https://data.alpaca.markets/v2/stocks/bars?symbols=SPY&timeframe=1Day&feed=iex` -> HTTP 401
  (nginx). Retried at 02:50, 03:00 and 03:26 UTC. The fresh-install `make alpaca-check` gives the
  same 401.
- Likely causes, in order: the saved secret is not the one paired with this key ID (the
  network secret was saved before the third key ID arrived, or from a different regeneration);
  or the pair belongs to a live account (live keys are refused on the paper host).
- **Not done, because of this:** the live-data paper smoke test, and the measured IEX-vs-SIP
  volume comparison. Done instead: the volume answer from Alpaca's documentation (D-008), the
  paper runner tested end to end on research data (REPORT.md, "Paper dry run"), and
  `make alpaca-check`, which does both checks the moment a working pair is in `.env`.

## D-014 (2026-12-12) The paper drawdown stop is too tight for C2 at full size: open decision
- PAPER.md stop rule 1 is the smaller of 1.5x the backtest's out-of-sample drawdown ($9,161) and
  10% of the allocation ($2,000), so $2,000. The C2 dry run on research data (2 November to
  11 December 2026) fell $2,427 in 30 sessions and would have triggered it. That is not bad luck:
  the backtest's own daily P&L sd is $265 and its out-of-sample drawdown $6,107, so a $2,000 stop
  is likely to be hit inside 60 sessions even if C2 behaves exactly as backtested.
- **The rule is kept as written** (it was set before any paper day, and loosening it after seeing
  a drawdown is the mistake it exists to prevent). Before the first paper session, the member
  and a founder should choose one, in writing:
  (a) keep $2,000 and halve C2's size ($250 a name, 40 names, about $10,000 gross), or
  (b) keep the size and set the paper stop at 1.5x the backtest drawdown ($9,161), accepting a
  drawdown of up to 46% of the allocation in paper, or
  (c) do not paper-trade C2 at all, since it failed the pre-registered bar (D-011).
  The recommendation is (a): it keeps the firm's loss tolerance and still measures costs.

## D-015 (2026-12-12) From-scratch deployment test
- Followed DEPLOY.md from an empty directory in this container (Linux). Everything that can run
  off a Mac passed; the only failure is Alpaca's 401, and the runner handled it as designed (no
  trading, `STALE`, alert, unhealthy status). Record and untestable steps: DEPLOY.md appendix.

## D-016 (2026-12-12) C2 paper size: $250 a name (member's decision, settles D-014)
- **Decision:** C2 paper-trades at $250 a name (40 names, about $10,000 gross), and the $2,000
  paper stop stays as written.
- **Evidence:** in every 60-session window of C2's backtest, at $500 a name the drawdown passed
  $2,000 in 28.7% of windows (2016-2026) and 38.5% (2021-2026); at $250, 5.0% in both. The
  paper test would often have stopped on ordinary swings that say nothing about the strategy.
- **What it gives up:** dollar P&L halves; slightly smaller orders mean slightly less impact, so
  measured costs will be a little better than at $500. Spread costs depend on each stock's
  liquidity tier, not order size, so cost per dollar traded is comparable.
- **Baseline:** the paper report compares against a backtest of the same strategy at $250
  (`reports/backtest/c2-micro-pead-250.json`, same data and code). This is a sizing baseline,
  not a new trial: no parameter that selects trades changed.
  Result at $250: +$20,305 over 2016-2026 (half of $500's $40,052), out-of-sample excess vs IWC
  +$3,888 with Sharpe 0.37, deflated Sharpe 0.68 (still under the pre-registered bar),
  out-of-sample drawdown $2,944, the same 68 bps of half spread per dollar traded.
- If C2 ever goes to a live review, the live size should be the one paper-tested ($250), or a
  new paper period is needed at the new size.


## D-017 (2026-12-12) C2 vs holding the S&P 500: analysis only, nothing changed
- **Question (member):** can C2 beat the S&P 500? Measured with `scripts/vs_spy.py` on the
  same backtest ledgers. No parameter was searched; the only choices (idle cash in SPY,
  yearly reset to $20,000, 1 bp per SPY dollar traded) were fixed before running it.
- **Result:** C2 alone at $250 returns 7.0%/yr out of sample against SPY's 12.8%, because half
  the book sits in cash. With the idle half in SPY the book returns 14.2%/yr, but the gap
  over SPY has a Newey-West t of 0.38 (0.97 over 2016-2026). That is not distinguishable from
  zero, and survivorship bias inflates the long micro-cap half.
- **Not done:** tuning C2's signal to beat SPY. 2021-2026 has already been seen, so any
  variant chosen now would be fitted to it. A new variant has to be written down first and
  judged on data that arrives after that (the paper run).
- **Founder question, open:** may a strategy hold SPY (or T-bills) with the part of its
  allocation it does not use? Under the 50/50 split that pays out beta the firm can hold
  itself, so the paper config is unchanged (C2 alone, $250 a name).

## D-018 (2026-12-12) Paper book: C2 + SPY with the unused cash (member's decision)
- **Decision:** paper-trade `c2-pead-spy` instead of C2 alone: C2 exactly as in D-016 ($250 a
  name), plus SPY with whatever part of the $20,000 C2 is not using
  (`mtcx/strategies/pead_core.py`; floor((20,000 - C2's book) / SPY price) shares, re-sized at
  the close when more than 5% off). C2 alone moves to stage `backtest` in `config/paper.toml`.
- **Evidence (D-017 and `reports/backtest/c2-pead-spy-250.json`):** the book beats SPY in the
  backtest by about 0.9 points a year out of sample (t 0.26) and 2.1 points over 2016-2026
  (t 0.88). That is not significant. The member accepted this: the aim is not to leave half
  the allocation in cash.
- **The test stays a test of C2.** The book's C2 sleeve matches C2 alone to the cent, so
  tracking, fills and the $2,000 drawdown stop (PAPER.md) are judged on the C2 sleeve against
  `c2-micro-pead-250.json`; the SPY sleeve is split out (`mtcx/sleeve.py`) and shown for
  information. Otherwise an ordinary market fall (SPY fell 19% in 2018, 34% in 2020, 25% in
  2022 and 19% in 2025) would end the paper run without saying anything about C2. This was settled before the
  first paper session (14 December 2026), so no criterion moved after a result.
- **Founder question, still open (from D-017):** the SPY sleeve pays index returns through the
  50/50 split. A founder must accept that, or ask for C2 alone, before any live review.
- 5 trials are now counted for C2-family deflated Sharpe (C1-C4 plus this book).

## D-019 (2026-12-13) Round 2: nothing beat the founder's PEAD book
- **Question (member):** build anything that beats the founder's PEAD book, including C2 built
  his way with a hedge. Three candidates were pre-registered and pushed before their runs
  (`research/06-round2-preregistration.md`): C5 opportunistic insider purchases, C6 earnings
  announcement premium, C7 C2's signal in his book shape hedged with IWC.
- **Result** (`research/07-round2-results.md`): all three are dead under the pre-registered
  rule (Sharpe -0.09, -0.69, -0.40) and each makes the founder's book worse when added to it.
  The replica of his book (Sharpe 0.82, drawdown 11.5%) matches his published run, so the
  comparison is like for like.
- **Not done:** no variant of C5-C7 is re-run with new settings. 28 trials are counted.
- **Recommendation:** support the founder's PEAD book as the firm's paper candidate. Keep the
  member's C2 + SPY paper run as a micro-cap cost measurement only. Next real improvement is
  better data (delisted companies included), which costs money: ask before buying.

## D-020 (2026-12-13) C8 turn of the month: dead, and the search stops here
- Pre-registered and pushed before its data was downloaded
  (`research/08-turn-of-month-preregistration.md`); run once. In 2006-2026, after the published
  samples, SPY's month-end days beat other days by 0.4 bps a day (t 0.12). Sharpe 0.21 against
  buy-and-hold SPY's 0.54. Dead under the pre-registered rule.
- 29 trials are now counted on this research data. Each further idea raises the bar for all of
  them and makes a lucky "winner" more likely, so the member and the record stop the search
  here. Next steps that could change the answer need new information, not new tries: better data
  (delisted companies, which costs money: ask first) or the paper runs' real fills.

## D-021 (2026-12-13) T1, the firm's PEAD book at 300 names: no improvement
- Pre-registered (`research/09-pead-300-preregistration.md`): R0 unchanged except 300 x $267.
  Run once. Sharpe 0.78 against R0's 0.82, drawdown 12.1% against 11.5%: fails the
  improvement rule. Out of sample it was better (0.90 against 0.82) and steadier since 2023,
  noted for the founder but not counted as a win. 30 trials counted.

## D-022 (2026-12-15) The member's idea list: closed-end fund discounts (C9, C10), both dead
- **Ruled out for now:**
  - Options/OPRA, Level 2/3 order books and earnings-call audio need paid data (ask first).
  - Crypto, DeFi, prediction markets and futures are outside "US stocks and ETFs".
- **Data hosts:** ClinicalTrials.gov, openFDA, USAspending and PubMed were blocked by the
  network policy. The member approved adding them (free) for the biotech ideas, which are not
  started.
- **Picked:** CEF discount reversion, because it fits the capacity thesis and its data is free:
  NAVs from Yahoo's `X<ticker>X` symbols (unofficial, research only, as D-003), and the universe
  from SEC N-CSR filers.
- **C9** (`research/10-...`), pre-registered before any data:
  - The signal is real: +9.1% a year over the average CEF before costs, t 6.47, out-of-sample
    t 5.28. It survives clipped returns and delayed trading.
  - But weekly rebuilding costs 14.3% a year, so the hedged Sharpe is -1.14. Dead.
  - The first run had a bug: costs were not in returns. It was caught by the doubled-cost
    stress test and fixed, with a regression test, before judging.
- **C10** (`research/11-...`), pre-registered after C9 as trial 32: the same signal traded
  slowly. Costs fell to 1.7% a year, but so did the edge, to 2.4% (t 1.93). Hedged Sharpe
  -0.25. Dead.
- **What would change the answer:**
  - Measured CEF spreads. The framework's tiers may overstate them for NAV-anchored funds; this
    needs Alpaca quotes, so working keys.
  - A NAV source the firm may use, for paper and live.
- 32 trials are now counted.

## D-023 (2026-12-15) Biotech idea: trial-registry diffing blocked, FDA 510(k) instead (C11)
- A trial-delay backtest needs what each ClinicalTrials.gov record said on past dates.
  - The official API serves only the current version.
  - The site's internal history pages refuse automated access; we do not scrape.
  - AACT (the official snapshot archive) needs an account, and has payment pages.
  - The member chose not to sign up for now.
- The member picked FDA 510(k) clearances instead: free, no account, history back decades. It is
  pre-registered as C11 before any data, trial 33. aact.ctti-clinicaltrials.org was added to the
  network allowlist (free), for later.
- **C11 result: dead.** Small device makers gain about 2% in the week of a clearance (company
  press releases), then do not drift; from day 30 the held stocks lagged their peers (t -1.05).
  33 trials are now counted. Of the free-data ideas on the member's list, the trial-registry
  diffing (needs AACT or months of forward snapshots) and federal contract awards (USAspending)
  remain untested.
- **C12 (federal contract awards, USAspending) result: dead.** 42 eligible events from 2010:
  held minus universe +4.0%/yr, t 0.61, negative out of sample; hedged Sharpe -0.24; DSR 0.00 at
  34 trials. Awards big enough to matter (10% of revenue) are rare for listed companies, and they
  did not drift once public. api.usaspending.gov was added to the network allowlist (free). 34
  trials are now counted.

## D-024 (2026-12-16) Local-AI article reviewed; C13 pre-registered (LLM-read 8-K press releases)
- The member shared an article on local AI for quant firms. What applies here:
  - Its "alpha factory" (agents generating thousands of strategies) works against the trial
    count. This repo's binding limits are costs and data, not ideas.
  - Its speed claims don't fit Mac minis or daily bars.
  - Its one useful point matches research/05: models are cheap readers of text that structured
    feeds lack.
- The member chose to test that point once, as **C13** (`research/14-...`, trial 35), using the
  existing classifier unchanged.
- **Gates before any return is seen:**
  - G0: the labels must agree with a hand-labelled sample.
  - G1: there must be at least 12 months and 100 events after the model's training cutoff.
  - If either fails, nothing is counted.
- The model and window are fixed in the file's addendum before classification. A pass is not
  expected, and the file says what is learned anyway.
- Also noted, not started: using the models to link old names, tickers and CIKs is the cheapest
  step toward survivorship-free data (MEMO failure mode 1), and it adds no trial.
