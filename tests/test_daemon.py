"""The daily runner's schedule, and the guarantee that nothing in this repo can trade live."""
import re
import unittest
from datetime import datetime
from pathlib import Path

from mtcx import daemon

SRC = Path(__file__).resolve().parents[1] / "mtcx"


class ScheduleTest(unittest.TestCase):
    def run_at(self, local, et, last_pass):
        return daemon.should_run(local, et, last_pass)

    def test_waits_for_the_evening_slot(self):
        # Tuesday 16 Dec 2026, Monday already done; 15:00 Central = 16:00 Eastern
        done_mon = {"session": "2026-12-14", "ok": True, "at": "2026-12-14T17:20:00"}
        self.assertFalse(self.run_at(datetime(2026, 12, 15, 15, 0), datetime(2026, 12, 15, 16, 0), done_mon))
        # 17:20 Central: the session is complete and the slot (17:15) has passed
        self.assertTrue(self.run_at(datetime(2026, 12, 15, 17, 20), datetime(2026, 12, 15, 18, 20), done_mon))

    def test_runs_once_per_session(self):
        done = {"session": "2026-12-15", "ok": True, "at": "2026-12-15T17:20:00"}
        self.assertFalse(self.run_at(datetime(2026, 12, 15, 22, 0), datetime(2026, 12, 15, 23, 0), done))

    def test_catches_up_after_downtime(self):
        # Box was off Friday evening; Saturday morning the Friday pass is still owed.
        thu = {"session": "2026-12-10", "ok": True, "at": "2026-12-10T17:20:00"}
        self.assertTrue(self.run_at(datetime(2026, 12, 12, 9, 0), datetime(2026, 12, 12, 10, 0), thu))

    def test_failed_pass_retries_every_30_minutes(self):
        failed = {"session": "2026-12-15", "ok": False, "at": "2026-12-15T17:20:00"}
        self.assertFalse(self.run_at(datetime(2026, 12, 15, 17, 40), datetime(2026, 12, 15, 18, 40), failed))
        self.assertTrue(self.run_at(datetime(2026, 12, 15, 17, 51), datetime(2026, 12, 15, 18, 51), failed))


class NoLiveTest(unittest.TestCase):
    """Live trading must need a founder's change in the firm's repo; nothing here may do it."""

    def test_no_live_paths(self):
        for p in SRC.rglob("*.py"):
            code = p.read_text()
            self.assertNotRegex(code, r"mode\s*=\s*[\"']live[\"']", p.name)
            self.assertNotIn("MTC_ALLOW_LIVE", re.sub(r'""".*?"""', "", code, flags=re.S), p.name)
            self.assertNotIn("brokers.alpaca", code, p.name)
            self.assertNotIn("AlpacaBroker", code, p.name)

    def test_paper_config_has_no_live_stage(self):
        cfg = Path(__file__).resolve().parents[1] / "config" / "paper.toml"
        if cfg.exists():
            self.assertNotRegex(cfg.read_text(), r'stage\s*=\s*"live"')


if __name__ == "__main__":
    unittest.main()
