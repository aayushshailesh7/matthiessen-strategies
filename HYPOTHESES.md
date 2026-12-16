# Hypotheses (pre-registrations)

Every idea here was written down, with its pass/fail rule, **before** its test was run, and
committed so the git history proves the order. Changing a rule after a result would make it a
new hypothesis. Full write-ups are in the linked files; results are in [TRIALS.md](TRIALS.md).

Firm bar (docs/EDGE.md, ladder rung 4): deflated Sharpe >= 0.95 after counting every trial,
positive after realistic costs, out-of-sample untouched until the final test.

| id | hypothesis (mechanism) | where it is pre-registered | judged on | status |
|---|---|---|---|---|
| C1 | Biotechs priced below net cash are mispriced: holders sell for reasons other than value | research/SUMMARY.md, config/research.toml | OOS 2021-2026, excess vs XBI | failed bar |
| C2 | Post-earnings drift is larger in micro-caps ($100k-$1M a day) that big funds cannot hold | research/SUMMARY.md, config/research.toml | OOS 2021-2026, excess vs IWC | failed bar narrowly; paper as cost experiment |
| C3 | Micro-caps fall after dilutive offerings (S-3/424B5): short them | research/SUMMARY.md, config/research.toml | OOS, absolute, borrow stress | failed (borrow) |
| C4 | Micro-cap crashes over-react and bounce | research/SUMMARY.md, config/research.toml | OOS, excess vs IWC | dead |
| C2+SPY | C2 at $250 a name with idle cash in SPY (portfolio construction, not a new signal) | DECISIONS.md D-017/D-018 | C2 sleeve vs C2 alone | paper book |
| R0 | The firm's PEAD book (`engine/config/pead.toml`), replicated as the comparator | research/06-round2-preregistration.md | | comparator |
| C5 | Opportunistic (not routine) insider purchases carry information (Cohen-Malloy-Pomorski 2012) | research/06-round2-preregistration.md | B1/B2 vs R0, 27 trials | dead |
| C6 | Earnings announcement premium: stocks rise into expected announcements | research/06-round2-preregistration.md | B1/B2 vs R0, 27 trials | dead (costs) |
| C7 | C2's micro-cap signal built like R0 (150 x $533, IWC hedge) | research/06-round2-preregistration.md (addendum) | B1/B2 vs R0, 28 trials | dead |
| C8 | Turn of the month in SPY (days -1..+3), T-bills otherwise | research/08-turn-of-month-preregistration.md | 2006-2026 (after the published samples), 29 trials | dead |
| T1 | R0 with 300 names x $267 (its cap is full on 75% of days) | research/09-pead-300-preregistration.md | improvement rule vs R0, 30 trials | no improvement |
| C9 | Closed-end fund discounts that widen past their own 1-year norm revert: retail sells, big funds can't absorb it | research/10-cef-discount-preregistration.md | W1-W3, 2010-2026 (OOS 2018-2026), 31 trials | dead (costs 14%/yr from weekly rebuilds); signal real, t 6.5 |
| C10 | C9's signal traded slowly: enter z <= -1.5, hold until z >= 0 or 6 months, monthly, no resizing (designed after C9's result) | research/11-cef-discount-slow-preregistration.md | W1-W3, 32 trials | dead (edge +2.4%/yr, t 1.93; most of it is in the first days) |
| C11 | Small device makers drift up after FDA 510(k) clearances (little coverage, slow news) | research/12-fda-510k-preregistration.md | W1-W3, 33 trials | dead (~2% move in the first week, then no drift) |
| C12 | Small companies drift up after federal contract awards worth >= 10% of revenue (USAspending, little coverage) | research/13-federal-contracts-preregistration.md | W1-W3, 34 trials | **dead**: held minus universe +4.0%/yr, t 0.61 (OOS negative); hedged Sharpe -0.24; DSR 0.00; 42 events |
| C13 | Small companies drift up after good news (trial success, FDA approval, licensing, guidance raise) that a local model reads from masked 8-K EX-99.1 press releases; XBRL carries none of it | research/14-llm-8k-events-preregistration.md | W1-W3 on the window after the model's training cutoff only, 35 trials; gates G0 (labels) and G1 (enough data) first | pre-registered; scripts checked on synthetic data only |

Trial count on this research data: **34** with C9-C12 (the founder's ~23 + this repo's), used in
every deflated Sharpe since round 2.

## Template for the next one (docs/EDGE.md, 7 points)

1. Hypothesis and mechanism: who is on the other side, and why they keep trading.
2. Expected size, with a source.
3. Data: sources, and how each value is point-in-time (public time + latency).
4. Exact rules: universe, entry, exit, size, hedge, costs.
5. In-sample / out-of-sample split; the out-of-sample is touched once.
6. Pass threshold, and what would kill it.
7. Trials counted so far, including this one.
