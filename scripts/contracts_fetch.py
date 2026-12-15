"""Download C12's data (research/13-federal-contracts-preregistration.md); files stay outside git.

    python scripts/contracts_fetch.py --companies DIR/tickers_exchange.json --out DIR/contracts

1. recipients.json: USAspending recipients (contracts) with >= $1M in the last 12 months.
2. matches.json: recipient name -> ticker, exact normalized-name matches to SEC listed companies.
3. actions/<TICKER>.json: contract actions found by searching the matched name, largest first,
   until under $500k or 30 pages.
4. facts/<CIK>.json.gz: SEC XBRL company facts (revenue), with MTC_SEC_USER_AGENT.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from mtcx.fda import match  # noqa: E402

API = "https://api.usaspending.gov/api/v2"
FIELDS = ["Award ID", "Recipient Name", "Action Date", "Transaction Amount", "Awarding Agency", "Mod", "Award Type"]
MIN_ACTION, MAX_PAGES = 500_000, 30


def post(path: str, body: dict) -> dict:
    data = json.dumps(body).encode()
    for attempt in range(6):
        try:
            req = urllib.request.Request(API + path, data=data, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.load(r)
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"USAspending failed: {path} {body}")


def recipients(out: Path) -> list[dict]:
    path = out / "recipients.json"
    if path.exists():
        return json.loads(path.read_text())
    def page(k):
        return post("/recipient/", {"order": "desc", "sort": "amount", "limit": 100, "page": k, "award_type": "contracts"})

    rows, k, done = [], 1, False
    with ThreadPoolExecutor(8) as ex:                 # pages are slow (~20 s); fetch 8 at a time
        while not done:
            for d in ex.map(page, range(k, k + 8)):
                res = d["results"]
                rows += [r for r in res if (r.get("amount") or 0) >= 1e6]
                if not res or (res[-1].get("amount") or 0) < 1e6 or not d["page_metadata"]["hasNext"]:
                    done = True
            k += 8
            print("recipient pages", k - 1, len(rows), flush=True)
    path.write_text(json.dumps(rows))
    return rows


def actions(name: str) -> list[dict]:
    out, page = [], 1
    while page <= MAX_PAGES:
        d = post("/search/spending_by_transaction/", {
            "filters": {"award_type_codes": ["A", "B", "C", "D"], "recipient_search_text": [name],
                        "time_period": [{"start_date": "2008-10-01", "end_date": "2026-12-31"}]},
            "fields": FIELDS, "page": page, "limit": 100, "sort": "Transaction Amount", "order": "desc"})
        res = d.get("results") or []
        out += res
        if not res or (res[-1].get("Transaction Amount") or 0) < MIN_ACTION or not d["page_metadata"].get("hasNext"):
            break
        page += 1
    return [r for r in out if (r.get("Transaction Amount") or 0) >= MIN_ACTION]


def facts(cik: int, out: Path, ua: str) -> None:
    path = out / f"{cik}.json.gz"
    if path.exists():
        return
    req = urllib.request.Request(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json", headers={"User-Agent": ua})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            d = json.load(r)
    except urllib.error.HTTPError as e:
        d = {"error": e.code}
    with gzip.open(path, "wt") as f:
        json.dump(d, f)
    time.sleep(0.15)


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--companies", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    a = p.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    rec = recipients(a.out)
    d = json.loads(a.companies.read_text())
    comps = [dict(zip(d["fields"], r)) for r in d["data"]]
    m = match({r["name"] for r in rec if r.get("name")}, comps)
    (a.out / "matches.json").write_text(json.dumps(m, indent=1, sort_keys=True))
    print(len(rec), "recipients;", len(m), "names matched;", len(set(m.values())), "tickers", flush=True)

    act_dir = a.out / "actions"
    act_dir.mkdir(exist_ok=True)
    def fname(n, t):
        return act_dir / f"{t}__{hashlib.md5(n.encode()).hexdigest()[:8]}.json"

    todo = [(n, t) for n, t in sorted(m.items()) if not fname(n, t).exists()]

    def job(nt):
        n, t = nt
        rows = actions(n)
        fname(n, t).write_text(json.dumps({"name": n, "ticker": t, "actions": rows}))
        return t, len(rows)

    with ThreadPoolExecutor(4) as ex:
        for i, (t, k) in enumerate(ex.map(job, todo)):
            if i % 25 == 0:
                print("actions", i, len(todo), t, k, flush=True)

    ua = os.environ.get("MTC_SEC_USER_AGENT") or Path.home().joinpath(".sec_user_agent").read_text().strip()
    fact_dir = a.out / "facts"
    fact_dir.mkdir(exist_ok=True)
    ciks = sorted({c["cik"] for c in comps if c["ticker"] in set(m.values())})
    for c in ciks:
        facts(c, fact_dir, ua)
    print("facts", len(ciks), flush=True)


if __name__ == "__main__":
    main()
