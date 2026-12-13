"""Round 2 signal builders, as pre-registered (research/06-round2-preregistration.md)."""
import unittest
from datetime import date, datetime

from mtcx.round2 import OwnerHistory, eap, tie_break


class TestOwnerHistory(unittest.TestCase):
    def test_routine_opportunistic_and_unclassified(self):
        h = OwnerHistory()
        for y in (2013, 2014, 2015):                       # March every year: routine
            h.add(1, date(y, 3, 20), date(y, 3, 15))
        for y, m in ((2013, 2), (2014, 7), (2015, 11)):    # every year, never the same month
            h.add(2, date(y, m, 20), date(y, m, 15))
        h.add(3, date(2014, 5, 2), date(2014, 5, 1))       # missing 2013 and 2015
        self.assertEqual(h.classify(1, 2016), "routine")
        self.assertEqual(h.classify(2, 2016), "opportunistic")
        self.assertEqual(h.classify(3, 2016), "")

    def test_only_trades_filed_before_1_january_count(self):
        h = OwnerHistory()
        h.add(9, date(2013, 2, 20), date(2013, 2, 15))
        h.add(9, date(2014, 6, 20), date(2014, 6, 15))
        h.add(9, date(2016, 1, 10), date(2015, 12, 28))   # a 2015 trade filed late, in 2016
        self.assertEqual(h.classify(9, 2016), "")          # not known on 1 Jan 2016
        self.assertEqual(h.classify(9, 2017), "")          # 2016 itself has no trade


class TestEAP(unittest.TestCase):
    def test_a_week_before_the_anniversary_on_a_weekday(self):
        (sym, ts, v, meta), = eap([("AAA", datetime(2024, 2, 1, 8, 0))])   # a Thursday
        self.assertEqual(meta["expected"], "2025-01-30")                   # 364 days: Thursday
        self.assertEqual(ts, datetime(2025, 1, 23, 16, 5))
        (_, ts2, _, _), = eap([("AAA", datetime(2024, 2, 5, 8, 0))])       # Monday -> Sunday-7 ... weekday
        self.assertLess(ts2.weekday(), 5)

    def test_tie_break_is_deterministic_and_in_unit_interval(self):
        a = tie_break("AAA", date(2025, 1, 23))
        self.assertEqual(a, tie_break("AAA", date(2025, 1, 23)))
        self.assertNotEqual(a, tie_break("AAB", date(2025, 1, 23)))
        self.assertTrue(0 < a < 1)


if __name__ == "__main__":
    unittest.main()
