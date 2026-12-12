"""Strategies on synthetic data, run through the framework's real Engine with FrictionBroker."""
import tempfile
import unittest
from datetime import datetime, time, timedelta
from pathlib import Path

from mtc.config import FirmConfig, Limits, StrategyConfig
from mtc.engine import Engine
from mtc.ledger import Ledger
from mtc.types import Bar

from mtcx.friction import FrictionBroker
from mtcx.memstore import MemorySignals


def days(n, start=datetime(2024, 1, 1)):
    out, d = [], start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.replace(hour=16))
        d += timedelta(days=1)
    return out


def engine(name, path, params, signals):
    firm = FirmConfig(execution="realistic", fee_bps=0, slippage_bps=1, participation=1.0, impact_coef=0.0)
    firm.strategies[name] = StrategyConfig(name, path, "t", "backtest", params=params,
                                           limits=Limits(max_position=1e6, max_order_qty=1e6, max_gross=1e6,
                                                         daily_loss_limit=1e6, max_orders_per_min=1000))
    tmp = Path(tempfile.mkdtemp())
    return Engine(firm, FrictionBroker(firm, adv_participation=1.0), Ledger(":memory:"), state_dir=tmp, signals=signals)


def flat_bars(symbols, dts, px=10.0, jump=None):
    """jump: {(symbol, index): new price from that bar on}"""
    out, price = [], {s: px for s in symbols}
    for i, ts in enumerate(dts):
        for s in symbols:
            if jump and (s, i) in jump:
                price[s] = jump[(s, i)]
            p = price[s]
            out.append(Bar(s, ts, p, p, p, p, 1_000_000))
    return out


class TestEventHold(unittest.TestCase):
    P = "mtcx.strategies.event_hold:EventHold"

    def test_event_after_close_trades_next_open_and_exits_after_hold(self):
        dts = days(40)
        sig = MemorySignals()
        ev = datetime.combine(dts[25].date(), time(16, 5))         # public after day 25's close
        sig.add("AAA", "crash", ev, -0.25)
        eng = engine("c4", self.P, {"kind": "crash", "side": 1, "dollars_per_name": 1000, "hold_days": 5}, sig)
        eng.run(flat_bars(["AAA", "BBB"], dts, jump={("AAA", 26): 12.0}))
        buys = [f for f in eng.ledger.fills("c4") if f[3] == "buy"]
        sells = [f for f in eng.ledger.fills("c4") if f[3] == "sell"]
        self.assertTrue(buys and sells)
        self.assertEqual(buys[0][7][:10], dts[26].date().isoformat())  # filled at day 26's open
        self.assertAlmostEqual(buys[0][5], 12.0 * 1.001, places=4)    # new open + 10 bp ($12M a day tier)
        self.assertEqual(sells[0][7][:10], dts[31].date().isoformat())
        self.assertEqual(eng.ledger.position("c4", "AAA"), 0)

    def test_no_lookahead_signal_is_not_seen_before_its_ts(self):
        dts = days(40)
        sig = MemorySignals()
        sig.add("AAA", "crash", datetime.combine(dts[30].date(), time(16, 5)), -0.3)
        eng = engine("c4", self.P, {"kind": "crash", "side": 1, "dollars_per_name": 1000, "hold_days": 5}, sig)
        eng.run(flat_bars(["AAA"], dts[:31]))                        # stop at day 30's close
        self.assertEqual(eng.ledger.fills("c4"), [])

    def test_short_side(self):
        dts = days(40)
        sig = MemorySignals()
        sig.add("AAA", "offering", datetime.combine(dts[25].date(), time(7, 0)), 1.0)   # pre-market
        eng = engine("c3", self.P, {"kind": "offering", "side": -1, "dollars_per_name": 1000, "hold_days": 3}, sig)
        eng.run(flat_bars(["AAA"], dts))
        fills = eng.ledger.fills("c3")
        self.assertEqual(fills[0][3], "sell")
        self.assertEqual(fills[0][7][:10], dts[25].date().isoformat())  # same day's open
        self.assertEqual(eng.ledger.position("c3", "AAA"), 0)


class TestBelowCash(unittest.TestCase):
    P = "mtcx.strategies.below_cash:BelowCash"

    def test_monthly_picks_lowest_ratios_and_exits_dropouts(self):
        dts = days(70)                                               # Jan to early April 2024
        firsts = [d for i, d in enumerate(dts) if i == 0 or d.month != dts[i - 1].month]
        sig = MemorySignals()
        feb, mar = firsts[1], firsts[2]
        nine = lambda d: datetime.combine(d.date(), time(9, 0))
        sig.add("AAA", "below_cash", nine(feb), 0.5)
        sig.add("BBB", "below_cash", nine(feb), 0.8)
        sig.add("CCC", "below_cash", nine(feb), 1.4)                # not below cash
        sig.add("BBB", "below_cash", nine(mar), 0.7)                # AAA drops out in March
        eng = engine("c1", self.P, {"dollars_per_name": 1000, "max_names": 1}, sig)
        eng.run(flat_bars(["AAA", "BBB", "CCC"], dts))
        f = eng.ledger.fills("c1")
        # April has no fresh screen, so BBB is sold too: no stale data is ever traded on.
        self.assertEqual([(x[2], x[3]) for x in f], [("AAA", "buy"), ("AAA", "sell"), ("BBB", "buy"), ("BBB", "sell")])
        self.assertEqual(f[0][7][:10], feb.date().isoformat())
        self.assertEqual(f[1][7][:10], mar.date().isoformat())
        self.assertEqual(f[3][7][:10], firsts[3].date().isoformat())


if __name__ == "__main__":
    unittest.main()
