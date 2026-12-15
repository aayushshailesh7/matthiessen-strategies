"""C11 test script on synthetic data: it must find a planted post-clearance drift, charge costs,
and find little when nothing is planted. Also checks the name matching."""
import contextlib
import csv
import io
import json
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

import numpy as np

from mtcx.fda import match, normalize
from scripts import fda_test
from tests.test_cef import _days, _write


def _build(tmp: Path, planted: bool, n=30, seed=3):
    rng = np.random.default_rng(seed)
    raw = tmp / "raw"
    raw.mkdir()
    days = _days()
    T = len(days)
    mkt = rng.normal(0.0003, 0.01, T)
    _write(raw, "SPY", days, 100 * np.cumprod(1 + mkt), kind="ETF")
    _write(raw, "IHI", days, 100 * np.cumprod(1 + mkt), kind="ETF")
    _write(raw, "^IRX", days, np.full(T, 2.0), kind="INDEX")
    events, companies = [], []
    for k in range(n):
        tk = f"DV{k:02d}"
        companies.append([1000 + k, f"Device Maker {k:02d}, Inc.", tk, "Nasdaq"])
        r = mkt + rng.normal(0, 0.02, T)
        for j in rng.choice(np.arange(300, T - 120), size=4, replace=False):
            if planted:
                r[j:j + 90] += 0.002              # ~18% drift over 90 days after the decision
            events.append({"k_number": f"K{k:02d}{j:05d}", "applicant": f"DEVICE MAKER {k:02d} INC",
                           "decision_date": days[j].isoformat(), "decision_code": "SESE"})
        price = 10 * np.cumprod(1 + r)
        _write(raw, tk, days, price, volume=np.full(T, 1e5) * 20 / price)   # ~$2M a day
    with open(tmp / "510k.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["k_number", "applicant", "decision_date", "decision_code"])
        w.writeheader()
        w.writerows(events)
    (tmp / "companies.json").write_text(json.dumps({"fields": ["cik", "name", "ticker", "exchange"], "data": companies}))
    return raw


class FDATest(unittest.TestCase):
    def run_main(self, planted, extra=()):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            raw = _build(tmp, planted)
            out = tmp / "out.json"
            with contextlib.redirect_stdout(io.StringIO()):
                fda_test.main(["--raw", str(raw), "--events", str(tmp / "510k.csv"), "--companies",
                               str(tmp / "companies.json"), "--out", str(out), *extra])
            return json.loads(out.read_text())

    def test_planted_drift_is_found_and_costs_are_charged(self):
        r = self.run_main(True)
        self.assertEqual(r["tickers_with_prices"], 30)
        self.assertGreater(r["positions_taken"], 20)
        self.assertGreater(r["periods"]["2010-2026 (full)"]["held_minus_universe"]["nw_t"], 2)
        self.assertGreater(r["car_minus_universe_from_decision_day"]["60"]["mean"], 0.05)
        r3 = self.run_main(True, ["--cost-mult", "3"])
        drag = r["costs_paid_pct_equity_per_year"] * 2
        gap = r["periods"]["2010-2026 (full)"]["hedged_book"]["cagr"] - r3["periods"]["2010-2026 (full)"]["hedged_book"]["cagr"]
        self.assertAlmostEqual(gap, drag, delta=drag * 0.3)

    def test_nothing_planted(self):
        r = self.run_main(False)
        self.assertLess(abs(r["periods"]["2010-2026 (full)"]["held_minus_universe"]["nw_t"]), 2.5)

    def test_names(self):
        self.assertEqual(normalize("Sientra, Inc."), "SIENTRA")
        self.assertEqual(normalize("The Cooper Companies, Inc."), "COOPER COMPANIES")
        comps = [{"name": "ACME MEDICAL CORP", "ticker": "ACM", "exchange": "Nasdaq"},
                 {"name": "Twin Co", "ticker": "TW1", "exchange": "NYSE"}, {"name": "Twin, Inc.", "ticker": "TW2", "exchange": "NYSE"},
                 {"name": "Otc Thing Inc", "ticker": "OTC", "exchange": "OTC"}]
        m = match({"Acme Medical Corporation", "TWIN LLC", "OTC THING"}, comps)
        self.assertEqual(m, {"Acme Medical Corporation": "ACM"})     # ambiguous and OTC names dropped


if __name__ == "__main__":
    unittest.main()
