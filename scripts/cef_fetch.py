"""Download C9's research data from Yahoo (research only; files stay outside git).

For each candidate ticker: the fund's daily bars with dividends (`TICKER`) and its NAV history
(`X<TICKER>X`). Also the hedge ETFs and ^IRX. One gzipped JSON chart response per symbol.

    python scripts/cef_fetch.py --candidates DIR/candidates.txt --out DIR/raw
"""
from __future__ import annotations

import argparse
import gzip
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

URL = "https://query1.finance.yahoo.com/v8/finance/chart/"
HEADERS = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
EXTRA = ["SPY", "EFA", "IEF", "HYG", "MUB", "^IRX"]


def get(symbol: str) -> dict | None:
    q = urllib.parse.urlencode({"period1": 0, "period2": int(time.time()) + 86400,
                                "interval": "1d", "events": "div,split"})
    req = urllib.request.Request(URL + urllib.parse.quote(symbol) + "?" + q, headers=HEADERS)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            time.sleep(5 * (attempt + 1))
        except (urllib.error.URLError, TimeoutError):
            time.sleep(5 * (attempt + 1))
    return None


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--candidates", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    a = p.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    tickers = [t.strip().upper().replace(".", "-") for t in a.candidates.read_text().split() if t.strip()]
    symbols = EXTRA + [s for t in tickers for s in (t, f"X{t}X")]
    for i, s in enumerate(symbols):
        path = a.out / f"{s.replace('^', '_')}.json.gz"
        if path.exists():
            continue
        d = get(s)
        with gzip.open(path, "wt") as f:
            json.dump(d or {}, f)
        time.sleep(0.4)
        if i % 100 == 0:
            print(i, len(symbols), flush=True)


if __name__ == "__main__":
    main()
