"""C9 test script on synthetic data: it must run end to end and find a planted effect.

Discounts here follow a mean-reverting process, so funds with very negative z should beat the
rest; with no effect planted, the basket should not.
"""
import contextlib
import gzip
import io
import json
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

from scripts import cef_test

NY = ZoneInfo("America/New_York")


def _days(start=date(2007, 1, 2), end=date(2012, 12, 31)):
    d, out = start, []
    while d <= end:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def _write(raw: Path, symbol: str, days, close, volume=None, adj=None, kind="EQUITY", divs=None):
    ts = [int(datetime(d.year, d.month, d.day, 16, tzinfo=NY).timestamp()) for d in days]
    res = {"meta": {"instrumentType": kind}, "timestamp": ts,
           "indicators": {"quote": [{"close": list(map(float, close)),
                                     "volume": list(map(float, volume if volume is not None else [1e6] * len(days)))}],
                          "adjclose": [{"adjclose": list(map(float, adj if adj is not None else close))}]}}
    if divs:
        res["events"] = {"dividends": {str(ts[i]): {"date": ts[i], "amount": a} for i, a in divs.items()}}
    with gzip.open(raw / f"{symbol.replace('^', '_')}.json.gz", "wt") as f:
        json.dump({"chart": {"result": [res]}}, f)


def _build(raw: Path, planted: bool, n_funds=40, seed=1):
    rng = np.random.default_rng(seed)
    days = _days()
    T = len(days)
    mkt = rng.normal(0.0003, 0.01, T)
    for e in cef_test.ETFS:
        _write(raw, e, days, 100 * np.cumprod(1 + mkt + rng.normal(0, 0.002, T)), kind="ETF")
    _write(raw, "^IRX", days, np.full(T, 2.0), kind="INDEX")
    names = []
    for k in range(n_funds):
        tk = f"F{k:02d}"
        names.append(tk)
        nav = 20 * np.cumprod(1 + 0.8 * mkt + rng.normal(0, 0.004, T))
        disc = np.zeros(T)
        disc[0] = -0.08
        for t in range(1, T):
            pull = 0.03 if planted else 0.0
            disc[t] = disc[t - 1] + pull * (-0.08 - disc[t - 1]) + rng.normal(0, 0.006)
            if not planted:              # no reversion: keep it from drifting off
                disc[t] = np.clip(disc[t], -0.3, 0.1)
        price = nav * (1 + disc)
        _write(raw, tk, days, price, volume=np.full(T, 1e5))   # $2M a day
        _write(raw, f"X{tk}X", days, nav, kind="MUTUALFUND")
    return names


class CEFTest(unittest.TestCase):
    def run_main(self, planted):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "raw"
            raw.mkdir()
            names = _build(raw, planted)
            (Path(tmp) / "c.txt").write_text("\n".join(names))
            out = Path(tmp) / "out.json"
            with contextlib.redirect_stdout(io.StringIO()):
                cef_test.main(["--raw", str(raw), "--candidates", str(Path(tmp) / "c.txt"), "--out", str(out)])
            return json.loads(out.read_text())

    def test_planted_effect_is_found(self):
        r = self.run_main(planted=True)
        full = r["periods"]["2010-2026 (full)"]
        self.assertEqual(r["universe"]["funds_with_price_and_nav"], 40)
        self.assertGreater(full["basket_minus_universe"]["nw_t"], 2)
        self.assertGreater(r["avg_funds_held"], 0)
        self.assertGreater(r["costs_paid_pct_equity_per_year"], 0)
        # the hedge should pick up the market exposure the NAVs were built with (0.8 spread over 5 ETFs)
        self.assertGreater(sum(r["hedge_beta_avg"].values()), 0.4)

    def test_costs_come_out_of_returns(self):
        cheap = self.run_main(planted=True)
        r2 = self._run_with(["--cost-mult", "3"])
        full1, full3 = cheap["periods"]["2010-2026 (full)"]["hedged_book"], r2["periods"]["2010-2026 (full)"]["hedged_book"]
        drag = cheap["costs_paid_pct_equity_per_year"] * 2          # extra cost of going from 1x to 3x
        self.assertAlmostEqual(full1["cagr"] - full3["cagr"], drag, delta=drag * 0.25)

    def _run_with(self, extra):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "raw"
            raw.mkdir()
            names = _build(raw, True)
            (Path(tmp) / "c.txt").write_text("\n".join(names))
            out = Path(tmp) / "out.json"
            with contextlib.redirect_stdout(io.StringIO()):
                cef_test.main(["--raw", str(raw), "--candidates", str(Path(tmp) / "c.txt"), "--out", str(out)] + extra)
            return json.loads(out.read_text())

    def test_c10_trades_less_and_still_finds_the_effect(self):
        c9 = self._run_with(["--spec", "c9"])
        c10 = self._run_with(["--spec", "c10"])
        self.assertEqual(c10["trials"], 32)
        self.assertLess(c10["annual_turnover_x_equity"], c9["annual_turnover_x_equity"] / 3)
        self.assertGreater(c10["periods"]["2010-2026 (full)"]["basket_minus_universe"]["nw_t"], 2)

    def test_no_effect_finds_nothing_much(self):
        r = self.run_main(planted=False)
        self.assertLess(r["periods"]["2010-2026 (full)"]["basket_minus_universe"]["nw_t"], 2.5)


if __name__ == "__main__":
    unittest.main()
