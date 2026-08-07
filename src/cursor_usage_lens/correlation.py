from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from .models import CORRELATION_ALGORITHM_VERSION, Correlation, Request, UsageEvent


ALGORITHM_VERSION = CORRELATION_ALGORITHM_VERSION


def _timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _models_compatible(selected: str | None, resolved: str) -> tuple[int, str]:
    selected_normalized = (selected or "").lower()
    resolved_normalized = resolved.lower()
    if selected_normalized == resolved_normalized and selected_normalized:
        return 20, "model_exact"
    if selected_normalized in {"", "default", "auto"} or resolved_normalized == "auto":
        return 10, "model_auto_compatible"
    return -25, "model_conflict"


@dataclass(slots=True)
class _Candidate:
    request: Request
    score: int
    delta_ms: int
    signals: list[str]


def _candidate(event: UsageEvent, request: Request) -> _Candidate | None:
    if event.conversation_id and request.conversation_id != event.conversation_id:
        return None
    event_time = _timestamp(event.timestamp)
    starts = [
        value
        for value in (
            _timestamp(request.started_at_bubble),
            _timestamp(request.started_at_hook),
        )
        if value is not None
    ]
    hook_start = _timestamp(request.started_at_hook)
    finish = _timestamp(request.finished_at_hook)
    if not event_time or not starts:
        return None

    delta_ms = min(round(abs((event_time - start).total_seconds()) * 1000) for start in starts)
    inside_window = bool(hook_start and finish and hook_start <= event_time <= finish)
    if delta_ms > 30_000 and not inside_window:
        return None

    score = 0
    signals: list[str] = []
    if event.conversation_id:
        score += 100
        signals.append("conversation_id_exact")
    if delta_ms <= 1_000:
        score += 60
        signals.append("start_delta_le_1s")
    elif delta_ms <= 3_000:
        score += 50
        signals.append("start_delta_le_3s")
    elif delta_ms <= 10_000:
        score += 35
        signals.append("start_delta_le_10s")
    else:
        score += 20
        signals.append("start_delta_le_30s")
    if inside_window:
        score += 35
        signals.append("inside_active_window")
    model_score, model_signal = _models_compatible(request.model_selected, event.model_resolved)
    score += model_score
    signals.append(model_signal)
    if request.project_id:
        score += 5
        signals.append("project_known")
    return _Candidate(request, score, delta_ms, signals)


def correlate_usage(
    events: list[UsageEvent], requests: list[Request]
) -> list[Correlation]:
    correlations: list[Correlation] = []
    for event in events:
        candidates = [candidate for request in requests if (candidate := _candidate(event, request))]
        candidates.sort(key=lambda item: (-item.score, item.delta_ms, item.request.request_id))
        if not candidates:
            correlations.append(
                Correlation(
                    usage_event_id=event.usage_event_id,
                    request_id=None,
                    project_id=None,
                    score=None,
                    confidence="none",
                    decision="unmatched",
                    time_delta_ms=None,
                    candidate_count=0,
                    signals=[],
                    algorithm_version=ALGORITHM_VERSION,
                )
            )
            continue

        best = candidates[0]
        margin = best.score - candidates[1].score if len(candidates) > 1 else best.score
        project_ids = {item.request.project_id for item in candidates if item.request.project_id}
        exact_project = bool(event.conversation_id and len(project_ids) == 1)
        decisive = best.score >= 70 and (len(candidates) == 1 or margin >= 20 or exact_project)
        if decisive:
            confidence = "high" if best.score >= 90 and (margin >= 20 or exact_project) else "medium"
            decision = "matched"
            request_id = best.request.request_id if len(candidates) == 1 or margin >= 20 else None
            project_id = best.request.project_id
        else:
            confidence = "ambiguous"
            decision = "ambiguous"
            request_id = None
            project_id = None
        signals = [*best.signals, f"runner_up_margin={margin}"]
        if decisive and exact_project and request_id is None:
            signals.append("request_ambiguous_project_exact")
        correlations.append(
            Correlation(
                usage_event_id=event.usage_event_id,
                request_id=request_id,
                project_id=project_id,
                score=best.score,
                confidence=confidence,
                decision=decision,
                time_delta_ms=best.delta_ms,
                candidate_count=len(candidates),
                signals=signals,
                algorithm_version=ALGORITHM_VERSION,
            )
        )
    return correlations
