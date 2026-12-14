"""Regression tests using two synthetic notes processed by a local Qwen model."""
import json
from pathlib import Path
import unittest

from trace_index import build
from verify import verify

ROOT = Path(__file__).resolve().parent


def fixture(filename):
    return json.loads((ROOT / filename).read_text(encoding="utf-8"))


class RecordingTests(unittest.TestCase):
    def test_saved_replay_matches_csv(self):
        self.assertEqual(fixture("data.json"), build())

    def test_clean_note(self):
        sample = fixture("recording.json")
        self.assertEqual(sample["note"], (ROOT / "analyst-note.txt").read_text(
            encoding="utf-8").strip())
        self.assertTrue(verify(build()["snapshots"][-1], sample["draft"])["ok"])

    def test_stale_note_totals_100_percent_but_is_ineligible(self):
        draft = fixture("recording-stale.json")["draft"]
        self.assertEqual(sum(r["weight_bps"] for r in draft["claims"]), 10000)
        result = verify(build()["snapshots"][-1], draft)
        self.assertFalse(result["ok"])
        self.assertCountEqual([(e["id"], e["field"]) for e in result["errors"]],
                              [("H03", "source"), ("H03", "weight_bps"),
                               ("H01", "weight_bps")])


if __name__ == "__main__":
    unittest.main()
