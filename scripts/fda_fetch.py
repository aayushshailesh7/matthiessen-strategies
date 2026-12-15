"""Download FDA 510(k) decisions from openFDA (api.fda.gov), month by month, for C11.

    python scripts/fda_fetch.py --start 2008-01 --end 2026-12 --out DIR/510k.csv

No API key: openFDA allows 240 requests a minute and 1,000 a day per address without one; this
makes about 230. Data stays outside git.
"""
from __future__ import annotations

import argparse
import csv
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from calendar import monthrange
from pathlib import Path

URL = "https://api.fda.gov/device/510k.json"
FIELDS = ["k_number", "applicant", "decision_date", "decision_code", "date_received", "product_code", "device_name"]


def get(params: dict) -> dict:
    q = urllib.parse.urlencode(params, safe="[]+:")
    for attempt in range(5):
        try:
            with urllib.request.urlopen(f"{URL}?{q}", timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404:                    # openFDA answers 404 when nothing matches
                return {"results": [], "meta": {"results": {"total": 0}}}
            time.sleep(3 * (attempt + 1))
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"openFDA failed for {params}")


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--start", default="2008-01")
    p.add_argument("--end", default="2026-12")
    p.add_argument("--out", required=True, type=Path)
    a = p.parse_args(argv)
    y, m = map(int, a.start.split("-"))
    ey, em = map(int, a.end.split("-"))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with open(a.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        while (y, m) <= (ey, em):
            last = monthrange(y, m)[1]
            search = f"decision_date:[{y}{m:02d}01+TO+{y}{m:02d}{last}]"
            skip, total = 0, None
            while total is None or skip < total:
                d = get({"search": search, "limit": 1000, "skip": skip})
                total = d["meta"]["results"]["total"]
                for r in d["results"]:
                    w.writerow({k: r.get(k, "") for k in FIELDS})
                    n += 1
                skip += 1000
                time.sleep(0.3)
            print(f"{y}-{m:02d} {total}", flush=True)
            m += 1
            if m == 13:
                y, m = y + 1, 1
    print("rows", n)


if __name__ == "__main__":
    main()
