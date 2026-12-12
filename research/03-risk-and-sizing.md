# Risk management and position sizing

## Kelly and fractional Kelly

- The Kelly fraction maximises long-run growth: for a single bet with edge mu and variance
  sigma², bet f* = mu / sigma² of capital (Kelly 1956; Thorp 2006, "The Kelly Criterion in
  Blackjack, Sports Betting and the Stock Market",
  https://scholar.google.com/scholar?q=Thorp+Kelly+criterion+blackjack+sports+betting+stock+market).
- **Estimates of mu are noisy, and over-betting is far worse than under-betting.** At 2x Kelly
  the expected growth rate falls to zero; at 1/2 Kelly you keep about three quarters of the
  growth with half the volatility (MacLean, Thorp and Ziemba, eds., *The Kelly Capital Growth
  Investment Criterion*, World Scientific 2011).
- **Practice:** with a backtested Sharpe we only half-trust, use a quarter Kelly or less. For a
  strategy with true Sharpe 0.7 at 20% volatility, full Kelly leverage is
  0.7 / 0.20 = 3.5x; a quarter Kelly is under 1x. Since our Sharpe estimates have standard errors
  around 0.5, the honest answer is "unlevered, and small".

## Volatility targeting

- Scale exposure so expected volatility is constant (Carver, *Systematic Trading*, 2015).
- **Moreira and Muir (2017)**, "Volatility-Managed Portfolios", *Journal of Finance* 72(4):
  scaling factor exposure inversely to recent variance raised Sharpe ratios for many factors.
  https://doi.org/10.1111/jofi.12513
- **Harvey et al. (2018)**, "The Impact of Volatility Targeting", *Journal of Portfolio
  Management* 45(1): helps mainly for risk assets (equities, credit) by trimming left tails.
  https://scholar.google.com/scholar?q=Harvey+Hoyle+Korgaonkar+Rattray+Sargaison+Van+Hemert+impact+of+volatility+targeting
- For event books with many small positions, equal dollar weights with a cap per name is
  simpler and close to vol-weighting within a sector; volatility targeting matters more at the
  book level.

## Drawdown limits

- **Grossman and Zhou (1993)**, "Optimal Investment Strategies for Controlling Drawdowns",
  *Mathematical Finance* 3(3): to never lose more than a fraction of the peak, exposure must
  shrink as the drawdown grows. https://doi.org/10.1111/j.1467-9965.1993.tb00044.x
- Multi-manager firms enforce hard drawdown stops per team (see 01-idea-to-production.md).
- **Practice here:** each strategy has a daily loss limit (gateway) plus a pre-agreed
  **strategy-level stop at a max drawdown** decided before paper starts (Phase 4 criteria).

## Position sizing for illiquid names

The binding constraint for small caps is liquidity, not risk:

1. **Participation cap:** never plan to trade more than 1 to 5% of a stock's average daily
   volume (ADV) in a day. At 2% of a $200k ADV stock, one day's order is $4,000.
2. **Square-root impact:** cost ≈ spread/2 + Y × daily vol × sqrt(order / ADV), Y ≈ 0.5 to 1.
   A $4,000 order in that stock (2% of ADV, 5% daily vol) costs about 0.8 × 5% × 0.14 = 57 bps of
   impact on top of the spread.
3. **Exit liquidity:** size for the day you need to get out, when volume can be half of normal
   (after a failed trial, a delisting notice, a halt).
4. **Diversify across many names.** The fundamental law (Grinold 1989, "The Fundamental Law of
   Active Management", *Journal of Portfolio Management* 15(3)): information ratio ≈ skill ×
   sqrt(number of independent bets). With small edges per name, breadth is the only way to a
   usable Sharpe. The firm's own PEAD result showed this: 40 names failed, 150 worked.

## What this implies for a low-five-figure account

| Account | Names | $ per name | Max order as % of a $250k-ADV stock |
|---|---|---|---|
| $20,000 | 20 | $1,000 | 0.4% |
| $20,000 | 10 | $2,000 | 0.8% |
| $50,000 | 25 | $2,000 | 0.8% |

- At our size, 1 to 2% of ADV is reachable even in micro-caps with $100k to $500k a day of
  trading. That is the capacity edge: a $1B fund wanting a 1% position ($10M) in the same
  stock would need 40 to 100 days of the entire volume.
- **Pattern day trader rule:** a margin account under $25,000 is limited to 3 day trades in 5
  business days. All strategies here hold overnight on daily bars, so they avoid it.
- **Shorting** needs a margin account and borrowable stock; micro-cap borrow is scarce and
  expensive (D'Avolio 2002, "The Market for Borrowing Stock", *JFE* 66,
  https://doi.org/10.1016/S0304-405X(02)00206-4). A long-only firm should treat any profit that
  depends on shorting micro-caps as unproven.
