"""Build point-in-time signals for the four candidates from cached EDGAR data and price files.

    python -m mtcx.prep --prices DATA/prices --edgar DATA/edgar --sue-db DATA/signals.db --out DATA/mtcx_signals.pkl.gz

Rules (research/SUMMARY.md, fixed before testing):
- Every signal's ts is when it could first be acted on: EDGAR acceptance time + 5 minutes, or
  09:00 on a monthly screen date using only data available before then, or 16:05 on the day of
  a price event.
- Filters on price and liquidity use RAW (as-traded) bars strictly before the decision; returns
  use adjusted bars.
- EDGAR is read from the cache only (no network): run `mtc edgar-sue` first to fill it.

Signal kinds written:
  below_cash  (C1)  value = market cap / net cash, biotech only, first trading day of each month
  sue_band    (C2)  value = SUE, only events whose stock was in the micro-cap band before entry
  offering    (C3)  value = 1, 424B4/424B5 prospectus filings, price >= $2, ADV >= $250k
  crash       (C4)  value = the day's return, <= -20%, no filing that day or 3 days before
"""
from __future__ import annotations

import argparse
import bisect
import csv
import json
import sqlite3
import statistics
import sys
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path

from mtc.edgar import tickers as tickers_mod
from mtc.edgar.client import SUBMISSIONS_URL, EdgarClient, _rows

from .memstore import MemorySignals

LATENCY = timedelta(minutes=5)
BIOTECH_SIC = {2834, 2835, 2836, 8731}
OFFERING_FORMS = {"424B4", "424B5"}
OPEN = time(9, 30)

# ---- parameters fixed in research/SUMMARY.md --------------------------------------------
C1 = dict(min_price=1.0, min_dv=50_000, max_age_days=135, sanity_min_ratio=0.1)
C2 = dict(min_price=1.0, min_dv=100_000, max_dv=1_000_000)
C3 = dict(min_price=2.0, min_dv=250_000, dedupe_days=5)
C4 = dict(drop=-0.20, min_price=1.0, min_dv=100_000, max_dv=5_000_000, quiet_days=3)
WINDOW = 20


@dataclass
class Series:
    days: list[date]
    close: list[float]
    volume: list[float]
    open: list[float]

    def before(self, d: date) -> int:
        """Index just past the last bar strictly before d."""
        return bisect.bisect_left(self.days, d)

    def dv_stats(self, i: int, n: int = WINDOW):
        """(mean, median) dollar volume of the n bars before index i, or None."""
        if i < n:
            return None
        dv = [c * v for c, v in zip(self.close[i - n:i], self.volume[i - n:i])]
        return sum(dv) / n, statistics.median(dv)


def read_series(path: Path) -> Series | None:
    if not path.exists():
        return None
    days, close, vol, opn = [], [], [], []
    with path.open() as f:
        for r in csv.DictReader(f):
            try:
                days.append(datetime.fromisoformat(r["ts"]).date())
                opn.append(float(r["open"]))
                close.append(float(r["close"]))
                vol.append(float(r.get("volume") or 0))
            except (ValueError, KeyError):
                continue
    return Series(days, close, vol, opn) if days else None


def entry_day(ts: datetime, cal: list[date]) -> date | None:
    """First session whose open is at or after ts."""
    d = ts.date()
    if ts.time() > OPEN:
        d = d + timedelta(days=1)
    i = bisect.bisect_left(cal, d)
    return cal[i] if i < len(cal) else None


# ---- EDGAR (cache only) -------------------------------------------------------------------
def company_filings(client: EdgarClient, cik: int) -> tuple[int | None, list[dict]]:
    """(SIC code, filings oldest first) from the cached submissions; older pages if cached."""
    sub = client.get_json(SUBMISSIONS_URL.format(cik=int(cik)))
    rows = _rows(sub["filings"]["recent"])
    for f in sub["filings"].get("files", []):
        try:
            rows += _rows(client.get_json(f"https://data.sec.gov/submissions/{f['name']}"))
        except Exception:
            pass                                        # page not cached: use what we have
    try:
        sic = int(sub.get("sic") or 0) or None
    except ValueError:
        sic = None
    seen, out = set(), []
    for r in rows:
        if r["accession"] not in seen:
            seen.add(r["accession"])
            out.append(r)
    out.sort(key=lambda r: (r["accepted"] or datetime.min, r["accession"]))
    return sic, out


CASH_TAGS = ("CashAndCashEquivalentsAtCarryingValue", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents", "Cash")
STI_TAGS = ("ShortTermInvestments", "MarketableSecuritiesCurrent", "AvailableForSaleSecuritiesDebtSecuritiesCurrent",
            "AvailableForSaleSecuritiesCurrent", "HeldToMaturitySecuritiesCurrent")
LIAB_TAGS = ("Liabilities",)


def _first_filed(facts: dict, ns: str, tags, unit: str) -> dict[str, tuple[str, float, str]]:
    """accession -> (period end, value, form) for the first tag (in order) that has data. Only the
    first filing that reported a period counts (later restatements are ignored)."""
    block = facts.get("facts", {}).get(ns, {})
    for tag in tags:
        units = block.get(tag, {}).get("units", {}).get(unit)
        if not units:
            continue
        first_for_period: dict[str, tuple] = {}
        for u in units:
            if not str(u.get("form", "")).startswith(("10-Q", "10-K")):
                continue
            key = u["end"]
            prev = first_for_period.get(key)
            if prev is None or u["filed"] < prev[3]:
                first_for_period[key] = (u["end"], float(u["val"]), u["form"], u["filed"], u["accn"])
        out = {}
        for end, val, form, filed, accn in first_for_period.values():
            if accn not in out or end > out[accn][0]:
                out[accn] = (end, val, form)
        return out
    return {}


def balance_sheets(facts: dict, accepted: dict[str, datetime]) -> list[tuple[datetime, date, float]]:
    """[(available ts, period end, net cash)] from 10-Q/10-K balance sheets, oldest first."""
    cash = _first_filed(facts, "us-gaap", CASH_TAGS, "USD")
    sti = _first_filed(facts, "us-gaap", STI_TAGS, "USD")
    liab = _first_filed(facts, "us-gaap", LIAB_TAGS, "USD")
    out = []
    for accn, (end, c, _) in cash.items():
        if accn not in liab or liab[accn][0] != end:
            continue
        s = sti[accn][1] if accn in sti and sti[accn][0] == end else 0.0
        ts = accepted.get(accn)
        if ts is None:
            continue
        out.append((ts + LATENCY, date.fromisoformat(end), c + s - liab[accn][1]))
    out.sort()
    return out


def shares_outstanding(facts: dict, accepted: dict[str, datetime]) -> list[tuple[datetime, float]]:
    """[(available ts, shares)] from the dei cover-page count, oldest first."""
    units = facts.get("facts", {}).get("dei", {}).get("EntityCommonStockSharesOutstanding", {}).get("units", {}).get("shares", [])
    by_accn: dict[str, float] = defaultdict(float)
    for u in units:
        if str(u.get("form", "")).startswith(("10-Q", "10-K")):
            by_accn[u["accn"]] += float(u["val"])          # several share classes: add them
    out = [(accepted[a] + LATENCY, v) for a, v in by_accn.items() if a in accepted and v > 0]
    out.sort()
    return out


# ---- builders ------------------------------------------------------------------------------
def build(prices: Path, edgar: Path, sue_db: Path | None, out: Path, log=print) -> MemorySignals:
    client = EdgarClient(edgar, user_agent="cache-only", cache_only=True)
    tmap = tickers_mod.load(client)
    cal_series = read_series(prices / "SPY.csv") or read_series(prices / "IWM.csv")
    cal = cal_series.days
    first_of_month = [d for i, d in enumerate(cal) if i == 0 or d.month != cal[i - 1].month]
    sig = MemorySignals()
    counts = defaultdict(int)
    # Yahoo research data keeps as-traded bars in prices/raw. Alpaca bars (paper) have no raw copy:
    # there the latest day's adjusted price equals the traded price, and dollar volume is
    # split-invariant, so the filters use the same files.
    raw_dir = prices / "raw" if (prices / "raw").is_dir() else prices
    symbols = sorted(p.stem for p in prices.glob("*.csv"))
    biotech: list[str] = []

    for n, sym in enumerate(symbols):
        if n % 500 == 0:
            log(f"  {n}/{len(symbols)} symbols, signals so far: {dict(counts)}")
        co = tmap.get(sym)
        raw = read_series(raw_dir / f"{sym}.csv")
        adj = read_series(prices / f"{sym}.csv")
        if co is None or raw is None or adj is None:
            continue
        try:
            sic, rows = company_filings(client, co.cik)
        except Exception:
            counts["no_submissions"] += 1
            continue
        accepted = {r["accession"]: r["accepted"] for r in rows if r["accepted"]}
        filing_days = sorted({date.fromisoformat(r["filing_date"]) for r in rows if r["filing_date"]})

        # C3: offerings
        last_evt = None
        for r in rows:
            if r["form"] not in OFFERING_FORMS or not r["accepted"]:
                continue
            ts = r["accepted"] + LATENCY
            if last_evt and (ts - last_evt).days < C3["dedupe_days"]:
                continue
            d = entry_day(ts, cal)
            if d is None:
                continue
            i = raw.before(d)
            st = raw.dv_stats(i)
            if st is None or raw.close[i - 1] < C3["min_price"] or st[1] < C3["min_dv"]:
                continue
            sig.add(sym, "offering", ts, 1.0, {"form": r["form"], "accession": r["accession"]})
            last_evt = ts
            counts["offering"] += 1

        # C4: one-day crashes with no filing that day or the 3 days before
        for i in range(WINDOW + 1, len(adj.days)):
            if adj.close[i - 1] <= 0:
                continue
            ret = adj.close[i] / adj.close[i - 1] - 1
            if ret > C4["drop"]:
                continue
            d = adj.days[i]
            j = raw.before(d)
            if j >= len(raw.days) or raw.days[j] != d:
                continue
            st = raw.dv_stats(j)
            if st is None or raw.close[j] < C4["min_price"] or not (C4["min_dv"] <= st[1] <= C4["max_dv"]):
                continue
            k = bisect.bisect_left(filing_days, d - timedelta(days=C4["quiet_days"]))
            if k < len(filing_days) and filing_days[k] <= d:
                counts["crash_with_filing"] += 1
                continue
            sig.add(sym, "crash", datetime.combine(d, time(16, 5)), ret, {})
            counts["crash"] += 1

        # C1: below-cash biotech, monthly
        if sic in BIOTECH_SIC:
            biotech.append(sym)
            try:
                facts = client.companyfacts(co.cik)
            except Exception:
                counts["no_facts"] += 1
                continue
            bs = balance_sheets(facts, accepted)
            sh = shares_outstanding(facts, accepted)
            if not bs or not sh:
                counts["no_balance_sheet"] += 1
                continue
            bs_ts = [b[0] for b in bs]
            sh_ts = [s[0] for s in sh]
            for d in first_of_month:
                decide = datetime.combine(d, time(9, 0))
                a = bisect.bisect_right(bs_ts, decide) - 1
                b = bisect.bisect_right(sh_ts, decide) - 1
                if a < 0 or b < 0:
                    continue
                avail, period_end, net_cash = bs[a]
                if (d - period_end).days > C1["max_age_days"] or net_cash <= 0:
                    continue
                i = raw.before(d)
                st = raw.dv_stats(i)
                if st is None or raw.close[i - 1] < C1["min_price"] or st[1] < C1["min_dv"]:
                    continue
                mcap = raw.close[i - 1] * sh[b][1]
                ratio = mcap / net_cash
                if ratio < C1["sanity_min_ratio"]:
                    counts["below_cash_unit_suspect"] += 1
                    continue
                if ratio < 3:
                    sig.add(sym, "below_cash", decide, ratio,
                            {"mcap": mcap, "net_cash": net_cash, "period_end": period_end.isoformat()})
                    counts["below_cash" if ratio < 1 else "below_cash_ratio_1_3"] += 1

    # C2: SUE events in the micro-cap band
    if sue_db is not None and Path(sue_db).exists():
        db = sqlite3.connect(f"file:{sue_db}?mode=ro", uri=True)
        cache: dict[str, Series | None] = {}
        for symbol, ts, value, meta in db.execute("SELECT symbol, ts, value, meta FROM signals WHERE kind='sue'"):
            ts = datetime.fromisoformat(ts)
            sym = symbol.upper()
            if sym not in cache:
                cache[sym] = read_series(raw_dir / f"{sym}.csv")
            raw = cache[sym]
            if raw is None:
                continue
            d = entry_day(ts, cal)
            if d is None:
                continue
            i = raw.before(d)
            st = raw.dv_stats(i)
            if st is None or raw.close[i - 1] < C2["min_price"] or not (C2["min_dv"] <= st[0] <= C2["max_dv"]):
                continue
            sig.add(sym, "sue_band", ts, value, {})
            counts["sue_band"] += 1
        db.close()

    sig.save(out)
    (out.parent / "biotech_symbols.txt").write_text("\n".join(sorted(biotech)) + "\n")
    log(f"done: {dict(counts)}; {len(biotech)} biotech symbols")
    return sig


def main(argv=None):
    p = argparse.ArgumentParser(prog="mtcx.prep", description=__doc__.splitlines()[0])
    p.add_argument("--prices", required=True, type=Path)
    p.add_argument("--edgar", required=True, type=Path)
    p.add_argument("--sue-db", type=Path)
    p.add_argument("--out", required=True, type=Path)
    a = p.parse_args(argv)
    build(a.prices, a.edgar, a.sue_db, a.out, log=lambda m: print(m, flush=True))


if __name__ == "__main__":
    main()
