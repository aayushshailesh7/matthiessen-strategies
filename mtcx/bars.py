"""Daily bar refresh from Alpaca for the paper runs, one symbol at a time, tolerant of bad tickers.

    python -m mtcx.bars --symbols-file config/universe.txt --data data/bars --feed sip

Uses the framework's recorder (`mtc.feeds.alpaca.record`: appends bars newer than each file's
last row, split- and dividend-adjusted, stamped 16:00 US/Eastern). The framework's
`alpaca-record` command stops at the first error; here a ticker Alpaca rejects is logged and
skipped. The run fails (exit 1) if the calendar symbol fails, if the feed or keys are refused,
or if more than 10% of symbols fail: the paper guard then sees stale data and does not trade.
Paced under the free plan's 200 requests a minute. Reads APCA_API_KEY_ID / APCA_API_SECRET_KEY.
"""
from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime
from pathlib import Path

from mtc.feeds import alpaca as alpaca_feed

CALENDAR = ["SPY", "IWM", "IWC", "XBI"]


def refresh(symbols, data: Path, feed: str, start: datetime, *, record=alpaca_feed.record,
            pause: float = 0.31, log=print) -> int:
    syms = list(dict.fromkeys(CALENDAR + list(symbols)))
    failed: dict[str, str] = {}
    added = 0
    for n, s in enumerate(syms):
        try:
            added += sum(record([s], "1Day", data, start=start, feed=feed).values())
        except Exception as e:                       # noqa: BLE001 - one bad ticker must not stop the rest
            code = getattr(e, "code", None) or getattr(e, "status", None)
            failed[s] = f"{type(e).__name__} {code or ''} {str(e)[:120]}".strip()
            if s == "SPY":
                if code in (401, 403):
                    log(f"FAIL SPY: HTTP {code}: keys rejected, or the plan does not allow feed={feed}")
                else:
                    log(f"FAIL SPY: {failed[s]}")
                return 1
        if n % 500 == 0:
            log(f"  {n}/{len(syms)} symbols, {added} bars added, {len(failed)} failed")
        if pause:
            time.sleep(pause)
    for s, msg in list(failed.items())[:20]:
        log(f"  skipped {s}: {msg}")
    share = len(failed) / len(syms)
    log(f"bars: {len(syms)} symbols, {added} bars added, {len(failed)} failed ({share:.1%}), feed={feed}")
    return 1 if share > 0.10 else 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="mtcx.bars")
    p.add_argument("--symbols-file", required=True, type=Path)
    p.add_argument("--data", required=True, type=Path)
    p.add_argument("--feed", default="sip", choices=["sip", "iex"])
    p.add_argument("--start", default="2025-06-01")
    a = p.parse_args(argv)
    syms = [s.strip().upper() for s in a.symbols_file.read_text().split() if s.strip() and not s.startswith("#")]
    return refresh(syms, a.data, a.feed, datetime.fromisoformat(a.start))


if __name__ == "__main__":
    sys.exit(main())
