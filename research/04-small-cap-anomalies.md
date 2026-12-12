# Small-cap and low-capacity anomalies: do they survive costs?

For each: the claim, the evidence, what costs and capacity do to it, and whether it is worth
testing here. "Firm log" refers to the founders' research log in the public repo
(`docs/EDGE.md`), which already tested several of these on 2014 to 2026 data.

## Summary table

| Anomaly | Evidence (gross) | After costs, small caps | Needs shorting? | Verdict for us |
|---|---|---|---|---|
| Post-earnings drift (PEAD) | Strong historically; weaker now; survives mainly in small/illiquid names | Firm log: +3%/yr long minus benchmark, Sharpe ~0.7, in the $1M+ ADV universe | No (long-only works) | **Test below the house universe** (micro-caps) |
| Biotech catalysts (run-up, post-event drift) | Mostly practitioner lore; academic evidence thin; big binary jumps | Unknown; halts and gaps dominate | Often | **Test what free data allows**: below-cash biotechs after failures |
| Short-term reversal / overreaction | Strong gross, concentrated in illiquid stocks | Firm log: dead in liquid universe; literature: not profitable after costs | No (long leg) | **Test once in micro-caps**, expect failure |
| Low-float / attention momentum | Attention spikes predict short-term rise then reversal | Very high costs, squeeze risk; the reversal side needs hard-to-borrow shorts | Mostly | Not testable without float and borrow data; skip |
| Dilution / offerings | Robust long-run underperformance after equity issues, worse in small caps | Gross short edge; borrow cost and availability likely eat it | Yes | **Test short with borrow scenarios**; use as a filter if it fails |
| Net-net / below-cash stocks | Graham net-nets strong historically, tiny capacity | Low turnover, so costs are small | No | **Test (biotech version)** |

## 1. Post-earnings-announcement drift (PEAD)

- **Evidence:** Ball and Brown (1968); Bernard and Thomas (1989, 1990): prices underreact to
  earnings surprises; long top minus short bottom decile earned ~4% over 60 days in 1974-86,
  more in small firms. https://doi.org/10.2307/2491062
- **Decay:** Chordia, Goyal, Sadka, Sadka and Shivakumar (2009), *FAJ* 65(4): the drift lives in
  illiquid stocks and costs eat most of it.
  https://scholar.google.com/scholar?q=Chordia+Goyal+Sadka+Shivakumar+Liquidity+and+the+post-earnings-announcement+drift
  Martineau (2022), "Rest in Peace Post-Earnings Announcement Drift", *Critical Finance Review*:
  gone in large caps, what remains is in microcaps.
  https://scholar.google.com/scholar?q=Martineau+Rest+in+peace+post-earnings+announcement+drift
- **Firm log:** long-only, 150 names, IWM hedge: Sharpe 0.85 for 2014-26, 0.31 for 2023-26, in
  the price >= $5, ADV >= $1M universe. "Not bigger in smaller stocks once their wider spreads are
  paid" (ranks 500-3000).
- **Our angle:** the house universe stops at $1M ADV and $5. Below that (micro-caps at $1-5 and
  $100k-$1M a day) is where Martineau says the drift remains and where a $1B fund cannot go. The
  question is whether it survives 50-150 bp spreads. Worth one pre-registered test.

## 2. Biotech catalyst effects

- **What happens:** small biotechs carry binary events (trial readouts, FDA decisions on PDUFA
  dates). Prices often gap 50-80% on failures and 30-300% on successes.
- **Evidence:** Rothenstein, Tomlinson, Tannock and Detsky (2011), *Journal of the National
  Cancer Institute* 103(20), on oncology drug announcements: large reactions, and signs of price
  moves before public announcements. https://doi.org/10.1093/jnci/djr338
  Sharma and Lacey (2004), *Journal of Product Innovation Management* 21(5): negative FDA and
  trial news moves prices more than positive news.
  https://doi.org/10.1111/j.0737-6782.2004.00098.x
  The widely repeated "run-up into PDUFA, sell the news" pattern is practitioner lore; we found
  no strong peer-reviewed evidence that it survives costs.
- **Data problem:** historical PDUFA and readout calendars are sold by vendors
  (BioPharmCatalyst, etc.); free point-in-time versions don't exist. Press releases on 8-Ks
  (EDGAR) are free and timestamped, which is where a local LLM could classify outcomes.
- **Testable with free data now:** what happens *after* a failure. A failed lead program often
  leaves a company trading below the cash on its balance sheet. Mechanism: specialist holders
  must sell (mandates, tax losses, attention moves on), while the cash is eventually returned by
  liquidation, a reverse merger, a buyout or activist pressure. Low turnover and too small for
  institutions.
- **SLS (SELLAS) as a case study:** a single small-cap biotech whose price was driven by
  anticipation of one Phase 3 readout (REGAL, galinpepimut-S in AML) and by heavy retail
  attention, with share issuance along the way. One profitable trade in one name is not evidence
  of an edge: it is one draw from a distribution with fat tails. The useful lessons are the
  ingredients: binary event dates, retail attention, dilution risk, and halts. We do not fit
  anything to SLS.

## 3. Overreaction and short-term reversal

- **Evidence:** De Bondt and Thaler (1985), *JF* 40(3), long-horizon losers beat winners.
  https://doi.org/10.1111/j.1540-6261.1985.tb05004.x Jegadeesh (1990) and Lehmann (1990):
  one-week/one-month reversal.
- **Costs:** Avramov, Chordia and Goyal (2006), "Liquidity and Autocorrelations in Individual
  Stock Returns", *JF* 61(5): reversal profits concentrate in high-turnover, illiquid stocks and
  do not survive trading costs. https://doi.org/10.1111/j.1540-6261.2006.01063.x
  Nagel (2012), "Evaporating Liquidity", *RFS* 25(7): reversal returns are pay for providing
  liquidity, and are largest when liquidity is scarce. https://doi.org/10.1093/rfs/hhs066
- **Firm log:** weekly reversal +9.4%/yr gross, negative net; PCA residual reversion net
  Sharpe -2.65. Dead in the liquid universe.
- **Our angle:** one test of extreme one-day drops (no SEC filing that day) in micro-caps,
  entered next open. We expect costs to kill it; the test documents that for this universe.

## 4. Low-float and attention-driven momentum

- **Evidence:** Barber and Odean (2008), "All That Glitters", *RFS* 21(2): retail investors buy
  attention-grabbing stocks. https://doi.org/10.1093/rfs/hhm079
  Da, Engelberg and Gao (2011), "In Search of Attention", *JF* 66(5): attention spikes predict
  higher prices for two weeks and a reversal within a year.
  https://doi.org/10.1111/j.1540-6261.2011.01679.x
  Gervais, Kaniel and Mingelgrin (2001), "The High-Volume Return Premium", *JF* 56(3): unusual
  volume predicts higher returns, strongest in small stocks.
  https://doi.org/10.1111/0022-1082.00349
- **Why we skip it now:** float data is not free point-in-time; the profitable side is often the
  short reversal (hard to borrow, squeeze risk, as in early 2021), and riding a low-float
  runner means trading against our own price impact, which our no-manipulation rule forbids us
  to rely on. Revisit with float and borrow data.

## 5. Dilution and offering effects

- **Evidence:** Loughran and Ritter (1995), "The New Issues Puzzle", *JF* 50(1): firms issuing
  equity underperform for years after. https://doi.org/10.1111/j.1540-6261.1995.tb05166.x
  Spiess and Affleck-Graves (1995), *JFE* 38(3), same for seasoned offerings.
  https://doi.org/10.1016/0304-405X(94)00820-K
  Hertzel, Lemmon, Linck and Rees (2002), *JF* 57(6): negative long-run returns after private
  placements (PIPEs). https://doi.org/10.1111/1540-6261.00507
  Brophy, Ouimet and Sialm (2009), *RFS* 22(2): hedge funds that fund small-cap PIPEs often short
  the stock. https://doi.org/10.1093/rfs/hhn015
  Gustafson and Iliev (2017), *JFE* 124(3): the 2008 rule letting small firms use shelf
  registrations made small-cap issuance cheaper and more frequent.
- **Costs:** this is a short-side effect. Micro-cap borrow is often unavailable or costs
  20-100%+ a year (D'Avolio 2002; Engelberg, Reed and Ringgenberg 2018, "Short-Selling Risk",
  *JF* 73(2), https://doi.org/10.1111/jofi.12601). A long-only firm can still use it as a
  **filter**: don't buy names that just raised money.
- **Testable:** 424B4/424B5 prospectus filings on EDGAR carry acceptance timestamps.

## 6. Net-nets and below-cash stocks

- **Evidence:** Graham's net current asset value rule. Oppenheimer (1986), "Ben Graham's Net
  Current Asset Values: A Performance Update", *FAJ* 42(6): large excess returns for NCAV stocks
  in 1970-83. https://doi.org/10.2469/faj.v42.n6.40
  Carlisle, *Deep Value* (Wiley, 2014). Capacity is tiny by construction; turnover is low.
- **Risks:** cash burn (biotechs spend cash every quarter), value-destroying management,
  dilution, delisting. Survivorship bias is severe because failures are missing from our data.
- **Testable:** EDGAR XBRL facts give cash, investments, liabilities and shares outstanding with
  filing dates. Our version: biotechs whose market value is below net cash.

## Other low-capacity effects considered and not tested

- **Turn-of-year / tax-loss reversal** in small-cap December losers (Roll 1983; Reinganum 1983):
  well known and weakened; one trade a year gives too few observations for a fast test.
- **Russell reconstitution:** big capacity, crowded; not a small-fund edge.
- **Reverse splits and exchange deficiency notices:** plausible negative drift, short-side only.
