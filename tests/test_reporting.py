import unittest

from cursor_usage_lens.models import Correlation, UsageEvent
from cursor_usage_lens.reporting import build_project_report


def event(event_id: str, total: int) -> UsageEvent:
    return UsageEvent(event_id, "2026-08-06T12:00:00Z", "Included", "auto", False, 1, 2, 3, 4, total, "Included")


class ReportingTests(unittest.TestCase):
    def test_separates_attributed_and_ambiguous_totals(self) -> None:
        events = [event("event-1", 10), event("event-2", 20)]
        correlations = [
            Correlation("event-1", "request-1", "/project", 100, "high", "matched", 100, 1),
            Correlation("event-2", None, None, 100, "ambiguous", "ambiguous", 100, 2),
        ]
        report = build_project_report(events, correlations)
        self.assertEqual(report["projects"][0]["tokens"]["total_tokens"], 10)
        self.assertEqual(report["unattributed"]["tokens"]["total_tokens"], 20)
        self.assertEqual(report["unattributed"]["ambiguous_events"], 1)
