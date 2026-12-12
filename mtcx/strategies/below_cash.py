"""C1: hold small biotechs whose market value is below their net cash. Rebalanced monthly.

The screen is computed point-in-time by mtcx/prep.py and arrives as a signal of kind
"below_cash" stamped 09:00 on the first trading day of each month, with
value = market cap / net cash (market cap from the previous close, net cash from the latest
10-Q/10-K accepted before then). This strategy only picks from it and sizes positions.

Params:
  kind              "below_cash"
  max_ratio         buy when 0 < market cap / net cash < max_ratio        1.0
  dollars_per_name  position size                                         1000
  max_names         most positions held                                   20
"""
from __future__ import annotations

import math
from datetime import timedelta

from mtc.strategy import Strategy


class BelowCash(Strategy):
    cross_sectional = True
    history = 5

    def __init__(self, name, params=None):
        super().__init__(name, params)
        p = self.params
        self.kind = str(p.get("kind", "below_cash"))
        self.max_ratio = float(p.get("max_ratio", 1.0))
        self.dollars = float(p.get("dollars_per_name", 1000))
        self.max_names = int(p.get("max_names", 20))
        self._known: set[str] = set()
        self._month = None
        self._targets: dict[str, float] = {}

    def pre_open(self, ts, ctx):
        if (ts.year, ts.month) == self._month or not self._known:
            return None
        self._month = (ts.year, ts.month)
        picks = []
        for sym in self._known:
            rows = [r for r in ctx.signals(sym, self.kind, timedelta(days=3)) if r[0] <= ts]
            if rows:
                ratio = rows[-1][1]
                if 0 < ratio < self.max_ratio:
                    picks.append((ratio, sym))
        picks.sort()
        chosen = {sym for _, sym in picks[: self.max_names]}
        new = {}
        for sym in chosen:
            if sym in self._targets and self._targets[sym] != 0:
                new[sym] = self._targets[sym]           # keep the share count: no churn
                continue
            last = ctx.bars(sym, 1)
            if last and last[-1].close > 0:
                shares = math.floor(self.dollars / last[-1].close)
                if shares > 0:
                    new[sym] = shares
        out = dict(new)
        for sym in self._targets:
            if sym not in new:
                out[sym] = 0
        self._targets = {s: q for s, q in out.items() if q != 0}
        self._exits = {s for s, q in out.items() if q == 0}
        return out

    def on_bars(self, ts, bars, ctx):
        self._known.update(bars)
        out = dict(self._targets)
        for sym in list(getattr(self, "_exits", set())):
            if ctx.position(sym) == 0:
                self._exits.discard(sym)
            else:
                out[sym] = 0
        return out or None
