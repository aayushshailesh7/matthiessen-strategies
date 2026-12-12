import unittest
from datetime import datetime, timedelta

from mtc.config import FirmConfig
from mtc.types import Bar, Order, Side

from mtcx.friction import BorrowModel, FrictionBroker


def firm():
    return FirmConfig(execution="realistic", slippage_bps=2.0, fee_bps=0.0, participation=0.10, impact_coef=0.0)


def bar(sym, day, px=10.0, vol=100_000, o=None):
    ts = datetime(2024, 1, 1, 16) + timedelta(days=day)
    return Bar(sym, ts, o if o is not None else px, px * 1.01, px * 0.99, px, vol)


def warm(b, sym, days, px=10.0, vol=100_000):
    for d in range(days):
        b.on_bar(bar(sym, d, px, vol))
        b.on_bar(bar("SPY", d, 400, 1e7))


class TestFriction(unittest.TestCase):
    def test_halted_session_cancels_instead_of_filling_at_reopen(self):
        b = FrictionBroker(firm())
        warm(b, "AAA", 25)
        o = Order("s", "AAA", Side.BUY, 10, ts=datetime(2024, 1, 25, 16))
        b.submit(o)
        b.on_bar(bar("SPY", 25, 400, 1e7))           # a session passes with no AAA bar: halted
        fills = b.on_bar(bar("AAA", 26, 5.0))        # reopens far lower
        self.assertEqual(fills, [])
        self.assertIn(o.id, b.drain_cancels())
        self.assertEqual(b.stats.halt_cancels, 1)

    def test_zero_volume_bar_does_not_fill(self):
        b = FrictionBroker(firm())
        warm(b, "AAA", 25)
        b.submit(Order("s", "AAA", Side.BUY, 10, ts=datetime(2024, 1, 25, 16)))
        self.assertEqual(b.on_bar(bar("AAA", 25, 10.0, vol=0)), [])

    def test_participation_cap_against_trailing_adv(self):
        b = FrictionBroker(firm(), adv_participation=0.02)
        warm(b, "AAA", 25, vol=10_000)               # ADV 10k shares -> cap 200 shares a day
        b.submit(Order("s", "AAA", Side.BUY, 1000, ts=datetime(2024, 1, 25, 16)))
        fills = b.on_bar(bar("AAA", 25, vol=10_000))
        self.assertAlmostEqual(sum(f.qty for f in fills), 200, delta=1)
        self.assertEqual(b.stats.capped_fills, 1)

    def test_illiquid_stock_pays_wider_spread(self):
        b = FrictionBroker(firm())
        warm(b, "LIQ", 25, px=10, vol=1_000_000)     # $10M a day -> 10 bps
        warm(b, "ILQ", 25, px=10, vol=10_000)        # $100k a day -> 100 bps
        self.assertAlmostEqual(b.half_spread_for("LIQ", 10), 0.0010)
        self.assertAlmostEqual(b.half_spread_for("ILQ", 10), 0.0100)
        self.assertAlmostEqual(b.half_spread_for("ILQ", 0.20), 0.025)   # half a cent on $0.20
        b.submit(Order("s", "ILQ", Side.BUY, 10, ts=datetime(2024, 1, 25, 16)))
        fills = b.on_bar(bar("ILQ", 25, px=10, vol=10_000))
        self.assertAlmostEqual(fills[0].price, 10 * 1.01, places=6)

    def test_short_refused_without_borrow(self):
        b = FrictionBroker(firm(), borrow=BorrowModel(min_price=2.0, min_dollar_adv=250_000))
        warm(b, "PNY", 25, px=1.5, vol=1_000_000)    # under $2: no borrow
        o = Order("s", "PNY", Side.SELL, 100, ts=datetime(2024, 1, 25, 16))
        b.submit(o)
        self.assertEqual(b.on_bar(bar("PNY", 25, px=1.5, vol=1_000_000)), [])
        self.assertGreaterEqual(b.stats.borrow_rejects, 1)

    def test_borrow_fee_charged_when_covering(self):
        b = FrictionBroker(firm(), borrow=BorrowModel(fee_annual=0.252))   # hard to borrow: 0.1% a day
        warm(b, "SHT", 25, px=5, vol=1_000_000)      # $5M a day but under $10: hard-to-borrow fee
        b.submit(Order("s", "SHT", Side.SELL, 100, ts=datetime(2024, 1, 25, 16)))
        self.assertEqual(len(b.on_bar(bar("SHT", 25, px=5, vol=1_000_000))), 1)
        for d in range(26, 36):
            b.on_bar(bar("SHT", d, px=5, vol=1_000_000))
        b.submit(Order("s", "SHT", Side.BUY, 100, ts=datetime(2024, 2, 5, 16)))     # after day 35's close
        fills = b.on_bar(bar("SHT", 36, px=5, vol=1_000_000))
        # accrued at each of the 11 bars after the short opened: 11 x $500 x 0.1%
        self.assertAlmostEqual(fills[0].fee, 11 * 500 * 0.001, places=6)
        self.assertAlmostEqual(b.stats.borrow_fees, 5.5, places=6)

    def test_easy_to_borrow_rate(self):
        b = FrictionBroker(firm())
        warm(b, "BIG", 25, px=50, vol=1_000_000)
        self.assertEqual(b.borrow_rate("BIG"), BorrowModel().easy_fee_annual)

    def test_estimates_use_only_earlier_bars(self):
        b = FrictionBroker(firm())
        warm(b, "AAA", 25, vol=10_000)
        before = b.dollar_adv("AAA")
        b.on_bar(bar("AAA", 25, vol=10_000_000))     # a huge day
        self.assertAlmostEqual(before, 10 * 10_000)
        b.submit(Order("s", "AAA", Side.BUY, 10, ts=datetime(2024, 1, 26, 16)))
        self.assertGreater(b.dollar_adv("AAA"), before)


if __name__ == "__main__":
    unittest.main()
