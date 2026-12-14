"""Reference tests for verify.py. No database, model or network required."""

from copy import deepcopy
import json
import unittest

from verify import verify


def example():
    # A static fixture, independent of the replay engine and draft generator.
    rows = [
        {"id": f"H{i:02}", "name": f"Issuer {i}", "source": f"R{i:03}",
         "received": "2026-12-14T09:00:00Z", "previous_bps": old,
         "weight_bps": new, "delta_bps": new - old, "change": change}
        for i, (old, new, change) in enumerate([
            (2400, 2150, "REWEIGHT"), (2100, 2100, "UNCHANGED"),
            (1800, 1800, "UNCHANGED"), (1500, 1500, "UNCHANGED"),
            (1200, 1200, "UNCHANGED"), (1000, 0, "DELETE"), (0, 1250, "ADD"),
        ], start=1)
    ]
    header = dict(as_of="2026-12-14T09:00:00Z", total_bps=10000, turnover_bps=1250)
    claims = [{field: row[field] for field in ("id", "source", "weight_bps")} for row in rows]
    return dict(header, rows=rows, status="PASS"), dict(header, claims=claims)


class VerifyTests(unittest.TestCase):
    def setUp(self):
        self.snapshot, self.draft = example()

    def rejected(self, code, field=None):
        result = verify(self.snapshot, self.draft)
        self.assertFalse(result["ok"])
        self.assertTrue(result["errors"])
        json.dumps(result, allow_nan=False)
        for error in result["errors"]:
            self.assertEqual(set(error), {"code", "id", "field", "expected", "actual"})
        self.assertTrue(any(e["code"] == code and (field is None or e["field"] == field)
                            for e in result["errors"]), result)
        return result["errors"]

    def test_claims_can_be_reordered_without_mutating_inputs(self):
        self.draft["claims"].reverse()
        before = deepcopy((self.snapshot, self.draft))
        self.assertEqual(verify(self.snapshot, self.draft), {"ok": True, "errors": []})
        self.assertEqual(before, (self.snapshot, self.draft))

    def test_all_header_mismatches_and_stale_source(self):
        self.draft.update(as_of="2026-12-14T08:30:00Z", total_bps=9999, turnover_bps=4)
        self.draft["claims"][2].update(source="R010", weight_bps=1801)
        errors = self.rejected("MISMATCH")
        self.assertEqual({(e["id"], e["field"]) for e in errors}, {
            ("", "as_of"), ("", "total_bps"), ("", "turnover_bps"),
            ("H03", "source"), ("H03", "weight_bps")})
        self.assertIn(dict(code="MISMATCH", id="H03", field="source",
                           expected="R003", actual="R010"), errors)

    def test_equal_totals_do_not_prove_individual_weights(self):
        a, b = self.draft["claims"][:2]
        a["weight_bps"], b["weight_bps"] = b["weight_bps"], a["weight_bps"]
        self.assertEqual(len(self.rejected("MISMATCH", "weight_bps")), 2)

    def test_deleted_security_still_requires_explicit_zero(self):
        del self.draft["claims"][5]
        errors = self.rejected("MISSING", "id")
        self.assertEqual([e["id"] for e in errors], ["H06"])

    def test_duplicates_and_unknown_ids_cannot_replace_missing_rows(self):
        claims = self.draft["claims"]
        claims[1] = claims[0].copy()
        claims[2]["id"] = "H99"
        errors = self.rejected("DUPLICATE")
        self.assertEqual({(e["code"], e["id"]) for e in errors}, {
            ("DUPLICATE", "H01"), ("UNKNOWN", "H99"), ("MISSING", "H02"), ("MISSING", "H03")})

    def test_extra_or_missing_fields(self):
        for index, field in ((None, "as_of"), (None, "turnover_bps"), (None, "claims"),
                             (0, "id"), (0, "weight_bps"), (0, "source")):
            with self.subTest(index=index, field=field):
                _, self.draft = example()
                target = self.draft if index is None else self.draft["claims"][index]
                target["note"] = "untrusted text"
                self.assertNotIn("untrusted text", str(self.rejected("SCHEMA")))
                del target["note"], target[field]
                self.rejected("SCHEMA", field)

    def test_malformed_containers_and_identifiers(self):
        for bad in (None, False, 42, [], "x"):
            with self.subTest(value=bad):
                self.draft = bad
                self.rejected("SCHEMA", "draft")
                _, self.draft = example()
                self.draft["claims"][0] = bad
                self.rejected("SCHEMA", "claims[0]")
        for bad in (None, [], {}, 7, True, "", " "):
            self.draft["claims"][0] = {"id": bad, "weight_bps": 2150, "source": "R001"}
            self.rejected("SCHEMA", "id")
        self.draft["claims"] = {}
        self.rejected("SCHEMA", "claims")

    def test_no_implicit_type_coercion(self):
        for bad in (False, 0.0, "0", None, {}, [], float("nan")):
            with self.subTest(value=bad):
                self.draft["claims"][5]["weight_bps"] = bad
                self.rejected("SCHEMA", "weight_bps")
        _, self.draft = example()
        self.draft["total_bps"] = 10000.0
        self.rejected("SCHEMA", "total_bps")

    def test_snapshot_failure_takes_priority_over_draft_errors(self):
        self.draft = None
        for change in ({"status": "BLOCKED"}, {"total_bps": 10001},
                       {"turnover_bps": 2500}, {"as_of": "2026-02-30T10:00:00Z"},
                       {"rows": []}, {"errors": ["unresolved"]}, {"previous_total_bps": 0}):
            with self.subTest(change=change):
                self.snapshot = dict(example()[0], **change)
                self.assertEqual(len(self.rejected("BLOCKED")), 1)

    def test_corrupt_reference_rows(self):
        for change in ({"received": "2026-12-14T09:00:01Z"}, {"source": "R002"},
                       {"id": "H02"}, {"delta_bps": -1}, {"change": "DELETE"},
                       {"weight_bps": False}, {"previous_bps": 2399, "delta_bps": -249},
                       {"weight_bps": 2151, "delta_bps": -249}):
            with self.subTest(change=change):
                self.snapshot, _ = example()
                self.snapshot["rows"][0].update(change)
                self.rejected("BLOCKED")

    def test_balanced_reference_with_seven_positive_weights_is_blocked(self):
        # Keep totals, deltas and turnover internally consistent. Only the
        # number of active constituents should disqualify this snapshot.
        rows = self.snapshot["rows"]
        rows[5].update(weight_bps=100, delta_bps=-900, change="REWEIGHT")
        rows[6].update(weight_bps=1150, delta_bps=1150)
        self.snapshot["turnover_bps"] = 1150
        self.rejected("BLOCKED", "weight_bps")


if __name__ == "__main__":
    unittest.main()
