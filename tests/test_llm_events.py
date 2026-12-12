import json
import unittest
from datetime import datetime, timedelta

from mtc.llm import Client

from mtcx.llm_events import (FROZEN_VERSION, PROMPT_VERSION, Classifier, Document, anonymize)
from mtcx.memstore import MemorySignals


class FakeTransport:
    def __init__(self, reply):
        self.reply = reply
        self.bodies = []

    def __call__(self, url, headers, body, timeout):
        self.bodies.append(body)
        return {"choices": [{"message": {"content": json.dumps(self.reply)}}]}


def client(reply):
    t = FakeTransport(reply)
    return Client(urls="http://fake:4000/v1", key="", cache_dir=None, transport=t, retries=0), t


class LLMEventsTest(unittest.TestCase):
    def test_prompt_is_frozen(self):
        # Editing PROMPT or SYSTEM changes the hash: bump the version and re-run, never edit in place.
        self.assertEqual(PROMPT_VERSION, FROZEN_VERSION)

    def test_anonymize_masks_names_ticker_and_product_codes(self):
        t = "Acme Bio (NASDAQ: ACMB) reports ACM-101 data. ACMB shares; Acme Bio CEO."
        out = anonymize(t, "ACMB", ("Acme Bio",))
        for leak in ("Acme", "ACMB", "ACM-101"):
            self.assertNotIn(leak, out)

    def test_signal_stamped_after_public_time_and_future_docs_refused(self):
        c, t = client({"event_type": "equity_offering", "confidence": 0.9})
        clf = Classifier(c, latency=timedelta(minutes=5), model_cutoff=datetime(2025, 1, 1))
        store = MemorySignals()
        pub = datetime(2026, 3, 2, 16, 10)
        docs = [Document("ACMB", pub, "Acme prices offering", ("Acme",), doc_id="a"),
                Document("ACMB", datetime(2026, 3, 3, 8, 0), "later news", doc_id="b")]
        n = clf.to_signals(docs, store, as_of=datetime(2026, 3, 2, 20, 0))
        self.assertEqual(n, 1)                                  # the 3 March document is refused
        rows = store.query("ACMB", "llm_event", datetime(2026, 1, 1), datetime(2026, 12, 31))
        self.assertEqual(len(rows), 1)
        ts, value, meta = rows[0]
        self.assertEqual(ts, pub + timedelta(minutes=5))
        self.assertEqual(meta["event_type"], "equity_offering")
        self.assertEqual(meta["prompt_version"], PROMPT_VERSION)
        self.assertFalse(meta["contaminated"])
        self.assertNotIn("Acme", t.bodies[0]["messages"][-1]["content"])

    def test_unknown_label_becomes_other_and_missing_time_refused(self):
        c, _ = client({"event_type": "stock will moon", "confidence": 3})
        clf = Classifier(c)
        self.assertEqual(clf.classify(Document("X", datetime(2026, 1, 1), "text")),
                         {"event_type": "other", "confidence": 1.0})
        with self.assertRaises(ValueError):
            clf.to_signals([Document("X", None, "text")], MemorySignals(), as_of=datetime(2026, 1, 2))


if __name__ == "__main__":
    unittest.main()
