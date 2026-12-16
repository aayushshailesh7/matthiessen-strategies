"""C13 scripts: rules on small cases, each script on fakes, and the test end to end on synthetic
prices with and without a planted drift. Nothing here touches the network or the cluster."""
import contextlib
import csv
import io
import json
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
from mtc.edgar.client import EdgarClient

from mtcx import llm8k
from mtcx.eventbook import Market
from mtcx.llm_events import EVENT_TYPES, PROMPT_VERSION
from scripts import llm8k_classify as lc
from scripts import llm8k_fetch as lf
from scripts import llm8k_gates as lg
from scripts import llm8k_test as lt
from tests.test_cef import _days, _write

CUTOFF = date(2009, 6, 30)            # synthetic prices run 2007-2012
END = "2012-12-31"


class Rules(unittest.TestCase):
    def test_public_time_takes_the_later_reading(self):
        # 21:30Z is 17:30 in New York (EDT); read as New York wall time it is 21:30: keep 21:30
        self.assertEqual(llm8k.public_time("2024-05-01T21:30:00.000Z"), datetime(2024, 5, 1, 21, 30))
        # 01:30Z on 2 May is 21:30 on 1 May in New York; as wall time it is 2 May: keep 2 May
        self.assertEqual(llm8k.public_time("2024-05-02T01:30:00.000Z").date(), date(2024, 5, 2))
        self.assertEqual(llm8k.next_day("2024-05-31"), "2024-06-01")

    def test_windows(self):
        w = llm8k.windows(date(2025, 6, 15))
        self.assertEqual((w["clean_start"], w["contaminated_start"]), ("2025-08-01", "2024-06-16"))
        self.assertEqual(llm8k.windows(date(2025, 11, 30))["clean_start"], "2026-01-01")
        self.assertEqual(llm8k.period_of("2025-07-10", w), "buffer")
        self.assertEqual(llm8k.period_of("2025-06-15", w), "contaminated")
        self.assertEqual(llm8k.period_of("2024-06-15", w), "before")
        self.assertEqual(llm8k.period_of("2025-08-01", w), "clean")

    def test_only_ex991(self):
        docs = [{"type": "EX-99.2", "seq": 2, "name": "ex992.htm", "desc": "press release"},
                {"type": "EX-99.1", "seq": 3, "name": "slides.pdf", "desc": ""}]
        self.assertIsNone(llm8k.pick_ex991(docs))
        docs.append({"type": "EX-99.01", "seq": 4, "name": "ex9901.htm", "desc": ""})
        self.assertEqual(llm8k.pick_ex991(docs)["name"], "ex9901.htm")

    def test_mask_names(self):
        names = llm8k.mask_names(["ACME BIO INC /DE/", "Old Acme Holdings, Corp."])
        self.assertIn("ACME BIO", names)
        self.assertIn("OLD ACME", names)
        from mtcx.llm_events import anonymize
        out = anonymize("Acme Bio, Inc. (formerly Old Acme Holdings) today announced", "ACMB", names)
        self.assertNotIn("Acme", out)

    def test_g0_score(self):
        ids = [f"d{i:03d}" for i in range(100)]
        member = {i: ("fda_approval" if k < 20 else "other") for k, i in enumerate(ids)}
        model = dict(member)
        self.assertTrue(llm8k.score_g0(member, model)["pass"])
        for i in ids[:6]:                                   # 6 traded labels wrong but still traded
            model[i] = "guidance_raise"
        r = llm8k.score_g0(member, model)
        self.assertEqual(r["agree_traded_or_not"], 100)
        self.assertAlmostEqual(r["precision"], 0.7)
        self.assertFalse(r["pass"])                        # precision under 75%
        model = dict(member)
        for i in ids[20:36]:                                # 16 'other' called traded
            model[i] = "partnership_or_license"
        self.assertFalse(llm8k.score_g0(member, model)["pass"])   # agreement 84
        self.assertFalse(llm8k.score_g0(dict(list(member.items())[:99]), model)["pass"])


def _fake_reply(label="fda_approval", served="qwen-test-8b"):
    bodies = []

    def transport(url, headers, body, timeout):
        bodies.append(body)
        return {"model": served, "choices": [{"message": {"content": json.dumps({"event_type": label, "confidence": 0.9})}}]}
    return transport, bodies


class Fetch(unittest.TestCase):
    def test_collect_filters_and_reads_ex991(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            raw = tmp / "raw"
            raw.mkdir()
            days = _days()
            T = len(days)
            for s in ("SPY", "IWM"):
                _write(raw, s, days, np.full(T, 100.0), kind="ETF")
            _write(raw, "^IRX", days, np.full(T, 2.0), kind="INDEX")
            _write(raw, "ACMB", days, np.full(T, 10.0), volume=np.full(T, 1e5))        # $1M a day
            thin = np.where(np.array(days) < date(2010, 1, 1), 1e3, 1e5)                  # $10k a day until 2010
            _write(raw, "THIN", days, np.full(T, 10.0), volume=thin)
            mk = Market(raw, {"ACMB", "THIN"}, "IWM", since="2008-01-01")

            sub = {"name": "ACME BIO INC /DE/", "formerNames": [{"name": "OLD ACME CORP"}], "filings": {"files": [], "recent": {
                "accessionNumber": ["0001-09-000001", "0001-09-000002", "0001-09-000003", "0001-09-000004", "0001-07-000009"],
                "form": ["8-K", "8-K/A", "8-K", "10-Q", "8-K"],
                "acceptanceDateTime": ["2009-03-02T16:30:00.000Z", "2009-03-03T16:30:00.000Z", "2009-04-01T10:00:00.000Z",
                                       "2009-05-01T10:00:00.000Z", "2007-01-05T10:00:00.000Z"],
                "items": ["8.01,9.01", "8.01", "2.02,9.01", "", "8.01"],
                "primaryDocument": ["a.htm", "b.htm", "c.htm", "d.htm", "e.htm"]}}}
            thin_sub = {"name": "THIN CO", "filings": {"files": [], "recent": {
                "accessionNumber": ["0002-09-000001"], "form": ["8-K"], "acceptanceDateTime": ["2009-03-02T16:30:00.000Z"],
                "items": ["8.01"], "primaryDocument": ["t.htm"]}}}
            hdr_ok = "<TYPE>8-K\n<SEQUENCE>1\n<FILENAME>a.htm\n<TYPE>EX-99.1\n<SEQUENCE>2\n<FILENAME>ex991.htm\n<DESCRIPTION>PRESS RELEASE\n"
            hdr_slides = "<TYPE>8-K\n<SEQUENCE>1\n<FILENAME>c.htm\n<TYPE>EX-99.2\n<SEQUENCE>2\n<FILENAME>ex992.htm\n"

            def http(url, headers):
                if url.endswith("CIK0000000001.json"):
                    return 200, json.dumps(sub).encode()
                if url.endswith("CIK0000000002.json"):
                    return 200, json.dumps(thin_sub).encode()
                if "000109000001-index-headers" in url.replace("-", "") or "0001-09-000001-index-headers" in url:
                    return 200, hdr_ok.encode()
                if "0001-09-000003-index-headers" in url:
                    return 200, hdr_slides.encode()
                if url.endswith("ex991.htm"):
                    return 200, b"<html><body><p>Acme Bio announces FDA approval of ACM-101.</p></body></html>"
                return 404, b""

            client = EdgarClient(tmp / "edgar", user_agent="test test@example.com", http=http, max_rps=1000, retries=0)
            counts = lf.collect(client, {1: "ACMB", 2: "THIN"}, mk, "2008-07-01", END, tmp, workers=1, log=lambda *a, **k: None)
            docs = lg.read_jsonl(tmp / "docs.jsonl")
            self.assertEqual(counts["eight_ks_in_range"], 3)         # 8-K/A, 10-Q and the 2007 8-K left out
            self.assertEqual(counts["not_eligible_before"], 1)       # THIN trades $10k a day
            self.assertEqual(counts["no_ex991"], 1)                  # only an EX-99.2
            self.assertEqual(len(docs), 1)
            d = docs[0]
            self.assertEqual((d["doc_id"], d["ticker"], d["public_date"]), ("0001-09-000001", "ACMB", "2009-03-02"))
            self.assertEqual(d["public_ts"], "2009-03-02T16:30:00")  # later of 11:30 (as UTC) and 16:30 (as ET)
            self.assertIn("FDA approval", d["text"])
            self.assertEqual(d["names"], ["ACME BIO INC /DE/", "OLD ACME CORP"])
            again = lf.collect(client, {1: "ACMB", 2: "THIN"}, mk, "2008-07-01", END, tmp, workers=1, log=lambda *a, **k: None)
            self.assertEqual((again["docs_new"], again["docs_kept_from_before"]), (0, 1))

    def test_one_ticker_per_company(self):
        d = {"fields": ["cik", "name", "ticker", "exchange"],
             "data": [[1, "A", "BRK.A", "NYSE"], [1, "A", "BRK.B", "NYSE"], [2, "B", "OTCX", "OTC"], [3, "C", "CCC", "Nasdaq"]]}
        self.assertEqual(lf.listed_companies(d), {1: "BRK-A", 3: "CCC"})


class Classify(unittest.TestCase):
    def test_labels_masked_flagged_and_resumable(self):
        docs = [{"doc_id": "a", "ticker": "ACMB", "names": ["ACME BIO INC"], "public_ts": "2009-03-02T16:30:00",
                 "public_date": "2009-03-02", "text": "Acme Bio (NASDAQ: ACMB) announces approval."},
                {"doc_id": "b", "ticker": "ACMB", "names": ["ACME BIO INC"], "public_ts": "2010-03-02T16:30:00",
                 "public_date": "2010-03-02", "text": "Acme Bio announces approval."},
                {"doc_id": "old", "ticker": "ACMB", "names": [], "public_ts": "2008-01-02T16:30:00",
                 "public_date": "2008-01-02", "text": "before the contaminated year"}]
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "labels.jsonl"
            t, bodies = _fake_reply()
            c = lc.classify_all(docs, CUTOFF, "Qwen-test 8B 4-bit", out, transport=t, workers=1, log=lambda *a, **k: None)
            self.assertEqual(c["labelled"], 2)                         # 'old' is before the contaminated year
            rows = {r["doc_id"]: r for r in lc.read_jsonl(out)}
            self.assertTrue(rows["a"]["contaminated"])
            self.assertFalse(rows["b"]["contaminated"])
            self.assertEqual(rows["b"]["served_model"], "qwen-test-8b")
            self.assertEqual(rows["b"]["prompt_version"], PROMPT_VERSION)
            for b in bodies:
                self.assertNotIn("Acme", b["messages"][-1]["content"])
                self.assertNotIn("ACMB", b["messages"][-1]["content"])
            c = lc.classify_all(docs, CUTOFF, "Qwen-test 8B 4-bit", out, transport=t, workers=1, log=lambda *a, **k: None)
            self.assertEqual((c["to_label"], c["already_done"]), (0, 2))

    def test_probe_reports_served_model(self):
        t, _ = _fake_reply(served="llama-test-70b")
        self.assertEqual(lc.probe(transport=t, url="http://fake:4000/v1")["served_model"], "llama-test-70b")


class EndToEnd(unittest.TestCase):
    def build(self, tmp: Path, planted: bool, n=80, per=8, seed=7):
        rng = np.random.default_rng(seed)
        raw = tmp / "raw"
        raw.mkdir()
        days = _days()
        darr = np.array([d.isoformat() for d in days])
        T = len(days)
        mkt = rng.normal(0.0003, 0.01, T)
        for s in ("SPY", "IWM"):
            _write(raw, s, days, 100 * np.cumprod(1 + mkt), kind="ETF")
        _write(raw, "^IRX", days, np.full(T, 2.0), kind="INDEX")
        lo, hi = int(np.searchsorted(darr, "2008-07-01")), int(np.searchsorted(darr, "2012-09-01"))
        docs, labels = [], []
        for k in range(n):
            tk = f"EV{k:02d}"
            r = mkt + rng.normal(0, 0.02, T)
            for j in rng.choice(np.arange(lo, hi), size=per, replace=False):
                lab = EVENT_TYPES[int(rng.integers(len(EVENT_TYPES)))]
                pub = days[j].isoformat()
                if planted and lab in llm8k.TRADED:
                    r[j + 2:j + 62] += 0.002                       # after the entry close (day after public)
                doc_id = f"{k:03d}-{j:05d}"
                docs.append({"doc_id": doc_id, "ticker": tk, "public_ts": f"{pub}T16:30:00", "public_date": pub,
                             "items": ["2.02"] if j % 3 == 0 else ["8.01"], "names": [], "text": "x"})
                labels.append({"doc_id": doc_id, "ticker": tk, "public_date": pub, "event_type": lab, "confidence": 0.9,
                               "model": "default", "model_name": "m", "served_model": "m-8b",
                               "prompt_version": PROMPT_VERSION, "contaminated": pub <= CUTOFF.isoformat()})
            price = 10 * np.cumprod(1 + r)
            _write(raw, tk, days, price, volume=np.full(T, 2e6) / price)
        (tmp / "docs.jsonl").write_text("".join(json.dumps(d) + "\n" for d in docs))
        (tmp / "labels.jsonl").write_text("".join(json.dumps(r) + "\n" for r in labels))
        (tmp / "g0.json").write_text(json.dumps({"pass": True, "prompt_version": [PROMPT_VERSION]}))
        return raw

    def run_main(self, planted, n=80, labels_edit=None, g0=True):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            raw = self.build(tmp, planted, n=n)
            if labels_edit:
                rows = lg.read_jsonl(tmp / "labels.jsonl")
                labels_edit(rows)
                (tmp / "labels.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
            if not g0:
                (tmp / "g0.json").write_text(json.dumps({"pass": False}))
            out = tmp / "out.json"
            with contextlib.redirect_stdout(io.StringIO()):
                code = lt.main(["--docs", str(tmp / "docs.jsonl"), "--labels", str(tmp / "labels.jsonl"),
                                "--raw", str(raw), "--cutoff", CUTOFF.isoformat(), "--g0", str(tmp / "g0.json"),
                                "--end", END, "--out", str(out)])
            return code, json.loads(out.read_text())

    def test_planted(self):
        code, r = self.run_main(True)
        self.assertEqual(code, 0)
        self.assertTrue(r["g1"]["pass"])
        P = r["periods"]["clean window"]
        self.assertGreater(P["held_minus_universe"]["nw_t"], 2)
        self.assertTrue(r["verdict"]["W1_signal_real"])
        self.assertIn("car_contaminated_by_label", r["diagnostics_not_judged"])
        car = r["car_minus_universe_by_group"]["all_traded"]
        self.assertGreater(car["60"]["mean"], 0.08)                  # ~0.002 x 60 planted after entry
        self.assertLess(abs(r["diagnostics_not_judged"]["day0_clean_by_label"]["fda_approval"]["0"]["mean"]), 0.02)

    def test_nothing_planted(self):
        code, r = self.run_main(False)
        self.assertEqual(code, 0)
        self.assertLess(abs(r["periods"]["clean window"]["held_minus_universe"]["nw_t"]), 2.5)

    def test_only_clean_traded_events_are_traded(self):
        _, r = self.run_main(False)
        clean_traded = sum(r["labels_by_period"]["clean"][lab] for lab in llm8k.TRADED)
        self.assertEqual(r["events"], clean_traded)                 # the book saw only these
        self.assertLess(r["events"], r["events_all_labels"])
        self.assertLessEqual(r["events_eligible_2010_on"], r["events"])

    def test_g1_fails_before_any_return(self):
        code, r = self.run_main(True, n=10)
        self.assertEqual(code, 3)
        self.assertFalse(r["g1"]["pass"])
        self.assertNotIn("periods", r)
        self.assertNotIn("verdict", r)

    def test_refusals(self):
        code, r = self.run_main(True, g0=False)
        self.assertEqual(code, 2)
        self.assertNotIn("g1", r)

        def two_models(rows):
            rows[0]["served_model"] = "other-70b"
        code, r = self.run_main(True, labels_edit=two_models)
        self.assertEqual(code, 2)

        def wrong_flags(rows):
            for x in rows:
                x["contaminated"] = not x["contaminated"]
        code, r = self.run_main(True, labels_edit=wrong_flags)
        self.assertEqual(code, 2)


class Gates(unittest.TestCase):
    def test_g0_sheet_has_masked_text_and_no_answers(self):
        docs = [{"doc_id": f"d{i:03d}", "ticker": "ACMB", "names": ["ACME BIO INC"], "public_date": "2010-01-04",
                 "text": f"Acme Bio (NASDAQ: ACMB) item {i}"} for i in range(150)]
        docs += [{"doc_id": "early", "ticker": "X", "names": [], "public_date": "2009-01-04", "text": "x"}]
        with tempfile.TemporaryDirectory() as tmp:
            sheet = Path(tmp) / "sheet.csv"
            self.assertEqual(lg.g0_sample(docs, CUTOFF, sheet), 100)
            with open(sheet, newline="") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(list(rows[0]), ["doc_id", "member_label", "text"])
            self.assertNotIn("early", {r["doc_id"] for r in rows})
            self.assertTrue(all("Acme" not in r["text"] and "ACMB" not in r["text"] for r in rows))
            first = [r["doc_id"] for r in rows]
            lg.g0_sample(docs, CUTOFF, sheet)                       # fixed seed: the same draw
            with open(sheet, newline="") as f:
                self.assertEqual([r["doc_id"] for r in csv.DictReader(f)], first)
            for r in rows:
                r["member_label"] = "fda_approval"
            with open(sheet, "w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=["doc_id", "member_label", "text"])
                w.writeheader()
                w.writerows(rows)
            labels = [{"doc_id": r["doc_id"], "event_type": "fda_approval", "prompt_version": PROMPT_VERSION} for r in rows]
            self.assertTrue(lg.g0_score(sheet, labels)["pass"])
            labels[0]["prompt_version"] = "pr-v0-old"
            self.assertFalse(lg.g0_score(sheet, labels)["pass"])


if __name__ == "__main__":
    unittest.main()
