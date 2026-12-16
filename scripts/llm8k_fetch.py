"""Download C13's data (research/14-llm-8k-events-preregistration.md); files stay outside git.

    python scripts/llm8k_fetch.py --companies DIR/tickers_exchange.json --out DIR/llm8k \
        --start YYYY-MM-DD [--end 2026-12-11]

--start should be the first day of the contaminated year (the model's cutoff minus 12 months,
plus a day; `scripts/llm8k_classify.py windows --cutoff ...` prints it).

1. raw/: Yahoo daily bars (research only, D-003) for SPY, IWM, ^IRX and one ticker per listed
   company (NYSE, Nasdaq, NYSE American).
2. edgar/: the framework's EDGAR cache (submissions, filing index headers, exhibits), with
   MTC_SEC_USER_AGENT.
3. docs.jsonl: one line per 8-K (not 8-K/A) with an EX-99.1, public in [start, end], whose stock
   passed the eligibility rule at the last close before the public date (the pre-filter).
4. fetch_counts.json: how many filings each step dropped.

Data cleaning (not strategy choices):
- A company with several listed tickers (share classes) uses the first one in SEC's file.
- Yahoo symbols use '-' for '.', and that symbol is the ticker everywhere after this.
- Re-running skips documents already in docs.jsonl; EDGAR answers come from the cache.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from mtc.edgar.client import SUBMISSIONS_URL, EdgarClient, archive_url  # noqa: E402
from mtc.edgar.press import html_to_text, normalize as norm_text, parse_index_headers  # noqa: E402

from mtcx.eventbook import Market  # noqa: E402
from mtcx.llm8k import END, TEXT_KEEP, pick_ex991, public_time  # noqa: E402

EXCHANGES = ("NYSE", "Nasdaq", "NYSE American", "NYSE MKT")
ETFS = ("SPY", "IWM", "^IRX")


def listed_companies(companies_json: dict) -> dict[int, str]:
    """CIK -> Yahoo ticker, one per company (the first listed one in SEC's file)."""
    out: dict[int, str] = {}
    for r in companies_json["data"]:
        c = dict(zip(companies_json["fields"], r))
        if c.get("exchange") in EXCHANGES and c.get("ticker") and int(c["cik"]) not in out:
            out[int(c["cik"])] = str(c["ticker"]).upper().replace(".", "-")
    return out


def fetch_prices(raw: Path, symbols, get=None, log=print) -> None:
    import gzip
    if get is None:
        from cef_fetch import get                                 # Yahoo chart API, as C9-C12
    raw.mkdir(parents=True, exist_ok=True)
    todo = [s for s in symbols if not (raw / f"{s.replace('^', '_')}.json.gz").exists()]
    for i, s in enumerate(todo):
        d = get(s)
        with gzip.open(raw / f"{s.replace('^', '_')}.json.gz", "wt") as f:
            json.dump(d or {"chart": {"result": []}}, f)
        if i % 250 == 0:
            log("prices", i, len(todo), s, flush=True)


def eight_ks(client: EdgarClient, cik: int, start: str, end: str) -> tuple[list[dict], list[str]]:
    """8-K filings (amendments excluded) public in [start, end], with the raw acceptance time,
    plus the company's current and former names."""
    sub = client.get_json(SUBMISSIONS_URL.format(cik=cik))
    names = [sub.get("name") or ""] + [f.get("name") or "" for f in sub.get("formerNames") or []]
    blocks = [sub["filings"]["recent"]]
    for f in sub["filings"].get("files", []):
        if (f.get("filingTo") or "9999") >= start:
            blocks.append(client.get_json(f"https://data.sec.gov/submissions/{f['name']}"))
    out, seen = [], set()
    for b in blocks:
        n = len(b.get("accessionNumber", []))
        col = lambda k: b.get(k) or [""] * n                     # noqa: E731
        for acc, form, acc_raw, items, doc in zip(col("accessionNumber"), col("form"), col("acceptanceDateTime"),
                                                  col("items"), col("primaryDocument")):
            if form != "8-K" or not acc_raw or acc in seen:
                continue
            ts = public_time(acc_raw)
            if not (start <= ts.date().isoformat() <= end):
                continue
            seen.add(acc)
            out.append({"accession": acc, "accepted_raw": acc_raw, "public_ts": ts.isoformat(),
                        "public_date": ts.date().isoformat(), "primary_doc": doc or "",
                        "items": [i.strip() for i in (items or "").split(",") if i.strip()]})
    out.sort(key=lambda r: (r["public_ts"], r["accession"]))
    return out, [n for n in names if n]


def exhibit(client: EdgarClient, cik: int, accession: str) -> tuple[str, str] | None:
    """(text, url) of the filing's EX-99.1, or None."""
    hdr = client.get_text(archive_url(cik, accession, f"{accession}-index-headers.html"))
    doc = pick_ex991(parse_index_headers(hdr))
    if doc is None:
        return None
    url = archive_url(cik, accession, doc["name"])
    raw = client.get_text(url)
    text = html_to_text(raw) if "<" in raw[:4000] else norm_text(raw)
    return text[:TEXT_KEEP], url


def collect(client: EdgarClient, companies: dict[int, str], mk: Market, start: str, end: str, out: Path,
            workers: int = 4, log=print) -> dict:
    docs_path = out / "docs.jsonl"
    done = set()
    if docs_path.exists():
        done = {json.loads(ln)["doc_id"] for ln in docs_path.read_text().splitlines() if ln.strip()}
    counts = {"companies": len(companies), "companies_with_prices": 0, "eight_ks_in_range": 0,
              "not_eligible_before": 0, "no_ex991": 0, "fetch_errors": 0, "docs_new": 0, "docs_kept_from_before": 0}
    lock = threading.Lock()
    fout = open(docs_path, "a")

    def eligible_before(tk: str, public_date: str) -> bool:
        i = mk.first_on_or_after(public_date)
        i = (mk.T if i is None else i) - 1                        # last close before the public date
        return i >= 0 and bool(mk.ELIG[mk.col[tk], i])

    def one(cik_tk):
        cik, tk = cik_tk
        if tk not in mk.col:
            return
        try:
            filings, names = eight_ks(client, cik, start, end)
        except Exception as e:                                    # noqa: BLE001  (logged and counted)
            with lock:
                counts["fetch_errors"] += 1
            log("submissions failed", cik, tk, type(e).__name__, e, flush=True)
            return
        c = {"companies_with_prices": 1, "eight_ks_in_range": len(filings), "not_eligible_before": 0,
             "no_ex991": 0, "fetch_errors": 0, "docs_new": 0, "docs_kept_from_before": 0}
        for f in filings:
            if f["accession"] in done:
                c["docs_kept_from_before"] += 1
                continue
            if not eligible_before(tk, f["public_date"]):
                c["not_eligible_before"] += 1
                continue
            try:
                ex = exhibit(client, cik, f["accession"])
            except Exception as e:                                # noqa: BLE001
                c["fetch_errors"] += 1
                log("exhibit failed", cik, f["accession"], type(e).__name__, e, flush=True)
                continue
            if ex is None:
                c["no_ex991"] += 1
                continue
            text, url = ex
            row = {"doc_id": f["accession"], "cik": cik, "ticker": tk, "names": names, "url": url, **f, "text": text}
            with lock:
                fout.write(json.dumps(row) + "\n")
                fout.flush()
            c["docs_new"] += 1
        with lock:
            for k, v in c.items():
                counts[k] += v

    items = sorted(companies.items())
    with ThreadPoolExecutor(workers) as ex:
        for i, _ in enumerate(ex.map(one, items)):
            if i % 200 == 0:
                log("companies", i, len(items), counts, flush=True)
    fout.close()
    (out / "fetch_counts.json").write_text(json.dumps({"start": start, "end": end, **counts}, indent=1) + "\n")
    return counts


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--companies", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--start", required=True)
    p.add_argument("--end", default=END)
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--skip-prices", action="store_true", help="use the bars already in OUT/raw")
    a = p.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    companies = listed_companies(json.loads(a.companies.read_text()))
    raw = a.out / "raw"
    if not a.skip_prices:
        fetch_prices(raw, list(ETFS) + sorted(set(companies.values())))
    since = (date.fromisoformat(a.start) - timedelta(days=60)).isoformat()     # 20-day volume window + slack
    mk = Market(raw, set(companies.values()), "IWM", since=since)
    ua = os.environ.get("MTC_SEC_USER_AGENT")
    if not ua:
        raise SystemExit("set MTC_SEC_USER_AGENT (the SEC refuses anonymous clients)")
    client = EdgarClient(a.out / "edgar", user_agent=ua)
    counts = collect(client, companies, mk, a.start, a.end, a.out, workers=a.workers)
    print(json.dumps(counts, indent=1))


if __name__ == "__main__":
    main()
