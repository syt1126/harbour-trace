# Local API

Run `python -B serve.py --port 8765` and use the URL printed by the process. The service binds only to 127.0.0.1. It recomputes each requested snapshot from the CSVs. Restart it after changing the demo files so the embedded client and the API use the same data.

## Reproduce the two recorded decisions

Run this Python example in the repository directory with the service running. It reads two saved model outputs and submits them to the independent verifier. No model is needed for replay.

```python
from http.client import HTTPConnection
from pathlib import Path
import json

for filename in ("recording.json", "recording-stale.json"):
    draft = json.loads(Path(filename).read_text(encoding="utf-8"))["draft"]
    payload = {"as_of": "2026-12-14T09:00:00Z", "draft": draft}
    conn = HTTPConnection("127.0.0.1", 8765, timeout=5)
    conn.request("POST", "/api/verify", json.dumps(payload),
                 {"Content-Type": "application/json"})
    result = json.loads(conn.getresponse().read())
    conn.close()
    print(filename, result["ok"], len(result["errors"]))
```

| Endpoint | Input | Result |
| --- | --- | --- |
| GET /api/snapshot | `?as_of=2026-12-14T08:30:00Z` | One snapshot, scoped audit and accepted revisions. R009 has yet to arrive. |
| POST /api/verify | `as_of` and a complete `draft` | A decision and field-level mismatches. The examples print True 0 and False 3. |
| POST /api/extract | `as_of` and a string `note` | A structured model draft and independent verification. Only available on a passing snapshot with a configured local model. |

Send JSON with unique keys and integer basis points. An HTTP 200 indicates that processing completed. Check `ok` for verification and `verification.ok` for extraction before using the results. Unsupported content types return 415, malformed requests return 400 and disabled extraction returns 409.

The local service is intended for a single operator on a trusted computer. It has no user accounts, signed evidence, durable approvals or production release endpoint. Use synthetic material. The offline and hosted editions have no HTTP API and contain the full demonstration history.
