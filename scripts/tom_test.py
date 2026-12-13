"""C8 turn of the month, exactly as pre-registered (research/08-turn-of-month-preregistration.md).

    python scripts/tom_test.py --data DIR_WITH_SPY_AND_IRX --out reports/backtest/c8-turn-of-month.json
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
from pathlib import Path

from mtc.research.stats import deflated_sharpe

COST_JUDGED, COST_STRESS = 0.0002, 0.0005       # per side
TRIALS = 29
R0_SHARPE_2014_2026 = 0.82
PERIODS = {"1993-2005 (published samples)": ("1993-01-01", "2005-12-31"),
           "2006-2026 (judged)": ("2006-01-01", "2026-12-31"),
           "2014-2026 (R0 window)": ("2014-01-01", "2026-12-31"),
           "2021-2026": ("2021-01-01", "2026-12-31")}


def load(path: Path) -> dict[str, dict]:
    with open(path) as f:
        return {r["ts"][:10]: {k: float(r[k]) for k in ("open", "close")} for r in csv.DictReader(f)}


def window_days(days: list[str]) -> set[int]:
    """Indices of trading days -1..+3 around each month end."""
    out = set()
    for i in range(len(days) - 1):
        if days[i][:7] != days[i + 1][:7]:                      # i is the last trading day of its month
            out.update(j for j in range(i, i + 4) if j < len(days))
    return out


def nw_t(x: list[float]) -> float:
    n, m = len(x), statistics.fmean(x)
    L = int(n ** 0.25)
    d = [v - m for v in x]
    var = sum(v * v for v in d) / n
    for l in range(1, L + 1):
        var += 2 * (1 - l / (L + 1)) * sum(d[t] * d[t - l] for t in range(l, n)) / n
    return m / math.sqrt(var / n) if var > 0 else 0.0


def stats(ret: list[float], rf: list[float]) -> dict:
    ex = [a - b for a, b in zip(ret, rf)]
    sd = statistics.pstdev(ex)
    nav = peak = 1.0
    dd = 0.0
    for r in ret:
        nav *= 1 + r
        peak = max(peak, nav)
        dd = max(dd, 1 - nav / peak)
    return {"cagr": nav ** (252 / len(ret)) - 1, "sharpe_excess": statistics.fmean(ex) / sd * math.sqrt(252) if sd else 0.0,
            "vol": statistics.pstdev(ret) * math.sqrt(252), "max_dd": dd}


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--data", required=True, type=Path)
    p.add_argument("--out", type=Path)
    a = p.parse_args(argv)
    spy, irx = load(a.data / "SPY.csv"), load(a.data / "IRX.csv")
    days = sorted(spy)
    rf, last = [], 0.0
    for d in days:                                              # T-bill yield, carried over missing days
        if d in irx:
            last = irx[d]["close"] / 100
        rf.append(last / 252)
    win = window_days(days)
    n = len(days) - 1                                           # open-to-open return of day t: open t -> open t+1
    oo = [spy[days[t + 1]]["open"] / spy[days[t]]["open"] - 1 for t in range(n)]
    cc = [spy[days[t]]["close"] / spy[days[t - 1]]["close"] - 1 if t else 0.0 for t in range(n)]

    def book(cost: float, r: list[float]) -> list[float]:
        out = []
        for t in range(n):
            if t in win:
                x = r[t]
                if t - 1 not in win:
                    x -= cost                                   # buy
                if t + 1 not in win:
                    x -= cost                                   # sell
                out.append(x)
            else:
                out.append(rf[t])
        return out

    judged, stress, diag = book(COST_JUDGED, oo), book(COST_STRESS, oo), book(COST_JUDGED, cc)
    res = {"days": n, "share_of_days_in_spy": len([t for t in range(n) if t in win]) / n, "periods": {}, "by_year": {}}
    for name, (s, e) in PERIODS.items():
        idx = [t for t in range(n) if s <= days[t] <= e]
        f = lambda xs: [xs[t] for t in idx]
        ex = [oo[t] - rf[t] for t in idx]
        p_in = sum(1 for t in idx if t in win) / len(idx)
        z = [x * ((1 / p_in) if t in win else -(1 / (1 - p_in))) for x, t in zip(ex, idx)]
        inside = [x for x, t in zip(ex, idx) if t in win]
        outside = [x for x, t in zip(ex, idx) if t not in win]
        res["periods"][name] = {
            "window_minus_rest_bps_per_day": 1e4 * (statistics.fmean(inside) - statistics.fmean(outside)),
            "window_minus_rest_nw_t": nw_t(z),
            "spy_buy_and_hold": stats(f(oo), f(rf)),
            "tom_2bps": stats(f(judged), f(rf)),
            "tom_5bps": stats(f(stress), f(rf)),
            "tom_close_to_close_diag": stats(f(diag), f(rf)),
        }
    j = [judged[t] - rf[t] for t in range(n) if days[t] >= "2006-01-01"]
    res["deflated_sharpe_2006_2026_29_trials"] = deflated_sharpe(j, TRIALS)
    for y in sorted({d[:4] for d in days[:n]}):
        idx = [t for t in range(n) if days[t][:4] == y]
        g = lambda xs: math.prod(1 + xs[t] for t in idx) - 1
        res["by_year"][y] = {"spy": g(oo), "tom": g(judged), "tbills": g(rf)}

    P = res["periods"]
    t1 = P["2006-2026 (judged)"]["window_minus_rest_nw_t"]
    w2 = all(P[k]["tom_2bps"]["sharpe_excess"] > P[k]["spy_buy_and_hold"]["sharpe_excess"]
             for k in ("2006-2026 (judged)", "2014-2026 (R0 window)"))
    w3 = (P["2014-2026 (R0 window)"]["tom_2bps"]["sharpe_excess"] > R0_SHARPE_2014_2026
          and res["deflated_sharpe_2006_2026_29_trials"] >= 0.95)
    res["verdict"] = {"W1_real_after_publication": t1 >= 2, "W2_beats_spy_per_unit_risk": w2,
                      "W3_beats_firm_pead_book": w3, "dead": t1 < 1.5}

    print(f"SPY held {res['share_of_days_in_spy']:.0%} of days")
    for k, v in P.items():
        print(f"\n{k}: window minus rest {v['window_minus_rest_bps_per_day']:.1f} bps/day, NW t {v['window_minus_rest_nw_t']:.2f}")
        for b in ("spy_buy_and_hold", "tom_2bps", "tom_5bps", "tom_close_to_close_diag"):
            s = v[b]
            print(f"  {b:26} CAGR {s['cagr']:6.1%}  Sharpe {s['sharpe_excess']:5.2f}  vol {s['vol']:5.1%}  max DD {s['max_dd']:5.1%}")
    print(f"\ndeflated Sharpe 2006-2026 at {TRIALS} trials: {res['deflated_sharpe_2006_2026_29_trials']:.2f}")
    print("verdict:", res["verdict"])
    print("\nyear    SPY     TOM   T-bills")
    for y, r in res["by_year"].items():
        print(f"{y} {r['spy']:7.1%} {r['tom']:7.1%} {r['tbills']:7.1%}")
    if a.out:
        a.out.write_text(json.dumps(res, indent=2) + "\n")


if __name__ == "__main__":
    main()
