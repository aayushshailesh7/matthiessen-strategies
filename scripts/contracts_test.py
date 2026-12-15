"""C12 federal contract award drift, exactly as pre-registered
(research/13-federal-contracts-preregistration.md). One run; nothing here is tuned.

    python scripts/contracts_test.py --data DIR/contracts --raw DIR/contracts/raw \
        --companies DIR/tickers_exchange.json --out reports/backtest/c12-federal-contracts.json

Data cleaning (not strategy choices):
- An action found under two matched names of the same company is counted once (same award ID,
  modification, date, amount and recipient).
- Revenue: the annual value (10-K or 10-K/A, a 350-380 day period) with the latest period end among
  those filed before the public date, across the four pre-registered tags in order.
"""
from __future__ import annotations

import argparse
import gzip
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from mtcx.eventbook import Market, run  # noqa: E402

TRIALS = 34
MATERIAL = 0.10
DOD = "Department of Defense"
REVENUE_TAGS = ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax",
                "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet"]


def is_original(mod: str | None) -> bool:
    """An original award: the modification number has no digit other than 0."""
    return not re.search(r"[1-9]", mod or "")


def public_date(action_date: str, agency: str | None) -> str:
    d = date.fromisoformat(action_date)
    return (d + timedelta(days=90 if agency == DOD else 7)).isoformat()


def annual_revenues(facts: dict) -> list[tuple[str, str, float]]:
    """(filed, period end, value) for annual revenue facts, tags in pre-registered order."""
    out = []
    gaap = ((facts or {}).get("facts") or {}).get("us-gaap") or {}
    for rank, tag in enumerate(REVENUE_TAGS):
        for f in ((gaap.get(tag) or {}).get("units") or {}).get("USD") or []:
            if not f.get("start") or f.get("form") not in ("10-K", "10-K/A"):
                continue
            days = (date.fromisoformat(f["end"]) - date.fromisoformat(f["start"])).days
            if 350 <= days <= 380 and f.get("val") is not None:
                out.append((f["filed"], f["end"], float(f["val"]), rank))
    return out


def revenue_before(revs, when: str) -> float | None:
    known = [r for r in revs if r[0] < when]
    if not known:
        return None
    end = max(r[1] for r in known)
    same = [r for r in known if r[1] == end]
    rank = min(r[3] for r in same)
    return max((r for r in same if r[3] == rank), key=lambda r: r[0])[2]     # latest filing of the first tag


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--data", required=True, type=Path)
    p.add_argument("--raw", required=True, type=Path)
    p.add_argument("--companies", required=True, type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--cost-mult", type=float, default=1.0)
    a = p.parse_args(argv)

    d = json.loads(a.companies.read_text())
    cik_of = {r[2]: r[0] for r in d["data"]}
    matches = json.loads((a.data / "matches.json").read_text())
    tickers = sorted(set(matches.values()))

    actions: dict[str, dict] = {}
    for f in sorted((a.data / "actions").glob("*.json")):
        j = json.loads(f.read_text())
        for r in j["actions"]:
            key = (j["ticker"], r.get("Award ID"), r.get("Mod"), r.get("Action Date"), r.get("Transaction Amount"),
                   r.get("Recipient Name"))
            actions[repr(key)] = {"ticker": j["ticker"], **r}
    grouped: dict[tuple[str, str], dict] = {}
    n_original = 0
    for r in actions.values():
        if not r.get("Action Date") or not is_original(r.get("Mod")):
            continue
        n_original += 1
        pd = public_date(r["Action Date"], r.get("Awarding Agency"))
        g = grouped.setdefault((r["ticker"], pd), {"amount": 0.0, "action_date": r["Action Date"], "dod": False})
        g["amount"] += float(r["Transaction Amount"])
        g["action_date"] = min(g["action_date"], r["Action Date"])
        g["dod"] = g["dod"] or r.get("Awarding Agency") == DOD

    revs = {}
    for tk in tickers:
        fp = a.data / "facts" / f"{cik_of.get(tk)}.json.gz"
        if fp.exists():
            with gzip.open(fp, "rt") as f:
                revs[tk] = annual_revenues(json.load(f))

    mk = Market(a.raw, tickers, "IWM")
    events, no_revenue, immaterial = [], 0, 0
    for (tk, pd), g in sorted(grouped.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        if tk not in mk.col:
            continue
        rev = revenue_before(revs.get(tk, []), pd)
        if not rev or rev <= 0:
            no_revenue += 1
            continue
        if g["amount"] < MATERIAL * rev:
            immaterial += 1
            continue
        entry, day0 = mk.first_on_or_after(pd), mk.first_on_or_after(g["action_date"])
        if entry is None or day0 is None:
            continue
        events.append({"ticker": tk, "public": pd, "action_date": g["action_date"], "amount": g["amount"],
                       "revenue": rev, "dod": g["dod"], "entry": entry, "day0": day0})

    def event_ok(e) -> bool:
        return bool(mk.ELIG[mk.col[e["ticker"]], e["entry"]])

    res = run(mk, events, event_ok, trials=TRIALS, spec="research/13-federal-contracts-preregistration.md",
              cost_mult=a.cost_mult, car_days=(-5, -1, 0, 5, 10, 21, 42, 60, 90, 120),
              car_groups={"all": lambda e: True, "dod": lambda e: e["dod"], "non_dod": lambda e: not e["dod"]})
    res = {"candidate_names": len(matches), "candidate_tickers": len(tickers), "actions_over_500k": len(actions),
           "original_awards": n_original, "company_days_no_revenue": no_revenue, "company_days_immaterial": immaterial,
           "material_events": len(events), "dod_share_of_events": sum(e["dod"] for e in events) / max(1, len(events)), **res}
    print(json.dumps({k: v for k, v in res.items() if k != "by_year"}, indent=1))
    for y, v in res["by_year"].items():
        print(y, v)
    if a.out:
        a.out.write_text(json.dumps(res, indent=2) + "\n")


if __name__ == "__main__":
    main()
