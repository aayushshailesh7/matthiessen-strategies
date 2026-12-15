"""C9 and C10, closed-end fund discount reversion, exactly as pre-registered
(research/10-cef-discount-preregistration.md, research/11-cef-discount-slow-preregistration.md).
One run each; nothing here is tuned.

    python scripts/cef_test.py --spec c9 --raw DIR/raw --candidates DIR/candidates.txt --out reports/backtest/c9-cef-discount.json
    python scripts/cef_test.py --spec c10 ... --out reports/backtest/c10-cef-discount-slow.json

Data cleaning (not strategy choices, written here so they can be checked):
- Dates are New York trading dates; everything is aligned to SPY's calendar with no forward fill
  of prices or NAVs (a missing NAV makes that day's discount invalid).
- If a fund had splits, the discount is computed with whichever price basis (as-traded or
  split-adjusted) matches the NAV series better (smaller median |discount|): Yahoo is not
  consistent about adjusting NAV tickers.
- Weekly NAV total returns for the hedge regression are clipped to +-25% (bad NAV prints).
- A held fund that falls out of the eligible set is sold at 100 bps if its dollar volume is under
  $200k (the framework's thinnest tier), otherwise at its normal tier.
"""
from __future__ import annotations

import argparse
import gzip
import json
import math
import statistics
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

from mtc.research.stats import deflated_sharpe

NY = ZoneInfo("America/New_York")
ETFS = ["SPY", "EFA", "IEF", "HYG", "MUB"]
R0_SHARPE_2014_2026 = 0.82
START = "2010-01-01"
N_LONG, CAPITAL = 20, 20_000.0
SPECS = {
    # C9: rebuild the whole book every 5 days from the 20 lowest z <= -1
    "c9": {"doc": "research/10-cef-discount-preregistration.md", "trials": 31, "rebal": 5, "z_entry": -1.0,
           "z_exit": None, "max_hold": None, "resize": True},
    # C10: every 21 days; sell at z >= 0, after 126 days or if ineligible; fill free slots from z <= -1.5;
    # holdings are not resized
    "c10": {"doc": "research/11-cef-discount-slow-preregistration.md", "trials": 32, "rebal": 21, "z_entry": -1.5,
            "z_exit": 0.0, "max_hold": 126, "resize": False},
}
PERIODS = {"2010-2026 (full)": ("2010-01-01", "2026-12-31"), "2010-2017 (in-sample)": ("2010-01-01", "2017-12-31"),
           "2018-2026 (out-of-sample)": ("2018-01-01", "2026-12-31"), "2014-2026 (R0 window)": ("2014-01-01", "2026-12-31")}


def load(raw: Path, symbol: str) -> dict | None:
    p = raw / f"{symbol.replace('^', '_')}.json.gz"
    if not p.exists():
        return None
    with gzip.open(p, "rt") as f:
        d = json.load(f)
    res = ((d or {}).get("chart") or {}).get("result") or []
    if not res or not res[0].get("timestamp"):
        return None
    r = res[0]
    q = r["indicators"]["quote"][0]
    adj = (r["indicators"].get("adjclose") or [{}])[0].get("adjclose") or [None] * len(r["timestamp"])
    out = {"meta": r["meta"], "rows": {}, "divs": {}, "splits": []}
    for i, ts in enumerate(r["timestamp"]):
        day = datetime.fromtimestamp(ts, NY).date().isoformat()
        c, v, a = q["close"][i], (q.get("volume") or [0] * len(r["timestamp"]))[i], adj[i]
        if c is None or c <= 0:
            continue
        out["rows"][day] = (float(c), float(v or 0), float(a) if a else float(c))
    ev = r.get("events") or {}
    for e in (ev.get("dividends") or {}).values():
        out["divs"][datetime.fromtimestamp(e["date"], NY).date().isoformat()] = float(e["amount"])
    for e in (ev.get("splits") or {}).values():
        if e.get("numerator") and e.get("denominator"):
            out["splits"].append((datetime.fromtimestamp(e["date"], NY).date().isoformat(),
                                  float(e["numerator"]) / float(e["denominator"])))
    return out


def nw_t(x) -> float:
    x = np.asarray(x, float)
    n = len(x)
    if n < 10:
        return 0.0
    d = x - x.mean()
    L = int(n ** 0.25)
    var = d @ d / n
    for l in range(1, L + 1):
        var += 2 * (1 - l / (L + 1)) * (d[l:] @ d[:-l]) / n
    return float(x.mean() / math.sqrt(var / n)) if var > 0 else 0.0


def perf(ret, rf) -> dict:
    ret, rf = np.asarray(ret, float), np.asarray(rf, float)
    if len(ret) < 2:
        return {"days": int(len(ret))}
    ex = ret - rf
    nav = np.cumprod(1 + ret)
    dd = float(np.max(1 - nav / np.maximum.accumulate(nav))) if len(nav) else 0.0
    sd = ex.std()
    return {"days": int(len(ret)), "cagr": float(nav[-1] ** (252 / len(ret)) - 1) if len(ret) else 0.0,
            "sharpe_excess": float(ex.mean() / sd * math.sqrt(252)) if sd > 0 else 0.0,
            "vol": float(ret.std() * math.sqrt(252)), "max_dd": dd, "nw_t_excess": nw_t(ex)}


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--raw", required=True, type=Path)
    p.add_argument("--candidates", required=True, type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--spec", choices=sorted(SPECS), default="c9")
    p.add_argument("--cost-mult", type=float, default=1.0)
    # data-integrity diagnostics only (not judged): trade `lag` closes after the signal (1 = pre-registered),
    # and clip each fund's daily return (0 = off, pre-registered)
    p.add_argument("--lag", type=int, default=1)
    p.add_argument("--clip", type=float, default=0.0)
    a = p.parse_args(argv)
    spec = SPECS[a.spec]

    spy = load(a.raw, "SPY")
    days = sorted(spy["rows"])
    T = len(days)
    ix = {d: i for i, d in enumerate(days)}

    def series(rows, k):
        x = np.full(T, np.nan)
        for d, v in rows.items():
            if d in ix:
                x[ix[d]] = v[k]
        return x

    etf_adj = {e: series(load(a.raw, e)["rows"], 2) for e in ETFS}
    irx = load(a.raw, "^IRX")
    rf = series(irx["rows"], 0)
    last = 0.0
    for t in range(T):                       # T-bill yield carried over missing days
        if not np.isnan(rf[t]):
            last = rf[t]
        rf[t] = last / 100 / 252

    tickers = [t.strip().upper().replace(".", "-") for t in a.candidates.read_text().split() if t.strip()]
    F = {}                                   # per fund: arrays on SPY's calendar
    skipped = {"no_price": 0, "not_equity": 0, "no_nav": 0}
    for tk in tickers:
        px = load(a.raw, tk)
        if px is None:
            skipped["no_price"] += 1
            continue
        if px["meta"].get("instrumentType") != "EQUITY":
            skipped["not_equity"] += 1
            continue
        nv = load(a.raw, f"X{tk}X")
        if nv is None or len(nv["rows"]) < 300:
            skipped["no_nav"] += 1
            continue
        close, vol, adj = series(px["rows"], 0), series(px["rows"], 1), series(px["rows"], 2)
        nav = series(nv["rows"], 0)
        unsplit = np.ones(T)
        for sd, ratio in px["splits"]:
            unsplit[np.array(days) < sd] *= ratio
        disc_traded = close * unsplit / nav - 1
        disc_adj = close / nav - 1
        if px["splits"] and np.nanmedian(np.abs(disc_adj)) < np.nanmedian(np.abs(disc_traded)):
            disc, price_raw = disc_adj, close
        else:
            disc, price_raw = disc_traded, close * unsplit
        divs = np.zeros(T)
        for d, amt in px["divs"].items():
            if d in ix:
                divs[ix[d]] += amt
        stale = np.zeros(T, bool)
        stale[2:] = (nav[2:] == nav[1:-1]) & (nav[1:-1] == nav[:-2])
        r = np.full(T, np.nan)
        r[1:] = adj[1:] / adj[:-1] - 1
        F[tk] = {"disc": disc, "price": price_raw, "dv": close * vol, "adj": adj, "nav": nav, "divs": divs,
                 "stale": stale, "ret": r}
    names = sorted(F)
    N = len(names)
    D = np.vstack([F[n]["disc"] for n in names])
    PRICE = np.vstack([F[n]["price"] for n in names])
    DV = np.vstack([F[n]["dv"] for n in names])
    STALE = np.vstack([F[n]["stale"] for n in names])
    ADJ = np.vstack([F[n]["adj"] for n in names])
    NAV = np.vstack([F[n]["nav"] for n in names])
    DIV = np.vstack([F[n]["divs"] for n in names])
    # forward-filled adjusted close, only to compute returns over gaps (a missing day returns 0,
    # the next valid day carries the whole move)
    ADJF = ADJ.copy()
    for t in range(1, T):
        m = np.isnan(ADJF[:, t])
        ADJF[m, t] = ADJF[m, t - 1]
    RET = np.zeros((N, T))
    RET[:, 1:] = np.nan_to_num(ADJF[:, 1:] / ADJF[:, :-1] - 1)
    if a.clip > 0:
        RET = np.clip(RET, -a.clip, a.clip)
    ETF_RET = {e: np.nan_to_num(np.r_[0.0, etf_adj[e][1:] / etf_adj[e][:-1] - 1]) for e in ETFS}

    def med_dv(t):
        return np.nanmedian(DV[:, max(0, t - 19):t + 1], axis=1)

    def half_spread(dv):
        return np.where(dv >= 5e6, 0.0010, np.where(dv >= 1e6, 0.0030, np.where(dv >= 2e5, 0.0060, 0.0100))) * a.cost_mult

    def signal(s):
        """z-scores and eligibility at the close of day s."""
        z = np.full(N, np.nan)
        lo = max(0, s - 299)
        window = D[:, lo:s + 1]
        valid = ~np.isnan(window) & (np.abs(window) <= 0.5)
        mdv = med_dv(s)
        elig = ((PRICE[:, s] >= 5) & (mdv >= 2e5) & ~np.isnan(D[:, s]) & (np.abs(D[:, s]) <= 0.5)
                & ~STALE[:, s] & (valid.sum(axis=1) >= 252))
        for i in np.where(elig)[0]:
            v = window[i][valid[i]][-252:]
            sd = v.std()
            if sd > 0:
                z[i] = (D[i, s] - v.mean()) / sd
            else:
                elig[i] = False
        return z, elig & ~np.isnan(z), mdv

    def nav_tr(i, t0, t1):
        """NAV total return of fund i from close t0 to close t1, using the nearest valid NAV up to 2 days back."""
        def at(t):
            for k in range(3):
                if t - k >= 0 and not np.isnan(NAV[i, t - k]):
                    return NAV[i, t - k]
            return np.nan
        n0, n1 = at(t0), at(t1)
        if np.isnan(n0) or np.isnan(n1) or n0 <= 0:
            return np.nan
        return float(np.clip((n1 + DIV[i, t0 + 1:t1 + 1].sum()) / n0 - 1, -0.25, 0.25))

    def hedge_betas(members, s):
        ends = [s - 5 * k for k in range(104, -1, -1) if s - 5 * k >= 0]
        Y, X = [], []
        for t0, t1 in zip(ends[:-1], ends[1:]):
            vals = [v for v in (nav_tr(i, t0, t1) for i in members) if not np.isnan(v)]
            xs = [etf_adj[e][t1] / etf_adj[e][t0] - 1 for e in ETFS]
            if vals and not any(np.isnan(xs)):
                Y.append(np.mean(vals))
                X.append(xs)
        if len(Y) < 52:
            return {e: 0.0 for e in ETFS}
        X = np.column_stack([np.ones(len(Y)), np.array(X)])
        b = np.linalg.lstsq(X, np.array(Y), rcond=None)[0][1:]
        return {e: max(0.0, float(bk)) for e, bk in zip(ETFS, b)}

    start = next(i for i, d in enumerate(days) if d >= START)
    rebal = list(range(start, T - 1, spec["rebal"]))
    rebal_set = set(rebal)

    # ---- the tradable book ----
    equity = CAPITAL
    pos = np.zeros(N)                         # dollars in each fund
    hedge = {e: 0.0 for e in ETFS}            # dollars short in each ETF
    pending = None                            # (targets, betas, dv at signal) to trade at the next close
    book, rfs, book_days, costs_paid, turnover = [], [], [], 0.0, 0.0
    long_only, ew_univ, basket, dec_spread = [], [], [], []
    held_counts, hedge_hist = [], []
    cur_sel, cur_elig, cur_dec = None, None, None
    held_since: dict[int, int] = {}          # fund -> day index it was bought
    for t in range(start, T):
        if t > start:
            pnl = pos @ RET[:, t] + (equity - pos.sum()) * rf[t] - sum(hedge[e] * ETF_RET[e][t] for e in ETFS)
            lo_pnl = pos @ RET[:, t] + (equity - pos.sum()) * rf[t]
            pos = pos * (1 + RET[:, t])
            for e in ETFS:
                hedge[e] *= 1 + ETF_RET[e][t]
            prev = equity
            equity += pnl
            book_pnl_today = pnl
            book.append(pnl / prev)
            long_only.append(lo_pnl / prev)
            rfs.append(rf[t])
            book_days.append(days[t])
            if cur_sel is not None:            # diagnostics: equal-weight daily returns
                u = RET[cur_elig, t].mean() if cur_elig.any() else 0.0
                b = RET[cur_sel, t].mean() if cur_sel.any() else u
                ew_univ.append(u)
                basket.append(b)
                bot, top = cur_dec
                dec_spread.append(RET[bot, t].mean() - RET[top, t].mean() if bot.any() and top.any() else 0.0)
            else:
                ew_univ.append(0.0); basket.append(0.0); dec_spread.append(0.0)
        if pending is not None and t >= pending_at:   # trade at this close
            sel, keep, new, betas, mdv_sig, diag = pending
            cur_sel, cur_elig, cur_dec = diag        # diagnostics switch on the same close the book trades
            target = np.zeros(N)
            if spec["resize"]:
                target[sel] = equity / N_LONG
            else:                                # held funds keep their dollars; new ones get 1/20 of equity
                target[keep] = pos[keep]
                target[new] = equity / N_LONG
            held_since = {**{int(i): held_since.get(int(i), t) for i in keep}, **{int(i): t for i in new}}
            mdv_now = med_dv(t)
            spread = np.where(target > 0, half_spread(np.nan_to_num(mdv_sig)), half_spread(np.nan_to_num(mdv_now)))
            trade = np.abs(target - pos)
            c = float(trade @ spread)
            new_h = {e: betas[e] * target.sum() for e in ETFS}
            c_cef = c
            c += sum(abs(new_h[e] - hedge[e]) for e in ETFS) * 0.0001
            if book:                           # costs are paid at this close: they come out of today's return
                prev = equity - book_pnl_today
                book[-1] -= c / prev
                long_only[-1] -= c_cef / prev
            equity -= c
            costs_paid += c / equity
            turnover += trade.sum() / equity
            pos, hedge = target, new_h
            held_counts.append(int(len(sel)))
            hedge_hist.append({"day": days[t], **{e: round(betas[e], 3) for e in ETFS}})
            pending = None
        if t in rebal_set:
            z, elig, mdv = signal(t)
            if spec["resize"]:
                keep = np.array([], int)
            else:
                keep = np.array([i for i in held_since
                                 if elig[i] and z[i] < spec["z_exit"] and t - held_since[i] < spec["max_hold"]], int)
            order = [i for i in np.argsort(np.where(elig, z, np.inf))
                     if elig[i] and z[i] <= spec["z_entry"] and (spec["resize"] or i not in held_since)][:N_LONG - len(keep)]
            new = np.array(order, int)
            sel = np.concatenate([keep, new]).astype(int)
            betas = hedge_betas(sel, t) if len(sel) else {e: 0.0 for e in ETFS}
            sel_mask = np.zeros(N, bool); sel_mask[sel] = True
            ez = np.where(elig)[0]
            k = max(1, len(ez) // 10)
            srt = ez[np.argsort(z[ez])]
            bot = np.zeros(N, bool); bot[srt[:k]] = True
            top = np.zeros(N, bool); top[srt[-k:]] = True
            pending = (sel, keep, new, betas, mdv, (sel_mask, elig.copy(), (bot, top)))
            pending_at = t + a.lag

    book, rfs, long_only = np.array(book), np.array(rfs), np.array(long_only)
    spread = np.array(basket) - np.array(ew_univ)
    dec_spread = np.array(dec_spread)
    bd = np.array(book_days)
    res = {"spec": a.spec, "doc": spec["doc"], "trials": spec["trials"], "cost_multiplier": a.cost_mult,
           "lag": a.lag, "clip": a.clip,
           "universe": {"candidates": len(tickers), "funds_with_price_and_nav": N, "skipped": skipped},
           "avg_funds_held": float(np.mean(held_counts)), "rebalances": len(held_counts),
           "costs_paid_pct_equity_per_year": costs_paid / (len(book) / 252),
           "annual_turnover_x_equity": turnover / (len(book) / 252),
           "hedge_betas_last": hedge_hist[-1] if hedge_hist else None,
           "hedge_beta_avg": {e: float(np.mean([h[e] for h in hedge_hist])) for e in ETFS},
           "periods": {}}
    for name, (lo, hi) in PERIODS.items():
        m = (bd >= lo) & (bd <= hi)
        res["periods"][name] = {
            "hedged_book": perf(book[m], rfs[m]),
            "long_only_unhedged": perf(long_only[m], rfs[m]),
            "basket_minus_universe": {"ann_mean": float(spread[m].mean() * 252) if m.any() else 0.0, "nw_t": nw_t(spread[m])},
            "decile_spread": {"ann_mean": float(dec_spread[m].mean() * 252) if m.any() else 0.0, "nw_t": nw_t(dec_spread[m])},
        }
    full = (bd >= "2010-01-01")
    res["deflated_sharpe"] = float(deflated_sharpe(list(book[full] - rfs[full]), spec["trials"]))
    res["by_year"] = {}
    for y in sorted({d[:4] for d in book_days}):
        m = np.array([d[:4] == y for d in book_days])
        res["by_year"][y] = {"hedged": round(float(np.prod(1 + book[m]) - 1), 4),
                             "long_only": round(float(np.prod(1 + long_only[m]) - 1), 4),
                             "basket_minus_universe": round(float(spread[m].sum()), 4)}
    P = res["periods"]
    w1 = P["2010-2026 (full)"]["basket_minus_universe"]["nw_t"] >= 2.0 and P["2018-2026 (out-of-sample)"]["basket_minus_universe"]["ann_mean"] > 0
    w2 = (P["2014-2026 (R0 window)"]["hedged_book"].get("sharpe_excess", 0.0) >= R0_SHARPE_2014_2026
          and P["2018-2026 (out-of-sample)"]["hedged_book"].get("sharpe_excess", 0.0) >= 0.5)
    w3 = res["deflated_sharpe"] >= 0.95
    dead = P["2010-2026 (full)"]["basket_minus_universe"]["nw_t"] < 1.5 or P["2010-2026 (full)"]["hedged_book"].get("sharpe_excess", 0.0) < 0.3
    res["verdict"] = {"W1_signal_real": w1, "W2_tradable_book": w2, "W3_deflated_sharpe": w3,
                      "pass": w1 and w2 and w3, "dead": dead}
    print(json.dumps({k: v for k, v in res.items() if k != "by_year"}, indent=1))
    for y, v in res["by_year"].items():
        print(y, v)
    if a.out:
        a.out.write_text(json.dumps(res, indent=2) + "\n")


if __name__ == "__main__":
    main()
