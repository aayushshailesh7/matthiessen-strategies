"""C11 helpers: normalise company names and match 510(k) applicants to listed tickers."""
from __future__ import annotations

import re

SUFFIXES = {"INC", "INCORPORATED", "CORP", "CORPORATION", "CO", "COMPANY", "LTD", "LIMITED", "LLC", "LP",
            "PLC", "HOLDINGS", "HOLDING", "GROUP", "SA", "AG", "NV", "GMBH", "THE"}


def normalize(name: str) -> str:
    """Upper case, punctuation removed, company suffixes dropped (research/12, section 3)."""
    words = re.sub(r"[^A-Z0-9 ]+", " ", (name or "").upper().replace("&", " AND ")).split()
    return " ".join(w for w in words if w not in SUFFIXES)


def match(applicants: set[str], companies: list[dict], exchanges=("NYSE", "Nasdaq", "NYSE American", "NYSE MKT")) -> dict[str, str]:
    """applicant -> ticker, exact normalized-name matches only. A name that maps to more than one
    listed company is dropped (ambiguous)."""
    by_name: dict[str, set[str]] = {}
    for c in companies:
        if c.get("exchange") in exchanges and c.get("ticker"):
            by_name.setdefault(normalize(c["name"]), set()).add(c["ticker"])
    out = {}
    for a in applicants:
        k = normalize(a)
        tickers = by_name.get(k, set())
        if k and len(tickers) == 1:
            out[a] = next(iter(tickers))
    return out
