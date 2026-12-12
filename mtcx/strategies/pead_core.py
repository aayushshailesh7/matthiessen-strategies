"""C2 with its unused cash in an index: the framework's PEAD, plus a core holding.

The signal's trades are exactly the framework PEAD's (`strategies.pead:PEAD`, unchanged). At each
close the strategy also targets

    core shares = floor((core_capital - dollars held by PEAD's book) / core price)

so the allocation is always about fully invested: what the signal does not use sits in the core
ETF (SPY) instead of cash. The core is re-sized only when it is more than core_band away from
that target, so it trades only when the signal's book changes materially.

Returns targets only; the framework's gateway, risk checks and broker do everything else.

Extra params (on top of PEAD's):
  core_symbol    ETF that holds the unused cash        "SPY"
  core_capital   the allocation the book should fill   20000
  core_band      re-size when this far off the target   0.05

Why: DECISIONS.md D-017/D-018. With $250 a name the signal uses about half of $20,000; idle cash
earning nothing made the book trail the S&P 500 even when the signal itself did not.
"""
from __future__ import annotations

import math

from strategies.pead import PEAD


class PEADWithCore(PEAD):
    def __init__(self, name, params=None):
        super().__init__(name, params)
        p = self.params
        self.core = str(p.get("core_symbol", "SPY")).upper()
        self.core_capital = float(p.get("core_capital", 20_000))
        self.core_band = float(p.get("core_band", 0.05))

    def _book_dollars(self, bars, ctx) -> float:
        total = 0.0
        for sym, (shares, _) in self._held.items():
            b = bars.get(sym) or (ctx.bars(sym, 1) or [None])[-1]
            if b is not None:
                total += abs(shares) * b.close
        return total

    def on_bars(self, ts, bars, ctx):
        targets = dict(super().on_bars(ts, bars, ctx) or {})
        targets.pop(self.core, None)         # the signal never trades the core symbol
        b = bars.get(self.core)
        if b is None or b.close <= 0:
            return targets
        want = max(math.floor((self.core_capital - self._book_dollars(bars, ctx)) / b.close), 0)
        have = ctx.position(self.core)
        if abs(want - have) > self.core_band * max(want, 1) or (want == 0 and have != 0):
            targets[self.core] = want
        return targets
