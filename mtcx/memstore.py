"""In-memory signal store with the same query() as the framework's SignalStore.

Backtests over thousands of symbols query signals millions of times; SQLite is too slow for
that. Signals are loaded once and searched with bisect. Same rule as the framework: a signal's
`ts` is when it became usable (public time + latency), and `query` never returns anything
stamped after `end` (the engine passes the current bar time as `end`).
"""
from __future__ import annotations

import bisect
import gzip
import pickle
from collections import defaultdict
from datetime import datetime
from pathlib import Path


class MemorySignals:
    def __init__(self):
        self._ts: dict[tuple[str, str], list[datetime]] = defaultdict(list)
        self._rows: dict[tuple[str, str], list[tuple[datetime, float, dict]]] = defaultdict(list)
        self._sorted = True

    def add(self, symbol: str, kind: str, ts: datetime, value: float, meta: dict | None = None) -> None:
        key = (symbol.upper(), kind)
        self._ts[key].append(ts)
        self._rows[key].append((ts, float(value), meta or {}))
        self._sorted = False

    def _sort(self) -> None:
        for key, rows in self._rows.items():
            rows.sort(key=lambda r: r[0])
            self._ts[key] = [r[0] for r in rows]
        self._sorted = True

    def query(self, symbol: str, kind: str, start, end) -> list[tuple[datetime, float, dict]]:
        """Signals with start <= ts <= end, oldest first."""
        if not self._sorted:
            self._sort()
        key = (symbol.upper(), kind)
        ts = self._ts.get(key)
        if not ts:
            return []
        lo = bisect.bisect_left(ts, start)
        hi = bisect.bisect_right(ts, end)
        return self._rows[key][lo:hi]

    def kinds(self) -> dict[str, int]:
        out: dict[str, int] = defaultdict(int)
        for (_, kind), rows in self._rows.items():
            out[kind] += len(rows)
        return dict(out)

    def symbols(self, kind: str | None = None) -> set[str]:
        return {s for (s, k), rows in self._rows.items() if rows and (kind is None or k == kind)}

    def merge(self, other: "MemorySignals") -> "MemorySignals":
        for key, rows in other._rows.items():
            for ts, v, m in rows:
                self.add(key[0], key[1], ts, v, m)
        return self

    # ---- persistence ------------------------------------------------------------------
    def save(self, path: str | Path) -> None:
        if not self._sorted:
            self._sort()
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(path, "wb") as f:
            pickle.dump(dict(self._rows), f, protocol=pickle.HIGHEST_PROTOCOL)

    @classmethod
    def load(cls, path: str | Path) -> "MemorySignals":
        m = cls()
        with gzip.open(path, "rb") as f:
            rows = pickle.load(f)
        for key, r in rows.items():
            m._rows[key] = list(r)
            m._ts[key] = [x[0] for x in r]
        m._sorted = True
        return m

    @classmethod
    def from_signal_store(cls, path: str | Path, kinds: list[str]) -> "MemorySignals":
        """Load signals of the given kinds from a framework SignalStore SQLite file."""
        import json
        import sqlite3
        m = cls()
        db = sqlite3.connect(str(path))
        q = "SELECT symbol, kind, ts, value, meta FROM signals WHERE kind IN (%s)" % ",".join("?" * len(kinds))
        for sym, kind, ts, value, meta in db.execute(q, kinds):
            m.add(sym, kind, datetime.fromisoformat(ts), value, json.loads(meta) if meta else {})
        db.close()
        m._sort()
        return m
