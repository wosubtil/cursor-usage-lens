from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


CORRELATION_ALGORITHM_VERSION = "v0.2"


@dataclass(slots=True)
class Evidence:
    source: str
    detail: str
    confidence: str = "observed"


@dataclass(slots=True)
class Project:
    project_id: str
    path: str
    display_name: str
    is_git_repository: bool
    evidence: list[Evidence] = field(default_factory=list)


@dataclass(slots=True)
class Workspace:
    workspace_id: str
    path: str | None
    project_id: str | None
    evidence: list[Evidence] = field(default_factory=list)


@dataclass(slots=True)
class Conversation:
    conversation_id: str
    workspace_id: str | None = None
    project_id: str | None = None
    title: str | None = None
    evidence: list[Evidence] = field(default_factory=list)


@dataclass(slots=True)
class Request:
    request_id: str
    conversation_id: str | None = None
    project_id: str | None = None
    started_at_hook: str | None = None
    finished_at_hook: str | None = None
    started_at_bubble: str | None = None
    model_selected: str | None = None
    repository_hint: str | None = None
    status: str = "observed"
    local_input_tokens: int | None = None
    local_output_tokens: int | None = None
    evidence: list[Evidence] = field(default_factory=list)


@dataclass(slots=True)
class UsageEvent:
    usage_event_id: str
    timestamp: str
    kind: str
    model_resolved: str
    max_mode: bool
    input_cache_write: int
    input_no_cache_write: int
    cache_read: int
    output_tokens: int
    total_tokens: int
    official_cost: str | None
    cloud_agent_id: str | None = None
    automation_id: str | None = None
    conversation_id: str | None = None


@dataclass(slots=True)
class Correlation:
    usage_event_id: str
    request_id: str | None
    project_id: str | None
    score: int | None
    confidence: str
    decision: str
    time_delta_ms: int | None
    candidate_count: int
    signals: list[str] = field(default_factory=list)
    algorithm_version: str = CORRELATION_ALGORITHM_VERSION


@dataclass(slots=True)
class ScanResult:
    projects: list[Project] = field(default_factory=list)
    workspaces: list[Workspace] = field(default_factory=list)
    conversations: list[Conversation] = field(default_factory=list)
    requests: list[Request] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    capabilities: dict[str, bool] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
