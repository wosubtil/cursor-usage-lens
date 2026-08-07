# cursor-usage-lens

Local-first tooling to relate Cursor IDE consumption to projects, workspaces, repositories, conversations, and requests.

The primary executable is `cursor-usage-lens`. A `cursor-usage` compatibility alias
also exists, but the longer name avoids collisions with older local scripts.

The repository also includes a dependency-free launcher that does not require an
editable installation:

```bash
./cursor-usage-lens doctor
./cursor-usage-lens api-probe
./cursor-usage-lens update
./cursor-usage-lens hooks status
```

The attribution pipeline follows this evidence chain:

```text
request/generation → conversation/composer → workspace → repository
```

Official usage is imported independently and then correlated with the local identity
chain. Exact conversation matches take precedence; time and model compatibility are
used as supporting signals. Ambiguous events remain unattributed.

The local identity chain is validated with synthetic fixtures and against a real
Cursor installation. See [docs/architecture.md](docs/architecture.md) for the
evidence model and attribution policy.

## Principles

- Cursor data is opened read-only.
- Prompts and assistant responses are not collected.
- Missing token fields are represented as unknown, never as zero consumption.
- Every attribution records its evidence source.
- Ambiguous attribution remains ambiguous.

## Development

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m cursor_usage_lens.cli doctor
PYTHONPATH=src python3 -m cursor_usage_lens.cli scan --pretty
PYTHONPATH=src python3 -m cursor_usage_lens.cli import-usage ~/Downloads/usage-events.csv --pretty
PYTHONPATH=src python3 -m cursor_usage_lens.cli correlate ~/Downloads/usage-events.csv --pretty
PYTHONPATH=src python3 -m cursor_usage_lens.cli report ~/Downloads/usage-events.csv --pretty
PYTHONPATH=src python3 -m cursor_usage_lens.cli ingest ~/Downloads/usage-events.csv
PYTHONPATH=src python3 -m cursor_usage_lens.cli dashboard
PYTHONPATH=src python3 -m cursor_usage_lens.cli api-probe
PYTHONPATH=src python3 -m cursor_usage_lens.cli sync-api --database exports/cursor-usage-lens.sqlite3
```

By default the CLI discovers the current macOS Cursor paths. Use `--cursor-home` and `--dot-cursor` for fixtures or alternate installations.

## Current commands

- `doctor`: reports available data sources and schema capabilities.
- `scan`: reads hooks, workspace mappings, composer headers, bubbles, and AI tracking to build the local identity chain.
- `import-usage`: validates, normalizes, and deduplicates an official usage CSV.
- `correlate`: scores official events against local requests, preserving matched,
  ambiguous, and unmatched outcomes separately.
- `report`: totals confidently attributed tokens by project and keeps all ambiguous
  or unmatched consumption in a separate bucket.
- `ingest`: saves an idempotent snapshot to a local SQLite database. Reimporting the
  same official events does not duplicate consumption.
- `dashboard`: creates a standalone HTML report with project totals and an event
  audit table. It makes no network requests.
- `api-probe`: safely reports the fields exposed by the Cursor Admin API without
  printing credentials, emails, or identifier values.
- `sync-api`: downloads all paginated official events and ingests them directly.
  Credentials are read from `CURSOR_ADMIN_API_KEY` or the ignored `.env` file.
- `update`: finds the newest official CSV in `CURSOR_USAGE_CSV_DIR`, imports it,
  regenerates the dashboard, and opens it. Use `--no-open` in headless workflows.
- `hooks status`: diagnoses Node.js, the tracker script, and both required lifecycle hooks.
- `hooks install`: installs or upgrades the bundled privacy-minimizing hook, backs up
  `hooks.json`, preserves unrelated hooks, and migrates the legacy tracker.
- `hooks uninstall`: removes only entries and files managed by this project while
  preserving all other Cursor hooks.

## Cursor hooks setup

```bash
./cursor-usage-lens hooks status
./cursor-usage-lens hooks install
```

Restart Cursor after an installation that reports `restart_cursor_required: true`.
The tracker records identifiers, timestamps, model, Cursor version, and workspace/
repository paths. It deliberately does not persist prompts, responses, attachments,
user email, or transcript content. Backups are stored under
`~/.cursor/backups/cursor-usage-lens/`.

## Cost estimates

The dashboard estimates API-equivalent cost using the official Cursor per-million
token catalog. Rates are versioned in `pricing.py`; unsupported models remain
unpriced instead of receiving a guessed value. An estimate represents usage value,
not necessarily an extra charge when the official event is included in a plan.

## Status

Early MVP. Collection, official usage import, correlation, persistence, and dashboard
generation are implemented and covered by automated tests. The SQLite schemas used
by Cursor are internal and may change without notice.
