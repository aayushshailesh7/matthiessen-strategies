"""Press-release event classifier for the firm's LOCAL models (offline research only).

Not used by any reported backtest. It exists so that LLM-derived signals, if the firm wants
them, are built under the rules in research/05-ai-and-llms.md:

  * every document carries the time it became public; a signal is stamped no earlier than
    that time plus a processing latency, and documents newer than `as_of` are refused;
  * names, tickers and drug names are masked before the model sees the text, so the model
    cannot answer from memory of what happened to the stock next;
  * the model is asked what the document SAYS (an event type), never whether it is good
    news or what the stock will do;
  * the prompt is frozen: PROMPT_VERSION is a hash of the prompt text and a test fails if
    someone edits the prompt without bumping the version;
  * model, prompt version and a contamination flag (document public before the model's
    training cutoff) are stored with every signal.

The client is the firm's `mtc.llm.Client` (LiteLLM router on the Mac minis). Tests pass a
fake transport, so nothing here needs the cluster to be tested.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timedelta

EVENT_TYPES = (
    "equity_offering", "trial_positive", "trial_negative", "fda_approval", "fda_rejection",
    "partnership_or_license", "guidance_raise", "guidance_cut", "reverse_split",
    "going_concern", "other",
)

SYSTEM = ("You label corporate press releases. Report only what the text states. Do not "
          "guess which company it is and do not predict prices.")

PROMPT = """Read the press release below. Company names, tickers and product names are masked.

Classify the main event it announces as exactly one of:
{types}

Use "other" when none fits or the text is ambiguous.

Press release:
\"\"\"
{text}
\"\"\"
"""

SCHEMA = {"event_type": str, "confidence": (int, float)}

PROMPT_VERSION = "pr-v1-" + hashlib.sha256((SYSTEM + PROMPT).encode()).hexdigest()[:12]
FROZEN_VERSION = "pr-v1-e8e70cfc27db"   # tests/test_llm_events.py checks the two agree

MAX_CHARS = 6000


@dataclass(frozen=True)
class Document:
    symbol: str
    public_ts: datetime          # when the text became public (wire time / EDGAR acceptance)
    text: str
    names: tuple[str, ...] = ()  # company, product and people names to mask
    source: str = ""
    doc_id: str = ""


def anonymize(text: str, symbol: str, names=()) -> str:
    """Mask the ticker, the given names, and drug-code patterns (e.g. ABC-123)."""
    out = text
    for n in sorted({n for n in names if n and len(n) > 1}, key=len, reverse=True):
        out = re.sub(re.escape(n), "[COMPANY]", out, flags=re.IGNORECASE)
    if symbol:
        out = re.sub(rf"(?<![A-Za-z]){re.escape(symbol)}(?![A-Za-z])", "[TICKER]", out)
    out = re.sub(r"\b(?:NASDAQ|NYSE|NYSE American|OTC)\s*:\s*\[?[A-Z.]{1,6}\]?", "[EXCHANGE:TICKER]", out)
    out = re.sub(r"\b[A-Z]{2,5}-\d{2,6}[A-Z]?\b", "[PRODUCT]", out)
    return out


class Classifier:
    def __init__(self, client, model: str = "default", latency: timedelta = timedelta(minutes=5),
                 model_cutoff: datetime | None = None):
        self.client = client
        self.model = model
        self.latency = latency
        self.model_cutoff = model_cutoff

    def classify(self, doc: Document) -> dict:
        text = anonymize(doc.text, doc.symbol, doc.names)[:MAX_CHARS]
        prompt = PROMPT.format(types="\n".join(f"- {t}" for t in EVENT_TYPES), text=text)
        ans = self.client.ask_json(prompt, SCHEMA, model=self.model, system=SYSTEM, temperature=0.0)
        label = str(ans.get("event_type", "other")).strip().lower()
        if label not in EVENT_TYPES:
            label = "other"
        conf = float(ans.get("confidence", 0.0))
        return {"event_type": label, "confidence": max(0.0, min(1.0, conf))}

    def to_signals(self, docs, store, as_of: datetime, kind: str = "llm_event") -> int:
        """Classify each document public by `as_of` and add one signal per document.

        Signal ts = public_ts + latency. Value = confidence. Meta holds the label, model,
        prompt version and whether the document predates the model's training cutoff."""
        n = 0
        for d in docs:
            if d.public_ts is None:
                raise ValueError(f"{d.doc_id or d.symbol}: no public timestamp; refusing to use it")
            if d.public_ts > as_of:
                continue                       # not public yet at the decision time
            r = self.classify(d)
            meta = {"event_type": r["event_type"], "model": self.model,
                    "prompt_version": PROMPT_VERSION, "source": d.source, "doc_id": d.doc_id,
                    "contaminated": bool(self.model_cutoff and d.public_ts <= self.model_cutoff)}
            store.add(d.symbol, kind, d.public_ts + self.latency, r["confidence"], meta)
            n += 1
        return n
