"""C13 classification on the firm's cluster (research/14-llm-8k-events-preregistration.md).

Runs on a Mac mini with MTC_LLM_URL(S) set; this container cannot reach the cluster.

    python scripts/llm8k_classify.py windows --cutoff YYYY-MM-DD
    python scripts/llm8k_classify.py probe
    python scripts/llm8k_classify.py run --docs DIR/llm8k/docs.jsonl --cutoff YYYY-MM-DD \
        --model-name NAME --out DIR/llm8k/labels.jsonl

`windows` prints the clean window and contaminated year for a cutoff (and the fetch --start).
`probe` asks the `default` alias one tiny question and prints the model that answered and the
router's model list: copy them into section 8 of the pre-registration and push it BEFORE `run`.
`run` labels every document public from the contaminated year's start on, with the frozen prompt,
and appends one JSON line per document. Re-running skips documents already labelled; a document
whose call fails is left out and retried on the next run.

Each label stores the alias, the model name recorded in section 8 (--model-name), the model the
router says served the reply, the prompt version and the contamination flag. The test script
refuses labels from more than one served model or prompt version.
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from mtc.llm import Client, LLMError, http_transport  # noqa: E402

from mtcx.llm8k import END, mask_names, windows  # noqa: E402
from mtcx.llm_events import PROMPT_VERSION, Classifier, Document  # noqa: E402

ALIAS = "default"
LATENCY = timedelta(minutes=5)


class RecordingTransport:
    """Wraps the HTTP transport and remembers, per thread, which model the router says answered."""

    def __init__(self, inner=http_transport):
        self.inner = inner
        self.local = threading.local()

    def __call__(self, url, headers, body, timeout):
        reply = self.inner(url, headers, body, timeout)
        self.local.model = reply.get("model")
        return reply

    def last_model(self):
        return getattr(self.local, "model", None)


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(ln) for ln in path.read_text().splitlines() if ln.strip()]


def classify_all(docs: list[dict], cutoff: date, model_name: str, out: Path, transport=None, workers: int = 2,
                 end: str = END, log=print) -> dict:
    w = windows(cutoff)
    tr = RecordingTransport(transport or http_transport)
    client = Client(transport=tr, cache_dir=None)               # no disk cache: every label is a real reply
    clf = Classifier(client, model=ALIAS, latency=LATENCY, model_cutoff=w["cutoff_dt"])
    done = {r["doc_id"] for r in read_jsonl(out)}
    todo = [d for d in docs if w["contaminated_start"] <= d["public_date"] <= end and d["doc_id"] not in done]
    lock = threading.Lock()
    counts = {"to_label": len(todo), "labelled": 0, "failed": 0, "already_done": len(done)}
    fout = open(out, "a")

    def one(d):
        ts = datetime.fromisoformat(d["public_ts"])
        doc = Document(d["ticker"], ts, d["text"], mask_names(d.get("names") or ()), source=d.get("url", ""),
                       doc_id=d["doc_id"])
        try:
            r = clf.classify(doc)
        except LLMError as e:
            with lock:
                counts["failed"] += 1
            log("failed", d["doc_id"], e, flush=True)
            return
        row = {"doc_id": d["doc_id"], "ticker": d["ticker"], "public_date": d["public_date"],
               "event_type": r["event_type"], "confidence": r["confidence"], "model": ALIAS,
               "model_name": model_name, "served_model": tr.last_model(), "prompt_version": PROMPT_VERSION,
               "contaminated": ts <= w["cutoff_dt"], "signal_ts": (ts + LATENCY).isoformat()}
        with lock:
            fout.write(json.dumps(row) + "\n")
            fout.flush()
            counts["labelled"] += 1
            if counts["labelled"] % 500 == 0:
                log("labelled", counts, client.stats()["seconds"], flush=True)

    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(one, todo))
    fout.close()
    return counts


def probe(transport=None, url=None) -> dict:
    client = Client(urls=url, cache_dir=None)
    base = client.urls[0]
    t = transport or http_transport
    reply = t(base + "/chat/completions", {"Content-Type": "application/json", "Authorization": f"Bearer {client.key}"},
              {"model": ALIAS, "messages": [{"role": "user", "content": "Reply with the word ok."}],
               "temperature": 0.0, "max_tokens": 5}, 60)
    out = {"endpoint": base, "alias": ALIAS, "served_model": reply.get("model"), "prompt_version": PROMPT_VERSION}
    try:
        import urllib.request
        req = urllib.request.Request(base + "/models", headers={"Authorization": f"Bearer {client.key}"})
        with urllib.request.urlopen(req, timeout=30) as r:
            out["router_models"] = [m.get("id") for m in json.loads(r.read()).get("data", [])]
    except Exception as e:                                       # noqa: BLE001  (informational only)
        out["router_models"] = f"not available: {type(e).__name__}"
    return out


def main(argv=None):
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    pw = sub.add_parser("windows")
    pw.add_argument("--cutoff", required=True, type=date.fromisoformat)
    sub.add_parser("probe")
    pr = sub.add_parser("run")
    pr.add_argument("--docs", required=True, type=Path)
    pr.add_argument("--cutoff", required=True, type=date.fromisoformat)
    pr.add_argument("--model-name", required=True, help="the model recorded in section 8 of research/14")
    pr.add_argument("--out", required=True, type=Path)
    pr.add_argument("--workers", type=int, default=2)
    a = p.parse_args(argv)
    if a.cmd == "windows":
        w = windows(a.cutoff)
        print(json.dumps({k: v for k, v in w.items() if k != "cutoff_dt"} | {"fetch_start": w["contaminated_start"]},
                         indent=1))
    elif a.cmd == "probe":
        print(json.dumps(probe(), indent=1))
    else:
        print(json.dumps(classify_all(read_jsonl(a.docs), a.cutoff, a.model_name, a.out, workers=a.workers), indent=1))


if __name__ == "__main__":
    main()
