"""Paper trading in the engine's paper mode, one strategy at a time, on the latest data.

    python -m mtcx.paper run    --config config/paper.toml -s c2-micro-pead --prices DATA/prices \\
                                --signals DATA/mtcx_signals.pkl.gz --signal-symbols sue_band \\
                                --start 2026-12-14 --state STATE --reports reports/paper
    python -m mtcx.paper status --state STATE --reports reports/paper

How a run works (once a day, after the data refresh):

  1. Kill switch: if state/KILL or state/KILL.<strategy> exists, nothing runs.
  2. Stale-data guard: the calendar symbol must have a bar for the last complete NYSE session,
     at least `min_coverage` of the universe must have it too, and the signal file must be
     newer than that session's close. Any failure: no trading, status STALE, exit code 2.
  3. Deterministic replay: the framework's Engine (mode "paper", strategies at stage "paper")
     runs from the paper start date to the latest session with FrictionBroker filling orders
     against each next day's real bar. History before the start date only warms up the
     strategy and the broker's volume estimates. The new ledger replaces the old one in one
     rename, so a crash mid-run leaves yesterday's state untouched.
  4. Daily log: one row per session in reports/paper/<strategy>/daily.csv, the orders queued
     for the next open, and a comparison with the backtest (latest.md).

Replaying from the start date each day means a restart never loses open orders or strategy
state, and a re-run of the same day gives the same answer. If a vendor revises history, the
replayed P&L of past days changes; the daily log keeps what each day's run reported, and the
report flags any past day whose replayed equity moved.

Nothing here talks to a broker. Orders are simulated; no order leaves this machine.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import statistics
import sys
import tempfile
import traceback
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from mtc import config as config_mod
from mtc.data import feed, read_symbol
from mtc.engine import Engine
from mtc.ledger import Ledger
from mtc.risk import KillSwitch

from .backtest import strategy_symbols
from .calendar import LAST_KNOWN_YEAR, last_complete_session, sessions_between
from .friction import FrictionBroker
from .memstore import MemorySignals
from .sleeve import closes, symbol_pnl

CALENDAR_SYMBOL = "SPY"
WARMUP_DAYS = 90
EXIT_OK, EXIT_ERROR, EXIT_STALE = 0, 1, 2


def now_et() -> datetime:
    from zoneinfo import ZoneInfo
    return datetime.now(ZoneInfo("America/New_York")).replace(tzinfo=None)


def _last_bar_dates(prices: Path, symbols: list[str]) -> dict[str, date]:
    """Date of each symbol's last bar, read from the end of its CSV."""
    out = {}
    for s in symbols:
        p = prices / f"{s}.csv"
        if not p.exists():
            continue
        with open(p, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - 512))
            tail = f.read().decode(errors="ignore").strip().splitlines()
        if tail:
            try:
                out[s] = datetime.fromisoformat(tail[-1].split(",")[0]).date()
            except ValueError:
                pass
    return out


def guard(prices: Path, symbols: list[str], signals_path: Path, now: datetime,
          min_coverage: float = 0.9) -> tuple[list[str], date | None]:
    """Problems that make today's data unsafe to act on (empty list = fine), and the session."""
    problems = []
    if now.year > LAST_KNOWN_YEAR:
        problems.append(f"holiday table ends in {LAST_KNOWN_YEAR}: extend mtcx/calendar.py")
    want = last_complete_session(now)
    last = _last_bar_dates(prices, [CALENDAR_SYMBOL] + symbols)
    cal = last.get(CALENDAR_SYMBOL)
    if cal is None:
        problems.append(f"no {CALENDAR_SYMBOL} data in {prices}")
    elif cal < want:
        problems.append(f"{CALENDAR_SYMBOL} last bar {cal}, expected {want}: price feed is stale")
    elif cal > want:
        problems.append(f"{CALENDAR_SYMBOL} has a bar for {cal}, after the last complete session {want}: "
                        "partial-day data, refusing")
    # Universe coverage: of names that traded in the last ~2 weeks, how many have today's bar.
    recent = [s for s in symbols if s in last and (want - last[s]).days <= 14]
    if recent:
        cov = sum(last[s] >= want for s in recent) / len(recent)
        if cov < min_coverage:
            problems.append(f"only {cov:.0%} of {len(recent)} active names have a bar for {want} "
                            f"(need {min_coverage:.0%}): price download incomplete")
    if not signals_path.exists():
        problems.append(f"no signal file at {signals_path}")
    else:
        built = datetime.fromtimestamp(signals_path.stat().st_mtime)    # local clock; launchd runs in ET
        if built.date() < want:
            problems.append(f"signals built {built:%Y-%m-%d %H:%M}, before session {want}: run the refresh first")
    return problems, want


def replay(cfg_path, name, prices: Path, signals: MemorySignals, symbols: list[str], start: date,
           state: Path) -> tuple[Path, FrictionBroker, Engine]:
    """Rebuild the paper ledger for `name` from `start` and swap it in atomically."""
    firm = config_mod.load(cfg_path)
    if name not in firm.strategies:
        raise ValueError(f"unknown strategy {name!r}")
    if firm.strategies[name].stage not in ("paper",):
        raise ValueError(f"{name} is at stage {firm.strategies[name].stage!r}; paper runs need stage = \"paper\"")
    out_dir = state / "paper"
    out_dir.mkdir(parents=True, exist_ok=True)
    final = out_dir / f"{name}.db"
    for old in out_dir.glob(f".{name}.*.db"):       # left by a pass that was stopped mid-replay
        old.unlink(missing_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{name}.", suffix=".db", dir=out_dir)
    os.close(fd)
    os.unlink(tmp)
    broker = FrictionBroker(firm)
    ledger = Ledger(tmp, mode="paper")
    # Alerts off during replay: past days' events were already reported when they happened.
    eng = Engine(firm, broker, ledger, mode="paper", state_dir=state, only=[name], signals=signals)
    start_dt = datetime.combine(start, datetime.min.time())
    traded = 0
    last_ts = None
    for bar in feed(prices, sorted(set(symbols) | {CALENDAR_SYMBOL}),
                    start_dt - timedelta(days=WARMUP_DAYS), None):
        if bar.ts < start_dt:
            eng.warm(bar)
            broker.on_bar(bar)          # volume estimates only: nothing is pending yet
            continue
        eng.step(bar)
        last_ts, traded = bar.ts, traded + 1
    eng.flush()
    if last_ts is not None:
        ledger.snapshot(last_ts.date(), eng.active)
        ledger.set_meta("last_ts", last_ts.isoformat())
    ledger.set_meta("replayed_at", datetime.now().isoformat(timespec="seconds"))
    ledger.db.commit()
    ledger.db.close()
    os.replace(tmp, final)
    return final, broker, eng


def _backtest_baseline(path: Path | None) -> dict | None:
    if not path or not path.exists():
        return None
    r = json.loads(path.read_text())
    oos = r.get("absolute", {}).get("out_of_sample") or {}
    return {"daily_mean": oos.get("daily_mean"), "daily_std": oos.get("daily_std"),
            "max_drawdown": oos.get("max_drawdown"), "fills_per_day": r.get("fills_per_day"),
            "cost_bps": r.get("frictions", {}).get("spread_cost_bps_of_traded")}


def _drawdown(eq: list[float]) -> float:
    peak, dd = 0.0, 0.0                 # worst fall from the running peak, in dollars (>= 0)
    for e in eq:
        peak = max(peak, e)
        dd = max(dd, peak - e)
    return dd


def report(name: str, db: Path, broker: FrictionBroker, session: date, reports: Path,
           capital: float, baseline: dict | None, status: str, core_symbol: str | None = None,
           core_close: dict[str, float] | None = None, book_baseline: dict | None = None) -> dict:
    """Daily row, latest.md and flags. With core_symbol (a book that holds an index with its
    unused cash), every check is on the signal sleeve: the book minus the index sleeve, compared
    with the signal's own backtest (PAPER.md). The whole book is shown for information."""
    ledger = Ledger(str(db), mode="paper")
    curve = ledger.equity_curve(name)
    fills = ledger.fills(name)
    by_day = defaultdict(list)
    for f in fills:
        by_day[f[7][:10]].append(f)
    book_eq = [e for _, e in curve]
    if core_symbol:
        core_eq = symbol_pnl(fills, core_symbol, core_close or {}, [d for d, _ in curve])
        sig_fills = [f for f in fills if f[2] != core_symbol]
    else:
        core_eq, sig_fills = [0.0] * len(book_eq), fills
    eq = [a - b for a, b in zip(book_eq, core_eq)]      # the signal sleeve
    pnl = [b - a for a, b in zip([0.0] + eq[:-1], eq)]
    dd = _drawdown(eq)
    book_dd = _drawdown(book_eq)
    today = session.isoformat()
    today_fills = by_day.get(today, [])
    positions = {s: q for (st, s), q in ledger.positions(name).items() if abs(q) > 1e-9}
    sig_positions = {s: q for s, q in positions.items() if s != core_symbol}
    queued = [(o.order.symbol, o.order.side.value, o.order.qty) for ws in broker.pending.values()
              for o in ws if o.order.strategy == name]
    row = {
        "session": today, "status": status, "equity_pnl": round(book_eq[-1], 2) if book_eq else 0.0,
        "signal_pnl": round(eq[-1], 2) if eq else 0.0,
        "core_pnl": round(core_eq[-1], 2) if core_eq else 0.0,
        "day_pnl": round(pnl[-1], 2) if pnl and curve and curve[-1][0] == today else 0.0,
        "drawdown": round(dd, 2), "book_drawdown": round(book_dd, 2),
        "gross": round(ledger.gross_exposure(name), 2),
        "positions": len(sig_positions), "fills_today": len(today_fills),
        "traded_today": round(sum(f[4] * f[5] for f in today_fills), 2),
        "fees_today": round(sum(f[6] for f in today_fills), 2),
        "queued_for_next_open": len(queued),
        "spread_cost_total": round(broker.stats.spread_cost, 2),
        "halt_cancels_total": broker.stats.halt_cancels, "borrow_rejects_total": broker.stats.borrow_rejects,
        "run_at": datetime.now().isoformat(timespec="seconds"),
    }
    d = reports / name
    d.mkdir(parents=True, exist_ok=True)
    log = d / "daily.csv"
    prior = {}
    if log.exists():
        with open(log) as f:
            for r in csv.DictReader(f):
                prior[r["session"]] = r
    # Revisions: did a past day's replayed equity move since it was logged?
    replayed = dict(curve)
    revised = [s for s, r in prior.items() if s != today and r.get("status") == "OK" and s in replayed
               and abs(float(r["equity_pnl"]) - replayed[s]) > 0.01 * capital / 100]
    if today not in prior:
        new = not log.exists()
        with open(log, "a", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(row))
            if new:
                w.writeheader()
            w.writerow(row)

    # Comparison with the backtest (out-of-sample period).
    lines = [f"# Paper: {name}, session {today}", "", f"Status: **{status}**", ""]
    if core_symbol:
        bb = book_baseline or {}
        lines += [f"Book = signal + {core_symbol} with the unused cash. The checks below are on the signal",
                  f"sleeve (book minus the {core_symbol} sleeve), against the signal's own backtest (PAPER.md).", "",
                  f"| book | paper | backtest (OOS) |", "|---|---|---|",
                  f"| P&L, whole book ($) | {book_eq[-1] if book_eq else 0.0:.2f} | |",
                  f"| P&L, {core_symbol} sleeve ($) | {core_eq[-1] if core_eq else 0.0:.2f} | |",
                  f"| max drawdown, whole book ($) | {book_dd:.2f} | "
                  f"{'n/a' if bb.get('max_drawdown') is None else format(bb['max_drawdown'], '.2f')} |", ""]
    lines += ["| signal | paper | backtest (OOS) |", "|---|---|---|"]
    n = len(pnl)
    mean = statistics.fmean(pnl) if pnl else 0.0
    sd = statistics.pstdev(pnl) if n > 1 else 0.0
    b = baseline or {}
    fb = lambda k: "n/a" if b.get(k) is None else f"{b[k]:.2f}"
    lines.append(f"| sessions | {n} | |")
    lines.append(f"| mean daily P&L ($) | {mean:.2f} | {fb('daily_mean')} |")
    lines.append(f"| sd daily P&L ($) | {sd:.2f} | {fb('daily_std')} |")
    lines.append(f"| max drawdown ($) | {dd:.2f} | {fb('max_drawdown')} |")
    lines.append(f"| fills per day | {len(sig_fills) / max(n, 1):.2f} | {fb('fills_per_day')} |")
    flags = []
    if b.get("daily_mean") is not None and b.get("daily_std") and n >= 5:
        se = b["daily_std"] / n ** 0.5
        z = (mean - b["daily_mean"]) / se if se else 0.0
        lines.append(f"| tracking z (paper mean vs backtest) | {z:.2f} | within +/-2 |")
        if abs(z) > 2:
            flags.append(f"mean daily P&L is {z:.1f} standard errors from the backtest")
    # PAPER.md stop rule 1: the smaller of 1.5x the backtest's OOS drawdown and 10% of the allocation.
    dd_limit = 0.10 * capital
    if b.get("max_drawdown") is not None:
        dd_limit = min(dd_limit, 1.5 * b["max_drawdown"])
    lines.append(f"| drawdown stop (PAPER.md rule 1) | {dd:.2f} of {dd_limit:.2f} | |")
    if dd > dd_limit:
        flags.append(f"STOP RULE: drawdown ${dd:,.0f} is beyond ${dd_limit:,.0f} (PAPER.md rule 1): end the paper run")
    if revised:
        flags.append(f"replayed equity changed for {len(revised)} past session(s) (data revised): {', '.join(sorted(revised)[-5:])}")
    lines += ["", "## Positions", ""] + ([f"- {s}: {q:g}" for s, q in sorted(positions.items())] or ["- none"])
    lines += ["", "## Orders queued for the next open", ""] + ([f"- {s} {side} {q:g}" for s, side, q in queued] or ["- none"])
    lines += ["", "## Today's fills", ""] + ([f"- {f[2]} {f[3]} {f[4]:g} @ {f[5]:.4f} fee {f[6]:.2f}" for f in today_fills] or ["- none"])
    lines += ["", "## Flags", ""] + ([f"- {x}" for x in flags] or ["- none"])
    (d / "latest.md").write_text("\n".join(lines) + "\n")
    row["flags"] = flags
    return row


def write_status(state: Path, name: str, status: str, detail: str, session: date | None) -> None:
    p = state / "paper" / "status.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    cur = json.loads(p.read_text()) if p.exists() else {}
    cur[name] = {"status": status, "detail": detail, "session": session.isoformat() if session else None,
                 "at": datetime.now().isoformat(timespec="seconds")}
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(cur, indent=2))
    os.replace(tmp, p)


def _symbols(a, sig: MemorySignals) -> list[str]:
    have = {x.stem for x in a.prices.glob("*.csv")}
    syms = set()
    if a.symbols_file:
        syms |= {s.strip().upper() for s in a.symbols_file.read_text().split() if s.strip()}
    if a.signal_symbols:
        syms |= sig.symbols(a.signal_symbols)
    syms |= strategy_symbols(a.config, a.strategy)      # a core or hedge ETF the strategy trades
    return sorted(s for s in syms if s in have)


def cmd_run(a) -> int:
    name, state = a.strategy, a.state
    kill = KillSwitch(state)
    firm_kill = Path(os.environ.get("MTCX_FIRM_STATE", "/opt/mtc/engine/state")) / "KILL"
    if firm_kill.exists():
        write_status(state, name, "KILLED", f"firm-wide kill switch {firm_kill} is set; not running", None)
        print(f"{name}: firm-wide kill switch {firm_kill} is set; not running")
        return EXIT_OK
    if kill.killed(name):
        write_status(state, name, "KILLED", "kill switch file present; not running", None)
        print(f"{name}: kill switch is set ({state}/KILL or KILL.{name}); not running")
        return EXIT_OK
    now = datetime.fromisoformat(a.now) if a.now else now_et()
    try:
        sig = MemorySignals.load(a.signals) if a.signals.exists() else MemorySignals()
        symbols = _symbols(a, sig)
        problems, session = guard(a.prices, symbols, a.signals, now)
        if problems:
            write_status(state, name, "STALE", "; ".join(problems), session)
            print(f"{name}: NOT TRADING, data is not safe to act on:\n  - " + "\n  - ".join(problems))
            return EXIT_STALE
        if session < a.start:
            write_status(state, name, "WAITING", f"paper starts {a.start}", session)
            print(f"{name}: paper period starts {a.start}; nothing to do")
            return EXIT_OK
        db, broker, _ = replay(a.config, name, a.prices, sig, symbols, a.start, state)
        core = config_mod.load(a.config).strategies[name].params.get("core_symbol")
        core = str(core).upper() if core else None
        row = report(name, db, broker, session, a.reports, a.capital,
                     _backtest_baseline(a.baseline), "OK", core_symbol=core,
                     core_close=closes(a.prices, core) if core else None,
                     book_baseline=_backtest_baseline(a.book_baseline))
        write_status(state, name, "OK", f"{len(row['flags'])} flag(s)", session)
        print(json.dumps(row, indent=2))
        return EXIT_OK
    except Exception as e:
        write_status(state, name, "ERROR", repr(e), None)
        traceback.print_exc()
        return EXIT_ERROR


def cmd_status(a) -> int:
    """One screen of health. Exit 0 only if every paper strategy ran OK for the last session."""
    p = a.state / "paper" / "status.json"
    kill = KillSwitch(a.state)
    print(f"kill switch: {'ALL TRADING STOPPED (state/KILL)' if kill.killed() else 'off'}")
    if not p.exists():
        print("no paper run recorded yet")
        return EXIT_ERROR
    want = last_complete_session(now_et())
    ok = True
    for name, s in sorted(json.loads(p.read_text()).items()):
        late = s.get("session") and sessions_between(date.fromisoformat(s["session"]), want) > 0
        flag = "" if s["status"] in ("OK", "WAITING") and not late else "  <-- needs attention"
        ok &= not flag
        print(f"{name:<24} {s['status']:<8} session {s.get('session')}  at {s['at']}  {s['detail']}{flag}"
              f"{'  (killed)' if kill.killed(name) else ''}")
        latest = a.reports / name / "latest.md"
        if latest.exists():
            print(f"{'':<24} report: {latest}")
    return EXIT_OK if ok else EXIT_ERROR


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="mtcx.paper")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--config", required=True)
    r.add_argument("-s", "--strategy", required=True)
    r.add_argument("--prices", required=True, type=Path)
    r.add_argument("--signals", required=True, type=Path)
    r.add_argument("--symbols-file", type=Path)
    r.add_argument("--signal-symbols")
    r.add_argument("--start", required=True, type=date.fromisoformat, help="first paper session")
    r.add_argument("--state", required=True, type=Path)
    r.add_argument("--reports", required=True, type=Path)
    r.add_argument("--baseline", type=Path, help="backtest JSON to compare against (the signal on its own)")
    r.add_argument("--book-baseline", type=Path, help="backtest JSON of the whole book, when it holds a core index")
    r.add_argument("--capital", type=float, default=20_000)
    r.add_argument("--now", help="pretend it is this US/Eastern time (tests, smoke runs)")
    s = sub.add_parser("status")
    s.add_argument("--state", required=True, type=Path)
    s.add_argument("--reports", required=True, type=Path)
    a = p.parse_args(argv)
    return cmd_run(a) if a.cmd == "run" else cmd_status(a)


if __name__ == "__main__":
    sys.exit(main())
