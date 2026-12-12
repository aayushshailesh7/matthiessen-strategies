"""Markdown comparison table from the backtest JSON files (reports/backtest/*.json).

    .venv/bin/python scripts/report_table.py reports/backtest/*.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


def f(x, fmt="{:.2f}", none="n/a"):
    return none if x is None else fmt.format(x)


def row(r: dict) -> list[str]:
    ref = r["vs_benchmark"] or r["absolute"]
    lab = "excess" if r["vs_benchmark"] else "absolute"
    full, ins, oos = ref["full"], ref["in_sample"], ref["out_of_sample"]
    ab = r["absolute"]
    dsr = r.get("deflated_sharpe")
    dsr_v = dsr.get("dsr") if isinstance(dsr, dict) else dsr
    cap = r.get("capacity_book_at_2pct_adv_p90")
    return [
        r["strategy"], f"{r.get('benchmark') or 'none'} ({lab})",
        f(ins.get("sharpe")), f(oos.get("sharpe")), f(oos.get("nw_t")),
        f(ab["in_sample"].get("pnl"), "${:,.0f}"), f(ab["out_of_sample"].get("pnl"), "${:,.0f}"),
        f(oos.get("pnl"), "${:,.0f}"),
        f(ab["full"].get("max_drawdown"), "${:,.0f}"),
        f(r.get("turnover_per_year"), "{:.1f}x"),
        f(dsr_v, "{:.2f}"),
        f(cap, "${:,.0f}"),
        str(r.get("fills")),
    ]


HEAD = ["strategy", "measured vs", "IS Sharpe", "OOS Sharpe", "OOS NW t", "IS P&L", "OOS P&L",
        "OOS P&L vs bench", "max DD (full, absolute)", "turnover/yr", "deflated Sharpe", "book at 2% ADV (p90)", "fills"]


def main(paths) -> None:
    rows = [row(json.loads(Path(p).read_text())) for p in paths]
    print("| " + " | ".join(HEAD) + " |")
    print("|" + "---|" * len(HEAD))
    for r in rows:
        print("| " + " | ".join(r) + " |")


if __name__ == "__main__":
    main(sys.argv[1:])
