"""The event-driven research book shared by C11, C12 and C13 (research/12, 13 and 14).

Buy $1,000 of a stock at the close of an event's entry day, hold it a fixed number of trading
days, hedge the long dollars with one ETF, and judge the result against the pre-registered
W1-W3 rules. Nothing here places orders; it is a research backtest on daily bars.

Data cleaning (not strategy choices):
- New York trading dates on SPY's calendar. A missing price day returns 0 and the next valid day
  carries the move (adjusted closes carried forward only for computing returns).
- The equal-weight universe on day t uses eligibility from day t-1's close (no look-ahead).
- Events with the same entry close are taken in the order given (the caller sorts them).
- A position sold with dollar volume under $200k pays 100 bps (the framework's thinnest tier).
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from cef_test import load, nw_t, perf  # noqa: E402

from mtc.research.stats import deflated_sharpe  # noqa: E402

R0_SHARPE_2014_2026 = 0.82
START = "2010-01-01"
CAPITAL, PER_NAME, MAX_NAMES, HOLD = 20_000.0, 1_000.0, 20, 60
PRICE_MIN, DV_MIN, DV_MAX = 2.0, 2e5, 2e7
PERIODS = {"2010-2026 (full)": ("2010-01-01", "2026-12-31"), "2010-2017 (in-sample)": ("2010-01-01", "2017-12-31"),
           "2018-2026 (out-of-sample)": ("2018-01-01", "2026-12-31"), "2014-2026 (R0 window)": ("2014-01-01", "2026-12-31")}


def half_spread(dv: float, mult: float) -> float:
    return (0.0010 if dv >= 5e6 else 0.0030 if dv >= 1e6 else 0.0060 if dv >= 2e5 else 0.0100) * mult


class Market:
    """Prices of `tickers` and the hedge ETF on SPY's calendar, with eligibility filters.

    `since` (ISO date) drops calendar days before it, so a short test over thousands of tickers
    fits in memory. None keeps SPY's whole history (C11, C12)."""

    def __init__(self, raw: Path, tickers, hedge_symbol: str, since: str | None = None):
        spy = load(raw, "SPY")
        self.days = sorted(d for d in spy["rows"] if since is None or d >= since)
        T = self.T = len(self.days)
        ix = {d: i for i, d in enumerate(self.days)}
        self.day_arr = day_arr = np.array(self.days)

        def series(rows, k):
            x = np.full(T, np.nan)
            for d, v in rows.items():
                if d in ix:
                    x[ix[d]] = v[k]
            return x

        h = series(load(raw, hedge_symbol)["rows"], 2)
        self.hedge_ret = np.nan_to_num(np.r_[0.0, h[1:] / h[:-1] - 1])
        rf = series(load(raw, "^IRX")["rows"], 0)
        last = 0.0
        for t in range(T):
            if not np.isnan(rf[t]):
                last = rf[t]
            rf[t] = last / 100 / 252
        self.rf = rf

        S = {}
        for tk in sorted(set(tickers)):
            px = load(raw, tk)
            if px is None or len(px["rows"]) < 30:
                continue
            close, vol, adj = series(px["rows"], 0), series(px["rows"], 1), series(px["rows"], 2)
            unsplit = np.ones(T)
            for sd, ratio in px["splits"]:
                unsplit[day_arr < sd] *= ratio
            S[tk] = (close * unsplit, close * vol, adj)
        self.names = sorted(S)
        self.N = len(self.names)
        self.col = {n: i for i, n in enumerate(self.names)}
        PRICE = np.vstack([S[n][0] for n in self.names])
        DV = np.vstack([S[n][1] for n in self.names])
        ADJ = np.vstack([S[n][2] for n in self.names])
        ADJF = ADJ.copy()
        for t in range(1, T):
            m = np.isnan(ADJF[:, t])
            ADJF[m, t] = ADJF[m, t - 1]
        self.RET = np.zeros((self.N, T))
        self.RET[:, 1:] = np.nan_to_num(ADJF[:, 1:] / ADJF[:, :-1] - 1)
        self.MDV = np.full((self.N, T), np.nan)
        for t in range(19, T):
            self.MDV[:, t] = np.nanmedian(DV[:, t - 19:t + 1], axis=1)
        self.ELIG = (PRICE >= PRICE_MIN) & (self.MDV >= DV_MIN) & (self.MDV <= DV_MAX) & ~np.isnan(ADJ)

    def first_on_or_after(self, d: str) -> int | None:
        i = int(np.searchsorted(self.day_arr, d))
        return i if i < self.T else None


def verdict_c11_c12(res: dict) -> dict:
    """W1-W3 and the dead rule of research/12 and research/13 (periods in PERIODS)."""
    P = res["periods"]
    w1 = P["2010-2026 (full)"]["held_minus_universe"]["nw_t"] >= 2.0 and P["2018-2026 (out-of-sample)"]["held_minus_universe"]["ann_mean"] > 0
    w2 = (P["2014-2026 (R0 window)"]["hedged_book"].get("sharpe_excess", 0.0) >= R0_SHARPE_2014_2026
          and P["2018-2026 (out-of-sample)"]["hedged_book"].get("sharpe_excess", 0.0) >= 0.5)
    w3 = res["deflated_sharpe"] >= 0.95
    dead = P["2010-2026 (full)"]["held_minus_universe"]["nw_t"] < 1.5 or P["2010-2026 (full)"]["hedged_book"].get("sharpe_excess", 0.0) < 0.3
    return {"W1_signal_real": w1, "W2_tradable_book": w2, "W3_deflated_sharpe": w3,
            "pass": w1 and w2 and w3, "dead": dead}


def car_table(mk: Market, events: list[dict], event_ok, car_days, groups: dict, start: str = START) -> dict:
    """Return minus the eligible universe, added up from the first day in car_days (day 0 = e["day0"])
    to each day in car_days: {group: {day: {mean, n, t}}}. Diagnostic only, never judged."""
    days, T, RET, ELIG = mk.days, mk.T, mk.RET, mk.ELIG
    cars = {g: {k: [] for k in car_days} for g in groups}
    for e in events:
        if days[e["entry"]] < start or not event_ok(e):
            continue
        i, d0 = mk.col[e["ticker"]], e["day0"]
        cum, cum_by = 0.0, {}
        for k in range(min(car_days), max(car_days) + 1):
            t = d0 + k
            if t <= 0 or t >= T:
                break
            uni = ELIG[:, t - 1]
            cum += RET[i, t] - (RET[uni, t].mean() if uni.any() else 0.0)
            cum_by[k] = cum
        for g, f in groups.items():
            if f(e):
                for k in car_days:
                    if k in cum_by:
                        cars[g][k].append(cum_by[k])
    return {g: {str(k): {"mean": float(np.mean(v)), "n": len(v),
                         "t": float(np.mean(v) / (np.std(v) / np.sqrt(len(v)))) if len(v) > 2 and np.std(v) > 0 else 0.0}
                for k, v in car.items() if v}
            for g, car in cars.items()}


def run(mk: Market, events: list[dict], event_ok, *, trials: int, spec: str, cost_mult: float = 1.0,
        car_days=(-5, -1, 0, 5, 10, 21, 30, 42, 60, 90), car_groups=None,
        start: str = START, periods: dict | None = None, judge=verdict_c11_c12) -> dict:
    """events: dicts with ticker, entry (index), day0 (index); taken in list order on the same entry day.
    event_ok(e) -> bool is the pre-registered event filter (eligibility at entry included by the caller).
    start, periods and judge default to C11/C12's; C13 passes its own clean window and rules."""
    periods = PERIODS if periods is None else periods
    days, T, N, RET, MDV, ELIG, rf = mk.days, mk.T, mk.N, mk.RET, mk.MDV, mk.ELIG, mk.rf
    by_entry: dict[int, list[dict]] = {}
    for e in events:
        by_entry.setdefault(e["entry"], []).append(e)
    start_i = mk.first_on_or_after(start)
    equity, hedge = CAPITAL, 0.0
    pos = np.zeros(N)
    held: dict[int, int] = {}                 # column -> entry index
    book, long_only, rfs, bdays, spread = [], [], [], [], []
    costs_paid = turnover = 0.0
    taken = skipped_full = 0
    n_held = []
    for t in range(start_i, T):
        if t > start_i:
            pnl = pos @ RET[:, t] + (equity - pos.sum()) * rf[t] - hedge * mk.hedge_ret[t]
            lo = pos @ RET[:, t] + (equity - pos.sum()) * rf[t]
            pos = pos * (1 + RET[:, t])
            hedge *= 1 + mk.hedge_ret[t]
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
        c_long = traded = 0.0                  # trades at this close: exits, then entries
        changed = False
        for i in [i for i, e0 in held.items() if t - e0 >= HOLD]:
            dv = MDV[i, t] if not np.isnan(MDV[i, t]) else 0.0
            c_long += pos[i] * half_spread(dv, cost_mult)
            traded += pos[i]
            pos[i] = 0.0
            del held[i]
            changed = True
        for e in by_entry.get(t, []):
            if not event_ok(e):
                continue
            i = mk.col[e["ticker"]]
            if i in held:
                continue
            if len(held) >= MAX_NAMES:
                skipped_full += 1
                continue
            pos[i] = PER_NAME
            held[i] = t
            c_long += PER_NAME * half_spread(MDV[i, t], cost_mult)
            traded += PER_NAME
            taken += 1
            changed = True
        if changed:
            new_h = pos.sum()
            c = c_long + abs(new_h - hedge) * 0.0001 * cost_mult
            hedge = new_h
            if book:
                prev = equity / (1 + book[-1])  # equity before today's P&L
                book[-1] -= c / prev
                long_only[-1] -= c_long / prev
            equity -= c
            costs_paid += c / equity
            turnover += traded / equity

    # event-window diagnostic: return minus the universe, added up from the first day in car_days
    # (day 0 = the first trading day on or after the event date) to each day in car_days
    cars = car_table(mk, events, event_ok, car_days, car_groups or {"all": lambda e: True}, start)

    book, long_only, rfs, spread = map(np.array, (book, long_only, rfs, spread))
    bd = np.array(bdays)
    years = len(book) / 252
    res = {"spec": spec, "trials": trials, "cost_multiplier": cost_mult, "tickers_with_prices": N,
           "events": len(events), "events_eligible_2010_on": sum(1 for e in events if days[e["entry"]] >= start and event_ok(e)),
           "positions_taken": taken, "skipped_book_full": skipped_full,
           "avg_positions_held": float(np.mean(n_held)) if n_held else 0.0,
           "costs_paid_pct_equity_per_year": costs_paid / years, "annual_turnover_x_equity": turnover / years,
           "periods": {}}
    if car_groups is None:
        res["car_minus_universe_from_decision_day"] = cars["all"]
    else:
        res["car_minus_universe_by_group"] = cars
    for name, (lo_d, hi_d) in periods.items():
        m = (bd >= lo_d) & (bd <= hi_d)
        res["periods"][name] = {"hedged_book": perf(book[m], rfs[m]), "long_only_unhedged": perf(long_only[m], rfs[m]),
                                "held_minus_universe": {"ann_mean": float(spread[m].mean() * 252) if m.any() else 0.0,
                                                        "nw_t": nw_t(spread[m])}}
    res["deflated_sharpe"] = float(deflated_sharpe(list(book - rfs), trials))
    res["by_year"] = {}
    for y in sorted({x[:4] for x in bdays}):
        m = np.array([x[:4] == y for x in bdays])
        res["by_year"][y] = {"hedged": round(float(np.prod(1 + book[m]) - 1), 4),
                             "long_only": round(float(np.prod(1 + long_only[m]) - 1), 4),
                             "held_minus_universe": round(float(spread[m].sum()), 4)}
    res["verdict"] = judge(res)
    return res
