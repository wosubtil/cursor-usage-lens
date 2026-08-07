from __future__ import annotations

import csv
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path

from .models import UsageEvent


REQUIRED_COLUMNS = {
    "Date",
    "Kind",
    "Model",
    "Max Mode",
    "Input (w/ Cache Write)",
    "Input (w/o Cache Write)",
    "Cache Read",
    "Output Tokens",
    "Total Tokens",
    "Cost",
}


class UsageCsvError(ValueError):
    pass


def _integer(row: dict[str, str], field: str, line_number: int) -> int:
    raw = (row.get(field) or "0").strip().replace(",", "")
    try:
        value = int(raw)
    except ValueError as error:
        raise UsageCsvError(f"line {line_number}: invalid integer in {field!r}") from error
    if value < 0:
        raise UsageCsvError(f"line {line_number}: negative token count in {field!r}")
    return value


def _event_id(normalized: dict[str, object]) -> str:
    encoded = json.dumps(normalized, sort_keys=True, separators=(",", ":")).encode()
    return sha256(encoded).hexdigest()


def read_usage_csv(path: Path) -> list[UsageEvent]:
    events: list[UsageEvent] = []
    seen: set[str] = set()
    with path.open(newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source)
        columns = set(reader.fieldnames or [])
        missing = REQUIRED_COLUMNS - columns
        if missing:
            raise UsageCsvError(f"missing columns: {', '.join(sorted(missing))}")
        for line_number, row in enumerate(reader, 2):
            normalized = {
                "timestamp": (row.get("Date") or "").strip(),
                "kind": (row.get("Kind") or "").strip(),
                "model_resolved": (row.get("Model") or "").strip(),
                "max_mode": (row.get("Max Mode") or "").strip().lower() in {"yes", "true", "1"},
                "input_cache_write": _integer(row, "Input (w/ Cache Write)", line_number),
                "input_no_cache_write": _integer(row, "Input (w/o Cache Write)", line_number),
                "cache_read": _integer(row, "Cache Read", line_number),
                "output_tokens": _integer(row, "Output Tokens", line_number),
                "total_tokens": _integer(row, "Total Tokens", line_number),
                "official_cost": (row.get("Cost") or "").strip() or None,
                "cloud_agent_id": (row.get("Cloud Agent ID") or "").strip() or None,
                "automation_id": (row.get("Automation ID") or "").strip() or None,
            }
            if not normalized["timestamp"]:
                raise UsageCsvError(f"line {line_number}: missing Date")
            event_id = _event_id(normalized)
            if event_id in seen:
                continue
            seen.add(event_id)
            events.append(UsageEvent(usage_event_id=event_id, **normalized))
    return events


def usage_event_dict(event: UsageEvent) -> dict[str, object]:
    return asdict(event)
