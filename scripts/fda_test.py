"""C11 FDA 510(k) clearance drift, exactly as pre-registered (research/12-fda-510k-preregistration.md).
One run; nothing here is tuned.

    python scripts/fda_test.py --raw DIR/raw --events DIR/510k.csv --companies DIR/tickers_exchange.json \
        --out reports/backtest/c11-fda-510k.json

Data cleaning (not strategy choices):
- New York trading dates on SPY's calendar. A missing price day returns 0 and the next valid day
  carries the move (adjusted closes carried forward only for computing returns).
- The equal-weight universe on day t uses eligibility from day t-1's close (no look-ahead).
- Events on the same entry close are taken in decision-date, then K-number order.
- A position sold with dollar volume under $200k pays 100 bps (the framework's thinnest tier).
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cef_test import load, nw_t, perf  # noqa: E402

from mtc.research.stats import deflated_sharpe  # noqa: E402
from mtcx.fda import match  # noqa: E402

TRIALS = 33
R0_SHARPE_2014_2026 = 0.82
START = "2010-01-01"
CAPITAL, PER_NAME, MAX_NAMES, HOLD = 20_000.0, 1_000.0, 20, 60
LAG_DAYS, MAX_PRIOR = 30, 5
PRICE_MIN, DV_MIN, DV_MAX = 2.0, 2e5, 2e7
PERIODS = {"2010-2026 (full)": ("2010-01-01", "2026-12-31"), "2010-2017 (in-sample)": ("2010-01-01", "2017-12-31"),
           "2018-2026 (out-of-sample)": ("2018-01-01", "2026-12-31"), "2014-2026 (R0 window)": ("2014-01-01", "2026-12-31")}
CAR_DAYS = [-5, -1, 0, 5, 10, 21, 30, 42, 60, 90]


def half_spread(dv: float, mult: float) -> float:
    return (0.0010 if dv >= 5e6 else 0.0030 if dv >= 1e6 else 0.0060 if dv >= 2e5 else 0.0100) * mult


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--raw", required=True, type=Path)
    p.add_argument("--events", required=True, type=Path)
    p.add_argument("--companies", required=True, type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--cost-mult", type=float, default=1.0)
    a = p.parse_args(argv)

    spy = load(a.raw, "SPY")
    days = sorted(spy["rows"])
    T = len(days)
    ix = {d: i for i, d in enumerate(days)}
    day_arr = np.array(days)

    def series(rows, k):
        x = np.full(T, np.nan)
        for d, v in rows.items():
            if d in ix:
                x[ix[d]] = v[k]
        return x

    def first_on_or_after(d: str) -> int | None:
        i = int(np.searchsorted(day_arr, d))
        return i if i < T else None

    ihi_adj = series(load(a.raw, "IHI")["rows"], 2)
    ihi_ret = np.nan_to_num(np.r_[0.0, ihi_adj[1:] / ihi_adj[:-1] - 1])
    rf = series(load(a.raw, "^IRX")["rows"], 0)
    last = 0.0
    for t in range(T):
        if not np.isnan(rf[t]):
            last = rf[t]
        rf[t] = last / 100 / 252

    with open(a.events) as f:
        rows = [r for r in csv.DictReader(f) if r["decision_code"].startswith("SE") and r["decision_date"]]
    d = json.loads(a.companies.read_text())
    companies = [dict(zip(d["fields"], r)) for r in d["data"]]
    amap = match({r["applicant"] for r in rows}, companies)

    tickers = sorted({amap[r["applicant"]] for r in rows if r["applicant"] in amap})
    S = {}
    for tk in tickers:
        px = load(a.raw, tk)
        if px is None or len(px["rows"]) < 30:
            continue
        close, vol, adj = series(px["rows"], 0), series(px["rows"], 1), series(px["rows"], 2)
        unsplit = np.ones(T)
        for sd, ratio in px["splits"]:
            unsplit[day_arr < sd] *= ratio
        S[tk] = (close * unsplit, close * vol, adj)
    names = sorted(S)
    N = len(names)
    col = {n: i for i, n in enumerate(names)}
    PRICE = np.vstack([S[n][0] for n in names])
    DV = np.vstack([S[n][1] for n in names])
    ADJ = np.vstack([S[n][2] for n in names])
    ADJF = ADJ.copy()
    for t in range(1, T):
        m = np.isnan(ADJF[:, t])
        ADJF[m, t] = ADJF[m, t - 1]
    RET = np.zeros((N, T))
    RET[:, 1:] = np.nan_to_num(ADJF[:, 1:] / ADJF[:, :-1] - 1)
    MDV = np.full((N, T), np.nan)
    for t in range(T):
        MDV[:, t] = np.nanmedian(DV[:, max(0, t - 19):t + 1], axis=1) if t >= 19 else np.nan
    ELIG = (PRICE >= PRICE_MIN) & (MDV >= DV_MIN) & (MDV <= DV_MAX) & ~np.isnan(ADJ)

    # events: SE clearances of matched companies, public at decision date + 30 days
    by_ticker: dict[str, list[str]] = {}
    for r in rows:
        if r["applicant"] in amap:
            by_ticker.setdefault(amap[r["applicant"]], []).append(r["decision_date"])
    for v in by_ticker.values():
        v.sort()
    events = []
    for r in sorted(rows, key=lambda r: (r["decision_date"], r["k_number"])):
        tk = amap.get(r["applicant"])
        if tk not in col:
            continue
        dd = date.fromisoformat(r["decision_date"])
        prior = sum(1 for x in by_ticker[tk] if (dd - timedelta(days=365)).isoformat() <= x < r["decision_date"])
        entry = first_on_or_after((dd + timedelta(days=LAG_DAYS)).isoformat())
        day0 = first_on_or_after(r["decision_date"])
        if entry is None or day0 is None:
            continue
        events.append({"k": r["k_number"], "ticker": tk, "decision": r["decision_date"], "entry": entry, "day0": day0,
                       "prior": prior})
    by_entry: dict[int, list[dict]] = {}
    for e in events:
        by_entry.setdefault(e["entry"], []).append(e)

    def event_ok(e) -> bool:
        i, t = col[e["ticker"]], e["entry"]
        return bool(ELIG[i, t]) and e["prior"] <= MAX_PRIOR

    start = first_on_or_after(START)
    equity, hedge = CAPITAL, 0.0
    pos = np.zeros(N)
    held: dict[int, int] = {}                 # column -> entry index
    book, long_only, rfs, bdays, spread = [], [], [], [], []
    costs_paid = turnover = 0.0
    taken = skipped_full = 0
    n_held = []
    for t in range(start, T):
        if t > start:
            pnl = pos @ RET[:, t] + (equity - pos.sum()) * rf[t] - hedge * ihi_ret[t]
            lo = pos @ RET[:, t] + (equity - pos.sum()) * rf[t]
            pos = pos * (1 + RET[:, t])
            hedge *= 1 + ihi_ret[t]
            prev = equity
            equity += pnl
            book.append(pnl / prev)
            long_only.append(lo / prev)
            rfs.append(rf[t])
            bdays.append(days[t])
            uni = ELIG[:, t - 1]
            h = np.array(sorted(held), int)
            spread.append(RET[h, t].mean() - RET[uni, t].mean() if len(h) and uni.any() else 0.0)
            n_held.append(len(h))
        # trades at this close: exits, then entries
        c = c_long = traded = 0.0
        changed = False
        for i in [i for i, e0 in held.items() if t - e0 >= HOLD]:
            dv = MDV[i, t] if not np.isnan(MDV[i, t]) else 0.0
            c_long += pos[i] * half_spread(dv, a.cost_mult)
            traded += pos[i]
            pos[i] = 0.0
            del held[i]
            changed = True
        for e in by_entry.get(t, []):
            if not event_ok(e):
                continue
            i = col[e["ticker"]]
            if i in held:
                continue
            if len(held) >= MAX_NAMES:
                skipped_full += 1
                continue
            pos[i] = PER_NAME
            held[i] = t
            c_long += PER_NAME * half_spread(MDV[i, t], a.cost_mult)
            traded += PER_NAME
            taken += 1
            changed = True
        if changed:
            new_h = pos.sum()
            c = c_long + abs(new_h - hedge) * 0.0001 * a.cost_mult
            hedge = new_h
            if book:
                prev = equity / (1 + book[-1])  # equity before today's P&L
                book[-1] -= c / prev
                long_only[-1] -= c_long / prev
            equity -= c
            costs_paid += c / equity
            turnover += traded / equity

    # event-window diagnostic: return minus the universe, added up from trading day -5 (day 0 = the first
    # trading day on or after the decision date) to each day in CAR_DAYS
    car = {k: [] for k in CAR_DAYS}
    for e in events:
        if days[e["entry"]] < START or not event_ok(e):
            continue
        i, d0 = col[e["ticker"]], e["day0"]
        cum, cum_by = 0.0, {}
        for k in range(min(CAR_DAYS), max(CAR_DAYS) + 1):
            t = d0 + k
            if t <= 0 or t >= T:
                break
            uni = ELIG[:, t - 1]
            cum += RET[i, t] - (RET[uni, t].mean() if uni.any() else 0.0)
            cum_by[k] = cum
        for k in CAR_DAYS:
            if k in cum_by:
                car[k].append(cum_by[k])

    book, long_only, rfs, spread = map(np.array, (book, long_only, rfs, spread))
    bd = np.array(bdays)
    years = len(book) / 252
    res = {"spec": "research/12-fda-510k-preregistration.md", "trials": TRIALS, "cost_multiplier": a.cost_mult,
           "matched_applicants": len(amap), "tickers_with_prices": N, "events_matched": len(events),
           "events_eligible_2010_on": sum(1 for e in events if days[e["entry"]] >= START and event_ok(e)),
           "positions_taken": taken, "skipped_book_full": skipped_full,
           "avg_positions_held": float(np.mean(n_held)) if n_held else 0.0,
           "costs_paid_pct_equity_per_year": costs_paid / years, "annual_turnover_x_equity": turnover / years,
           "car_minus_universe_from_decision_day": {str(k): {"mean": float(np.mean(v)), "n": len(v),
                                                             "t": float(np.mean(v) / (np.std(v) / np.sqrt(len(v))))
                                                             if len(v) > 2 and np.std(v) > 0 else 0.0}
                                                    for k, v in car.items() if v},
           "periods": {}}
    for name, (lo_d, hi_d) in PERIODS.items():
        m = (bd >= lo_d) & (bd <= hi_d)
        res["periods"][name] = {"hedged_book": perf(book[m], rfs[m]), "long_only_unhedged": perf(long_only[m], rfs[m]),
                                "held_minus_universe": {"ann_mean": float(spread[m].mean() * 252) if m.any() else 0.0,
                                                        "nw_t": nw_t(spread[m])}}
    res["deflated_sharpe"] = float(deflated_sharpe(list(book - rfs), TRIALS))
    res["by_year"] = {}
    for y in sorted({x[:4] for x in bdays}):
        m = np.array([x[:4] == y for x in bdays])
        res["by_year"][y] = {"hedged": round(float(np.prod(1 + book[m]) - 1), 4),
                             "long_only": round(float(np.prod(1 + long_only[m]) - 1), 4),
                             "held_minus_universe": round(float(spread[m].sum()), 4)}
    P = res["periods"]
    w1 = P["2010-2026 (full)"]["held_minus_universe"]["nw_t"] >= 2.0 and P["2018-2026 (out-of-sample)"]["held_minus_universe"]["ann_mean"] > 0
    w2 = (P["2014-2026 (R0 window)"]["hedged_book"].get("sharpe_excess", 0.0) >= R0_SHARPE_2014_2026
          and P["2018-2026 (out-of-sample)"]["hedged_book"].get("sharpe_excess", 0.0) >= 0.5)
    w3 = res["deflated_sharpe"] >= 0.95
    dead = P["2010-2026 (full)"]["held_minus_universe"]["nw_t"] < 1.5 or P["2010-2026 (full)"]["hedged_book"].get("sharpe_excess", 0.0) < 0.3
    res["verdict"] = {"W1_signal_real": w1, "W2_tradable_book": w2, "W3_deflated_sharpe": w3,
                      "pass": w1 and w2 and w3, "dead": dead}
    print(json.dumps({k: v for k, v in res.items() if k != "by_year"}, indent=1))
    for y, v in res["by_year"].items():
        print(y, v)
    if a.out:
        a.out.write_text(json.dumps(res, indent=2) + "\n")


if __name__ == "__main__":
    main()
