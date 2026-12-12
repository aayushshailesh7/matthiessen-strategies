"""Alpaca access check and IEX-vs-full-market volume comparison (read-only; places no orders).

    APCA_API_KEY_ID=... APCA_API_SECRET_KEY=... .venv/bin/python scripts/alpaca_check.py

Steps:
  1. GET /v2/account on the PAPER host (never the live host).
  2. Daily bars for a few small caps over a past window with feed=iex and feed=sip.
  3. Prints IEX volume / SIP volume per symbol. If sip is refused, the plan is IEX-only for
     that request, and volume caps computed from Alpaca bars would understate real volume.

Key ID from APCA_API_KEY_ID or ~/.alpaca_key_id; secret from APCA_API_SECRET_KEY. (In the
research container the secret is added by the network proxy, so a placeholder is sent.)
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

PAPER = "https://paper-api.alpaca.markets"
DATA = "https://data.alpaca.markets"
SYMBOLS = ["SLS", "OCGN", "SNDL", "CLOV", "SPY"]
WINDOW = ("2025-06-02", "2025-06-27")


def _headers() -> dict:
    kf = next((p for p in (Path.home() / ".alpaca_key_id", Path("/home/user/.alpaca_key_id")) if p.exists()), None)
    kid = os.environ.get("APCA_API_KEY_ID") or (kf.read_text().strip() if kf else "")
    return {"APCA-API-KEY-ID": kid, "APCA-API-SECRET-KEY": os.environ.get("APCA_API_SECRET_KEY", "proxy-injected")}


def get(url: str) -> tuple[int, dict | str]:
    req = urllib.request.Request(url, headers=_headers())
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(errors="replace")[:300]


def bars(feed: str) -> tuple[int, dict]:
    url = (f"{DATA}/v2/stocks/bars?symbols={','.join(SYMBOLS)}&timeframe=1Day&start={WINDOW[0]}"
           f"&end={WINDOW[1]}&adjustment=raw&feed={feed}&limit=10000")
    code, body = get(url)
    if code != 200:
        return code, {}
    vol = {}
    for sym, rows in (body.get("bars") or {}).items():
        vol[sym] = sum(r["v"] for r in rows)
    return code, vol


def main() -> int:
    code, body = get(f"{PAPER}/v2/account")
    if code != 200:
        print(f"FAIL /v2/account on the paper host: HTTP {code} {body}")
        return 1
    print(f"ok   /v2/account: status {body.get('status')}, equity {body.get('equity')}")
    c_iex, iex = bars("iex")
    if c_iex != 200:
        print(f"FAIL market data feed=iex: HTTP {c_iex}")
        return 1
    print(f"ok   market data feed=iex: {len(iex)} symbols")
    c_sip, sip = bars("sip")
    if c_sip != 200:
        print(f"sip  refused (HTTP {c_sip}): this plan gives IEX-only volume for these requests")
        return 0
    print(f"ok   market data feed=sip (historical, full market)")
    print(f"{'symbol':<8}{'IEX volume':>16}{'SIP volume':>16}{'IEX share':>11}")
    for s in SYMBOLS:
        a, b = iex.get(s, 0), sip.get(s, 0)
        print(f"{s:<8}{a:>16,.0f}{b:>16,.0f}{(a / b if b else float('nan')):>11.1%}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
