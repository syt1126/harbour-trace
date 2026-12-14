"""Exercise the HTTP boundary on loopback, with no model or external requests."""

import json
import re
import threading
import unittest
from http.client import HTTPConnection
from unittest.mock import patch
from urllib.parse import urlencode

import serve


EARLY = "2026-12-14T08:00:00Z"
FINAL = "2026-12-14T09:00:00Z"


def good_draft():
    weights = [2250, 1950, 1900, 1550, 1250, 0, 1100]
    sources = ["R001", "R002", "R008", "R004", "R009", "R006", "R007"]
    claims = [dict(id=f"H{i:02}", source=source, weight_bps=weight)
              for i, (source, weight) in enumerate(zip(sources, weights), start=1)]
    return dict(as_of=FINAL, total_bps=10000, turnover_bps=1250, claims=claims)


def dataset(html):
    tag = re.search(r'<script id="dataset" type="application/json">(.*?)</script>', html, re.S)
    if not tag:
        raise AssertionError("Missing embedded replay")
    return json.loads(tag.group(1))


class ServiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = serve.Service(port=0)
        cls.addClassCleanup(cls.server.server_close)
        worker = threading.Thread(target=cls.server.serve_forever, args=(0.02,), daemon=True)
        worker.start()
        cls.addClassCleanup(worker.join, 3)
        cls.addClassCleanup(cls.server.shutdown)

    def request(self, path, body=None, *, headers=None, status=200):
        # Connect directly to the ephemeral listener, ignoring any system proxy.
        host, port = self.server.server_address
        self.assertEqual(host, "127.0.0.1")
        conn = HTTPConnection(host, port, timeout=5)
        try:
            method = "GET" if body is None else "POST"
            if isinstance(body, dict):
                body = json.dumps(body).encode("utf-8")
            fields = {"Content-Type": "application/json", **(headers or {})}
            conn.request(method, path, body=body, headers=fields)
            reply = conn.getresponse()
            raw = reply.read()
            self.assertEqual(reply.status, status, raw[:160])
            self.assertEqual(reply.getheader("Cache-Control"), "no-store")
            if reply.headers.get_content_type() == "text/html":
                return raw.decode("utf-8")
            self.assertEqual(reply.headers.get_content_type(), "application/json")
            return json.loads(raw)
        finally:
            conn.close()

    def test_cutoff_scopes_the_entire_response(self):
        for cutoff, status, total, source in (
                (EARLY, "BLOCKED", 10250, "R003"),
                ("2026-12-14T08:21:00Z", "BLOCKED", 10050, "R008"),
                (FINAL, "PASS", 10000, "R008")):
            with self.subTest(cutoff=cutoff):
                point = self.request("/api/snapshot?" + urlencode({"as_of": cutoff}))
                snapshot, = point["snapshots"]
                self.assertEqual(snapshot["as_of"], cutoff)
                self.assertEqual((snapshot["status"], snapshot["total_bps"]), (status, total))
                by_id = {r["id"]: r for r in snapshot["rows"]}
                self.assertEqual(by_id["H03"]["source"], source)
                self.assertTrue(all(e["received"] <= cutoff for e in point["events"]))
                self.assertEqual(point["stats"]["accepted"], len(point["events"]))
                if cutoff != FINAL:
                    self.assertNotIn("R009", json.dumps(point))

    def test_invalid_or_ambiguous_cutoff(self):
        for query in ("", "?as_of=invalid", f"?as_of={EARLY}&as_of={FINAL}"):
            self.request("/api/snapshot" + query, status=400)

    def test_verified_draft(self):
        result = self.request("/api/verify", {"as_of": FINAL, "draft": good_draft()},
                              headers={"Origin": self.server.url})
        self.assertEqual(result, {"ok": True, "errors": []})

    def test_duplicate_json_keys_at_both_levels(self):
        for raw in ('{"as_of":"%s","as_of":"%s"}' % (EARLY, FINAL),
                    '{"as_of":"%s","draft":{"claims":[{"id":"H01","id":"H02"}]}}' % FINAL):
            self.request("/api/verify", raw.encode("utf-8"), status=400)

    def test_invalid_drafts_produce_structured_failures(self):
        stale, missing = good_draft(), good_draft()
        stale["claims"][2]["source"] = "R003"
        del missing["claims"][5]
        for draft, code, key in ((None, "SCHEMA", ""), (stale, "MISMATCH", "H03"),
                                 (missing, "MISSING", "H06")):
            with self.subTest(code=code):
                result = self.request("/api/verify", {"as_of": FINAL, "draft": draft})
                self.assertFalse(result["ok"])
                self.assertIn((code, key), [(e["code"], e["id"]) for e in result["errors"]])

    def test_blocked_cutoff_cannot_be_overridden_by_draft(self):
        result = self.request("/api/verify", {"as_of": EARLY, "draft": good_draft()})
        self.assertFalse(result["ok"])
        self.assertEqual(result["errors"][0]["code"], "BLOCKED")

    def test_extraction_requires_a_passing_snapshot_and_a_model(self):
        with patch.object(serve.draft_model, "generate_from_note") as generate:
            for cutoff, reason in ((EARLY, "blocked"), (FINAL, "model")):
                result = self.request("/api/extract", {"as_of": cutoff, "note": "test"},
                                      status=409)
                self.assertIn(reason, result["error"].lower())
            generate.assert_not_called()

    def test_only_same_origin_requests_are_accepted(self):
        for headers in ({"Origin": "https://example.invalid"}, {"Sec-Fetch-Site": "cross-site"},
                        {"Host": "example.invalid"}):
            with self.subTest(headers=headers):
                self.request("/", headers=headers, status=403)
                self.request("/api/verify", {"as_of": FINAL, "draft": good_draft()},
                             headers=headers, status=403)

    def test_offline_export_contains_inline_assets_and_replay(self):
        offline = serve.page()
        for marker in ("/*DATA*/", "/*STYLE*/", "/*SCRIPT*/"):
            self.assertNotIn(marker, offline)
        self.assertIn(serve.read("style.css"), offline)
        self.assertIn(serve.read("app.js"), offline)
        embedded = dataset(offline)
        self.assertFalse(embedded["live"])
        self.assertEqual([s["status"] for s in embedded["snapshots"]], ["BLOCKED", "BLOCKED", "PASS"])
        served = dataset(self.request("/"))
        self.assertTrue(served["live"])
        self.assertEqual(served["snapshots"], embedded["snapshots"])


if __name__ == "__main__":
    unittest.main()
