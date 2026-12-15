"""C11 FDA 510(k) clearance drift, exactly as pre-registered (research/12-fda-510k-preregistration.md).
One run; nothing here is tuned. The book itself is mtcx/eventbook.py (shared with C12).

    python scripts/fda_test.py --raw DIR/raw --events DIR/510k.csv --companies DIR/tickers_exchange.json \
        --out reports/backtest/c11-fda-510k.json
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from mtcx.eventbook import Market, run  # noqa: E402
from mtcx.fda import match  # noqa: E402

TRIALS = 33
LAG_DAYS, MAX_PRIOR = 30, 5


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--raw", required=True, type=Path)
    p.add_argument("--events", required=True, type=Path)
    p.add_argument("--companies", required=True, type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--cost-mult", type=float, default=1.0)
    a = p.parse_args(argv)

    with open(a.events) as f:
        rows = [r for r in csv.DictReader(f) if r["decision_code"].startswith("SE") and r["decision_date"]]
    d = json.loads(a.companies.read_text())
    companies = [dict(zip(d["fields"], r)) for r in d["data"]]
    amap = match({r["applicant"] for r in rows}, companies)
    mk = Market(a.raw, {amap[r["applicant"]] for r in rows if r["applicant"] in amap}, "IHI")

    # events: SE clearances of matched companies, public at decision date + 30 days
    by_ticker: dict[str, list[str]] = {}
    for r in rows:
        if r["applicant"] in amap:
            by_ticker.setdefault(amap[r["applicant"]], []).append(r["decision_date"])
    events = []
    for r in sorted(rows, key=lambda r: (r["decision_date"], r["k_number"])):
        tk = amap.get(r["applicant"])
        if tk not in mk.col:
            continue
        dd = date.fromisoformat(r["decision_date"])
        prior = sum(1 for x in by_ticker[tk] if (dd - timedelta(days=365)).isoformat() <= x < r["decision_date"])
        entry = mk.first_on_or_after((dd + timedelta(days=LAG_DAYS)).isoformat())
        day0 = mk.first_on_or_after(r["decision_date"])
        if entry is None or day0 is None:
            continue
        events.append({"k": r["k_number"], "ticker": tk, "decision": r["decision_date"], "entry": entry, "day0": day0,
                       "prior": prior})

    def event_ok(e) -> bool:
        return bool(mk.ELIG[mk.col[e["ticker"]], e["entry"]]) and e["prior"] <= MAX_PRIOR

    res = run(mk, events, event_ok, trials=TRIALS, spec="research/12-fda-510k-preregistration.md", cost_mult=a.cost_mult)
    res = {"matched_applicants": len(amap), "events_matched": len(events), **res}
    print(json.dumps({k: v for k, v in res.items() if k != "by_year"}, indent=1))
    for y, v in res["by_year"].items():
        print(y, v)
    if a.out:
        a.out.write_text(json.dumps(res, indent=2) + "\n")


if __name__ == "__main__":
    main()
