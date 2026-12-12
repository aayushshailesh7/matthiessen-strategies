"""Buy (or short) a fixed dollar amount after an event signal, hold N sessions, then exit.

Used by C3 (dilution short: kind "offering", side -1) and C4 (micro-cap overreaction: kind
"crash", side +1). Events are point-in-time signals (see mtcx/prep.py): `ts` is when the event
was public, so an event that arrives before 09:25 is traded at that day's open (pre_open), and
one that arrives during the session is traded at the next open.

Returns target positions only. Params (config TOML):
  kind              signal kind                                   required
  side              +1 long, -1 short                             +1
  dollars_per_name  position size in dollars                      500
  hold_days         sessions to hold                              5
  max_names         most positions at once                        20
  max_signal_age_days  ignore events older than this when seen    3
"""
from __future__ import annotations

import math
from datetime import timedelta

from mtc.strategy import Strategy


class EventHold(Strategy):
    cross_sectional = True
    history = 5

    def __init__(self, name, params=None):
        super().__init__(name, params)
        p = self.params
        self.kind = str(p["kind"])
        self.side = 1 if float(p.get("side", 1)) >= 0 else -1
        self.dollars = float(p.get("dollars_per_name", 500))
        self.hold_days = int(p.get("hold_days", 5))
        self.max_names = int(p.get("max_names", 20))
        self.max_age = timedelta(days=float(p.get("max_signal_age_days", 3)))
        self._known: set[str] = set()
        self._handled: dict[str, object] = {}      # symbol -> ts of the newest event handled
        self._held: dict[str, list] = {}            # symbol -> [target shares, sessions held]
        self._closing: set[str] = set()

    def _new_events(self, now, ctx):
        out = []
        for sym in self._known:
            for ts, value, meta in ctx.signals(sym, self.kind, self.max_age):
                if ts <= now and (sym not in self._handled or ts > self._handled[sym]):
                    out.append((ts, sym, value))
                    self._handled[sym] = ts
        out.sort(key=lambda e: (e[0], e[1]))
        return out

    def _open(self, events, ctx, targets):
        for _, sym, _ in events:
            if sym in self._held or sym in self._closing or len(self._held) >= self.max_names:
                continue
            last = ctx.bars(sym, 1)
            if not last or last[-1].close <= 0:
                continue
            shares = math.floor(self.dollars / last[-1].close)
            if shares > 0:
                self._held[sym] = [self.side * shares, 0]
                targets[sym] = self.side * shares

    def pre_open(self, ts, ctx):
        if not self._known:
            return None
        targets = {}
        self._open(self._new_events(ts, ctx), ctx, targets)
        return targets or None

    def on_bars(self, ts, bars, ctx):
        self._known.update(bars)
        targets = {}
        for sym in list(self._closing):
            if ctx.position(sym) == 0:
                self._closing.discard(sym)
            else:
                targets[sym] = 0
        for sym in list(self._held):
            if sym not in bars:
                continue
            h = self._held[sym]
            h[1] += 1
            never_filled = h[1] == 1 and ctx.position(sym) == 0
            if h[1] >= self.hold_days or never_filled:
                del self._held[sym]
                if not never_filled:
                    self._closing.add(sym)
                    targets[sym] = 0
                else:
                    targets[sym] = 0                    # cancel the wish; nothing to close
        self._open(self._new_events(ts, ctx), ctx, targets)
        for sym, (shares, _) in self._held.items():
            targets[sym] = shares
        return targets
