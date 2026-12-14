# Harbour Trace

**Two reports add up to 100%. Only one is fit to release.**

Harbour Trace is a bilingual review tool for analysts checking an index rebalance. It reconstructs the weights available at a chosen time, extracts claims from an English handoff note and links each number to the revision that supports it. A stale source can block an export even when the arithmetic looks right.

**[Try the demo in English](https://syt1126.github.io/harbour-trace/?lang=en)** · **[繁體中文示範](https://syt1126.github.io/harbour-trace/?lang=zh)** · [中文產品介紹](PRODUCT.zh-Hant.md) · [Download the offline page](https://raw.githubusercontent.com/syt1126/harbour-trace/main/docs/index.html)

![Harbour Trace comparing prior and proposed weights with the selected revision history for Lumen Foods](assets/review.png)

## Try it in 90 seconds

1. Start at **08:00 UTC**. The proposed weights total **102.50%**. Review is on hold and turnover is withheld.
2. Load the next two revisions. Tideway Power drops from 21% to 19%, then Lumen Foods drops from 13% to 12.5%. At **09:00**, the total reaches 100%. Open the revision log to see which records have been superseded.
3. Choose **Verify AI handoff**. The deliberately faulty note also totals 100%. It understates Cedar Transit by 2 percentage points and overstates Tideway Power by the same amount. It also cites the old revision R003. The reviewer identifies all three mismatches.
4. Load the clean Qwen result, export a report, then open **Edit JSON**. Replace `R008` with `R003`. The totals stay the same. The export controls lock again.

![A draft that totals 100 percent with two incorrect weights and one outdated source highlighted](assets/audit.png)

## Why the order of operations matters

A corrected number can be right at 09:00 and still be the wrong answer to “What did we know at 08:00?” The SQLite query filters records by receipt time **before** ranking revisions per constituent. Both a correction and the value it replaced remain available for review.

| Time on 14 Dec 2026 (UTC) | Evidence available | Total | Decision |
| --- | --- | ---: | --- |
| 08:00 | Seven initial records | 102.50% | Hold |
| 08:30 | R008 supersedes R003 for H03 | 100.50% | Hold |
| 09:00 | R009 supersedes R005 for H05 | 100.00% | Eligible for claim checks |

The six active names and the removed name all require evidence. A missing record cannot silently become a zero. The application stores integer basis points, so the total must equal exactly 10,000. The final one-way turnover in this scenario is 12.50%, computed as half the sum of absolute weight changes.

## What runs where

| Component | Responsibility |
| --- | --- |
| [Python and SQLite](trace_index.py) | Validate the input, quarantine malformed rows, deduplicate revisions and reconstruct each snapshot. |
| [Optional local model](draft_model.py) | Extract a constrained JSON draft from the note, without receiving the reference weights. |
| [Independent verifier](verify.py) | Recheck the snapshot, match every claim and source, and flag unknown, missing or duplicate constituents. |
| [Browser interface](app.js) | Switch between English and Traditional Chinese, inspect history, edit the draft and export verified TXT or JSON. |
| [Local HTTP service](serve.py) | Rebuild evidence from the CSVs and verify the draft again at export. |

The public demo contains precomputed snapshots and recorded local model output. It performs the comparisons in your browser. Live inference requires a separately running local model. The supplied [recording](recording.json) captures a Qwen3.5-4B Q4_K_M CPU run against [the clean note](analyst-note.txt). A [second recorded run](recording-stale.json) uses a note containing two offsetting errors and a stale source. The model extracted what each note said. The independent verifier caught the three mismatches in the second run. Two controlled examples cannot establish general accuracy.

## Run locally

Open [docs/index.html](docs/index.html) in a browser for an offline demo. For the Python service, use Python 3.11 with SQLite. There are no third-party Python dependencies.

```bash
python -B -m unittest discover -v
python -B serve.py --open
```

With a trusted local chat server running in JSON mode, replace the model alias and port as needed. Only press **Extract with local model** when you want to send a synthetic note to that loopback service.

```bash
python -B serve.py --model qwen35 --model-port 11434 --open
```

Rebuild the static page or query a specific historical cutoff.

```bash
python -B serve.py --export docs/index.html
python -B trace_index.py --cutoff 2026-12-14T08:30:00Z
```

See [replay design](PIPELINE.md), [model contract](MODEL.md) and [API examples](API.md) for implementation details.

## Scope

HARBOUR 6 is a fictional six-name index with one effective date. The input deliberately includes a duplicate and a malformed row. All names and figures are synthetic. This AI-assisted prototype has no market feed, order routing, live publication, or multi-user approval system. Its checks establish consistency with the supplied records. They cannot establish whether the original records are true. Use only synthetic data for demonstrations.

