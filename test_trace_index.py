"""Run with python -B -m unittest -v test_trace_index from this directory."""
from io import StringIO
import unittest

from trace_index import CUTOFFS, HERE, build, get_snapshot


LOG = (HERE / "revisions.csv").read_text(encoding="utf-8").strip() + "\n"
BASE = (HERE / "previous.csv").read_text(encoding="utf-8")
EARLY, MIDDLE, FINAL = CUTOFFS


def by_id(snapshot, sid):
    return next(row for row in snapshot["rows"] if row["id"] == sid)


class ReplayTests(unittest.TestCase):
    def test_totals_and_gate(self):
        replay = build()
        self.assertEqual(replay["stats"], dict(input=11, accepted=9, duplicates=1, rejected=1))
        self.assertEqual([(i["line"], i["kind"]) for i in replay["issues"]],
                         [(8, "duplicate"), (9, "rejected")])
        self.assertEqual([(s["total_bps"], s["status"], s["turnover_bps"])
                          for s in replay["snapshots"]], [
            (10250, "BLOCKED", None), (10050, "BLOCKED", None), (10000, "PASS", 1250)
        ])

    def test_no_lookahead_in_full_or_scoped_replay(self):
        replay = build()
        for index, timestamp in enumerate(CUTOFFS):
            scoped = build(cutoff=timestamp)
            self.assertEqual(scoped["snapshots"], [replay["snapshots"][index]])
            self.assertEqual(len(scoped["events"]), 7 + index)
            self.assertEqual(scoped["stats"]["input"], 9 + index)
            self.assertTrue(all(e["received"] <= timestamp for e in scoped["events"]))
            self.assertTrue(all(r["received"] <= timestamp for r in scoped["snapshots"][0]["rows"]))
        future = "R001,H01,2026-12-15T08:00:00Z,1\nR030,H06,2026-12-15T09:00:00Z,X\n"
        self.assertEqual(build(StringIO(LOG + future), EARLY), build(cutoff=EARLY))

    def test_source_lineage_and_inclusive_boundary(self):
        self.assertEqual([(by_id(s, "H03")["source"], by_id(s, "H05")["source"])
                          for s in build()["snapshots"]], [
            ("R003", "R005"), ("R008", "R005"), ("R008", "R009")
        ])
        self.assertEqual(get_snapshot("2026-12-14T08:42:59Z")["status"], "BLOCKED")
        self.assertEqual(get_snapshot("2026-12-14T08:43:00Z")["status"], "PASS")

    def test_zero_is_delete_missing_is_unresolved(self):
        last = get_snapshot(FINAL)
        self.assertEqual(by_id(last, "H06")["change"], "DELETE")
        self.assertEqual(by_id(last, "H07")["change"], "ADD")
        self.assertEqual(sum(r["delta_bps"] for r in last["rows"]), 0)
        without_zero = "\n".join(line for line in LOG.splitlines() if not line.startswith("R006,"))
        missing = get_snapshot(FINAL, StringIO(without_zero))
        self.assertEqual(missing["total_bps"], 10000)
        self.assertEqual(missing["status"], "BLOCKED")
        self.assertIsNone(missing["turnover_bps"])
        self.assertIsNone(by_id(missing, "H06")["weight_bps"])
        self.assertEqual(by_id(missing, "H06")["change"], "MISSING")

    def test_replay_is_idempotent_and_independent_of_arrival_order(self):
        self.assertEqual(build(), build())
        header, *records = LOG.splitlines()
        repeated = build(StringIO(LOG + "\n".join(records)))
        shuffled = build(StringIO("\n".join([header] + records[::-1])))
        for replay in [repeated, shuffled]:
            self.assertEqual(replay["events"], build()["events"])
            self.assertEqual(replay["snapshots"], build()["snapshots"])

    def test_new_revision_never_overwrites_prior_history(self):
        amended = build(StringIO(LOG + "R010,H01,2026-12-14T09:00:01Z,2249\n"),
                        cutoff="2026-12-14T09:00:01Z")
        self.assertEqual(amended["snapshots"][0]["total_bps"], 9999)
        self.assertEqual(amended["snapshots"][0]["status"], "BLOCKED")
        self.assertEqual(amended["events"][0]["source"], "R001")
        self.assertEqual(amended["events"][-1]["source"], "R010")

    def test_empty_history(self):
        snapshot = get_snapshot("2026-12-14T07:50:00Z")
        self.assertEqual(snapshot["status"], "BLOCKED")
        self.assertEqual(snapshot["total_bps"], 0)
        self.assertTrue(all(r["change"] == "MISSING" for r in snapshot["rows"]))

    def test_conflicts_are_fatal(self):
        for line in ("R001,H01,2026-12-14T07:51:00Z,500",
                     "R010,H01,2026-12-14T07:51:00Z,500"):
            with self.subTest(line=line), self.assertRaisesRegex(ValueError, "Conflicting"):
                build(StringIO(LOG + line))

    def test_invalid_dates_or_schema_are_fatal(self):
        for invalid in ["2026-02-30T00:00:00Z", "2026-12-14", "2026-12-14T00:00:00+08:00"]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                get_snapshot(invalid)
        with self.assertRaises(ValueError):
            build(StringIO("invalid,header\n"))
        with self.assertRaises(ValueError):
            build(StringIO(LOG + "R010,H01,now,10000\n"))

    def test_out_of_range_unknown_and_malformed_records_are_quarantined(self):
        for sid, value in [("H01", "-1"), ("H01", "10001"), ("H01", "1.25"), ("X", "10")]:
            with self.subTest(sid=sid, value=value):
                replay = build(StringIO(LOG + f"R010,{sid},2026-12-14T08:55:00Z,{value}\n"))
                self.assertEqual(replay["stats"]["rejected"], 2)
                self.assertEqual(replay["events"], build()["events"])

    def test_baseline_and_constituent_count_are_validated(self):
        wrong = StringIO(BASE.replace("2300", "2301"))
        self.assertEqual(get_snapshot(FINAL, previous_path=wrong)["status"], "BLOCKED")
        seven = StringIO(LOG + "R010,H06,2026-12-14T08:50:00Z,1\n"
                              "R011,H01,2026-12-14T08:50:00Z,2249\n")
        s = get_snapshot(FINAL, seven)
        self.assertEqual(s["total_bps"], 10000)
        self.assertEqual(s["status"], "BLOCKED")
        self.assertIsNone(s["turnover_bps"])


if __name__ == "__main__":
    unittest.main()
