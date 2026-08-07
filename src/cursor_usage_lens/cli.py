from __future__ import annotations

import argparse
from dataclasses import asdict
import json
import os
from pathlib import Path
import sys
import webbrowser

from .collector import CursorCollector
from .correlation import correlate_usage
from .cursor_api import CursorApiError, fetch_all, probe
from .dashboard import render_dashboard
from .env import load_dotenv
from .hooks_setup import HooksSetupError, hooks_status, install_hooks, uninstall_hooks
from .paths import CursorPaths
from .reporting import build_project_report
from .storage import ingest
from .usage_csv import read_usage_csv
from .update_workflow import UpdateError, configured_path, latest_usage_csv


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="cursor-usage-lens")
    parser.add_argument(
        "--cursor-home",
        type=Path,
        help="Cursor Application Support directory",
    )
    parser.add_argument(
        "--dot-cursor",
        type=Path,
        help="~/.cursor directory",
    )
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("doctor", help="report available Cursor data sources")
    scan = subcommands.add_parser("scan", help="build the local identity chain")
    scan.add_argument("--pretty", action="store_true")
    usage = subcommands.add_parser("import-usage", help="normalize an official usage CSV")
    usage.add_argument("csv", type=Path)
    usage.add_argument("--pretty", action="store_true")
    correlate = subcommands.add_parser("correlate", help="correlate official usage with local requests")
    correlate.add_argument("csv", type=Path)
    correlate.add_argument("--pretty", action="store_true")
    report = subcommands.add_parser("report", help="aggregate confidently attributed usage by project")
    report.add_argument("csv", type=Path)
    report.add_argument("--pretty", action="store_true")
    ingest_parser = subcommands.add_parser("ingest", help="persist an idempotent local snapshot")
    ingest_parser.add_argument("csv", type=Path)
    ingest_parser.add_argument("--database", type=Path, default=Path("cursor-usage-lens.sqlite3"))
    dashboard = subcommands.add_parser("dashboard", help="generate a local HTML report")
    dashboard.add_argument("--database", type=Path, default=Path("cursor-usage-lens.sqlite3"))
    dashboard.add_argument("--output", type=Path, default=Path("cursor-usage-lens.html"))
    api_probe = subcommands.add_parser("api-probe", help="inspect Cursor usage API capabilities safely")
    api_probe.add_argument("--env-file", type=Path, default=Path(".env"))
    api_probe.add_argument("--start-ms", type=int)
    api_probe.add_argument("--end-ms", type=int)
    sync_api = subcommands.add_parser("sync-api", help="fetch and persist official usage from Cursor API")
    sync_api.add_argument("--env-file", type=Path, default=Path(".env"))
    sync_api.add_argument("--database", type=Path, default=Path("cursor-usage-lens.sqlite3"))
    sync_api.add_argument("--start-ms", type=int)
    sync_api.add_argument("--end-ms", type=int)
    update = subcommands.add_parser("update", help="ingest the newest CSV and refresh the dashboard")
    update.add_argument("--env-file", type=Path, default=Path(".env"))
    update.add_argument("--csv-dir", type=Path)
    update.add_argument("--database", type=Path)
    update.add_argument("--output", type=Path)
    update.add_argument("--no-open", action="store_true")
    hooks = subcommands.add_parser("hooks", help="manage the Cursor usage collection hooks")
    hook_commands = hooks.add_subparsers(dest="hooks_command", required=True)
    hook_commands.add_parser("status", help="inspect the current hook installation")
    hook_commands.add_parser("install", help="install or safely upgrade the hooks")
    hook_commands.add_parser("uninstall", help="remove only hooks managed by this project")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    defaults = CursorPaths.macos_default()
    paths = CursorPaths(
        application_support=args.cursor_home or defaults.application_support,
        dot_cursor=args.dot_cursor or defaults.dot_cursor,
    )
    collector = CursorCollector(paths)

    if args.command == "doctor":
        print(json.dumps(collector.doctor(), indent=2, ensure_ascii=False))
        return 0
    if args.command == "scan":
        indent = 2 if args.pretty else None
        print(json.dumps(collector.scan().to_dict(), indent=indent, ensure_ascii=False))
        return 0
    if args.command == "import-usage":
        indent = 2 if args.pretty else None
        events = read_usage_csv(args.csv)
        print(json.dumps([asdict(event) for event in events], indent=indent, ensure_ascii=False))
        return 0
    if args.command == "correlate":
        indent = 2 if args.pretty else None
        scan_result = collector.scan()
        events = read_usage_csv(args.csv)
        correlations = correlate_usage(events, scan_result.requests)
        payload = {
            "summary": {
                "usage_events": len(events),
                "matched": sum(item.decision == "matched" for item in correlations),
                "ambiguous": sum(item.decision == "ambiguous" for item in correlations),
                "unmatched": sum(item.decision == "unmatched" for item in correlations),
            },
            "usage_events": [asdict(event) for event in events],
            "correlations": [asdict(item) for item in correlations],
        }
        print(json.dumps(payload, indent=indent, ensure_ascii=False))
        return 0
    if args.command == "report":
        indent = 2 if args.pretty else None
        scan_result = collector.scan()
        events = read_usage_csv(args.csv)
        correlations = correlate_usage(events, scan_result.requests)
        print(
            json.dumps(
                build_project_report(events, correlations),
                indent=indent,
                ensure_ascii=False,
            )
        )
        return 0
    if args.command == "ingest":
        scan_result = collector.scan()
        events = read_usage_csv(args.csv)
        correlations = correlate_usage(events, scan_result.requests)
        print(json.dumps(ingest(args.database, scan_result, events, correlations), indent=2))
        return 0
    if args.command == "dashboard":
        render_dashboard(args.database, args.output)
        print(json.dumps({"dashboard": str(args.output.resolve())}, indent=2))
        return 0
    if args.command == "api-probe":
        load_dotenv(args.env_file)
        scan_result = collector.scan()
        local_ids = {item.conversation_id for item in scan_result.conversations}
        try:
            result = probe(local_ids, start_ms=args.start_ms, end_ms=args.end_ms)
        except CursorApiError as error:
            print(f"API diagnostic failed: {error}", file=sys.stderr)
            return 1
        print(json.dumps(result, indent=2))
        return 0
    if args.command == "sync-api":
        load_dotenv(args.env_file)
        scan_result = collector.scan()
        try:
            events = fetch_all(start_ms=args.start_ms, end_ms=args.end_ms)
        except CursorApiError as error:
            print(f"API synchronization failed: {error}", file=sys.stderr)
            return 1
        correlations = correlate_usage(events, scan_result.requests)
        print(json.dumps(ingest(args.database, scan_result, events, correlations), indent=2))
        return 0
    if args.command == "update":
        load_dotenv(args.env_file)
        csv_directory = args.csv_dir or configured_path("CURSOR_USAGE_CSV_DIR", "~/Downloads")
        output_directory = configured_path("CURSOR_USAGE_OUTPUT_DIR", "exports")
        database = (args.database or output_directory / "cursor-usage-lens.sqlite3").expanduser().resolve()
        output = (args.output or output_directory / "dashboard.html").expanduser().resolve()
        pattern = os.environ.get("CURSOR_USAGE_CSV_GLOB", "usage-events*.csv")
        try:
            csv_path = latest_usage_csv(csv_directory.expanduser().resolve(), pattern)
        except UpdateError as error:
            print(f"Update failed: {error}", file=sys.stderr)
            return 1
        scan_result = collector.scan()
        events = read_usage_csv(csv_path)
        correlations = correlate_usage(events, scan_result.requests)
        result = ingest(database, scan_result, events, correlations)
        render_dashboard(database, output)
        if not args.no_open:
            webbrowser.open(output.as_uri())
        print(json.dumps({"csv": str(csv_path), "database": str(database), "dashboard": str(output), **result}, indent=2))
        return 0
    if args.command == "hooks":
        try:
            if args.hooks_command == "status":
                result = hooks_status(paths.dot_cursor)
            elif args.hooks_command == "install":
                result = install_hooks(paths.dot_cursor)
            else:
                result = uninstall_hooks(paths.dot_cursor)
        except HooksSetupError as error:
            print(f"Hooks setup failed: {error}", file=sys.stderr)
            return 1
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
