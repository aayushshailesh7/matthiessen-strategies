# Phase 1: how the framework works (notes for this repo)

Read from https://github.com/zachmb/matthiessen at commit `42ecab8` (2026-12-12). Quick start
(synth, backtest, paper, report, review) ran clean; 472/472 unit tests passed on Python 3.13.

## The firm's research so far (docs/EDGE.md)

- **Post-earnings drift (PEAD), small/mid caps, long-only, 150 x $533, short IWM at ~0.8 beta:**
  best house candidate, "ready for an Alpaca paper run". Sharpe 0.85 for 2014-26, 0.31 for
  2023-26; survivorship flatters it. Universe floor: price >= $5, 20-day dollar volume >= $1M.
- **Dead after costs (do not re-test):** PCA residual reversion, weekly/short-term reversal,
  earnings-announcement premium, the earnings-day reaction (EAR), insider cluster buys.
- **8-K item drifts:** short-side only, not used.
- Discipline: hypotheses are written down before running, every variant counts as a trial,
  deflated Sharpe at the total trial count must be >= 95% for promotion.

## How strategies plug in

- Subclass `mtc.strategy.Strategy`; `on_bar(bar, ctx)` returns `{symbol: target_shares}`.
  Cross-sectional strategies set `cross_sectional = True` and implement `on_bars(ts, bars, ctx)`.
  Optional `pre_open(ts, ctx)` runs at 09:25 ET; orders from it fill at that day's open.
- `ctx`: price history up to now, own positions/P&L, params, `ctx.signals(sym, kind, lookback)`
  (signals stamped at availability time; never anything after the current bar).
- Registered in a TOML config (stage, symbols, params, limits). A private config is passed with
  `mtc --config PATH`. Same `Engine` for backtest, paper and live; only feed and broker change.
- Simulated brokers: `simple` (next open + slippage) and `realistic` `SimBroker` (half spread +
  square-root impact + per-bar participation cap + partial fills + day-order expiry).

## What the gateway and risk engine enforce (per order, before any broker)

Kill switch (`state/KILL`, `state/KILL.<name>`); halted-for-the-day after the strategy's daily
loss limit; max order quantity (big moves are split); max position (counting in-flight orders);
a known price; price band (limit orders only); max gross dollars per strategy (increases only);
max orders per minute. After each bar: strategy daily loss -> halt for the day; firm daily loss
-> global kill file that stays until `mtc unkill`; a strategy that raises is killed alone.
Live needs `MTC_ALLOW_LIVE=1` and a live broker; positions are reconciled with the venue on start.

## Gaps found (founder-owned code; worked around here, not modified)

1. Strategies can only produce market orders (the gateway never sets a limit), so the price band
   never applies and every trade pays the spread.
2. No borrow model: the simulators short anything for free.
3. No halt model: an order sent before a multi-day halt fills at the reopen price.
4. The daily-loss halt is held in memory only; a crash and restart clears it.
5. No stale-data check: `alpaca-run` keeps polling; `pre_open` fires from the clock even if the
   previous day's bars never arrived.
6. No participation check at the gateway; only the simulator caps fills by volume.
7. `max_orders_per_min` (default 30) counts bar time in backtests, so daily cross-sectional
   strategies need it raised.
8. (found in Phase 4) `mtc paper` (cli.py `_run`) and `mtc alpaca-run` build the Engine without
   `signals=`, so any strategy that reads `ctx.signals` (the house PEAD book included) gets no
   signals and trades nothing in paper or live. Only `mtc signals-backtest` passes them. This
   repo's paper runner (`mtcx.paper`) passes them itself.

## Cluster and local AI

- **prod mini** (founders only): engine, ledgers, broker keys in `/opt/mtc/env` (mode 600),
  `MTC_ROLE=prod`, `MTC_ALLOW_LIVE=0`. launchd job `infra/com.matthiessen.daily.plist`
  (16:30 local, Mon-Fri) runs `infra/run-daily.sh`: record bars from Alpaca -> `mtc paper` ->
  live if enabled -> Discord report. Kill switch is a file.
- **research minis:** member logins, cluster coordinator (:8788) and workers (launchd KeepAlive,
  STOP file), model servers.
- **local AI:** mlx-lm (:8080+) or Ollama (:11434) per mini; LiteLLM router on
  `research-1:4000`, aliases `fast` / `default` / `coder` / `big`. Code reads `MTC_LLM_URL(S)` and
  `MTC_LLM_KEY`; temperature-0 answers cached on disk. Memory does not pool across minis, so the
  largest model is ~70B at 4-bit on a 64 GB mini. `infra/llm/machines.toml` is still an example.
- Tailscale ACL: members reach research :22/:4000/:8788 only; prod is founders-only.
