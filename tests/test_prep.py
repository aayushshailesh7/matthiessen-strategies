import tempfile
import unittest
from datetime import date, datetime, time
from pathlib import Path

from mtcx.memstore import MemorySignals
from mtcx.prep import _first_filed, balance_sheets, entry_day


class TestPrep(unittest.TestCase):
    CAL = [date(2024, 1, 2), date(2024, 1, 3), date(2024, 1, 4), date(2024, 1, 8)]

    def test_entry_day(self):
        self.assertEqual(entry_day(datetime(2024, 1, 3, 7, 0), self.CAL), date(2024, 1, 3))    # pre-market
        self.assertEqual(entry_day(datetime(2024, 1, 3, 9, 30), self.CAL), date(2024, 1, 3))
        self.assertEqual(entry_day(datetime(2024, 1, 3, 11, 0), self.CAL), date(2024, 1, 4))   # intraday
        self.assertEqual(entry_day(datetime(2024, 1, 4, 16, 30), self.CAL), date(2024, 1, 8))  # weekend
        self.assertIsNone(entry_day(datetime(2024, 1, 8, 17, 0), self.CAL))

    def test_first_filed_value_wins_over_restatement(self):
        facts = {"facts": {"us-gaap": {"CashAndCashEquivalentsAtCarryingValue": {"units": {"USD": [
            {"end": "2023-12-31", "val": 100, "form": "10-K", "filed": "2024-03-01", "accn": "A"},
            {"end": "2023-12-31", "val": 999, "form": "10-Q", "filed": "2024-05-01", "accn": "B"},   # restated comparative
            {"end": "2024-03-31", "val": 80, "form": "10-Q", "filed": "2024-05-01", "accn": "B"},
        ]}}}}}
        got = _first_filed(facts, "us-gaap", ("CashAndCashEquivalentsAtCarryingValue",), "USD")
        self.assertEqual(got["A"], ("2023-12-31", 100.0, "10-K"))
        self.assertEqual(got["B"], ("2024-03-31", 80.0, "10-Q"))

    def test_balance_sheet_available_only_after_acceptance(self):
        mk = lambda tag, val: {tag: {"units": {"USD": [{"end": "2024-03-31", "val": val, "form": "10-Q", "filed": "2024-05-01", "accn": "B"}]}}}
        facts = {"facts": {"us-gaap": {**mk("CashAndCashEquivalentsAtCarryingValue", 50), **mk("ShortTermInvestments", 20),
                                       **mk("Liabilities", 10)}}}
        bs = balance_sheets(facts, {"B": datetime(2024, 5, 1, 16, 30)})
        self.assertEqual(len(bs), 1)
        self.assertEqual(bs[0][0], datetime(2024, 5, 1, 16, 35))     # acceptance + 5 minutes
        self.assertEqual(bs[0][2], 60.0)                             # 50 + 20 - 10


class TestMemoryStore(unittest.TestCase):
    def test_query_bounds_and_roundtrip(self):
        m = MemorySignals()
        m.add("aaa", "k", datetime(2024, 1, 2, 9), 1.0)
        m.add("AAA", "k", datetime(2024, 1, 3, 9), 2.0)
        self.assertEqual([r[1] for r in m.query("AAA", "k", datetime(2024, 1, 1), datetime(2024, 1, 2, 9))], [1.0])
        self.assertEqual(m.query("AAA", "k", datetime(2024, 1, 1), datetime(2024, 1, 2, 8, 59)), [])
        p = Path(tempfile.mkdtemp()) / "s.pkl.gz"
        m.save(p)
        self.assertEqual(len(MemorySignals.load(p).query("AAA", "k", datetime(2024, 1, 1), datetime(2025, 1, 1))), 2)


if __name__ == "__main__":
    unittest.main()
