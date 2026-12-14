# Optional local extraction

The model turns a written update into claims that the replay engine can check. The replay log remains the source of truth. A plausible draft can be wrong even when every field is perfectly formatted.

## Two inputs

- `generate_from_note(note, model, port=11434)` takes up to 4,000 characters of analyst text. It sends the note as a single JSON field. The model receives no answer key. It should copy each constituent and source code, include deletions at zero weight and convert percentages to integer basis points. For example, 12.50% becomes 1250. The caller must check the reference snapshot has passed before invoking this function.
- `generate(snapshot, model, port=11434)` accepts a `PASS` snapshot for a controlled copy test. It sends the three header values and the ID, source and weight for each row. This mode can test the connection and output contract. It cannot measure independent note extraction accuracy.

Both functions return a Python dictionary. A valid one-row example looks like this.

```json
{
  "as_of": "2026-12-14T09:00:00Z",
  "total_bps": 10000,
  "turnover_bps": 0,
  "claims": [
    {"id": "H01", "source": "R001", "weight_bps": 10000}
  ]
}
```

The adapter checks the UTC timestamp format, exact keys, unique IDs, ASCII alphanumeric codes up to 24 characters, integer values from 0 through 10000 and 1–32 claims. Snapshot mode also checks the number of claims. Both modes require the application to compare the timestamp, complete set of IDs, sources, weights, total and turnover with the selected reference snapshot. A useful negative test is a correctly formatted draft citing R003 for H03 at 09:00 UTC. The later R008 observation supersedes it.

## Runtime and limits

The operator supplies the model name and local port. Importing the module makes no request. Each explicit invocation makes one non-streaming POST to `http://127.0.0.1:<port>/v1/chat/completions`. The adapter uses Python's standard library, ignores proxy settings, follows no redirects, and sends no credentials or tool definitions. Use a trusted offline model service and synthetic notes. The service itself controls any logging or forwarding it performs.

The server must support OpenAI-compatible JSON object mode and return one assistant message with `finish_reason` set to `stop`. A model that inserts explanations or reasoning tags in its content will fail validation. The request asks for temperature zero and up to 2,048 output tokens. The socket timeout is 150 seconds per blocking operation. The response limit is 64 KiB. Invalid inputs, transport failures and malformed replies raise `ValueError`. No fallback draft is generated.

The unit tests replace the HTTP connection with a mock. They exercise request boundaries, error handling and output validation. A successful test run alone establishes neither live inference nor extraction accuracy.
