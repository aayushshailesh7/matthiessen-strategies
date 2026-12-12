"""NYSE sessions, enough for the stale-data guard. Full-day holidays only; early closes are
normal sessions for daily bars. Extend HOLIDAYS each December (the status command warns when
the table runs out)."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

HOLIDAYS = {
    # 2025
    date(2025, 1, 1), date(2025, 1, 9), date(2025, 1, 20), date(2025, 2, 17), date(2025, 4, 18),
    date(2025, 5, 26), date(2025, 6, 19), date(2025, 7, 4), date(2025, 9, 1), date(2025, 11, 27),
    date(2025, 12, 25),
    # 2026
    date(2026, 1, 1), date(2026, 1, 19), date(2026, 2, 16), date(2026, 4, 3), date(2026, 5, 25),
    date(2026, 6, 19), date(2026, 7, 3), date(2026, 9, 7), date(2026, 11, 26), date(2026, 12, 25),
    # 2027
    date(2027, 1, 1), date(2027, 1, 18), date(2027, 2, 15), date(2027, 3, 26), date(2027, 5, 31),
    date(2027, 6, 18), date(2027, 7, 5), date(2027, 9, 6), date(2027, 11, 25), date(2027, 12, 24),
}
LAST_KNOWN_YEAR = max(d.year for d in HOLIDAYS)

# Daily bars for a session are taken as final this long after the 16:00 close.
BARS_FINAL = time(16, 45)


def is_session(d: date) -> bool:
    return d.weekday() < 5 and d not in HOLIDAYS


def previous_session(d: date) -> date:
    d -= timedelta(days=1)
    while not is_session(d):
        d -= timedelta(days=1)
    return d


def last_complete_session(now_et: datetime) -> date:
    """The latest session whose daily bar should exist at `now_et` (naive US/Eastern)."""
    d = now_et.date()
    if is_session(d) and now_et.time() >= BARS_FINAL:
        return d
    return previous_session(d)


def sessions_between(a: date, b: date) -> int:
    """Sessions in (a, b]."""
    n, d = 0, a
    while d < b:
        d += timedelta(days=1)
        n += is_session(d)
    return n
