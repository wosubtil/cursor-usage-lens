# Architecture

The project keeps observed facts separate from inferred attribution.

## Local identity chain

```text
hook generationId
        │ exact
        ▼
bubble requestId ── exact ──► conversation/composerId
                                  │ exact workspace mapping
                                  ▼
                              workspace
                                  │ filesystem/git discovery
                                  ▼
                              repository
```

AI code tracking supplies an independent request/conversation/file-path signal. When
several files are associated with one request, the current collector records the
dominant Git root and the supporting row count.

## Consumption attribution

Usage events are imported independently because official exports may not expose the
local request UUID. Correlation first uses an exact conversation identifier when one
is available, then scores compatible local requests using start-time distance, active
request windows, model compatibility, and known project identity. Each decision
preserves its signals, time delta, candidate count, score, confidence, and algorithm
version. Ambiguous events remain unattributed.

Only `matched` decisions with a project identity contribute to project totals.
`ambiguous` and `unmatched` consumption remains visible in separate audit buckets.

## Current boundaries

- Correlation is heuristic when no exact conversation identifier is available.
- Cursor's internal SQLite schemas are not public contracts and may change.
- API cost is unknown when the API omits `tokenUsage.totalCents`; the event kind is
  not treated as a monetary value.
- Pricing estimates represent API-equivalent value, not necessarily an extra charge.

## Local history

The `ingest` command maintains a tool-owned SQLite database. Official events use a
stable content hash as their primary key, so importing overlapping exports is safe.
Correlation decisions are keyed by event and algorithm version; the dashboard reads
only the active version, preventing double counting when the scoring model evolves.

The generated dashboard is a standalone HTML file with no remote scripts, fonts,
analytics, or network requests.

## Privacy and safety

- Cursor databases are opened in SQLite read-only/query-only mode.
- Prompt and response bodies are not exported.
- Zero or absent local token counts are treated as unknown.
- Raw scans should be considered private because paths and conversation titles may
  identify local work.
