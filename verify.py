"""Check a complete set of draft claims against a point-in-time index snapshot."""

from datetime import datetime


_HEADER = {"as_of": str, "total_bps": int, "turnover_bps": int}
_DRAFT = {**_HEADER, "claims": list}
_CLAIM = {"id": str, "source": str, "weight_bps": int}


def _error(code, field, expected, actual, row_id=""):
    return {"code": code, "id": row_id, "field": field,
            "expected": expected, "actual": actual}


def _utc(value):
    """Require the same precision and timezone before comparing timestamps."""
    if type(value) is not str:
        return None
    try:
        stamp = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return None
    return stamp if value == stamp.isoformat() + "Z" else None


def _change(old, new):
    if old == new:
        return "UNCHANGED"
    if old == 0:
        return "ADD"
    if new == 0:
        return "DELETE"
    return "REWEIGHT"


def _snapshot_problem(snapshot):
    """Stop before examining the draft if the reference cannot support a release."""
    if type(snapshot) is not dict or snapshot.get("status") != "PASS":
        return _error("BLOCKED", "status", "PASS",
                      snapshot.get("status") if type(snapshot) is dict else None)
    if snapshot.get("errors", []) != []:
        return _error("BLOCKED", "errors", "no outstanding errors", "inconsistent")
    cutoff = _utc(snapshot.get("as_of"))
    if cutoff is None:
        return _error("BLOCKED", "as_of", "UTC timestamp", None)
    rows = snapshot.get("rows")
    if type(rows) is not list or not rows:
        return _error("BLOCKED", "rows", "nonempty list", None)

    ids, sources = set(), set()
    previous = total = increases = 0
    for row in rows:
        if type(row) is not dict:
            return _error("BLOCKED", "rows", "row object", None)
        for field in ("id", "source", "name"):
            if type(row.get(field)) is not str or not row[field].strip():
                return _error("BLOCKED", field, "nonempty string", None)
        key, source = row["id"], row["source"]
        if key in ids or source in sources:
            field = "id" if key in ids else "source"
            return _error("BLOCKED", field, "unique", row[field], key)
        ids.add(key)
        sources.add(source)
        received = _utc(row.get("received"))
        if received is None or received > cutoff:
            return _error("BLOCKED", "received", "at or before as_of", row.get("received"), key)
        for field in ("previous_bps", "weight_bps", "delta_bps"):
            if type(row.get(field)) is not int:
                return _error("BLOCKED", field, "integer", None, key)
        old, new = row["previous_bps"], row["weight_bps"]
        if min(old, new) < 0 or max(old, new) > 10000:
            return _error("BLOCKED", "rows", "weights in 0..10000", [old, new], key)
        if row["delta_bps"] != new - old:
            return _error("BLOCKED", "delta_bps", new - old, row["delta_bps"], key)
        change = _change(old, new)
        if row.get("change") != change:
            return _error("BLOCKED", "change", change, row.get("change"), key)
        previous += old
        total += new
        increases += max(0, new - old)

    # At equal totals, positive deltas give one-way turnover independently of
    # the half-absolute-difference formula. No rounding is necessary.
    if previous != 10000 or total != 10000:
        field = "previous_bps" if previous != 10000 else "weight_bps"
        return _error("BLOCKED", field, 10000, previous if previous != 10000 else total)
    if "previous_total_bps" in snapshot:
        declared = snapshot["previous_total_bps"]
        if type(declared) is not int or declared != previous:
            return _error("BLOCKED", "previous_total_bps", previous, declared)
    for field in ("previous_bps", "weight_bps"):
        count = sum(row[field] > 0 for row in rows)
        if count != 6:
            return _error("BLOCKED", field, "6 positive weights", count)
    for field, expected in (("total_bps", total), ("turnover_bps", increases)):
        if type(snapshot.get(field)) is not int or snapshot[field] != expected:
            return _error("BLOCKED", field, expected, snapshot.get(field))
    return None


def _shape(value, schema, path, errors, key=""):
    """Reject extra fields without echoing untrusted payloads in diagnostics."""
    if type(value) is not dict:
        errors.append(_error("SCHEMA", path, "object", type(value).__name__, key))
        return False
    extra = len(value.keys() - schema.keys())
    if extra:
        errors.append(_error("SCHEMA", path, "no extra fields", extra, key))
    for field, kind in schema.items():
        if type(value.get(field)) is not kind:  # bool is an int subclass
            actual = type(value[field]).__name__ if field in value else "missing"
            errors.append(_error("SCHEMA", field, kind.__name__, actual, key))
    return True


def verify(snapshot, draft):
    """Return a JSON-compatible result. Claims may appear in any order."""
    problem = _snapshot_problem(snapshot)
    if problem:
        return {"ok": False, "errors": [problem]}

    errors = []
    if not _shape(draft, _DRAFT, "draft", errors):
        return {"ok": False, "errors": errors}
    for field, kind in _HEADER.items():
        if type(draft.get(field)) is kind and draft[field] != snapshot[field]:
            errors.append(_error("MISMATCH", field, snapshot[field], draft[field]))
    if type(draft.get("claims")) is not list:
        return {"ok": False, "errors": errors}

    rows = {row["id"]: row for row in snapshot["rows"]}
    seen = set()
    for index, claim in enumerate(draft["claims"]):
        key = claim.get("id") if type(claim) is dict else None
        valid_key = type(key) is str and bool(key.strip())
        _shape(claim, _CLAIM, f"claims[{index}]", errors, key if valid_key else "")
        if not valid_key:
            if type(key) is str:
                errors.append(_error("SCHEMA", "id", "nonempty string", key))
            continue
        if key in seen:
            errors.append(_error("DUPLICATE", "id", "unique", key, key))
        seen.add(key)
        if key not in rows:
            errors.append(_error("UNKNOWN", "id", "snapshot id", key, key))
            continue
        for field in ("source", "weight_bps"):
            if type(claim.get(field)) is _CLAIM[field] and claim[field] != rows[key][field]:
                errors.append(_error("MISMATCH", field, rows[key][field], claim[field], key))
    for key in rows:
        if key not in seen:
            errors.append(_error("MISSING", "id", key, None, key))
    return {"ok": not errors, "errors": errors}
