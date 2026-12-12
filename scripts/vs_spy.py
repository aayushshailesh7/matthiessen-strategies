"""Compare a backtest ledger against simply holding SPY, with no new parameters.

Three books on the same capital:
  strategy   the strategy alone; money it is not using earns nothing (as REPORT.md counts it)
  core       the strategy, with every dollar it is not using held in SPY (rebalanced each close,
             1 bp per dollar of SPY traded); no leverage: SPY is never shorted or bought on margin
  spy        all capital in SPY

The strategy's fills and daily P&L come from its backtest ledger unchanged. Positions are marked
at each day's close from the same price files the backtest read. Each book is reset to the
capital every 1 January (profits paid out, losses topped up), as an allocation with yearly
payouts would be, so the strategy stays the same size relative to its book. Nothing here is
fitted: the only choices are "idle cash in SPY", the yearly reset and the 1 bp SPY cost.

  python scripts/vs_spy.py --ledger /path/c2.db --strategy c2-micro-pead --prices DATA/prices
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sqlite3
from collections import defaultdict
from pathlib import Path

SPY_COST = 0.0001  # per dollar of SPY bought or sold


def closes(path: Path) -> dict[str, float]:
    with open(path) as f:
        return {r["ts"][:10]: float(r["close"]) for r in csv.DictReader(f)}


def nw_t(xs: list[float], lags: int = 5) -> float:
    n = len(xs)
    m = sum(xs) / n
    d = [x - m for x in xs]
    v = sum(x * x for x in d) / n
    for k in range(1, lags + 1):
        w = 1 - k / (lags + 1)
        v += 2 * w * sum(d[i] * d[i - k] for i in range(k, n)) / n
    return m / math.sqrt(v / n) if v > 0 else float("nan")


def stats(nav: list[float], days: list[str], a: str, b: str) -> dict:
    idx = [i for i, d in enumerate(days) if a <= d <= b]
    i0, i1 = idx[0], idx[-1]
    base = nav[i0 - 1] if i0 > 0 else nav[i0]
    yrs = (len(idx)) / 252
    rets = [nav[i] / nav[i - 1] - 1 for i in idx if i > 0]
    mu = sum(rets) / len(rets)
    sd = math.sqrt(sum((r - mu) ** 2 for r in rets) / (len(rets) - 1))
    peak, dd = base, 0.0
    for i in idx:
        peak = max(peak, nav[i])
        dd = max(dd, 1 - nav[i] / peak)
    return {"cagr": (nav[i1] / base) ** (1 / yrs) - 1, "vol": sd * math.sqrt(252),
            "sharpe0": mu / sd * math.sqrt(252) if sd else float("nan"), "max_dd": dd}


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--ledger", required=True)
    p.add_argument("--strategy", required=True)
    p.add_argument("--prices", required=True, type=Path)
    p.add_argument("--capital", type=float, default=20_000)
    p.add_argument("--oos", default="2021-01-01")
    p.add_argument("--out", type=Path)
    a = p.parse_args(argv)

    db = sqlite3.connect(a.ledger)
    pnl_cum = dict(db.execute("select day, equity from marks where strategy=? order by day", (a.strategy,)))
    fills = defaultdict(list)
    for sym, side, qty, ts in db.execute("select symbol, side, qty, ts from fills where strategy=?", (a.strategy,)):
        fills[ts[:10]].append((sym, qty if side == "buy" else -qty))

    spy = closes(a.prices / "SPY.csv")
    days = [d for d in sorted(pnl_cum) if d in spy]
    px: dict[str, dict[str, float]] = {}
    last: dict[str, float] = {}
    pos: dict[str, float] = defaultdict(float)
    gross = []
    for d in days:
        for sym, q in fills.get(d, ()):
            pos[sym] += q
        g = 0.0
        for sym, q in list(pos.items()):
            if abs(q) < 1e-9:
                del pos[sym]
                continue
            if sym not in px:
                px[sym] = closes(a.prices / f"{sym}.csv")
            c = px[sym].get(d, last.get(sym))
            if c is None:
                continue
            last[sym] = c
            g += abs(q) * c
        gross.append(g)

    cap = a.capital
    rets = {"strategy": [0.0], "core": [0.0], "spy": [0.0]}
    s_nav = c_nav = cap
    hold = max(cap - gross[0], 0.0)  # SPY dollars the core book holds into the next day
    for i in range(1, len(days)):
        if days[i][:4] != days[i - 1][:4]:  # yearly reset to the allocation
            s_nav = c_nav = cap
            hold = max(cap - gross[i - 1], 0.0)
        pnl = pnl_cum[days[i]] - pnl_cum[days[i - 1]]
        r = spy[days[i]] / spy[days[i - 1]] - 1
        rets["strategy"].append(pnl / s_nav)
        s_nav += pnl
        nav = c_nav + pnl + hold * r
        want = max(nav - gross[i], 0.0)
        nav -= SPY_COST * abs(want - hold * (1 + r))
        rets["core"].append(nav / c_nav - 1)
        rets["spy"].append(r)
        c_nav, hold = nav, want
    books = {}
    for k, rs in rets.items():
        nav, v = [], cap
        for x in rs:
            v *= 1 + x
            nav.append(v)
        books[k] = nav
    strat, core, spy_nav = books["strategy"], books["core"], books["spy"]

    end = days[-1]
    periods = {"full": (days[0], end), "in_sample": (days[0], "2020-12-31"), "out_of_sample": (a.oos, end)}
    out = {"strategy": a.strategy, "ledger": Path(a.ledger).name, "start": days[0], "end": end, "capital": cap,
           "avg_gross": sum(gross) / len(gross), "periods": {}, "by_year": {}}
    for name, (s, e) in periods.items():
        out["periods"][name] = {k: stats(v, days, s, e) for k, v in books.items()}
        idx = [i for i, d in enumerate(days) if s <= d <= e and i > 0]
        diff = [core[i] / core[i - 1] - spy_nav[i] / spy_nav[i - 1] for i in idx]
        out["periods"][name]["core_minus_spy_nw_t"] = nw_t(diff)
    for y in sorted({d[:4] for d in days}):
        ys = [i for i, d in enumerate(days) if d[:4] == y]
        b = ys[0] - 1 if ys[0] > 0 else ys[0]
        out["by_year"][y] = {k: v[ys[-1]] / v[b] - 1 for k, v in books.items()}

    print(f"{a.strategy}  {days[0]} to {end}  avg gross ${out['avg_gross']:,.0f} of ${cap:,.0f}")
    for name, per in out["periods"].items():
        print(f"\n{name}:  core minus SPY, Newey-West t = {per['core_minus_spy_nw_t']:.2f}")
        for k in books:
            s = per[k]
            print(f"  {k:9} CAGR {s['cagr']:6.1%}  vol {s['vol']:5.1%}  Sharpe(rf=0) {s['sharpe0']:4.2f}  max DD {s['max_dd']:5.1%}")
    print(f"\n{'year':6}{'strategy':>10}{'core':>9}{'SPY':>8}")
    for y, r in out["by_year"].items():
        print(f"{y:6}{r['strategy']:10.1%}{r['core']:9.1%}{r['spy']:8.1%}")
    beat = sum(r["core"] > r["spy"] for r in out["by_year"].values())
    print(f"core beat SPY in {beat} of {len(out['by_year'])} calendar years")
    if a.out:
        a.out.write_text(json.dumps(out, indent=2) + "\n")


if __name__ == "__main__":
    main()
