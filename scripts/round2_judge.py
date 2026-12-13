"""Apply round 2's pre-registered criteria (research/06-round2-preregistration.md) mechanically.

Reads each run's ledger (daily equity of the hedged book) and prints the table and verdicts.

    python scripts/round2_judge.py --ledgers DIR --out reports/backtest/round2-verdict.json
"""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
import statistics
from pathlib import Path

from mtc.research.stats import deflated_sharpe

TRIALS = {"c7-c2-hedged": 28}     # everything else: 27 (pre-registration and its addendum)
OOS = "2021-01-01"
CAPACITY = 80_000
RUNS = {"r0-pead": "R0 founder's PEAD book", "c5-insider-opp": "C5 opportunistic insider buys",
        "c6-eap": "C6 earnings announcement premium", "c7-c2-hedged": "C7 C2 signal, founder-style book, IWC hedge"}
CANDIDATES = ("c5-insider-opp", "c6-eap", "c7-c2-hedged")


def daily_pnl(db: Path, name: str) -> dict[str, float]:
    rows = sqlite3.connect(db).execute("select day, equity from marks where strategy=? order by day", (name,)).fetchall()
    out, prev = {}, 0.0
    for d, e in rows:
        out[d] = e - prev
        prev = e
    return out


def nw_t(x: list[float]) -> float:
    n, m = len(x), statistics.fmean(x)
    L = int(n ** 0.25)
    d = [v - m for v in x]
    var = sum(v * v for v in d) / n
    for l in range(1, L + 1):
        var += 2 * (1 - l / (L + 1)) * sum(d[t] * d[t - l] for t in range(l, n)) / n
    return m / math.sqrt(var / n) if var > 0 else 0.0


def stats(x: list[float]) -> dict:
    sd = statistics.pstdev(x)
    m = statistics.fmean(x)
    eq = peak = dd = 0.0
    for v in x:
        eq += v
        peak = max(peak, eq)
        dd = max(dd, peak - eq)
    return {"days": len(x), "ann_return_on_capacity": m * 252 / CAPACITY, "ann_vol": sd * math.sqrt(252) / CAPACITY,
            "sharpe": m / sd * math.sqrt(252) if sd else 0.0, "nw_t": nw_t(x), "max_dd_pct_capacity": dd / CAPACITY}


def block(series: dict[str, float], trials: int = 27) -> dict:
    days = sorted(series)
    full = [series[d] for d in days]
    out = {"full": stats(full), "in_sample": stats([series[d] for d in days if d < OOS]),
           "out_of_sample": stats([series[d] for d in days if d >= OOS])}
    out["trials"] = trials
    out["deflated_sharpe"] = deflated_sharpe(full, trials)
    by_year = {}
    for d in days:
        by_year.setdefault(d[:4], []).append(series[d])
    out["by_year_sharpe"] = {y: round(stats(v)["sharpe"], 2) for y, v in by_year.items() if len(v) > 20}
    return out


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--ledgers", required=True, type=Path)
    p.add_argument("--out", type=Path)
    a = p.parse_args(argv)
    pnl = {k: daily_pnl(a.ledgers / f"r2-{k}.db", k) for k in RUNS}
    days = sorted(set().union(*pnl.values()))
    pnl = {k: {d: v.get(d, 0.0) for d in days} for k, v in pnl.items()}
    res = {k: block(v, TRIALS.get(k, 27)) for k, v in pnl.items()}
    for c in CANDIDATES:
        res[f"r0+{c}"] = block({d: pnl["r0-pead"][d] + pnl[c][d] for d in days}, TRIALS.get(c, 27))
        x = [pnl["r0-pead"][d] for d in days]
        y = [pnl[c][d] for d in days]
        res[c]["corr_with_r0"] = statistics.correlation(x, y)

    r0 = res["r0-pead"]
    verdict = {}
    for c in CANDIDATES:
        s = res[c]
        combo = res[f"r0+{c}"]
        # B2 compares Sharpe of R0+C (twice the capital) with R0: Sharpe is scale-free, so fair.
        b1 = (s["full"]["sharpe"] > r0["full"]["sharpe"] and s["out_of_sample"]["sharpe"] > r0["out_of_sample"]["sharpe"]
              and s["full"]["max_dd_pct_capacity"] <= r0["full"]["max_dd_pct_capacity"]
              and s["full"]["nw_t"] >= 2 and s["deflated_sharpe"] >= 0.95)
        b2 = (combo["full"]["sharpe"] >= r0["full"]["sharpe"] + 0.10
              and combo["out_of_sample"]["sharpe"] > r0["out_of_sample"]["sharpe"] and s["full"]["nw_t"] >= 2)
        dead = s["full"]["sharpe"] < 0.3 or s["full"]["nw_t"] < 1.5
        verdict[c] = {"B1_standalone_beats_R0": b1, "B2_adds_to_R0": b2, "dead": dead}
    res["verdict"] = verdict

    print(f"{'run':24}{'Sharpe':>8}{'IS':>7}{'OOS':>7}{'NW t':>7}{'ret/yr':>8}{'maxDD':>8}{'DSR':>7}")
    for k, s in res.items():
        if k == "verdict":
            continue
        f = s["full"]
        print(f"{k:24}{f['sharpe']:8.2f}{s['in_sample']['sharpe']:7.2f}{s['out_of_sample']['sharpe']:7.2f}"
              f"{f['nw_t']:7.2f}{f['ann_return_on_capacity']:8.1%}{f['max_dd_pct_capacity']:8.1%}{s['deflated_sharpe']:7.2f}")
    for c in CANDIDATES:
        print(c, "corr with R0", round(res[c]["corr_with_r0"], 2), verdict[c])
    for k in RUNS:
        print(k, res[k]["by_year_sharpe"])
    if a.out:
        a.out.write_text(json.dumps(res, indent=2) + "\n")


if __name__ == "__main__":
    main()
