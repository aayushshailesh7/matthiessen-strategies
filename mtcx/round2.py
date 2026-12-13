"""Signals for round 2 (research/06-round2-preregistration.md). Built exactly as pre-registered.

  insider_opp  Form 4 purchases by officers/directors whose trading history is opportunistic,
               not routine (Cohen, Malloy and Pomorski 2012). ts = filing date 22:00 ET.
  eap          a week before the expected earnings date (same quarter last year + 364 days).
  sue          the firm's EDGAR earnings surprises, unchanged (for the comparator R0).

    python -m mtcx.round2 --insiders DIR --signals-db DATA/signals.db --edgar-cache DATA/edgar \\
        --out DATA/round2_signals.pkl.gz
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta
from pathlib import Path

from .memstore import MemorySignals

EAP_LEAD_DAYS = 7          # calendar days before the expected date
EAP_TIME = time(16, 5)


# ---- C5: opportunistic insiders ---------------------------------------------------------------
class OwnerHistory:
    """Who is routine or opportunistic at 1 January of a year, from trades already filed then."""

    def __init__(self):
        self._trades: dict[int, list[tuple[date, date]]] = defaultdict(list)   # owner -> (filed, traded)
        self._cache: dict[tuple[int, int], str] = {}

    def add(self, owner: int, filed: date, traded: date) -> None:
        self._trades[owner].append((filed, traded))

    def classify(self, owner: int, year: int) -> str:
        """"routine", "opportunistic" or "" (not eligible: no trade in one of the 3 prior years)."""
        key = (owner, year)
        if key not in self._cache:
            cutoff = date(year, 1, 1)
            months: dict[int, set[int]] = defaultdict(set)
            for filed, traded in self._trades.get(owner, ()):
                if filed < cutoff and year - 3 <= traded.year <= year - 1:
                    months[traded.year].add(traded.month)
            years = [months.get(y, set()) for y in (year - 1, year - 2, year - 3)]
            if not all(years):
                out = ""
            elif set.intersection(*years):
                out = "routine"
            else:
                out = "opportunistic"
            self._cache[key] = out
        return self._cache[key]


def insider_opp(filings, symbol_of) -> tuple[list[tuple[str, datetime, float, dict]], Counter]:
    """filings: the framework's parsed Form 4s (amendments already resolved).
    symbol_of(filing) -> price-file symbol or ''. Returns (signals, counts)."""
    from mtc.edgar.insider_bulk import availability

    hist = OwnerHistory()
    for f in filings:
        for t in f.trades:
            if t.code in ("P", "S") and t.trans_date:
                for o in f.owner_ciks:
                    hist.add(o, f.filing_date, t.trans_date)
    out, n = [], Counter()
    for f in filings:
        dollars = f.dollars("P")
        if dollars <= 0 or not f.is_od or f.ten_pct_only:
            continue
        n["od_purchase_filings"] += 1
        kinds = {hist.classify(o, f.filing_date.year) for o in f.owner_ciks}
        if "opportunistic" not in kinds:
            n["routine" if "routine" in kinds else "unclassified"] += 1
            continue
        sym = symbol_of(f)
        if not sym:
            n["no_symbol"] += 1
            continue
        n["signals"] += 1
        out.append((sym, availability(f.filing_date), dollars,
                    {"accession": f.accession, "owners": f.owners, "title": f.title}))
    return out, n


# ---- C6: earnings announcement premium --------------------------------------------------------
def _weekday_on_or_before(d: date) -> date:
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


def tie_break(symbol: str, d: date) -> float:
    """Deterministic pseudo-random number in (0, 1): which names fill a full book is arbitrary."""
    h = hashlib.sha256(f"{symbol}|{d.isoformat()}".encode()).digest()
    return (int.from_bytes(h[:8], "big") + 1) / (2 ** 64 + 2)


def eap(sue_events) -> list[tuple[str, datetime, float, dict]]:
    """sue_events: (symbol, ts) of past earnings releases -> one signal a week before each
    release's anniversary (364 days later, same weekday)."""
    out = []
    for sym, ts in sue_events:
        expected = ts.date() + timedelta(days=364)
        d = _weekday_on_or_before(expected - timedelta(days=EAP_LEAD_DAYS))
        out.append((sym, datetime.combine(d, EAP_TIME), tie_break(sym, d), {"expected": expected.isoformat()}))
    return out


# ---- build ----------------------------------------------------------------------------------
def main(argv=None):
    from mtc.edgar import insider_bulk as ib

    p = argparse.ArgumentParser(prog="mtcx.round2")
    p.add_argument("--insiders", required=True, type=Path, help="kept quarters from mtc insider-bulk")
    p.add_argument("--signals-db", required=True, type=Path, help="signals.db with kind sue")
    p.add_argument("--edgar-cache", required=True, type=Path, help="EDGAR cache with company_tickers.json")
    p.add_argument("--out", required=True, type=Path)
    a = p.parse_args(argv)

    filings = []
    for yq in ib.kept_quarters(a.insiders):
        filings += ib.read_filings(ib.quarter_file(a.insiders, yq))
    first = ib.quarter_start(ib.kept_quarters(a.insiders)[0])
    filings, dropped = ib.drop_restatements(filings, first)
    from mtc.edgar.client import EdgarClient
    from mtc.edgar.tickers import load
    smap = ib.SymbolMap(load(EdgarClient(a.edgar_cache, cache_only=True)))
    sigs, counts = insider_opp(filings, lambda f: smap.symbol(f.issuer_cik, f.symbol_raw))

    store = MemorySignals()
    for sym, ts, v, meta in sigs:
        store.add(sym, "insider_opp", ts, v, meta)
    db = sqlite3.connect(a.signals_db)
    sue = [(s, datetime.fromisoformat(t), v) for s, t, v in
           db.execute("select symbol, ts, value from signals where kind = 'sue'")]
    for s, t, v in sue:
        store.add(s, "sue", t, v)
    for sym, ts, v, meta in eap([(s, t) for s, t, _ in sue]):
        store.add(sym, "eap", ts, v, meta)
    store.save(a.out)
    print(json.dumps({"filings": len(filings), "amendment_groups_dropped": sum(dropped.values()),
                      "insider": dict(counts), "kinds": store.kinds()}, indent=2))


if __name__ == "__main__":
    main()
