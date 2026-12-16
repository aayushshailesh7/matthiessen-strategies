"""C13, good news read by a local model from 8-K press releases, exactly as pre-registered
(research/14-llm-8k-events-preregistration.md). One run; nothing here is tuned.

    python scripts/llm8k_test.py --docs DIR/llm8k/docs.jsonl --labels DIR/llm8k/labels.jsonl \
        --raw DIR/llm8k/raw --cutoff YYYY-MM-DD --g0 DIR/llm8k/g0.json \
        --out reports/backtest/c13-llm-8k.json

Order, as section 6 requires:
1. G0: refuse unless g0.json passed, for the same prompt version as the labels.
2. Labels: one prompt version, one alias, one served model; contamination flags must match --cutoff.
3. G1: at least 12 months of possible entry dates in the clean window and at least 100 eligible
   traded-label events. Eligibility is section 4's rule at the entry close, as in C11 and C12;
   no return is computed. If G1 fails, the output says "not counted" and the script stops.
4. The book (mtcx/eventbook.py) on clean-window traded-label events only; W1-W3; diagnostics.

Data cleaning (not strategy choices):
- An event is one labelled document; events with the same entry close are taken in order of
  public time, then accession number.
- An event needs its full 60-day hold inside the price data up to --end; later events are dropped.
- Day 0 for the diagnostics is the first trading day on or after the public date.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from mtcx.eventbook import HOLD, R0_SHARPE_2014_2026, Market, car_table, run  # noqa: E402
from mtcx.llm8k import (END, G1_MIN_EVENTS, G1_MIN_MONTHS, NOT_TRADED, SPEC, TRADED, TRIALS, months_between,  # noqa: E402
                        next_day, period_of, windows)
from mtcx.llm_events import PROMPT_VERSION  # noqa: E402

CAR_DAYS = (-1, 0, 1, 5, 10, 21, 42, 60)
WINDOW = "clean window"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(ln) for ln in path.read_text().splitlines() if ln.strip()]


def check_labels(labels: list[dict], w: dict) -> list[str]:
    problems = []
    for key in ("prompt_version", "model", "served_model"):
        vals = {r.get(key) for r in labels} - ({None} if key == "served_model" else set())
        if len(vals) > 1:
            problems.append(f"{len(vals)} different {key}: {sorted(map(str, vals))}")
    if {r.get("prompt_version") for r in labels} - {PROMPT_VERSION}:
        problems.append(f"labels not made with prompt {PROMPT_VERSION}")
    wrong = sum(1 for r in labels if r["contaminated"] != (r["public_date"] <= w["cutoff"]))
    if wrong:
        problems.append(f"{wrong} contamination flags disagree with cutoff {w['cutoff']}: wrong --cutoff?")
    return problems


def verdict_c13(res: dict) -> dict:
    """Section 7: W1-W3 and the dead rule, all on the clean window."""
    P = res["periods"][WINDOW]
    t, mean = P["held_minus_universe"]["nw_t"], P["held_minus_universe"]["ann_mean"]
    sharpe = P["hedged_book"].get("sharpe_excess", 0.0)
    w1 = t >= 2.0 and mean > 0
    w2 = sharpe >= R0_SHARPE_2014_2026
    w3 = res["deflated_sharpe"] >= 0.95
    return {"W1_signal_real": w1, "W2_tradable_book": w2, "W3_deflated_sharpe": w3,
            "pass": w1 and w2 and w3, "dead": t < 1.5 or sharpe < 0.3}


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--docs", required=True, type=Path)
    p.add_argument("--labels", required=True, type=Path)
    p.add_argument("--raw", required=True, type=Path)
    p.add_argument("--cutoff", required=True, type=date.fromisoformat)
    p.add_argument("--g0", required=True, type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--end", default=END)
    p.add_argument("--cost-mult", type=float, default=1.0)
    a = p.parse_args(argv)
    w = windows(a.cutoff)

    def finish(res: dict, code: int) -> int:
        res = {"spec": SPEC, "windows": {k: v for k, v in w.items() if k != "cutoff_dt"}, **res}
        print(json.dumps({k: v for k, v in res.items() if k != "by_year"}, indent=1))
        if a.out:
            a.out.write_text(json.dumps(res, indent=2) + "\n")
        return code

    # 1-2. gates on what was done before any price
    g0 = json.loads(a.g0.read_text()) if a.g0.exists() else {"pass": False, "reason": "no g0.json"}
    if not g0.get("pass") or g0.get("prompt_version") != [PROMPT_VERSION]:
        return finish({"status": "refused: G0 has not passed for this prompt version", "g0": g0}, 2)
    labels = read_jsonl(a.labels)
    problems = check_labels(labels, w)
    if problems:
        return finish({"status": "refused: labels inconsistent", "problems": problems}, 2)
    docs = {d["doc_id"]: d for d in read_jsonl(a.docs)}
    label_of = {r["doc_id"]: r for r in labels}

    # 3. events and G1
    since = (date.fromisoformat(w["contaminated_start"]) - timedelta(days=60)).isoformat()
    tickers = {docs[i]["ticker"] for i in label_of if i in docs}
    mk = Market(a.raw, tickers, "IWM", since=since)
    last_i = mk.first_on_or_after(next_day(a.end))
    last_i = (mk.T if last_i is None else last_i) - 1                 # last trading day <= end
    last_entry = last_i - HOLD
    events, dropped = [], {"no_doc": 0, "no_prices": 0, "outside_windows": 0, "hold_past_end": 0}
    for doc_id, lab in label_of.items():
        d = docs.get(doc_id)
        if d is None:
            dropped["no_doc"] += 1
            continue
        per = period_of(d["public_date"], w)
        if per not in ("clean", "contaminated") or d["public_date"] > a.end:
            dropped["outside_windows"] += 1
            continue
        if d["ticker"] not in mk.col:
            dropped["no_prices"] += 1
            continue
        entry, day0 = mk.first_on_or_after(next_day(d["public_date"])), mk.first_on_or_after(d["public_date"])
        if entry is None or day0 is None or entry > last_entry:
            dropped["hold_past_end"] += 1
            continue
        events.append({"doc_id": doc_id, "ticker": d["ticker"], "public_ts": d["public_ts"], "label": lab["event_type"],
                       "period": per, "earnings": "2.02" in (d.get("items") or []), "entry": entry, "day0": day0})
    events.sort(key=lambda e: (e["entry"], e["public_ts"], e["doc_id"]))

    def event_ok(e) -> bool:
        return bool(mk.ELIG[mk.col[e["ticker"]], e["entry"]])

    clean_traded = [e for e in events if e["period"] == "clean" and e["label"] in TRADED]
    eligible = sum(1 for e in clean_traded if event_ok(e))
    months = months_between(w["clean_start"], mk.days[last_entry]) if last_entry >= 0 else 0.0
    g1 = {"months_of_entry_dates": round(months, 1), "eligible_traded_events": eligible,
          "rule": f">= {G1_MIN_MONTHS} months and >= {G1_MIN_EVENTS} events",
          "pass": months >= G1_MIN_MONTHS and eligible >= G1_MIN_EVENTS}
    counts = {"labels": len(labels), "events_all_labels": len(events), "dropped": dropped,
              "labels_by_period": {per: {lab: sum(1 for e in events if e["period"] == per and e["label"] == lab)
                                         for lab in TRADED + NOT_TRADED + ("other",)}
                                   for per in ("clean", "contaminated")}}
    if not g1["pass"]:
        return finish({"status": "G1 failed: no return computed, not counted as a trial", "g0": g0, "g1": g1, **counts}, 3)

    # 4. the one run
    groups = {lab: (lambda e, lab=lab: e["label"] == lab) for lab in TRADED}
    res = run(mk, clean_traded, event_ok, trials=TRIALS, spec=SPEC, cost_mult=a.cost_mult, car_days=CAR_DAYS,
              car_groups={"all_traded": lambda e: True, **groups}, start=w["clean_start"],
              periods={WINDOW: (w["clean_start"], a.end)}, judge=verdict_c13)
    all_labels = {lab: (lambda e, lab=lab: e["label"] == lab) for lab in TRADED + NOT_TRADED + ("other",)}
    diag = {}
    for per, start in (("clean", w["clean_start"]), ("contaminated", w["contaminated_start"])):
        evs = [e for e in events if e["period"] == per]
        diag[f"car_{per}_by_label"] = car_table(mk, evs, event_ok, CAR_DAYS, all_labels, start)
        diag[f"day0_{per}_by_label"] = car_table(mk, evs, event_ok, (0,), all_labels, start)
        diag[f"day1_{per}_by_label"] = car_table(mk, evs, event_ok, (1,), all_labels, start)
    diag["car_clean_traded_earnings_vs_other"] = car_table(
        mk, clean_traded, event_ok, CAR_DAYS,
        {"item_2.02": lambda e: e["earnings"], "other_items": lambda e: not e["earnings"]}, w["clean_start"])
    res = {"status": "run", "g0": g0, "g1": g1, **counts, **res, "diagnostics_not_judged": diag}
    code = finish(res, 0)
    for y, v in res["by_year"].items():
        print(y, v)
    return code


if __name__ == "__main__":
    sys.exit(main())
