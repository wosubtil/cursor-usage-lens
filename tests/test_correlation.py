import unittest

from cursor_usage_lens.correlation import ALGORITHM_VERSION, correlate_usage
from cursor_usage_lens.models import Correlation, Request, UsageEvent


def usage(timestamp: str) -> UsageEvent:
    return UsageEvent("event-1", timestamp, "Included", "auto", False, 0, 10, 20, 5, 35, "Included")


class CorrelationTests(unittest.TestCase):
    def test_model_default_uses_current_algorithm_version(self) -> None:
        correlation = Correlation(
            usage_event_id="event-1", request_id=None, project_id=None,
            score=None, confidence="none", decision="unmatched",
            time_delta_ms=None, candidate_count=0,
        )
        self.assertEqual(correlation.algorithm_version, ALGORITHM_VERSION)

    def test_matches_unique_nearby_request(self) -> None:
        request = Request(
            request_id="request-1",
            project_id="/project-a",
            started_at_bubble="2026-08-06T11:57:50.057Z",
            started_at_hook="2026-08-06T11:57:52.378Z",
            finished_at_hook="2026-08-06T11:59:50.938Z",
            model_selected="default",
        )
        result = correlate_usage([usage("2026-08-06T11:57:52.978Z")], [request])[0]
        self.assertEqual(result.decision, "matched")
        self.assertEqual(result.request_id, "request-1")
        self.assertEqual(result.project_id, "/project-a")

    def test_refuses_equivalent_overlapping_candidates(self) -> None:
        requests = [
            Request(
                request_id=f"request-{number}",
                project_id=f"/project-{number}",
                started_at_hook="2026-08-06T11:57:52.000Z",
                finished_at_hook="2026-08-06T11:58:30.000Z",
                model_selected="default",
            )
            for number in (1, 2)
        ]
        result = correlate_usage([usage("2026-08-06T11:57:52.500Z")], requests)[0]
        self.assertEqual(result.decision, "ambiguous")
        self.assertIsNone(result.request_id)
        self.assertEqual(result.candidate_count, 2)

    def test_leaves_distant_event_unmatched(self) -> None:
        request = Request(request_id="request-1", started_at_hook="2026-08-06T11:00:00Z")
        result = correlate_usage([usage("2026-08-06T12:00:00Z")], [request])[0]
        self.assertEqual(result.decision, "unmatched")

    def test_exact_conversation_attributes_project_when_request_is_ambiguous(self) -> None:
        official = usage("2026-08-06T11:57:52.500Z")
        official.conversation_id = "conversation-1"
        requests = [
            Request(
                request_id=f"request-{number}", conversation_id="conversation-1",
                project_id="/same-project", started_at_hook="2026-08-06T11:57:52.000Z",
                finished_at_hook="2026-08-06T11:58:30.000Z", model_selected="default",
            )
            for number in (1, 2)
        ]
        result = correlate_usage([official], requests)[0]
        self.assertEqual(result.decision, "matched")
        self.assertEqual(result.confidence, "high")
        self.assertEqual(result.project_id, "/same-project")
        self.assertIsNone(result.request_id)
        self.assertIn("conversation_id_exact", result.signals)
