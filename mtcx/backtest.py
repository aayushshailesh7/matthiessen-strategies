"""Backtest one strategy through the framework's Engine with FrictionBroker, and report.

    python -m mtcx.backtest --config config/research.toml -s c1-below-cash \\
        --prices DATA/prices --signals DATA/mtcx_signals.pkl.gz --symbols-file DATA/biotech_symbols.txt \\
        --start 2016-01-01 --benchmark XBI --trials 4 --out reports/c1.json

The engine, gateway, risk checks and ledger are the framework's, unchanged. Only the broker
(FrictionBroker) and the signal store (MemorySignals) are ours.
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
import time
from bisect import bisect_left
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

from mtc import config as config_mod
from mtc.data import feed, read_symbol
from mtc.engine import Engine
from mtc.ledger import Ledger
from mtc.research.stats import deflated_sharpe

from .friction import BorrowModel, FrictionBroker
from .memstore import MemorySignals
from .sleeve import closes, symbol_pnl

OOS_START = date(2021, 1, 1)


def _stats(pnl: list[float], capital: float) -> dict:
    if len(pnl) < 2:
        return {"days": len(pnl)}
    sd = statistics.pstdev(pnl)
    mean = statistics.fmean(pnl)
    eq, peak, mdd = 0.0, 0.0, 0.0
    for x in pnl:
        eq += x
        peak = max(peak, eq)
        mdd = max(mdd, peak - eq)
    # Newey-West t of the mean daily P&L (lags = T^(1/4))
    T, L = len(pnl), int(len(pnl) ** 0.25)
    dev = [x - mean for x in pnl]
    var = sum(d * d for d in dev) / T
    for l in range(1, L + 1):
        w = 1 - l / (L + 1)
        var += 2 * w * sum(dev[t] * dev[t - l] for t in range(l, T)) / T
    nw_t = mean / math.sqrt(var / T) if var > 0 else 0.0
    return {"days": T, "pnl": eq, "daily_mean": mean, "daily_std": sd, "ann_return_on_capital": mean * 252 / capital,
            "ann_vol_on_capital": sd * math.sqrt(252) / capital,
            "sharpe": mean / sd * math.sqrt(252) if sd > 0 else 0.0, "nw_t": nw_t,
            "max_drawdown": mdd, "max_drawdown_pct_capital": mdd / capital}


def _bench_returns(prices: Path, symbol: str | None) -> dict[date, float]:
    if not symbol:
        return {}
    bars = list(read_symbol(prices / f"{symbol}.csv", symbol))
    return {b.ts.date(): b.close / a.close - 1 for a, b in zip(bars, bars[1:]) if a.close > 0}


def run(cfg_path, name, prices, signals, symbols, start, end, capital, benchmark, trials,
        borrow_fee=None, adv_participation=0.02, log=print, ledger_path=":memory:") -> dict:
    firm = config_mod.load(cfg_path)
    if name not in firm.strategies:
        sys.exit(f"unknown strategy {name!r}")
    borrow = BorrowModel() if borrow_fee is None else BorrowModel(fee_annual=borrow_fee)
    broker = FrictionBroker(firm, adv_participation=adv_participation, borrow=borrow)
    ledger = Ledger(str(ledger_path), mode="backtest")

    # Record gross exposure and participation, without touching the framework's classes.
    exposure: dict[str, float] = {}
    orig_snapshot = ledger.snapshot

    def snapshot(day, strategies):
        orig_snapshot(day, strategies)
        exposure[day.isoformat()] = ledger.gross_exposure(name)
    ledger.snapshot = snapshot

    participation: list[float] = []
    traded = defaultdict(float)
    orig_on_bar = broker.on_bar

    def on_bar(bar):
        dv = broker.dollar_adv(bar.symbol)
        fills = orig_on_bar(bar)
        for f in fills:
            notional = f.qty * f.price
            traded["notional"] += notional
            if dv:
                participation.append(notional / dv)
        return fills
    broker.on_bar = on_bar

    eng = Engine(firm, broker, ledger, mode="backtest", state_dir=Path(f"/tmp/mtcx-bt-{name}"),
                 only=[name], signals=signals)
    t0 = time.time()
    bars = feed(prices, symbols, start, end)
    n = eng.run(bars)
    log(f"{name}: {n} bars in {time.time() - t0:.0f}s")

    curve = ledger.equity_curve(name)
    days = [date.fromisoformat(d) for d, _ in curve]
    eq = [e for _, e in curve]
    pnl = [b - a for a, b in zip([0.0] + eq[:-1], eq)]
    bench = _bench_returns(prices, benchmark)
    exp_list = [exposure.get(d.isoformat(), 0.0) for d in days]
    prev_exp = [0.0] + exp_list[:-1]
    bench_pnl = [pe * bench.get(d, 0.0) for d, pe in zip(days, prev_exp)]
    excess = [a - b for a, b in zip(pnl, bench_pnl)]

    def split(series):
        is_ = [x for d, x in zip(days, series) if d < OOS_START]
        oos = [x for d, x in zip(days, series) if d >= OOS_START]
        return is_, oos

    fills = ledger.fills(name)
    years = max(len(days) / 252, 1e-9)
    avg_exp = statistics.fmean(exp_list) if exp_list else 0.0
    opened = sum(1 for f in fills if (f[3] == "buy") == (eng.strats[name].__dict__.get("side", 1) > 0))
    pnl_is, pnl_oos = split(pnl)
    ex_is, ex_oos = split(excess)
    try:
        dsr = deflated_sharpe(excess if benchmark else pnl, max(trials, 1))
    except Exception as e:                                  # too short, zero variance
        dsr = None
        log(f"deflated Sharpe not computed: {e}")
    part_sorted = sorted(participation)
    q = lambda p: part_sorted[min(len(part_sorted) - 1, int(p * len(part_sorted)))] if part_sorted else None
    p90 = q(0.9)
    cap_book = capital * (adv_participation / p90) if p90 else None
    st = broker.stats
    halts = sum(1 for e in ledger.events("halt") if e[1] == name)
    rejects = eng.gateway.rejections[name]
    return {
        "strategy": name, "config": str(cfg_path), "start": str(days[0]) if days else None,
        "end": str(days[-1]) if days else None, "capital": capital, "benchmark": benchmark,
        "trials_counted": trials,
        "absolute": {"full": _stats(pnl, capital), "in_sample": _stats(pnl_is, capital), "out_of_sample": _stats(pnl_oos, capital)},
        "vs_benchmark": ({"full": _stats(excess, capital), "in_sample": _stats(ex_is, capital), "out_of_sample": _stats(ex_oos, capital)}
                         if benchmark else None),
        "deflated_sharpe": dsr,
        "avg_gross_exposure": avg_exp,
        "turnover_per_year": traded["notional"] / 2 / avg_exp / years if avg_exp else None,
        "fills": len(fills), "entries_approx": opened,
        "fills_per_day": len(fills) / len(days) if days else None,
        "traded_notional": traded["notional"],
        "frictions": {"spread_cost": st.spread_cost,
                      "spread_cost_bps_of_traded": 1e4 * st.spread_cost / traded["notional"] if traded["notional"] else None, "borrow_fees": st.borrow_fees,
                      "fees_total": sum(f[6] for f in fills), "halt_cancels": st.halt_cancels,
                      "borrow_rejects": st.borrow_rejects, "capped_fills": st.capped_fills},
        "participation_of_adv": {"median": q(0.5), "p90": p90, "max": part_sorted[-1] if part_sorted else None},
        "capacity_book_at_2pct_adv_p90": cap_book,
        "risk_events": {"loss_halts": halts, "risk_rejections": rejects},
        "by_year": _by_year(days, pnl, excess, capital),
        "signal_sleeve": _signal_sleeve(firm.strategies[name].params, fills, prices, days, pnl, capital, split),
    }


def _signal_sleeve(params, fills, prices, days, pnl, capital, split):
    """For a strategy that parks unused cash in an index (core_symbol): the signal's P&L with the
    index sleeve taken out, so it can be compared with the signal run on its own."""
    core = params.get("core_symbol")
    if not core:
        return None
    core = str(core).upper()
    iso = [d.isoformat() for d in days]
    core_cum = symbol_pnl(fills, core, closes(prices, core), iso)
    core_pnl = [b - a for a, b in zip([0.0] + core_cum[:-1], core_cum)]
    sig = [a - b for a, b in zip(pnl, core_pnl)]
    s_is, s_oos = split(sig)
    c_is, c_oos = split(core_pnl)
    return {"core_symbol": core,
            "signal": {"full": _stats(sig, capital), "in_sample": _stats(s_is, capital), "out_of_sample": _stats(s_oos, capital)},
            "core": {"full": _stats(core_pnl, capital), "in_sample": _stats(c_is, capital), "out_of_sample": _stats(c_oos, capital)},
            "core_fills": sum(1 for f in fills if f[2] == core),
            "signal_fills": sum(1 for f in fills if f[2] != core)}


def _by_year(days, pnl, excess, capital):
    out = defaultdict(lambda: [0.0, 0.0])
    for d, p, e in zip(days, pnl, excess):
        out[d.year][0] += p
        out[d.year][1] += e
    return {y: {"return_on_capital": v[0] / capital, "excess_on_capital": v[1] / capital} for y, v in sorted(out.items())}


def strategy_symbols(cfg_path, name) -> set[str]:
    """Symbols a strategy trades by name in its params (core or hedge ETF), so the feed has them."""
    params = config_mod.load(cfg_path).strategies[name].params
    return {str(params[k]).upper() for k in ("core_symbol", "hedge_symbol")
            if params.get(k) and str(params[k]).lower() != "none"}


def main(argv=None):
    p = argparse.ArgumentParser(prog="mtcx.backtest")
    p.add_argument("--config", required=True)
    p.add_argument("-s", "--strategy", required=True)
    p.add_argument("--prices", required=True, type=Path)
    p.add_argument("--signals", required=True, type=Path)
    p.add_argument("--symbols-file", type=Path, help="restrict the feed to these symbols (plus the benchmark)")
    p.add_argument("--signal-symbols", help="restrict the feed to symbols that have this signal kind")
    p.add_argument("--start", default="2016-01-01")
    p.add_argument("--end")
    p.add_argument("--capital", type=float, default=20_000)
    p.add_argument("--benchmark")
    p.add_argument("--trials", type=int, default=1)
    p.add_argument("--borrow-fee", type=float)
    p.add_argument("--out", type=Path)
    p.add_argument("--ledger", default=":memory:", help="keep the ledger in this SQLite file (mtc report --db reads it)")
    a = p.parse_args(argv)
    sig = MemorySignals.load(a.signals)
    have = {x.stem for x in a.prices.glob("*.csv")}
    syms = set()
    if a.symbols_file:
        syms |= {s.strip().upper() for s in a.symbols_file.read_text().split() if s.strip()}
    if a.signal_symbols:
        syms |= sig.symbols(a.signal_symbols)
    syms |= strategy_symbols(a.config, a.strategy)
    syms = sorted(s for s in syms if s in have)
    res = run(a.config, a.strategy, a.prices, sig, syms, datetime.fromisoformat(a.start),
              datetime.fromisoformat(a.end) if a.end else None, a.capital, a.benchmark, a.trials,
              borrow_fee=a.borrow_fee, log=lambda m: print(m, flush=True), ledger_path=a.ledger)
    res["symbols_fed"] = len(syms)
    text = json.dumps(res, indent=2, default=str)
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(text)
    print(text)


if __name__ == "__main__":
    main()
