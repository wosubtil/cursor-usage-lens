from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any

from .models import Correlation, Request, ScanResult, UsageEvent


SCHEMA_VERSION = 1


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS metadata (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS projects (
            project_id TEXT PRIMARY KEY,
            path TEXT NOT NULL,
            display_name TEXT NOT NULL,
            is_git_repository INTEGER NOT NULL,
            evidence_json TEXT NOT NULL,
            last_seen_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS requests (
            request_id TEXT PRIMARY KEY,
            conversation_id TEXT,
            project_id TEXT,
            started_at_hook TEXT,
            finished_at_hook TEXT,
            started_at_bubble TEXT,
            model_selected TEXT,
            repository_hint TEXT,
            status TEXT NOT NULL,
            evidence_json TEXT NOT NULL,
            last_seen_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS usage_events (
            usage_event_id TEXT PRIMARY KEY,
            timestamp TEXT NOT NULL,
            kind TEXT NOT NULL,
            model_resolved TEXT NOT NULL,
            max_mode INTEGER NOT NULL,
            input_cache_write INTEGER NOT NULL,
            input_no_cache_write INTEGER NOT NULL,
            cache_read INTEGER NOT NULL,
            output_tokens INTEGER NOT NULL,
            total_tokens INTEGER NOT NULL,
            official_cost TEXT,
            cloud_agent_id TEXT,
            automation_id TEXT,
            conversation_id TEXT,
            first_imported_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS correlations (
            usage_event_id TEXT NOT NULL,
            algorithm_version TEXT NOT NULL,
            request_id TEXT,
            project_id TEXT,
            score INTEGER,
            confidence TEXT NOT NULL,
            decision TEXT NOT NULL,
            time_delta_ms INTEGER,
            candidate_count INTEGER NOT NULL,
            signals_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY (usage_event_id, algorithm_version),
            FOREIGN KEY (usage_event_id) REFERENCES usage_events(usage_event_id)
        );
        CREATE INDEX IF NOT EXISTS idx_usage_timestamp ON usage_events(timestamp);
        CREATE INDEX IF NOT EXISTS idx_correlation_project ON correlations(project_id);
        """
    )
    connection.execute(
        "INSERT OR REPLACE INTO metadata(key, value) VALUES ('schema_version', ?)",
        (str(SCHEMA_VERSION),),
    )
    usage_columns = {
        row["name"] for row in connection.execute("PRAGMA table_info(usage_events)")
    }
    if "conversation_id" not in usage_columns:
        connection.execute("ALTER TABLE usage_events ADD COLUMN conversation_id TEXT")
    return connection


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def ingest(
    database: Path,
    scan: ScanResult,
    events: list[UsageEvent],
    correlations: list[Correlation],
) -> dict[str, int]:
    now = datetime.now(timezone.utc).isoformat()
    with connect(database) as connection:
        active_algorithm = correlations[0].algorithm_version if correlations else "unknown"
        connection.execute(
            "INSERT OR REPLACE INTO metadata(key, value) VALUES ('active_algorithm', ?)",
            (active_algorithm,),
        )
        before_events = connection.execute("SELECT COUNT(*) FROM usage_events").fetchone()[0]
        for project in scan.projects:
            connection.execute(
                """
                INSERT INTO projects VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(project_id) DO UPDATE SET
                    path=excluded.path, display_name=excluded.display_name,
                    is_git_repository=excluded.is_git_repository,
                    evidence_json=excluded.evidence_json, last_seen_at=excluded.last_seen_at
                """,
                (
                    project.project_id,
                    project.path,
                    project.display_name,
                    project.is_git_repository,
                    _json([asdict(item) for item in project.evidence]),
                    now,
                ),
            )
        for request in scan.requests:
            connection.execute(
                """
                INSERT INTO requests VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(request_id) DO UPDATE SET
                    conversation_id=excluded.conversation_id,
                    project_id=excluded.project_id,
                    started_at_hook=excluded.started_at_hook,
                    finished_at_hook=excluded.finished_at_hook,
                    started_at_bubble=excluded.started_at_bubble,
                    model_selected=excluded.model_selected,
                    repository_hint=excluded.repository_hint,
                    status=excluded.status,
                    evidence_json=excluded.evidence_json,
                    last_seen_at=excluded.last_seen_at
                """,
                (
                    request.request_id,
                    request.conversation_id,
                    request.project_id,
                    request.started_at_hook,
                    request.finished_at_hook,
                    request.started_at_bubble,
                    request.model_selected,
                    request.repository_hint,
                    request.status,
                    _json([asdict(item) for item in request.evidence]),
                    now,
                ),
            )
        for event in events:
            connection.execute(
                """
                INSERT OR IGNORE INTO usage_events (
                    usage_event_id, timestamp, kind, model_resolved, max_mode,
                    input_cache_write, input_no_cache_write, cache_read,
                    output_tokens, total_tokens, official_cost, cloud_agent_id,
                    automation_id, conversation_id, first_imported_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event.usage_event_id,
                    event.timestamp,
                    event.kind,
                    event.model_resolved,
                    event.max_mode,
                    event.input_cache_write,
                    event.input_no_cache_write,
                    event.cache_read,
                    event.output_tokens,
                    event.total_tokens,
                    event.official_cost,
                    event.cloud_agent_id,
                    event.automation_id,
                    event.conversation_id,
                    now,
                ),
            )
        for correlation in correlations:
            connection.execute(
                """
                INSERT INTO correlations VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(usage_event_id, algorithm_version) DO UPDATE SET
                    request_id=excluded.request_id, project_id=excluded.project_id,
                    score=excluded.score, confidence=excluded.confidence,
                    decision=excluded.decision, time_delta_ms=excluded.time_delta_ms,
                    candidate_count=excluded.candidate_count,
                    signals_json=excluded.signals_json, created_at=excluded.created_at
                """,
                (
                    correlation.usage_event_id,
                    correlation.algorithm_version,
                    correlation.request_id,
                    correlation.project_id,
                    correlation.score,
                    correlation.confidence,
                    correlation.decision,
                    correlation.time_delta_ms,
                    correlation.candidate_count,
                    _json(correlation.signals),
                    now,
                ),
            )
        after_events = connection.execute("SELECT COUNT(*) FROM usage_events").fetchone()[0]
    return {
        "projects_seen": len(scan.projects),
        "requests_seen": len(scan.requests),
        "usage_events_seen": len(events),
        "usage_events_added": after_events - before_events,
        "correlations_written": len(correlations),
    }


def dashboard_data(database: Path) -> dict[str, Any]:
    with connect(database) as connection:
        projects = [
            dict(row)
            for row in connection.execute(
                """
                SELECT c.project_id, COALESCE(p.display_name, c.project_id) AS display_name,
                       COUNT(*) AS usage_events,
                       COUNT(DISTINCT c.request_id) AS requests,
                       SUM(u.total_tokens) AS total_tokens,
                       SUM(u.input_no_cache_write) AS input_tokens,
                       SUM(u.cache_read) AS cache_read,
                       SUM(u.output_tokens) AS output_tokens,
                       SUM(c.confidence = 'high') AS high_confidence,
                       SUM(c.confidence = 'medium') AS medium_confidence
                FROM correlations c
                JOIN usage_events u USING (usage_event_id)
                LEFT JOIN projects p ON p.project_id = c.project_id
                WHERE c.decision = 'matched' AND c.project_id IS NOT NULL
                  AND c.algorithm_version = (SELECT value FROM metadata WHERE key = 'active_algorithm')
                GROUP BY c.project_id
                ORDER BY total_tokens DESC
                """
            )
        ]
        decisions = {
            row["decision"]: {"events": row["events"], "tokens": row["tokens"]}
            for row in connection.execute(
                """
                SELECT c.decision, COUNT(*) AS events, SUM(u.total_tokens) AS tokens
                FROM correlations c JOIN usage_events u USING (usage_event_id)
                WHERE c.algorithm_version = (SELECT value FROM metadata WHERE key = 'active_algorithm')
                GROUP BY c.decision
                """
            )
        }
        details = [
            dict(row)
            for row in connection.execute(
                """
                SELECT u.timestamp, u.model_resolved, u.total_tokens, u.official_cost,
                       u.input_cache_write, u.input_no_cache_write,
                       u.cache_read, u.output_tokens,
                       c.decision, c.confidence, c.score, c.time_delta_ms,
                       c.candidate_count, c.request_id, c.project_id,
                       COALESCE(p.display_name, c.project_id) AS project_name,
                       c.signals_json
                FROM usage_events u JOIN correlations c USING (usage_event_id)
                LEFT JOIN projects p ON p.project_id = c.project_id
                WHERE c.algorithm_version = (SELECT value FROM metadata WHERE key = 'active_algorithm')
                ORDER BY u.timestamp DESC
                """
            )
        ]
    return {"projects": projects, "decisions": decisions, "details": details}
