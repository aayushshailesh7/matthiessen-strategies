"""Unattended daily runner for paper trading (launchd keeps it alive; see infra/ and DEPLOY.md).

    python -m mtcx.daemon            # loop forever: wait for the daily slot, refresh data, run paper
    python -m mtcx.daemon --once     # one refresh + paper pass now, then exit (what `make paper` does)
    python -m mtcx.daemon --once --skip-refresh   # paper pass on the data already on disk
    python -m mtcx.daemon status     # health: heartbeat, last pass, paper status, kill switch, data age

Settings come from the environment (the Makefile loads .env; launchd loads it through
scripts/run.sh). See .env.example. Nothing here can trade real money: the only broker it builds
is the simulated FrictionBroker, the engine runs in "paper" mode, and MTC_ALLOW_LIVE is never
read. Going live is a founder decision made in the firm's own repo (DEPLOY.md, "Before live").

Each daily pass:
  1. refresh daily bars (Alpaca, `python -m mtcx.bars`), SEC filings and earnings (`mtc edgar-sue`),
     and rebuild the signal file (`python -m mtcx.prep`);
  2. run `python -m mtcx.paper run` for every strategy listed in config/paper-runs.toml.
A refresh step that fails does not stop step 2: the paper runner's own guard then sees stale
data and refuses to trade, and an alert goes out. SIGTERM (launchctl bootout, shutdown) stops
the current step and exits; a paper ledger is only ever replaced whole, so a stop at any point
leaves the last good state.
"""
from __future__ import annotations

import argparse
import json
import logging
import logging.handlers
import os
import signal
import subprocess
import sys
import time
import tomllib
from datetime import datetime, timedelta
from pathlib import Path

from .calendar import is_session, last_complete_session

HOME = Path(os.environ.get("MTCX_HOME", Path(__file__).resolve().parents[1]))


def _path(var: str, default: str) -> Path:
    p = Path(os.environ.get(var, default))
    return p if p.is_absolute() else HOME / p


DATA = _path("MTCX_DATA", "data")
STATE = _path("MTCX_STATE", "state")
REPORTS = _path("MTCX_REPORTS", "reports/paper")
LOGS = _path("MTCX_LOGS", "logs")
RUNS = _path("MTCX_PAPER_RUNS", "config/paper-runs.toml")
BARS = _path("MTCX_BARS", "data/bars")                    # Alpaca daily bars (paper data)
RUN_AT = os.environ.get("MTCX_RUN_AT", "17:15")          # local wall clock of the box (Central on the minis)
STEP_TIMEOUT = int(os.environ.get("MTCX_STEP_TIMEOUT", str(3 * 3600)))

log = logging.getLogger("mtcx")
_stop = False
_child: subprocess.Popen | None = None


def setup_logging() -> None:
    LOGS.mkdir(parents=True, exist_ok=True)
    h = logging.handlers.RotatingFileHandler(LOGS / "mtcx.log", maxBytes=10_000_000, backupCount=10)
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(h)
    if sys.stderr.isatty():                  # under launchd stderr is a file that never rotates
        s = logging.StreamHandler(sys.stderr)
        s.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        log.addHandler(s)
    log.setLevel(logging.INFO)


def _on_signal(signum, _frame) -> None:
    global _stop
    _stop = True
    log.warning("signal %s: stopping after cleanup", signum)
    if _child and _child.poll() is None:
        _child.terminate()


def alert(msg: str) -> None:
    log.warning("ALERT %s", msg)
    try:
        from mtc.alerts import Alerter
        Alerter("env").send(f"[mtcx paper] {msg}")
    except Exception as e:                       # alerts must never take the runner down
        log.error("alert failed: %r", e)


def run_step(name: str, cmd: list[str], env: dict | None = None) -> int:
    """Run one step as a child process; its output goes to the rotating log."""
    global _child
    if _stop:
        return -1
    log.info("step %s: %s", name, " ".join(cmd))
    t0 = time.time()
    _child = subprocess.Popen(cmd, cwd=HOME, env={**os.environ, "PYTHONUNBUFFERED": "1", **(env or {})},
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        for line in _child.stdout:
            log.info("  %s| %s", name, line.rstrip())
        rc = _child.wait(timeout=STEP_TIMEOUT)
    except subprocess.TimeoutExpired:
        _child.kill()
        rc = -9
    finally:
        _child = None
    log.info("step %s: exit %s after %.0fs", name, rc, time.time() - t0)
    return rc


def load_runs() -> dict:
    cfg = tomllib.loads(RUNS.read_text())
    return cfg.get("run", {}), cfg.get("paper", {})


def refresh() -> dict:
    py = sys.executable
    mtc = [py, "-m", "mtc.cli", "--state", str(STATE)]
    universe = _path("MTCX_UNIVERSE", "config/universe.txt")
    res = {}
    # Paper and live data must come from Alpaca, never Yahoo (framework docs/DATA.md). Volume caps
    # and the dollar-volume filters need full-market volume, so the default feed is "sip"; the
    # free plan's "iex" volume is one exchange's share and would make them wrong (REPORT.md).
    feed = os.environ.get("MTCX_ALPACA_FEED", "sip")
    res["bars"] = run_step("bars", [py, "-m", "mtcx.bars", "--symbols-file", str(universe), "--data", str(BARS),
                                    "--feed", feed, "--start", os.environ.get("MTCX_BARS_START", "2025-06-01")])
    if not os.environ.get("MTC_SEC_USER_AGENT"):
        log.error("MTC_SEC_USER_AGENT is not set: the SEC refuses anonymous clients; skipping EDGAR")
        res["edgar"] = -2
    else:
        res["edgar"] = run_step("edgar", mtc + ["edgar-sue", "--symbols-file", str(universe),
                                                "--cache", str(DATA / "edgar"), "--signals-db", str(DATA / "signals.db"),
                                                "--start", "2012-01-01", "--workers", "4", "--max-rps", "8"])
    if res["bars"] != 0 or res["edgar"] != 0:
        # Leave the old signal file in place: the paper guard sees it is older than the session
        # and refuses to trade, instead of trading on signals built from incomplete inputs.
        log.error("not rebuilding signals: a refresh step failed (%s)", res)
        res["prep"] = -3
        return res
    res["prep"] = run_step("prep", [py, "-m", "mtcx.prep", "--prices", str(BARS),
                                    "--edgar", str(DATA / "edgar"), "--sue-db", str(DATA / "signals.db"),
                                    "--out", str(DATA / "mtcx_signals.pkl.gz")])
    return res


def paper_pass() -> dict:
    runs, common = load_runs()
    res = {}
    for name, r in runs.items():
        cmd = [sys.executable, "-m", "mtcx.paper", "run", "--config", str(HOME / common.get("config", "config/paper.toml")),
               "-s", name, "--prices", str(BARS), "--signals", str(DATA / "mtcx_signals.pkl.gz"),
               "--start", str(r["start"]), "--state", str(STATE), "--reports", str(REPORTS),
               "--capital", str(common.get("capital", 20000))]
        if r.get("signal_symbols"):
            cmd += ["--signal-symbols", r["signal_symbols"]]
        if r.get("symbols_file"):
            cmd += ["--symbols-file", str(DATA / r["symbols_file"])]
        if r.get("baseline"):
            cmd += ["--baseline", str(HOME / r["baseline"])]
        if r.get("book_baseline"):
            cmd += ["--book-baseline", str(HOME / r["book_baseline"])]
        rc = run_step(f"paper:{name}", cmd)
        res[name] = rc
        if rc == 2:
            alert(f"{name}: data stale or incomplete; did NOT trade today (see {LOGS / 'mtcx.log'})")
        elif rc != 0:
            alert(f"{name}: paper run failed with exit {rc} (see {LOGS / 'mtcx.log'})")
    return res


def heartbeat(**kw) -> None:
    p = STATE / "daemon.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    cur = json.loads(p.read_text()) if p.exists() else {}
    cur.update(kw, pid=os.getpid(), heartbeat=datetime.now().isoformat(timespec="seconds"))
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(cur, indent=2))
    os.replace(tmp, p)


def one_pass(skip_refresh: bool = False) -> bool:
    from .paper import now_et
    session = last_complete_session(now_et())
    log.info("daily pass for session %s", session)
    refreshed = {} if skip_refresh else refresh()
    if any(rc not in (0,) for rc in refreshed.values()):
        alert(f"data refresh had failures: {refreshed}; the paper guard decides whether to trade")
    papered = paper_pass() if not _stop else {}
    ok = bool(papered) and all(rc == 0 for rc in papered.values())
    heartbeat(last_pass={"session": session.isoformat(), "at": datetime.now().isoformat(timespec="seconds"),
                         "refresh": refreshed, "paper": papered, "ok": ok})
    return ok


def should_run(now_local: datetime, now_et_: datetime, last_pass: dict) -> bool:
    """Once per session: at RUN_AT local time on the session's evening, or at once to catch up
    on a session whose pass was missed (machine off, crash). A failed pass retries every 30 min."""
    session = last_complete_session(now_et_)
    if last_pass.get("session") == session.isoformat():
        if last_pass.get("ok"):
            return False
        return now_local - datetime.fromisoformat(last_pass["at"]) >= timedelta(minutes=30)
    if session < now_et_.date():
        return True                                   # catch up
    hh, mm = (int(x) for x in RUN_AT.split(":"))
    return now_local.time() >= datetime.min.replace(hour=hh, minute=mm).time()


def loop() -> None:
    from .paper import now_et
    log.info("mtcx daemon started (pid %s), home %s, runs at %s local", os.getpid(), HOME, RUN_AT)
    while not _stop:
        hb = json.loads((STATE / "daemon.json").read_text()) if (STATE / "daemon.json").exists() else {}
        if should_run(datetime.now(), now_et(), hb.get("last_pass") or {}):
            one_pass()
        heartbeat()
        for _ in range(60):                  # sleep 60s in 1s steps so a stop is quick
            if _stop:
                break
            time.sleep(1)
    heartbeat(stopped=datetime.now().isoformat(timespec="seconds"))
    log.info("mtcx daemon stopped cleanly")


def status() -> int:
    from mtc.risk import KillSwitch

    from .paper import _last_bar_dates, now_et
    ok = True
    hb_path = STATE / "daemon.json"
    print(f"home     {HOME}")
    print(f"logs     {LOGS / 'mtcx.log'}")
    print(f"reports  {REPORTS}")
    kill = KillSwitch(STATE)
    print(f"kill     {'SET: all paper trading stopped (' + str(STATE / 'KILL') + ')' if kill.killed() else 'off'}")
    if hb_path.exists():
        hb = json.loads(hb_path.read_text())
        age = datetime.now() - datetime.fromisoformat(hb["heartbeat"])
        alive = _pid_alive(hb.get("pid"))
        print(f"daemon   pid {hb.get('pid')} {'running' if alive else 'NOT RUNNING'}, heartbeat {age.seconds // 60} min ago"
              f"{'  (stopped ' + hb['stopped'] + ')' if hb.get('stopped') and not alive else ''}")
        lp = hb.get("last_pass") or {}
        print(f"last pass session {lp.get('session')} at {lp.get('at')}: {'OK' if lp.get('ok') else 'PROBLEM'}"
              f"  refresh {lp.get('refresh')}  paper {lp.get('paper')}")
        want = last_complete_session(now_et()).isoformat()
        if lp.get("session") != want or not lp.get("ok"):
            print(f"         last complete session is {want}: the daily pass for it has not succeeded yet")
            ok = False
        if not alive:
            ok = False
    else:
        print("daemon   never ran")
        ok = False
    spy = _last_bar_dates(BARS, ["SPY"]).get("SPY")
    print(f"data     SPY last bar {spy}; signals file "
          f"{datetime.fromtimestamp((DATA / 'mtcx_signals.pkl.gz').stat().st_mtime):%Y-%m-%d %H:%M}"
          if (DATA / "mtcx_signals.pkl.gz").exists() else f"data     SPY last bar {spy}; no signals file")
    from .paper import main as paper_main
    print("paper:")
    rc = paper_main(["status", "--state", str(STATE), "--reports", str(REPORTS)])
    return 0 if ok and rc == 0 else 1


def _pid_alive(pid) -> bool:
    if not pid:
        return False
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, ValueError):
        return False


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="mtcx.daemon")
    p.add_argument("cmd", nargs="?", default="loop", choices=["loop", "status"])
    p.add_argument("--once", action="store_true", help="one pass now, then exit")
    p.add_argument("--skip-refresh", action="store_true", help="with --once: use the data already on disk")
    a = p.parse_args(argv)
    if a.cmd == "status":
        return status()
    setup_logging()
    signal.signal(signal.SIGTERM, _on_signal)
    signal.signal(signal.SIGINT, _on_signal)
    if a.once:
        return 0 if one_pass(skip_refresh=a.skip_refresh) else 1
    loop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
