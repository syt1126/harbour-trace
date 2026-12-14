# HARBOUR 6 replay engine

This offline, AI-assisted prototype reconstructs a proposed index composition from a fictional correction log. It answers a narrow question. At a particular UTC instant, which weights were known, and did they satisfy the release checks?

All issuers, messages and weights in the example are fictional. The single effective date is 21 December 2026. The times below refer to receipt of proposals on 14 December, before the weights take effect.

## Reproduce the demonstration

Run these commands from the directory containing `trace_index.py`. They use Python 3.11 and the bundled SQLite driver. No network, packages, account or API key are needed.

```shell
python -B -m unittest -v test_trace_index
python -B trace_index.py --json data.json
python -B trace_index.py --cutoff 2026-12-14T08:30:00Z
```

The second command replaces the generated replay file. The last command prints a standalone historical response to standard output. For other inputs, pass `--csv revisions.csv --previous previous.csv` with your own paths. Keep the supplied CSVs intact to reproduce the tests.

| UTC on 14 Dec | Latest change | Total | Decision | One-way turnover |
|---|---|---:|---|---:|
| 08:00 | R001 through R007 received | 10,250 bps | BLOCKED | withheld |
| 08:30 | R008 reduced H03 from 2,100 to 1,900 | 10,050 bps | BLOCKED | withheld |
| 09:00 | R009 reduced H05 from 1,300 to 1,250 | 10,000 bps | PASS | 1,250 bps |

The replay has 11 input records. Nine valid events survive. A second copy of R006 is logged as a duplicate and BAD01 contains a non-integer weight. The malformed message for H04 cannot replace its previous valid source R004.

## Query from Python

```python
from trace_index import build, get_snapshot

cutoff = "2026-12-14T08:30:00Z"
snapshot = get_snapshot(cutoff)
assert snapshot["total_bps"] == 10050
assert snapshot["turnover_bps"] is None

audit = build(csv_path="revisions.csv", cutoff=cutoff, previous_path="previous.csv")
assert audit["snapshots"] == [snapshot]
assert audit["events"][-1]["source"] == "R008"
```

Both input parameters accept file paths or open text streams. With neither supplied, the module loads the CSVs beside its source. Each call builds an independent in-memory SQLite database, commits the validated records, switches SQLite to query-only mode and closes the connection when done.

- `build()` returns the three demonstration snapshots plus the **entire** input audit. Its top-level `stats`, `events` and `issues` describe the full log, even for events beyond the last preset.
- `build(cutoff=...)` returns one snapshot and restricts the audit to records received by that instant. Use this form for historical queries.
- `get_snapshot(as_of, csv_path=None, previous_path=None)` returns just one dictionary with the decision, totals, rows and errors.
- A valid response may be `BLOCKED`. The CLI exits successfully when it can produce a report. Consumers must check `status` before using the proposed weights. Invalid input schemas, unparseable timestamps and conflicting identities stop the run.

## Data contract and calculation

1. **Define the universe.** `previous.csv` stores `id,name,previous_bps`. It lists all seven possible securities, including the entrant with a previous weight of zero. The universe is fixed and assumed known before all queries.
2. **Append corrections.** `revisions.csv` stores `source,id,received,weight_bps`. Each correction gets a new source ID, its own receipt time and an absolute weight. IDs are case-sensitive. Use UTC second precision in `YYYY-MM-DDTHH:MM:SSZ` format. Valid weights are unsigned decimal integers from 0 to 10,000. One basis point is 0.01 percentage points.
3. **Resolve duplicates.** Repeating the same source with the same parsed payload changes only the audit counts. Reusing a valid source with a different valid payload or giving one security two different sources for the same second raises `ValueError`. Bad source IDs, unknown securities, invalid weights and timeable rows with a wrong field count are quarantined. Rows without a usable timestamp fail ingestion because their visibility cannot be established.
4. **Reconstruct history.** The SQL query filters `received <= cutoff` before applying `ROW_NUMBER()` per security in descending receipt order. A left join against the fixed universe preserves absent securities. The selected source ID and receipt timestamp travel with every weight. Missing weights have null values. Only an explicit zero can remove an existing constituent.
5. **Validate.** Both the baseline and proposal must total exactly 10,000 bps with six positive constituents. Every ID must have a visible valid message, even when the partial total happens to equal 10,000. A failure exposes diagnostic rows and the available subtotal while withholding turnover. There is no rescaling or silent repair.
6. **Calculate turnover.** For a passing proposal, compute half the sum of absolute changes from the baseline. Equal totals make the result integral. In this fixture the absolute changes sum to 2,500 bps, giving one-way turnover of 1,250 bps or 12.50%. The result compares target weights and assumes no intervening price drift.

## Limits

The CSV is append-only by convention. The engine reconstructs state on each invocation and cannot detect edits to earlier files or backdated receipt times. The synthetic demonstration trusts the baseline and uses one clock, one universe, second-level timestamps and a fixed effective date. A malformed later weight leaves the last valid value in force, so the issue log still needs review even after a pass.

A pass confirms only the stated arithmetic, completeness and positive-count checks. It does not authenticate a provider, validate a real index methodology or publish trades. Durable audit storage, security-master changes, corporate actions, price drift, concurrent ingestion, operational approvals and independent reconciliation are outside this prototype.
