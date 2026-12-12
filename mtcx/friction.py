"""Realistic frictions for illiquid stocks, on top of the framework's SimBroker.

The framework's SimBroker (engine/mtc/brokers/sim.py) already models a half spread, square-root
impact, a per-bar volume cap, partial fills and day-order expiry. It is founder-owned code, so
this subclass adds what small caps need without changing it:

- **Spread by liquidity tier.** One flat half spread is far too cheap for a stock trading
  $100k a day. The half spread here comes from the stock's trailing 20-day average dollar volume
  (bars before the fill only), with a floor of half a cent per share.
- **Participation cap against trailing ADV.** A fill is capped at `adv_participation` x the
  trailing average daily volume as well as `participation` x the fill bar's own volume.
- **Halts.** A day order that could not trade in its session (the stock has no bar in that
  session, or the bar has zero volume) is cancelled, not filled at the reopen days later.
- **Short borrow.** A sale that would open or add to a short is refused unless the stock passes a
  borrow proxy (price and liquidity floors); open shorts accrue a borrow fee every session,
  charged as a fee on the fill that covers them.

Everything is estimated from bars the broker has already seen, so it never uses future data.
"""
from __future__ import annotations

import bisect
import math
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import datetime

from mtc.brokers.sim import SimBroker
from mtc.types import Bar, Fill, Side

# (max trailing $ADV, half spread in bps). The last tier applies above every threshold.
DEFAULT_TIERS: tuple[tuple[float, float], ...] = ((250_000, 100.0), (1_000_000, 60.0), (5_000_000, 30.0), (math.inf, 10.0))


@dataclass
class BorrowModel:
    min_price: float = 2.0              # below this, assume no borrow is available
    min_dollar_adv: float = 250_000     # below this, assume no borrow is available
    fee_annual: float = 0.25            # hard-to-borrow fee, fraction of notional per year
    easy_price: float = 10.0            # at or above this price AND easy_dollar_adv: easy to borrow
    easy_dollar_adv: float = 5_000_000
    easy_fee_annual: float = 0.01


@dataclass
class FrictionStats:
    halt_cancels: int = 0
    borrow_rejects: int = 0
    borrow_fees: float = 0.0
    capped_fills: int = 0               # fills smaller than the remaining order because of the caps
    spread_cost: float = 0.0            # dollars paid in half spread on market orders
    by_tier: dict = field(default_factory=lambda: defaultdict(int))


class FrictionBroker(SimBroker):
    name = "friction"

    def __init__(self, firm, adv_participation: float = 0.02, tiers=DEFAULT_TIERS,
                 borrow: BorrowModel | None = None, adv_days: int = 20):
        super().__init__(firm)
        self.adv_participation = adv_participation
        self.tiers = tuple(tiers)
        self.borrow = borrow or BorrowModel()
        self.stats = FrictionStats()
        self._sessions: list[datetime] = []                 # distinct bar timestamps seen, sorted
        self._dv: dict[str, deque] = defaultdict(lambda: deque(maxlen=adv_days))
        self._close: dict[str, float] = {}
        self._pos: dict[tuple[str, str], float] = defaultdict(float)
        self._accrued: dict[tuple[str, str], float] = defaultdict(float)
        self._shorts: dict[str, set[str]] = defaultdict(set)     # symbol -> strategies short it

    # ---- estimates from earlier bars only --------------------------------------------------
    def dollar_adv(self, symbol: str) -> float | None:
        d = self._dv.get(symbol)
        return sum(d) / len(d) if d else None

    def half_spread_for(self, symbol: str, price: float) -> float:
        """Half spread as a fraction of price, from the trailing dollar volume tier."""
        dv = self.dollar_adv(symbol)
        bps = self.tiers[0][1]                              # unknown liquidity: the widest tier
        if dv is not None:
            for limit, b in self.tiers:
                if dv <= limit:
                    bps = b
                    break
        half_cent = 0.005 / price if price > 0 else 0.0
        return max(bps / 1e4, half_cent)

    def borrowable(self, symbol: str) -> bool:
        px, dv = self._close.get(symbol), self.dollar_adv(symbol)
        return px is not None and dv is not None and px >= self.borrow.min_price and dv >= self.borrow.min_dollar_adv

    def borrow_rate(self, symbol: str) -> float:
        px, dv = self._close.get(symbol, 0.0), self.dollar_adv(symbol) or 0.0
        if px >= self.borrow.easy_price and dv >= self.borrow.easy_dollar_adv:
            return self.borrow.easy_fee_annual
        return self.borrow.fee_annual

    # ---- SimBroker hooks -------------------------------------------------------------------
    def _cap(self, bar: Bar) -> float:
        if not bar.volume or bar.volume <= 0:
            return 0.0                                      # no trading: treat as halted
        cap = self.participation * bar.volume
        st = self.state.get(bar.symbol)
        adv = st.adv if st is not None and st.adv else bar.volume
        return min(cap, self.adv_participation * adv)

    def _try(self, w, bar, st, cap_left):
        o = w.order
        if o.side is Side.SELL:
            pos = self._pos[(o.strategy, o.symbol)]
            short_part = w.left - max(pos, 0.0)
            if short_part > 1e-9 and not self.borrowable(o.symbol):
                self.stats.borrow_rejects += 1
                allowed = max(pos, 0.0)                     # may still close a long
                if allowed <= 1e-9:
                    return 0.0, 0.0
                cap_left = min(cap_left, allowed)
        if o.limit is None:
            self.half_spread_now = self.half_spread_for(o.symbol, bar.open)
            self.half_spread, saved = self.half_spread_now, self.half_spread
            try:
                qty, px = super()._try(w, bar, st, cap_left)
            finally:
                self.half_spread = saved
            if qty > 0:
                self.stats.spread_cost += qty * bar.open * self.half_spread_now
        else:
            qty, px = super()._try(w, bar, st, cap_left)
        if 1e-9 < qty < w.left - 1e-9:
            self.stats.capped_fills += 1
        return qty, px

    def on_bar(self, bar: Bar) -> list[Fill]:
        if not self._sessions or bar.ts > self._sessions[-1]:
            self._sessions.append(bar.ts)
        self._cancel_missed_sessions(bar)
        self._accrue_borrow(bar.symbol)
        fills = super().on_bar(bar)
        out = []
        for f in fills:
            key = (f.strategy, f.symbol)
            before = self._pos[key]
            fee = f.fee
            if f.side is Side.BUY and before < 0:            # covering: pay the accrued borrow
                covered = min(f.qty, -before)
                share = covered / -before
                charge = self._accrued[key] * share
                self._accrued[key] -= charge
                fee += charge
                self.stats.borrow_fees += charge
            self._pos[key] = before + f.signed_qty
            if self._pos[key] < -1e-9:
                self._shorts[f.symbol].add(f.strategy)
            else:
                self._shorts[f.symbol].discard(f.strategy)
            out.append(Fill(f.order_id, f.strategy, f.symbol, f.side, f.qty, f.price, fee, f.ts) if fee != f.fee else f)
        if bar.volume and bar.volume > 0 and bar.close > 0:
            self._dv[bar.symbol].append(bar.close * bar.volume)
        self._close[bar.symbol] = bar.close
        return out

    def _cancel_missed_sessions(self, bar: Bar) -> None:
        """A day order whose first eligible session passed without a bar in its stock is cancelled."""
        keep = []
        for w in self.pending.get(bar.symbol, []):
            i = bisect.bisect_right(self._sessions, w.order.ts) if w.order.ts else 0
            missed = i < len(self._sessions) and self._sessions[i] < bar.ts and w.bars_seen == 0
            if missed:
                self._cancelled.append(w.order.id)
                self.stats.halt_cancels += 1
            else:
                keep.append(w)
        self.pending[bar.symbol] = keep

    def _accrue_borrow(self, symbol: str) -> None:
        strategies = self._shorts.get(symbol)
        px = self._close.get(symbol)
        if not strategies or px is None:
            return
        rate = self.borrow_rate(symbol)
        for strat in strategies:
            q = self._pos[(strat, symbol)]
            if q < 0:
                self._accrued[(strat, symbol)] += -q * px * rate / 252
