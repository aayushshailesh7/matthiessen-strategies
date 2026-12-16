"""C13 gate G0, label quality (research/14-llm-8k-events-preregistration.md, section 6).

    python scripts/llm8k_gates.py g0-sample --docs DIR/llm8k/docs.jsonl --cutoff YYYY-MM-DD \
        --out DIR/llm8k/g0-sheet.csv
    (the member fills in member_label for all 100 rows, without looking at labels.jsonl)
    python scripts/llm8k_gates.py g0-score --sheet DIR/llm8k/g0-sheet.csv \
        --labels DIR/llm8k/labels.jsonl --out DIR/llm8k/g0.json

The sheet holds the masked text exactly as the model sees it, and no model answer. The draw is
random with a fixed seed (35) over documents public in the clean window. G1 (enough data) is
checked by scripts/llm8k_test.py before it computes any return.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from mtcx.llm8k import END, G0_N, G0_SEED, mask_names, score_g0, windows  # noqa: E402
from mtcx.llm_events import EVENT_TYPES, MAX_CHARS, PROMPT_VERSION, anonymize  # noqa: E402

csv.field_size_limit(10_000_000)


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(ln) for ln in path.read_text().splitlines() if ln.strip()]


def g0_sample(docs: list[dict], cutoff: date, out: Path, end: str = END) -> int:
    w = windows(cutoff)
    pool = sorted((d for d in docs if w["clean_start"] <= d["public_date"] <= end), key=lambda d: d["doc_id"])
    if len(pool) < G0_N:
        raise SystemExit(f"only {len(pool)} clean-window documents; G0 needs {G0_N}")
    pick = random.Random(G0_SEED).sample(pool, G0_N)
    with open(out, "w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["doc_id", "member_label", "text"])
        for d in pick:
            wr.writerow([d["doc_id"], "", anonymize(d["text"], d["ticker"], mask_names(d.get("names") or ()))[:MAX_CHARS]])
    return len(pick)


def g0_score(sheet: Path, labels: list[dict]) -> dict:
    with open(sheet, newline="") as f:
        member = {r["doc_id"]: r["member_label"].strip().lower() for r in csv.DictReader(f)}
    mine = [r for r in labels if r["doc_id"] in member]
    versions = {r["prompt_version"] for r in mine}
    res = score_g0(member, {r["doc_id"]: r["event_type"] for r in mine})
    res["prompt_version"] = sorted(versions)
    if versions != {PROMPT_VERSION}:
        res["pass"] = False
        res["reason"] = f"labels carry prompt versions {sorted(versions)}, expected {PROMPT_VERSION}"
    return res


def main(argv=None):
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    ps = sub.add_parser("g0-sample")
    ps.add_argument("--docs", required=True, type=Path)
    ps.add_argument("--cutoff", required=True, type=date.fromisoformat)
    ps.add_argument("--out", required=True, type=Path)
    pc = sub.add_parser("g0-score")
    pc.add_argument("--sheet", required=True, type=Path)
    pc.add_argument("--labels", required=True, type=Path)
    pc.add_argument("--out", required=True, type=Path)
    a = p.parse_args(argv)
    if a.cmd == "g0-sample":
        n = g0_sample(read_jsonl(a.docs), a.cutoff, a.out)
        print(f"wrote {n} rows to {a.out}; fill member_label with one of: {', '.join(EVENT_TYPES)}")
    else:
        res = g0_score(a.sheet, read_jsonl(a.labels))
        a.out.write_text(json.dumps(res, indent=1) + "\n")
        print(json.dumps(res, indent=1))
        if not res["pass"]:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
