"""C2 + SPY core (mtcx.strategies.pead_core) and the sleeve split (mtcx.sleeve)."""
import unittest
from datetime import datetime, time

from mtcx.memstore import MemorySignals
from mtcx.sleeve import symbol_pnl
from tests.test_strategies import days, engine, flat_bars

PARAMS = {"kind": "sue_band", "long_only": True, "long_q": 0.8, "hold_days": 5, "dollars_per_name": 500,
          "max_names": 5, "min_price": 0, "min_dollar_volume": 0, "min_history": 3, "enter_at_open": True}


def signals(dts):
    sig = MemorySignals()
    after = lambda i: datetime.combine(dts[i].date(), time(16, 5))
    for i, (sym, v) in enumerate((("BBB", 0.4), ("CCC", 0.3), ("BBB", 0.2), ("CCC", 0.1))):
        sig.add(sym, "sue_band", after(25 + i), v)      # history; each ranks low, so nothing is bought
    sig.add("AAA", "sue_band", after(30), 1.0)           # top surprise after day 30's close
    return sig


def run(path, params):
    dts = days(50)
    eng = engine("c2", path, params, signals(dts))
    bars = flat_bars(["AAA", "BBB", "CCC"], dts) + flat_bars(["SPY"], dts, px=100.0)
    eng.run(sorted(bars, key=lambda b: (b.ts, b.symbol)))
    return eng, dts


class TestPEADWithCore(unittest.TestCase):
    def test_signal_trades_are_pead_s_and_idle_cash_sits_in_spy(self):
        plain, _ = run("strategies.pead:PEAD", PARAMS)
        core, dts = run("mtcx.strategies.pead_core:PEADWithCore",
                        dict(PARAMS, core_symbol="SPY", core_capital=2000, core_band=0.05))
        sig = lambda eng: [(f[2], f[3], f[4], f[7]) for f in eng.ledger.fills("c2") if f[2] != "SPY"]
        self.assertTrue(sig(plain))                                  # AAA bought and sold
        self.assertEqual(sig(core), sig(plain))                      # identical signal trades
        spy = [(f[3], f[4], f[7][:10]) for f in core.ledger.fills("c2") if f[2] == "SPY"]
        # $2,000 / $100 = 20 shares from the start; AAA ($500) bought at day 31's open, so at that
        # close the core drops to 15; AAA sold after 5 sessions, so the core goes back to 20.
        self.assertEqual(spy[0], ("buy", 20.0, dts[1].date().isoformat()))
        self.assertEqual(spy[1], ("sell", 5.0, dts[32].date().isoformat()))
        self.assertEqual(spy[2][:2], ("buy", 5.0))
        self.assertEqual(len(spy), 3)
        self.assertEqual(core.ledger.position("c2", "SPY"), 20)


class TestSleeve(unittest.TestCase):
    def test_symbol_pnl_is_cash_plus_marked_position(self):
        fills = [("o1", "s", "SPY", "buy", 10, 100.0, 1.0, "2026-01-05T09:30:00", "paper"),
                 ("o2", "s", "AAA", "buy", 99, 5.0, 0.0, "2026-01-05T09:30:00", "paper"),
                 ("o3", "s", "SPY", "sell", 4, 102.0, 0.5, "2026-01-07T09:30:00", "paper")]
        close = {"2026-01-05": 101.0, "2026-01-06": 99.0, "2026-01-07": 103.0}
        got = symbol_pnl(fills, "SPY", close, ["2026-01-02", "2026-01-05", "2026-01-06", "2026-01-07"])
        self.assertEqual(got, [0.0, 9.0, -11.0, 24.5])


if __name__ == "__main__":
    unittest.main()
