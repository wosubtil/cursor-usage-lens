from __future__ import annotations

from collections import defaultdict
from typing import Any

from .models import Correlation, UsageEvent


TOKEN_FIELDS = (
    "input_cache_write",
    "input_no_cache_write",
    "cache_read",
    "output_tokens",
    "total_tokens",
)


def build_project_report(
    events: list[UsageEvent], correlations: list[Correlation]
) -> dict[str, Any]:
    events_by_id = {event.usage_event_id: event for event in events}
    projects: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "usage_events": 0,
            "requests": set(),
            "confidence": {"high": 0, "medium": 0},
            "tokens": {field: 0 for field in TOKEN_FIELDS},
            "cost_labels": defaultdict(int),
        }
    )
    unattributed = {
        "ambiguous_events": 0,
        "unmatched_events": 0,
        "tokens": {field: 0 for field in TOKEN_FIELDS},
    }

    for correlation in correlations:
        event = events_by_id[correlation.usage_event_id]
        if correlation.decision == "matched" and correlation.project_id:
            bucket = projects[correlation.project_id]
            bucket["usage_events"] += 1
            if correlation.request_id:
                bucket["requests"].add(correlation.request_id)
            bucket["confidence"][correlation.confidence] += 1
            for field in TOKEN_FIELDS:
                bucket["tokens"][field] += getattr(event, field)
            bucket["cost_labels"][event.official_cost or "Unknown"] += 1
        else:
            key = "ambiguous_events" if correlation.decision == "ambiguous" else "unmatched_events"
            unattributed[key] += 1
            for field in TOKEN_FIELDS:
                unattributed["tokens"][field] += getattr(event, field)

    normalized_projects = []
    for project_id, bucket in projects.items():
        normalized_projects.append(
            {
                "project_id": project_id,
                "usage_events": bucket["usage_events"],
                "requests": len(bucket["requests"]),
                "confidence": bucket["confidence"],
                "tokens": bucket["tokens"],
                "cost_labels": dict(bucket["cost_labels"]),
            }
        )
    normalized_projects.sort(key=lambda item: (-item["tokens"]["total_tokens"], item["project_id"]))
    return {
        "projects": normalized_projects,
        "unattributed": unattributed,
        "policy": "Only matched correlations are included in project totals.",
    }
