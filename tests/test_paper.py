"""The paper runner: stale-data guard, kill switch, atomic replay, daily log, idempotent re-runs."""
import csv
import json
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

from mtcx import paper
from mtcx.calendar import is_session, last_complete_session
from mtcx.memstore import MemorySignals

CONFIG = """
[firm]
firm_daily_loss_limit = 6000.0
fee_bps = 0.5
execution = "realistic"
participation = 0.10
impact_coef = 0.0

[strategy.t-event]
path = "mtcx.strategies.event_hold:EventHold"
owner = "member"
stage = "paper"
params = { kind = "crash", side = 1, dollars_per_name = 500, hold_days = 3, max_names = 5 }
limits = { max_position = 100000, max_order_qty = 100000, max_gross = 15000, daily_loss_limit = 2500, max_orders_per_min = 1000 }
"""


def sessions(start, end):
    d, out = start, []
    while d <= end:
        if is_session(d):
            out.append(d)
        d += timedelta(days=1)
    return out


class PaperTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.prices = self.root / "prices"
        self.prices.mkdir()
        self.state = self.root / "state"
        self.reports = self.root / "reports"
        (self.root / "paper.toml").write_text(CONFIG)
        self.days = sessions(date(2026, 9, 1), date(2026, 12, 11))
        for sym, px in (("SPY", 600.0), ("AAA", 10.0), ("BBB", 5.0)):
            self.write(sym, px, self.days)
        sig = MemorySignals()
        sig.add("AAA", "crash", datetime(2026, 12, 7, 16, 5), -0.25)
        self.sigpath = self.root / "signals.pkl.gz"
        sig.save(self.sigpath)
        self.now = datetime(2026, 12, 11, 18, 0)            # Friday evening, after the bars are final

    def write(self, sym, px, days):
        with open(self.prices / f"{sym}.csv", "w") as f:
            f.write("ts,open,high,low,close,volume\n")
            for d in days:
                f.write(f"{d.isoformat()}T16:00:00,{px},{px * 1.01},{px * 0.99},{px},1000000\n")

    def run_paper(self, **kw):
        args = ["run", "--config", str(self.root / "paper.toml"), "-s", "t-event",
                "--prices", str(self.prices), "--signals", str(self.sigpath), "--signal-symbols", "crash",
                "--start", "2026-12-01", "--state", str(self.state), "--reports", str(self.reports),
                "--now", kw.get("now", self.now).isoformat(), "--capital", str(kw.get("capital", 20000))]
        return paper.main(args)

    def status(self):
        return json.loads((self.state / "paper" / "status.json").read_text())["t-event"]

    def test_last_complete_session(self):
        self.assertEqual(last_complete_session(datetime(2026, 12, 11, 12, 0)), date(2026, 12, 10))
        self.assertEqual(last_complete_session(datetime(2026, 12, 11, 17, 0)), date(2026, 12, 11))
        self.assertEqual(last_complete_session(datetime(2026, 12, 13, 9, 0)), date(2026, 12, 11))   # Sunday
        self.assertEqual(last_complete_session(datetime(2026, 11, 26, 20, 0)), date(2026, 11, 25))  # Thanksgiving

    def test_run_trades_logs_and_rerun_is_identical(self):
        self.assertEqual(self.run_paper(), paper.EXIT_OK)
        self.assertEqual(self.status()["status"], "OK")
        db = self.state / "paper" / "t-event.db"
        self.assertTrue(db.exists())
        rows = list(csv.DictReader(open(self.reports / "t-event" / "daily.csv")))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["session"], "2026-12-11")
        # crash signal after the close on 7 Dec -> bought at the 8 Dec open, held 3 sessions, sold
        # at the close-to-open on 11 Dec: two fills in the ledger
        from mtc.ledger import Ledger
        fills = Ledger(str(db)).fills("t-event")
        self.assertEqual([f[3] for f in fills], ["buy", "sell"])
        self.assertEqual(fills[0][7][:10], "2026-12-08")
        before = db.read_bytes()
        self.assertEqual(self.run_paper(), paper.EXIT_OK)    # same day again: same ledger, no new row
        self.assertEqual(len(list(csv.DictReader(open(self.reports / "t-event" / "daily.csv")))), 1)
        from mtc.ledger import Ledger as L2
        self.assertEqual([f[1:] for f in L2(str(db)).fills("t-event")], [f[1:] for f in fills])   # order ids aside
        self.assertTrue((self.reports / "t-event" / "latest.md").exists())
        self.assertIn("drawdown stop", (self.reports / "t-event" / "latest.md").read_text())

    def test_drawdown_stop_rule_is_flagged(self):
        # The test trade loses about $1 to spreads and fees; with a $5 allocation the 10% stop is $0.50.
        self.assertEqual(self.run_paper(capital=5), paper.EXIT_OK)
        self.assertIn("STOP RULE", (self.reports / "t-event" / "latest.md").read_text())

    def test_leftover_temp_ledger_from_a_stopped_pass_is_removed(self):
        d = self.state / "paper"
        d.mkdir(parents=True)
        (d / ".t-event.abc123.db").write_bytes(b"half written")
        self.assertEqual(self.run_paper(), paper.EXIT_OK)
        self.assertEqual(list(d.glob(".t-event.*.db")), [])

    def test_stale_prices_do_not_trade(self):
        self.write("SPY", 600.0, self.days[:-1])              # feed stopped a day early
        self.assertEqual(self.run_paper(), paper.EXIT_STALE)
        self.assertEqual(self.status()["status"], "STALE")
        self.assertFalse((self.state / "paper" / "t-event.db").exists())

    def test_partial_universe_download_does_not_trade(self):
        self.write("AAA", 10.0, self.days[:-1])
        self.write("BBB", 5.0, self.days[:-1])
        self.assertEqual(self.run_paper(), paper.EXIT_STALE)

    def test_old_signal_file_does_not_trade(self):
        old = datetime(2026, 12, 10, 12).timestamp()
        os.utime(self.sigpath, (old, old))
        self.assertEqual(self.run_paper(), paper.EXIT_STALE)
        self.assertIn("signals built", self.status()["detail"])

    def test_kill_switch_stops_the_run(self):
        self.state.mkdir(parents=True, exist_ok=True)
        (self.state / "KILL").write_text("test\n")
        self.assertEqual(self.run_paper(), paper.EXIT_OK)
        self.assertEqual(self.status()["status"], "KILLED")
        self.assertFalse((self.state / "paper" / "t-event.db").exists())

    def test_firm_wide_kill_switch_stops_the_run(self):
        firm = self.root / "firm-state"
        firm.mkdir()
        (firm / "KILL").write_text("founder\n")
        os.environ["MTCX_FIRM_STATE"] = str(firm)
        try:
            self.assertEqual(self.run_paper(), paper.EXIT_OK)
        finally:
            del os.environ["MTCX_FIRM_STATE"]
        self.assertEqual(self.status()["status"], "KILLED")
        self.assertFalse((self.state / "paper" / "t-event.db").exists())

    def test_core_index_loss_does_not_trigger_the_signal_stop(self):
        """C2 + SPY: SPY falls 20% in the paper period. The book's drawdown passes $2,000, but
        the stop rule judges the signal sleeve, which made no trades and lost nothing."""
        (self.root / "paper.toml").write_text(CONFIG + """
[strategy.t-core]
path = "mtcx.strategies.pead_core:PEADWithCore"
owner = "member"
stage = "paper"
params = { kind = "sue_band", long_only = true, min_price = 0, min_dollar_volume = 0, dollars_per_name = 250, core_symbol = "SPY", core_capital = 20000 }
limits = { max_position = 100000, max_order_qty = 100000, max_gross = 30000, daily_loss_limit = 2500, max_orders_per_min = 1000 }
""")
        with open(self.prices / "SPY.csv", "w") as f:
            f.write("ts,open,high,low,close,volume\n")
            paper_days = [d for d in self.days if d >= date(2026, 12, 1)]
            for d in self.days:
                k = paper_days.index(d) if d in paper_days else 0
                px = 600.0 * (1 - 0.2 * k / (len(paper_days) - 1))
                f.write(f"{d.isoformat()}T16:00:00,{px},{px},{px},{px},50000000\n")
        args = ["run", "--config", str(self.root / "paper.toml"), "-s", "t-core",
                "--prices", str(self.prices), "--signals", str(self.sigpath), "--signal-symbols", "crash",
                "--start", "2026-12-01", "--state", str(self.state), "--reports", str(self.reports),
                "--now", self.now.isoformat(), "--capital", "20000"]
        self.assertEqual(paper.main(args), paper.EXIT_OK)
        row = list(csv.DictReader(open(self.reports / "t-core" / "daily.csv")))[-1]
        self.assertLess(float(row["core_pnl"]), -2000)
        self.assertGreater(float(row["book_drawdown"]), 2000)
        self.assertEqual(float(row["signal_pnl"]), 0.0)
        self.assertEqual(float(row["drawdown"]), 0.0)
        text = (self.reports / "t-core" / "latest.md").read_text()
        self.assertIn("SPY sleeve", text)
        self.assertNotIn("STOP RULE", text)

    def test_backtest_stage_strategy_is_refused(self):
        (self.root / "paper.toml").write_text(CONFIG.replace('stage = "paper"', 'stage = "backtest"'))
        self.assertEqual(self.run_paper(), paper.EXIT_ERROR)
        self.assertEqual(self.status()["status"], "ERROR")


if __name__ == "__main__":
    unittest.main()
