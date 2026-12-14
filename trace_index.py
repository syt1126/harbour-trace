"""Deterministic, offline replay of one fictional HARBOUR 6 revision log."""
from __future__ import annotations

import argparse
import csv
from contextlib import closing, nullcontext
from datetime import datetime
import json
from pathlib import Path
import re
import sqlite3
from typing import TextIO

HERE = Path(__file__).resolve().parent
INDEX = "HARBOUR 6"
EFFECTIVE = "2026-12-21"
CUTOFFS = tuple(f"2026-12-14T{hm}:00Z" for hm in ("08:00", "08:30", "09:00"))
CSVInput = str | Path | TextIO | None
TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,39}")

SCHEMA = """
CREATE TABLE prior (
    id TEXT PRIMARY KEY, name TEXT NOT NULL,
    previous_bps INTEGER NOT NULL CHECK (previous_bps BETWEEN 0 AND 10000)
);
CREATE TABLE revisions (
    source TEXT PRIMARY KEY, id TEXT NOT NULL REFERENCES prior(id),
    received TEXT NOT NULL, weight_bps INTEGER NOT NULL CHECK (weight_bps BETWEEN 0 AND 10000),
    UNIQUE (id, received)
);
"""

# Filtering *before* ranking is essential. An older revision must remain visible
# even after later corrections have been loaded. A missing weight is not a zero.
AS_OF_SQL = """
WITH ranked AS (
    SELECT id, source, received, weight_bps,
           ROW_NUMBER() OVER (PARTITION BY id ORDER BY received DESC) AS position
    FROM revisions
    WHERE received <= :cutoff
)
SELECT p.id, p.name, p.previous_bps, r.weight_bps,
       r.weight_bps - p.previous_bps AS delta_bps, r.source, r.received
FROM prior p
LEFT JOIN ranked r ON r.id = p.id AND r.position = 1
ORDER BY p.id
"""


def _utc(value: str) -> str:
    if isinstance(value, str) and re.fullmatch(r"[0-9]{4}(-[0-9]{2}){2}T[0-9]{2}(:[0-9]{2}){2}Z", value):
        try:
            datetime.strptime(value, TIME_FORMAT)
            return value
        except ValueError:
            pass
    raise ValueError("Expected a valid UTC timestamp in YYYY-MM-DDTHH:MM:SSZ format")


def _bps(raw: str) -> int:
    if not re.fullmatch(r"[0-9]{1,5}", raw) or int(raw) > 10000:
        raise ValueError("expected an integer from 0 to 10000 bps")
    return int(raw)


def _records(path: CSVInput, default: str, fields: list[str]):
    src = HERE / default if path is None else path
    manager = nullcontext(src) if hasattr(src, "read") else Path(src).open(
        encoding="utf-8-sig", newline=""
    )
    with manager as stream:
        reader = csv.reader(stream, strict=True)
        try:
            if next(reader, None) != fields:
                raise ValueError(f"{default} header must be {','.join(fields)}")
            for row in reader:
                if row:
                    yield reader.line_num, row
        except csv.Error as exc:
            raise ValueError(f"Invalid CSV at line {reader.line_num}") from exc


def _load_prior(db: sqlite3.Connection, previous_path: CSVInput) -> set[str]:
    universe = set()
    for line, row in _records(previous_path, "previous.csv", ["id", "name", "previous_bps"]):
        if len(row) != 3 or not IDENTIFIER.fullmatch(row[0]) or not row[1].strip():
            raise ValueError(f"Invalid baseline row at line {line}")
        sid, name, bps = row
        if sid in universe:
            raise ValueError(f"Duplicate baseline ID at line {line}")
        db.execute("INSERT INTO prior VALUES (?, ?, ?)", (sid, name, _bps(bps)))
        universe.add(sid)
    if not universe:
        raise ValueError("The baseline universe is empty")
    return universe


def _ingest(db, csv_path, universe, cutoff):
    stats = dict(input=0, accepted=0, duplicates=0, rejected=0)
    issues = []
    fields = ["source", "id", "received", "weight_bps"]
    for line, row in _records(csv_path, "revisions.csv", fields):
        # Time is the visibility boundary. Untimeable records cannot be scoped.
        if len(row) < 3:
            raise ValueError(f"Missing received time at line {line}")
        received = _utc(row[2])
        if cutoff is not None and received > cutoff:
            continue
        stats["input"] += 1
        source, sid = row[:2]
        try:
            if len(row) != 4:
                raise ValueError("expected four columns")
            if not IDENTIFIER.fullmatch(source):
                raise ValueError("invalid source ID")
            if sid not in universe:
                raise ValueError(f"{source}: unknown security")
            bps = _bps(row[3])
        except ValueError as exc:
            stats["rejected"] += 1
            label = f"{source}: " if IDENTIFIER.fullmatch(source) and sid in universe else ""
            issues.append(dict(line=line, kind="rejected", detail=label + str(exc)))
            continue
        record = (source, sid, received, bps)
        prior = db.execute("SELECT * FROM revisions WHERE source = ?", (source,)).fetchone()
        if prior is not None:
            if tuple(prior) != record:
                raise ValueError(f"Conflicting revision for source {source} at line {line}")
            stats["duplicates"] += 1
            issues.append(dict(line=line, kind="duplicate", detail=f"Duplicate {source}"))
            continue
        try:
            db.execute("INSERT INTO revisions VALUES (?, ?, ?, ?)", record)
        except sqlite3.IntegrityError as exc:
            raise ValueError(f"Conflicting sources for {sid} at {received}") from exc
        stats["accepted"] += 1
    return stats, issues


def _change(before, after):
    if after is None:
        return "MISSING"
    if after == before:
        return "UNCHANGED"
    if after == 0:
        return "DELETE"
    return "ADD" if before == 0 else "REWEIGHT"


def _snapshot(db, as_of):
    rows = [dict(r) for r in db.execute(AS_OF_SQL, {"cutoff": as_of})]
    for r in rows:
        r["change"] = _change(r["previous_bps"], r["weight_bps"])
    missing = [r["id"] for r in rows if r["weight_bps"] is None]
    previous = sum(r["previous_bps"] for r in rows)
    total = sum(r["weight_bps"] for r in rows if r["weight_bps"] is not None)
    errors = []
    if previous != 10000 or sum(r["previous_bps"] > 0 for r in rows) != 6:
        errors.append("Baseline must have six positive weights totalling 10000 bps")
    if missing:
        errors.append("Missing weights for " + ", ".join(missing))
    elif sum(r["weight_bps"] > 0 for r in rows) != 6:
        errors.append("Expected six positive weights")
    if total != 10000:
        errors.append(f"Weight sum is {total} bps; expected 10000")
    turnover = None if errors else sum(abs(r["delta_bps"]) for r in rows) // 2
    return dict(as_of=as_of, status="BLOCKED" if errors else "PASS", total_bps=total,
                previous_total_bps=previous, turnover_bps=turnover, errors=errors, rows=rows)


def build(csv_path: CSVInput = None, cutoff: str | None = None,
          previous_path: CSVInput = None) -> dict:
    """Build the full replay or a single cutoff-scoped response from paths or text streams."""
    times = CUTOFFS if cutoff is None else (_utc(cutoff),)
    with closing(sqlite3.connect(":memory:")) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript(SCHEMA)
        with db:
            universe = _load_prior(db, previous_path)
            stats, issues = _ingest(db, csv_path, universe, cutoff)
        db.execute("PRAGMA query_only=ON")
        snapshots = [_snapshot(db, t) for t in times]
        events = [dict(r) for r in db.execute("SELECT * FROM revisions ORDER BY received, source")]
    return dict(index=INDEX, effective=EFFECTIVE, stats=stats,
                issues=issues, snapshots=snapshots, events=events)


def get_snapshot(as_of: str, csv_path: CSVInput = None, previous_path: CSVInput = None) -> dict:
    """Read a single snapshot. The boundary includes events received exactly at as_of."""
    return build(csv_path, _utc(as_of), previous_path)["snapshots"][0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, help="Revision log CSV")
    parser.add_argument("--previous", type=Path, help="Baseline and universe CSV")
    parser.add_argument("--cutoff", help="One inclusive UTC timestamp, e.g. 2026-12-14T08:30:00Z")
    parser.add_argument("--json", type=Path, help="Write a JSON file instead of standard output")
    args = parser.parse_args()
    try:
        result = build(args.csv, args.cutoff, args.previous)
        payload = json.dumps(result, indent=2, ensure_ascii=True) + "\n"
        if args.json:
            if args.json.resolve() in {(args.csv or HERE / "revisions.csv").resolve(),
                                        (args.previous or HERE / "previous.csv").resolve()}:
                parser.error("Cannot overwrite an input file")
            args.json.write_text(payload, encoding="utf-8", newline="\n")
        else:
            print(payload, end="")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
