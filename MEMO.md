# Memo: small-cap event strategies for a $20,000 member allocation

To: Matthiessen founders. From: member strategies repo (`main`).
Status: research and paper setup only. Nothing here is live or proposed for live yet.

## Thesis

Our edge is size. A $20,000 book can take $500 positions in stocks that trade $100k to $5M a
day and still be at or under 2% of daily volume. A fund cannot: the same names absorb only a few
thousand dollars a day each without moving the price, so a strategy worth running for us is
worth nothing to them. Within that space we look for **event-driven mispricings that come with a
public timestamp** (earnings, offerings, balance sheets), so tests can be point in time and the
firm's EDGAR pipeline already supplies the data.

SLS (SELLAS Life Sciences) is the reason for the biotech interest, and a reason for caution: one
profitable trade is an anecdote. No rule here was fitted to it. It sits inside C1's and C4's
universes like any other name.

## Why larger firms leave this alone

- **Capacity:** at 2% of ADV, a $500k-ADV stock takes $10k a day. A strategy over 40 such names
  holds a few hundred thousand dollars at most. That rounds to zero for a fund with fixed research,
  compliance and data costs per strategy.
- **Costs scale against them:** spread plus square-root impact grows with order size. Our orders
  sit at the bottom of the curve.
- **Mandate limits:** many funds cannot hold stocks under $5, under a market-cap floor, or
  without a borrow, which is most of this universe.
- **This is also why the edge may be small or absent:** the same friction that keeps them out
  eats our returns. Every result below is after a deliberately pessimistic cost model.

## Results (REPORT.md has the full tables)

Four candidates were fixed before testing and run once each, 2016-2026, through the firm's own
engine with a pessimistic cost model (size-tiered spreads, 2%-of-ADV cap, borrow fees, halts).
In-sample 2016-2020, out-of-sample 2021-2026.

| | idea | OOS P&L vs benchmark | OOS Sharpe vs benchmark | deflated Sharpe | verdict |
|---|---|---|---|---|---|
| C2 | post-earnings drift in micro-caps ($100k-$1M a day) | +$6,489 vs IWC | 0.31 | 0.65 | fails narrowly; **paper for evidence only** |
| C1 | biotechs priced below net cash | +$5,114 vs XBI | 0.10 | 0.33 | fails; five names are 64% of P&L |
| C3 | short after a registered offering | +$4,662 (absolute) | 0.33 | 0.08 | fails; borrow fees eat the edge |
| C4 | buy no-news micro-cap crashes | -$24,952 vs IWC | -1.05 | 0.00 | fails; crashes keep falling |

**No candidate passed the bar we set in advance.** C2 is the best: +$40,052 over 11 years on
$20,000 after costs (13.4%/yr out of sample, Sharpe 0.64 before subtracting the micro-cap
index), spread over 673 names. But most of that is micro-cap market exposure; its edge over IWC
is 5.5%/yr out of sample with a t-stat of 0.9, and it was negative in 2025 and 2026. It goes to
paper to measure execution costs, not because it earned promotion (DECISIONS.md D-011).

**Paper size: $250 a name (D-016).** At $500 a name C2 would hit the $2,000 paper stop in 29-39%
of 60-session stretches of its own backtest, so the test would often end on ordinary swings. At
$250 that falls to about 5%, and costs per dollar measure the same.

**Paper book: C2 + SPY (D-018).** At $250 a name C2 uses about half the $20,000, so the paper
book holds SPY with the rest. Backtest of the book after costs, out of sample: about 0.9 points
a year more than SPY on the same money, with a t-stat of 0.26 (2.1 points, t 0.88, over
2016-2026). That is not evidence of beating the S&P 500. The paper stop and tracking judge the C2 sleeve alone; SPY does not count.

**Capacity:** C2's median order is 0.13% of a stock's daily volume; the book could grow to about
$100,000 before the 90th-percentile order reaches 2% of volume. That is the capacity thesis
holding up, and its ceiling.


## Failure modes to watch

1. **Survivorship:** the test data holds only today's listings. Dead micro-caps and failed
   biotechs are missing, which flatters every long book here. A survivorship-free data set is a
   pre-live requirement.
2. **Costs:** spreads are modelled by liquidity tier, not measured. Micro-cap opening prints can
   be much worse than open plus half a spread. Paper trading checks this against real quotes
   (PAPER.md).
3. **Volume data:** Alpaca's free plan gives IEX-only volume, which would understate ADV, break
   the 2% cap and change which stocks qualify (REPORT.md). Full-market volume is required.
4. **Crowding and decay:** post-earnings drift is one of the best-known anomalies; it has shrunk
   in large caps since publication. The micro-cap band may decay the same way.
5. **Regime:** a handful of years can carry the whole result (see the by-year rows in the JSON
   files). One bad micro-cap year can take the book's drawdown past its limit.
6. **Operations:** the framework's `mtc paper` and `alpaca-run` do not pass signals to
   strategies (gap 8), so these strategies cannot run on the firm's own paper/live path today.
   The member paper runner here works around it; live needs a founder's change.
7. **Manipulation risk:** none by design (market orders sized at or under 2% of ADV, no
   layering, no orders meant to move a price), but thin names can still move on our order.
   The 2% cap is the control; it must hold on real volume data.

## What must be true before a live review

1. PAPER.md criteria met in full (60+ sessions, 30+ round trips, no stop rule, drift and fill
   checks inside their bands).
2. The result survives a survivorship-free data set.
3. Full-market volume feeds the caps.
4. Framework gaps 1, 5, 6 and 8 fixed or accepted in writing by a founder.
5. Compliance review (framework `docs/LEGAL-CHECKLIST.md`) and a start at a fraction of the
   allocation with a written loss limit.
