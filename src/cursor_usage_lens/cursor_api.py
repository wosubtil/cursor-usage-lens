from __future__ import annotations

import base64
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .models import UsageEvent


ENDPOINT = "https://api.cursor.com/teams/filtered-usage-events"
CONVERSATION_KEYS = (
    "conversation_id",
    "conversationId",
    "coversation_id",
    "composerId",
    "composer_id",
)


class CursorApiError(RuntimeError):
    pass


def _api_key() -> str:
    value = os.environ.get("CURSOR_ADMIN_API_KEY", "").strip()
    if not value:
        raise CursorApiError("CURSOR_ADMIN_API_KEY is not configured")
    if not value.startswith("key_"):
        raise CursorApiError(
            "CURSOR_ADMIN_API_KEY does not look like a Cursor Admin API key "
            "(the documented format starts with 'key_')"
        )
    return value


def _post(body: dict[str, Any]) -> dict[str, Any]:
    credential = base64.b64encode(f"{_api_key()}:".encode()).decode()
    request = Request(
        ENDPOINT,
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Basic {credential}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=30) as response:
            payload = json.load(response)
    except HTTPError as error:
        raise CursorApiError(f"Cursor API returned HTTP {error.code}") from error
    except URLError as error:
        raise CursorApiError(f"Could not reach Cursor API: {error.reason}") from error
    if not isinstance(payload, dict):
        raise CursorApiError("Cursor API returned an unexpected response")
    return payload


def fetch_page(
    *, start_ms: int | None = None, end_ms: int | None = None, page: int = 1, page_size: int = 100
) -> dict[str, Any]:
    body: dict[str, Any] = {"page": page, "pageSize": page_size}
    if start_ms is not None:
        body["startDate"] = start_ms
    if end_ms is not None:
        body["endDate"] = end_ms
    return _post(body)


def probe(
    local_conversation_ids: set[str], *, start_ms: int | None = None, end_ms: int | None = None
) -> dict[str, Any]:
    payload = fetch_page(start_ms=start_ms, end_ms=end_ms, page_size=100)
    events = payload.get("usageEvents") or []
    field_names = sorted({key for event in events if isinstance(event, dict) for key in event})
    conversation_keys = [key for key in CONVERSATION_KEYS if key in field_names]
    conversation_values = [
        str(event[key])
        for event in events
        if isinstance(event, dict)
        for key in conversation_keys
        if event.get(key)
    ]
    return {
        "reachable": True,
        "total_usage_events": payload.get("totalUsageEventsCount"),
        "events_on_page": len(events),
        "event_fields": field_names,
        "conversation_fields": conversation_keys,
        "events_with_conversation": len(conversation_values),
        "local_conversation_matches": sum(value in local_conversation_ids for value in conversation_values),
        "pagination": payload.get("pagination"),
        "privacy": "Values, emails, and API credentials are intentionally omitted.",
    }


def _millis_to_iso(value: Any) -> str:
    if isinstance(value, str) and value.isdigit():
        value = int(value)
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value / 1000, tz=timezone.utc).isoformat().replace("+00:00", "Z")
    return str(value)


def _conversation_id(event: dict[str, Any]) -> str | None:
    for key in CONVERSATION_KEYS:
        if event.get(key):
            return str(event[key])
    return None


def _normalize(event: dict[str, Any]) -> UsageEvent:
    token_usage = event.get("tokenUsage") if isinstance(event.get("tokenUsage"), dict) else {}
    normalized = {
        "timestamp": _millis_to_iso(event.get("timestamp")),
        "kind": str(event.get("kind") or "Unknown"),
        "model_resolved": str(event.get("model") or "unknown"),
        "max_mode": bool(event.get("maxMode")),
        "input_cache_write": int(token_usage.get("cacheWriteTokens") or 0),
        "input_no_cache_write": int(token_usage.get("inputTokens") or 0),
        "cache_read": int(token_usage.get("cacheReadTokens") or 0),
        "output_tokens": int(token_usage.get("outputTokens") or 0),
        "official_cost": (
            str(token_usage["totalCents"])
            if token_usage.get("totalCents") is not None
            else None
        ),
        "cloud_agent_id": str(event["cloudAgentId"]) if event.get("cloudAgentId") else None,
        "automation_id": str(event["automationId"]) if event.get("automationId") else None,
        "conversation_id": _conversation_id(event),
    }
    normalized["total_tokens"] = sum(
        int(normalized[key])
        for key in ("input_cache_write", "input_no_cache_write", "cache_read", "output_tokens")
    )
    identity = json.dumps(normalized, sort_keys=True, separators=(",", ":")).encode()
    return UsageEvent(usage_event_id=sha256(identity).hexdigest(), **normalized)


def fetch_all(*, start_ms: int | None = None, end_ms: int | None = None) -> list[UsageEvent]:
    events: dict[str, UsageEvent] = {}
    page = 1
    while True:
        payload = fetch_page(start_ms=start_ms, end_ms=end_ms, page=page, page_size=100)
        for raw in payload.get("usageEvents") or []:
            if isinstance(raw, dict):
                event = _normalize(raw)
                events[event.usage_event_id] = event
        pagination = payload.get("pagination") or {}
        if not pagination.get("hasNextPage"):
            break
        page += 1
    return sorted(events.values(), key=lambda event: event.timestamp)
