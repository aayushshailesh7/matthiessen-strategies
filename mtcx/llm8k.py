"""C13 rules shared by its scripts (research/14-llm-8k-events-preregistration.md).

Everything here is fixed by the pre-registration: the label sets, how a filing is dated, the
clean window, the masking and the G0/G1 gates. The scripts only read data and call these.
"""
from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta

from mtc.edgar.client import to_et

from .fda import normalize
from .llm_events import EVENT_TYPES

TRIALS = 35
SPEC = "research/14-llm-8k-events-preregistration.md"
END = "2026-12-11"
TRADED = ("trial_positive", "fda_approval", "partnership_or_license", "guidance_raise")
NOT_TRADED = ("equity_offering", "trial_negative", "fda_rejection", "guidance_cut", "going_concern", "reverse_split")
assert set(TRADED) | set(NOT_TRADED) | {"other"} == set(EVENT_TYPES)
EX991 = ("EX-99.1", "EX-99.01")
TEXT_KEEP = 20_000                  # stored per document; the classifier masks, then keeps MAX_CHARS
G0_N, G0_SEED, G0_MIN_AGREE, G0_MIN_PRECISION = 100, 35, 85, 0.75
G1_MIN_MONTHS, G1_MIN_EVENTS = 12, 100


# ---- when a filing is public --------------------------------------------------------------
def public_time(accepted_raw: str) -> datetime:
    """EDGAR acceptanceDateTime as naive New York time, read both ways, the later one kept.

    The submissions API labels it UTC ('...Z'). Read as UTC it converts to Eastern; read as
    Eastern wall-clock time (the label being wrong) it is kept as is. Whichever is later counts,
    so a misread zone can only delay the signal."""
    s = str(accepted_raw).strip()
    as_utc = to_et(s)
    wall = datetime.fromisoformat(re.sub(r"(Z|[+-]\d\d:\d\d)$", "", s)).replace(tzinfo=None)
    return max(as_utc, wall)


def next_day(d: str) -> str:
    """Entry is at the close of the first trading day strictly after the public date."""
    return (date.fromisoformat(d) + timedelta(days=1)).isoformat()


# ---- windows ------------------------------------------------------------------------------
def windows(cutoff: date) -> dict:
    """Clean window from the first day of the second month after the cutoff; contaminated year
    = the 12 months up to and including the cutoff. Documents in between are in neither."""
    y, m = cutoff.year, cutoff.month + 2
    if m > 12:
        y, m = y + 1, m - 12
    try:
        year_before = cutoff.replace(year=cutoff.year - 1)
    except ValueError:                                          # 29 February
        year_before = cutoff.replace(year=cutoff.year - 1, day=28)
    return {"cutoff": cutoff.isoformat(), "clean_start": date(y, m, 1).isoformat(),
            "contaminated_start": (year_before + timedelta(days=1)).isoformat(),
            "cutoff_dt": datetime.combine(cutoff, time(23, 59, 59))}


def period_of(public_date: str, w: dict) -> str:
    if public_date >= w["clean_start"]:
        return "clean"
    if w["contaminated_start"] <= public_date <= w["cutoff"]:
        return "contaminated"
    return "buffer" if public_date > w["cutoff"] else "before"


def months_between(a: str, b: str) -> float:
    return (date.fromisoformat(b) - date.fromisoformat(a)).days / (365.25 / 12)


# ---- documents ----------------------------------------------------------------------------
def pick_ex991(docs: list[dict]) -> dict | None:
    """Exhibit 99.1 only (EX-99.01 is the same exhibit numbered differently). No fallback to
    other EX-99 exhibits: those are usually slides or transcripts (pre-registration, section 3)."""
    ex = [d for d in docs if d["type"].upper() in EX991 and d["name"].lower().endswith((".htm", ".html", ".txt"))]
    return min(ex, key=lambda d: d["seq"]) if ex else None


STATE_TAG = re.compile(r"\s*/[A-Z]{2,3}/?\s*$")


def mask_names(names) -> tuple[str, ...]:
    """Current and former SEC names, each as filed and without its legal suffix and state tag
    ('ACME BIO INC /DE/' -> 'ACME BIO INC', 'ACME BIO'). Masking is case-insensitive."""
    out = set()
    for n in names:
        n0 = STATE_TAG.sub("", (n or "").strip())
        if len(n0) > 1:
            out.add(n0)
        short = normalize(n0)
        if len(short) >= 4:
            out.add(short)
    return tuple(sorted(out, key=lambda s: (-len(s), s)))


# ---- G0 -----------------------------------------------------------------------------------
def score_g0(member: dict[str, str], model: dict[str, str]) -> dict:
    """member and model: doc_id -> label. Agreement on 'traded label or not' must be at least 85
    of 100; at least 75% of the model's traded labels must be the member's label exactly."""
    ids = sorted(member)
    missing = [i for i in ids if i not in model]
    bad = [i for i in ids if member[i] not in EVENT_TYPES]
    if missing or bad or len(ids) != G0_N:
        return {"pass": False, "n": len(ids), "reason": f"{len(ids)} labelled (need {G0_N}); "
                f"{len(missing)} without a model label; {len(bad)} member labels not in the list"}
    agree = sum((member[i] in TRADED) == (model[i] in TRADED) for i in ids)
    traded = [i for i in ids if model[i] in TRADED]
    correct = sum(member[i] == model[i] for i in traded)
    precision = correct / len(traded) if traded else 0.0
    confusion: dict[str, dict[str, int]] = {}
    for i in ids:
        row = confusion.setdefault(member[i], {})
        row[model[i]] = row.get(model[i], 0) + 1
    ok = agree >= G0_MIN_AGREE and bool(traded) and precision >= G0_MIN_PRECISION
    return {"pass": ok, "n": len(ids), "agree_traded_or_not": agree, "model_traded": len(traded),
            "model_traded_correct": correct, "precision": precision,
            "rule": f"agree >= {G0_MIN_AGREE} of {G0_N}, precision >= {G0_MIN_PRECISION}",
            "confusion_member_to_model": confusion}
