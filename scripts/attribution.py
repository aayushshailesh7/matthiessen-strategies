"""P&L by symbol from a backtest ledger (mtcx.backtest --ledger FILE), to see what drives a result.

    python scripts/attribution.py LEDGER.db STRATEGY PRICES_DIR [--top 10]

Per symbol: cash from fills (sells minus buys minus fees) plus any open position at the last close.
Also prints how much of the total the top names carry and each top name's largest one-day move
in the price file (a large spike that reverses is a sign of a data error, not a trade).
"""
from __future__ import annotations

import argparse
import sqlite3
from collections import defaultdict
from pathlib import Path


def last_close_and_max_move(path: Path):
    rows = path.read_text().strip().splitlines()[1:]
    closes = [float(r.split(",")[4]) for r in rows if r]
    days = [r.split(",")[0][:10] for r in rows if r]
    best = (0.0, None)
    for i in range(1, len(closes)):
        if closes[i - 1] > 0:
            m = closes[i] / closes[i - 1] - 1
            if abs(m) > abs(best[0]):
                best = (m, days[i])
    return (closes[-1] if closes else 0.0), best


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("db")
    p.add_argument("strategy")
    p.add_argument("prices", type=Path)
    p.add_argument("--top", type=int, default=10)
    a = p.parse_args(argv)
    db = sqlite3.connect(a.db)
    cash, qty, trades = defaultdict(float), defaultdict(float), defaultdict(int)
    for sym, side, q, px, fee in db.execute(
            "SELECT symbol, side, qty, price, fee FROM fills WHERE strategy=?", (a.strategy,)):
        sgn = 1 if side == "sell" else -1
        cash[sym] += sgn * q * px - fee
        qty[sym] -= sgn * q
        trades[sym] += 1
    pnl = {}
    info = {}
    for sym in cash:
        last, move = last_close_and_max_move(a.prices / f"{sym}.csv")
        pnl[sym] = cash[sym] + qty[sym] * last
        info[sym] = move
    total = sum(pnl.values())
    ranked = sorted(pnl.items(), key=lambda kv: kv[1], reverse=True)
    print(f"{a.strategy}: {len(pnl)} symbols, total P&L ${total:,.0f}")
    for title, part in (("best", ranked[:a.top]), ("worst", ranked[-a.top:][::-1])):
        print(f"\n{title} {a.top}:")
        for sym, v in part:
            m, d = info[sym]
            print(f"  {sym:<7} ${v:>10,.0f}  fills {trades[sym]:>3}  largest one-day move {m:+.0%} on {d}")
    for k in (1, 5, 10):
        s = sum(v for _, v in ranked[:k])
        print(f"top {k:>2} names: ${s:,.0f} ({s / total:.0%} of total)" if total else "")
    wo = total - sum(v for _, v in ranked[:5])
    print(f"total without the best 5 names: ${wo:,.0f}")


if __name__ == "__main__":
    main()
