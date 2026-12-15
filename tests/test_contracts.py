"""C12 test script: rules on small cases, and end to end on synthetic data with a planted drift."""
import contextlib
import gzip
import io
import json
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

import numpy as np

from scripts import contracts_test as ct
from tests.test_cef import _days, _write


class Rules(unittest.TestCase):
    def test_original_awards(self):
        for m in ("0", "00", "P00000", "", None, "A00000"):
            self.assertTrue(ct.is_original(m), m)
        for m in ("P00012", "1", "35", "1A"):
            self.assertFalse(ct.is_original(m), m)

    def test_public_dates(self):
        self.assertEqual(ct.public_date("2015-01-01", "Department of Defense"), "2015-04-01")
        self.assertEqual(ct.public_date("2015-01-01", "Department of Energy"), "2015-01-08")

    def test_revenue_is_point_in_time(self):
        facts = {"facts": {"us-gaap": {
            "Revenues": {"units": {"USD": [
                {"start": "2013-01-01", "end": "2013-12-31", "val": 100.0, "form": "10-K", "filed": "2014-03-01"},
                {"start": "2014-01-01", "end": "2014-12-31", "val": 120.0, "form": "10-K", "filed": "2015-03-01"},
                {"start": "2014-10-01", "end": "2014-12-31", "val": 30.0, "form": "10-K", "filed": "2015-03-01"}]}},
            "SalesRevenueNet": {"units": {"USD": [
                {"start": "2014-01-01", "end": "2014-12-31", "val": 999.0, "form": "10-K", "filed": "2015-03-01"}]}}}}}
        revs = ct.annual_revenues(facts)
        self.assertIsNone(ct.revenue_before(revs, "2014-02-01"))
        self.assertEqual(ct.revenue_before(revs, "2014-06-01"), 100.0)
        self.assertEqual(ct.revenue_before(revs, "2015-03-02"), 120.0)     # first tag wins; quarter ignored


class EndToEnd(unittest.TestCase):
    def build(self, tmp: Path, planted: bool, n=30, seed=5):
        rng = np.random.default_rng(seed)
        raw = tmp / "raw"
        raw.mkdir()
        (tmp / "actions").mkdir()
        (tmp / "facts").mkdir()
        days = _days()
        T = len(days)
        mkt = rng.normal(0.0003, 0.01, T)
        for s in ("SPY", "IWM"):
            _write(raw, s, days, 100 * np.cumprod(1 + mkt), kind="ETF")
        _write(raw, "^IRX", days, np.full(T, 2.0), kind="INDEX")
        companies, matches = [], {}
        for k in range(n):
            tk = f"GV{k:02d}"
            companies.append([5000 + k, f"Gov Contractor {k:02d} Inc", tk, "Nasdaq"])
            matches[f"GOV CONTRACTOR {k:02d} INC"] = tk
            r = mkt + rng.normal(0, 0.02, T)
            acts = []
            for j in rng.choice(np.arange(300, T - 200), size=4, replace=False):
                agency = "Department of Energy" if k % 2 else "Department of Defense"
                lag = 7 if k % 2 else 90
                pub = int(np.searchsorted(np.array(days), days[j] + timedelta(days=lag)))
                if planted:
                    r[pub + 1:pub + 61] += 0.002
                acts.append({"Award ID": f"A{k}{j}", "Recipient Name": f"GOV CONTRACTOR {k:02d} INC",
                             "Action Date": days[j].isoformat(), "Transaction Amount": 5e6, "Awarding Agency": agency,
                             "Mod": "0", "Award Type": "DEFINITIVE CONTRACT"})
                acts.append({**acts[-1], "Mod": "P00003", "Award ID": f"B{k}{j}"})      # modifications ignored
            (tmp / "actions" / f"{tk}__x.json").write_text(json.dumps({"name": "n", "ticker": tk, "actions": acts}))
            facts = {"facts": {"us-gaap": {"Revenues": {"units": {"USD": [
                {"start": "2006-01-01", "end": "2006-12-31", "val": 30e6, "form": "10-K", "filed": "2007-03-01"}]}}}}}
            with gzip.open(tmp / "facts" / f"{5000 + k}.json.gz", "wt") as f:
                json.dump(facts, f)
            price = 10 * np.cumprod(1 + r)
            _write(raw, tk, days, price, volume=np.full(T, 2e6) / price)
        (tmp / "matches.json").write_text(json.dumps(matches))
        (tmp / "companies.json").write_text(json.dumps({"fields": ["cik", "name", "ticker", "exchange"], "data": companies}))
        return raw

    def run_main(self, planted, extra=()):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            raw = self.build(tmp, planted)
            out = tmp / "out.json"
            with contextlib.redirect_stdout(io.StringIO()):
                ct.main(["--data", str(tmp), "--raw", str(raw), "--companies", str(tmp / "companies.json"),
                         "--out", str(out), *extra])
            return json.loads(out.read_text())

    def test_planted(self):
        r = self.run_main(True)
        self.assertEqual(r["original_awards"], 120)
        self.assertEqual(r["material_events"], 120)                  # $5M >= 10% of $30M
        self.assertAlmostEqual(r["dod_share_of_events"], 0.5)
        self.assertGreater(r["periods"]["2010-2026 (full)"]["held_minus_universe"]["nw_t"], 2)

    def test_nothing_planted(self):
        r = self.run_main(False)
        self.assertLess(abs(r["periods"]["2010-2026 (full)"]["held_minus_universe"]["nw_t"]), 2.5)


if __name__ == "__main__":
    unittest.main()
