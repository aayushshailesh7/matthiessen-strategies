# Where local LLMs add value, and where they don't

The firm runs open-weight models on its Mac minis behind a LiteLLM router (`fast`, `default`,
`coder`, `big`; at most ~70B parameters at 4-bit per 64 GB machine). They are free per request
and private. That makes them good for bulk text work.

## Where they add real value

1. **Turning filings and press releases into structured events.** Classify an 8-K exhibit or
   press release: trial readout (met / missed primary endpoint), FDA approval / complete response
   letter, offering priced (size, discount, warrants), reverse split, going-concern warning.
   These are reading-comprehension tasks with objective answers, which is what models do well,
   and they turn free EDGAR text into point-in-time event signals.
   - Evidence: Ke, Kelly and Xiu (2019), "Predicting Returns with Text Data", NBER w26186:
     text signals predict returns, more so in small stocks.
     https://www.nber.org/papers/w26186
   - Lopez-Lira and Tang (2023), "Can ChatGPT Forecast Stock Price Movements?": headline scores
     predict next-day returns, concentrated in small stocks and fading over time.
     https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4412788
   - Kim, Muhn and Nikolaev (2024), "Financial Statement Analysis with Large Language Models".
     https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4835311
2. **Extracting numbers the XBRL tags miss** (EPS from 8-K press releases before the 10-Q; the
   firm already does this with `mtc edgar-live`; offering terms from a 424B5).
3. **Entity matching:** linking delisted tickers, old company names and CIKs (a main obstacle
   to survivorship-free free data).
4. **Research assistance:** summarising papers, drafting hypotheses (with every one counted as a
   trial), reading code. Not evidence of anything.

## Where it is mostly hype

- **"The model predicts prices."** Asking a model whether a stock will go up is asking a
  pattern-matcher trained on the internet. Any measured skill must survive the same tests as
  any signal, and the alpha miner (`mtc alpha-mine`) shows how fast a model can generate trials:
  the deflated Sharpe bar rises with every formula it proposes.
- **Autonomous trading agents.** Strategy code here returns targets only and never sees keys;
  that rule should not bend for a model.
- **Bigger is not automatically better** for classification: a 7-8B model at temperature 0 with a
  strict JSON schema often matches a 70B on simple extraction, at many times the throughput.
  Measure on a hand-labelled sample before choosing.

## The lookahead trap specific to LLMs

A model trained in 2025 has read about what happened to companies in 2016-2024. If you ask it to
classify a 2019 press release, it may "know" the stock collapsed. A backtest of an LLM signal on
data before the model's training cutoff therefore leaks the future.

- Glasserman and Lin (2023), "Assessing Look-Ahead Bias in Stock Return Predictions Generated
  by GPT Sentiment Analysis": anonymising company names reduces the effect.
  https://arxiv.org/abs/2309.17322
- **Rules used in this repo:**
  1. Every LLM input carries the timestamp it became public (EDGAR acceptance time + latency).
     The backtest replays signals at that time only (framework: `ctx.signals`).
  2. Strip company names and tickers from the text before classification.
  3. Prefer objective extraction ("did the release say the primary endpoint was met?") over
     judgement ("is this good news?").
  4. Treat only events after the model's training cutoff as a clean test; label everything
     before it as contaminated.
  5. Store model, prompt version and answer with each signal (framework: `signals` store), and
     never change a prompt in place.

## What we built

Phase 3 includes an offline press-release classifier (`mtcx/llm_events.py`) that follows these
rules: names, tickers and product codes masked; signals stamped at the document's public time
plus a latency, documents newer than the decision time refused; a frozen, hashed prompt; model,
prompt version and a contamination flag stored with every signal. It uses the firm's
`mtc.llm.Client`, so it runs against the cluster's LiteLLM router. It is tested with a fake
transport only: this container cannot reach the cluster, and no press-release archive with
reliable public timestamps was available for free. The backtests in REPORT.md use only
rule-based EDGAR form types (424B4/424B5) and XBRL numbers. No LLM output enters any reported
result.
