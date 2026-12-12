"""Split one symbol's P&L out of a strategy's book.

A strategy that parks its unused cash in an index (mtcx.strategies.pead_core) holds two
sleeves: the signal's positions and the index. Its ledger has one equity curve. To judge the
signal on its own (paper stop rule, tracking), take the index sleeve out:

    index P&L at a day's close = cash paid and received on its fills up to that day
                                 + shares held after them x that day's close

Fill rows are the framework ledger's: (order_id, strategy, symbol, side, qty, price, fee, ts, mode).
"""
from __future__ import annotations

from pathlib import Path

from mtc.data import read_symbol


def closes(prices: Path, symbol: str) -> dict[str, float]:
    """Daily closes by ISO date from the same price file the engine was fed."""
    return {b.ts.date().isoformat(): b.close for b in read_symbol(prices / f"{symbol}.csv", symbol)}


def symbol_pnl(fills, symbol: str, close_by_day: dict[str, float], days: list[str]) -> list[float]:
    """Cumulative P&L of `symbol` at each day's close, for days in ascending ISO order."""
    mine = sorted((f for f in fills if f[2] == symbol), key=lambda f: f[7])
    out, cash, pos, i, last = [], 0.0, 0.0, 0, None
    for d in days:
        while i < len(mine) and mine[i][7][:10] <= d:
            _, _, _, side, qty, price, fee, _, *_ = mine[i]
            sign = 1 if side == "buy" else -1
            pos += sign * qty
            cash -= sign * qty * price + fee
            i += 1
        last = close_by_day.get(d, last)
        out.append(cash + (pos * last if pos and last is not None else 0.0))
    return out
