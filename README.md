# matthiessen-strategies (private)

Member strategy research for Matthiessen Trading Company, built on the firm's framework
(`zachmb/matthiessen`, engine pinned to commit 42ecab8). **Paper only.** Nothing in this repo
places orders with a broker or can switch to live trading.

| Read | For |
|---|---|
| [MEMO.md](MEMO.md) | thesis, results, capacity, failure modes, what must be true before live review |
| [REPORT.md](REPORT.md) | backtest comparison of the four candidates after costs, data limits, IEX volume |
| [HYPOTHESES.md](HYPOTHESES.md) | every idea's pre-registration, with status |
| [TRIALS.md](TRIALS.md) | every run with its command and numbers, failures included |
| [PAPER.md](PAPER.md) | paper-trading success criteria (written before any paper result) |
| [DEPLOY.md](DEPLOY.md) | install on a Mac mini, run paper unattended, stop everything, pre-live checks |
| [DECISIONS.md](DECISIONS.md) | every decision, in order |
| [research/](research/) | notes with sources; [research/SUMMARY.md](research/SUMMARY.md) is the one-page summary and the pre-registered test plan |
| [notes/phase1-framework.md](notes/phase1-framework.md) | how strategies plug into the framework; framework gaps found |

## Layout

- `mtcx/strategies/` strategies (normal engine strategies: they return target positions only)
  - `event_hold.py` `EventHold`: enter on a timestamped event, hold N sessions (C3, C4)
  - `below_cash.py` `BelowCash`: monthly basket of biotechs priced below net cash (C1)
  - C2 uses the firm's own `strategies.pead:PEAD` with a micro-cap signal band
  - `pead_core.py` `PEADWithCore`: C2 unchanged, plus SPY with the cash C2 does not use (paper book)
- `mtcx/friction.py` `FrictionBroker`: size-tiered spreads, 2%-of-ADV and 10%-of-bar caps,
  partial fills, halts, short borrow and fees, on top of the framework's realistic simulator
- `mtcx/prep.py` point-in-time signals from prices and SEC EDGAR; `mtcx/memstore.py` signal store
- `mtcx/backtest.py` one candidate through the framework's Engine, with in/out-of-sample stats
- `mtcx/paper.py` daily paper pass with a stale-data guard; `mtcx/daemon.py` unattended runner;
  `mtcx/sleeve.py` splits the SPY sleeve out so C2 is judged on its own
- `mtcx/llm_events.py` offline, timestamped press-release classifier (not used in any result)
- `config/research.toml` the four candidates as pre-registered; `config/paper.toml` and
  `config/paper-runs.toml` what paper runs; `config/universe.txt` the ticker list
- `reports/backtest/*.json` full backtest output; `tests/` unit tests

## Commands

```bash
make setup && make test
```

```bash
make status
```

See DEPLOY.md for everything else. `data/`, `state/`, `logs/` and `.env` are gitignored.
