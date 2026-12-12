# How quant firms go from idea to production

Sources are public: books, papers, firm publications and interviews. Firms do not publish their
internal process, so treat statements about any one firm as what has been reported, not as
inside knowledge. Links were written in this session without being opened from it (the research
container could not browse); DOIs are stable, and the Google Scholar links are searches.

## The common pipeline

Every serious shop runs some version of:

```
hypothesis -> data -> backtest -> out-of-sample / paper -> small live -> scale (or kill)
```

What differs is how hard each gate is and how much capital rides on each step.

| Stage | What the good shops insist on | Typical failure it catches |
|---|---|---|
| Hypothesis | A written mechanism: who loses money to you and why they keep doing it | Patterns with no reason to persist |
| Data | Point-in-time data (as known on the day), delisted names, corporate actions, timestamps | Lookahead and survivorship |
| Backtest | Realistic costs and capacity, same code path as production | Edge that is really spread or impact |
| Out-of-sample / paper | Data and time the researcher never touched | Overfitting, bugs in live plumbing |
| Small live | Real fills, real borrow, real slippage at tiny size | Execution assumptions |
| Scale | Capacity measured from live fills | Impact growing with size |

## Renaissance Technologies

- **What is public:** Gregory Zuckerman, *The Man Who Solved the Market* (Portfolio, 2019);
  interviews with Jim Simons (e.g. Numberphile, 2015; MIT talk 2010).
- **Process as reported:** many small, weak, short-horizon signals combined in one model rather
  than separate strategies; heavy investment in cleaning historical data; one shared codebase so
  every researcher's improvement helps the whole system; trading costs modelled as carefully as
  the signals.
- **Capacity:** Medallion has been kept small (reportedly around $10B) and pays out profits,
  because its signals do not scale. Capacity limits are a feature of the best edges, not a bug.
- **Lesson for us:** capacity-constrained edges exist and are profitable precisely because big
  money cannot use them. That is our thesis too, at a much smaller scale.

## Two Sigma

- **What is public:** firm articles and talks on the scientific method in investing, and their
  data-platform engineering. (Search: https://www.twosigma.com/articles/)
- **Process as reported:** research treated as experiments with pre-stated hypotheses; a large
  shared data platform with point-in-time versions; peer review of research before capital.
- **Lesson:** reproducibility (same data version, same code) matters as much as the idea. The
  framework's cluster already enforces this with data-version hashes (docs/CLUSTER.md).

## Jane Street

- **What is public:** the *Signals and Threads* podcast (https://signalsandthreads.com), tech
  blog (https://blog.janestreet.com), interviews about their OCaml stack and trading culture.
- **Business:** mainly market making and ETF/index arbitrage. Their edge is execution, pricing
  and risk systems across thousands of instruments, not slow signals.
- **Process as reported:** heavy emphasis on understanding why a trade makes money before sizing
  it up; incremental rollout; strong risk culture where anyone can question a position.
- **Lesson:** we cannot compete on execution or market making. Our trades must be ones where
  speed does not matter.

## Citadel and the multi-manager model (Millennium, Point72)

- **What is public:** press coverage (Bloomberg, FT, WSJ) of the "pod" model; Ken Griffin
  interviews.
- **Process as reported:** many independent teams, each with its own capital and a hard
  drawdown limit (single-digit percent losses lead to cut capital; larger ones to the team being
  closed), central risk that strips out unwanted factor exposure. Capital follows realized
  risk-adjusted performance.
- **Lesson:** this is close to what the firm already does: per-strategy limits, a firm loss
  limit, capital that grows only when live tracks paper. A hard, pre-agreed drawdown stop per
  strategy is cheap insurance.

## Systematic managers that publish (AQR, Man AHL, WorldQuant)

- **AQR** publishes most of its factor research. Frazzini, Israel and Moskowitz, "Trading
  Costs" (2018), measures real execution costs from a trillion dollars of AQR trades:
  https://scholar.google.com/scholar?q=Frazzini+Israel+Moskowitz+Trading+Costs
  Big firms trade liquid stocks cheaply; their costs rise steeply in small, illiquid names,
  which is why they avoid them.
- **WorldQuant**: Igor Tulchinsky et al., *Finding Alphas* (Wiley, 2015; 2nd ed. 2019): an
  "alpha factory" of many weak signals, each tested out of sample, combined.
- **Man AHL / Robert Carver**: *Systematic Trading* (Harriman House, 2015): volatility
  targeting, sizing from forecast strength, and keeping the number of fitted parameters small.

## Smaller and emerging funds

- Emerging managers usually run a track record on a small account (often the founders' own
  money) before raising capital. Databases of fund returns show **incubation and backfill
  bias**: only funds that did well report their early history (Fung and Hsieh, 2000,
  https://scholar.google.com/scholar?q=Fung+Hsieh+2000+performance+characteristics+of+hedge+funds+natural+biases).
  Our paper record is the same thing: it only counts if we keep every strategy's record,
  including the ones that fail.
- The step from paper to live is where small funds most often find their fills were optimistic.
  Alpaca's own docs say its paper fills ignore queue position and market impact; the framework's
  BROKERS.md says the same.

## What this means for Matthiessen

1. The framework already has the hard parts: one code path for backtest, paper and live; a
   gateway that strategies cannot bypass; promotion by founder review.
2. Gates we should keep strict: pre-registered hypotheses and trial counts (docs/EDGE.md);
   paper for 30+ trading days; live at "tuition" size first.
3. Our structural advantage is size, not speed or data. A few thousand dollars per name fits in
   stocks where a $1B fund's minimum position would be days of volume.
