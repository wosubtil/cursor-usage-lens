from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from cursor_usage_lens.dashboard import render_dashboard
from cursor_usage_lens.models import Correlation, Project, Request, ScanResult, UsageEvent
from cursor_usage_lens.storage import ingest


class StorageTests(unittest.TestCase):
    def test_ingest_is_idempotent_and_dashboard_is_generated(self) -> None:
        scan = ScanResult(
            projects=[Project("/project", "/project", "project", True)],
            requests=[Request("request-1", project_id="/project")],
        )
        events = [
            UsageEvent(
                "event-1", "2026-08-06T12:00:00Z", "Included", "auto",
                False, 0, 10, 20, 5, 35, "Included"
            )
        ]
        correlations = [
            Correlation(
                "event-1", "request-1", "/project", 100, "high",
                "matched", 100, 1, ["start_delta_le_1s"]
            )
        ]
        with TemporaryDirectory() as temporary:
            database = Path(temporary) / "lens.sqlite3"
            output = Path(temporary) / "dashboard.html"
            first = ingest(database, scan, events, correlations)
            second = ingest(database, scan, events, correlations)
            self.assertEqual(first["usage_events_added"], 1)
            self.assertEqual(second["usage_events_added"], 0)
            with sqlite3.connect(database) as connection:
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM usage_events").fetchone()[0], 1)
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM correlations").fetchone()[0], 1)
            render_dashboard(database, output)
            rendered = output.read_text(encoding="utf-8")
            self.assertIn("Cursor Usage Lens", rendered)
            self.assertIn("project", rendered)
            self.assertIn("35", rendered)
            self.assertIn('id="month"', rendered)
            self.assertIn('id="project"', rendered)
            self.assertIn("Modelos consolidados", rendered)
            self.assertIn('data-model="auto"', rendered)
            self.assertIn("Legenda das decisões", rendered)
            self.assertIn("Somente estes eventos entram nos totais por projeto", rendered)
            self.assertIn("Custo equivalente", rendered)
            self.assertIn("Tokens de entrada", rendered)
            self.assertIn('data-cost="', rendered)
            self.assertIn("Uso acumulado por modelo", rendered)
            self.assertIn('id="usage-chart"', rendered)
            self.assertIn("renderChart(visible)", rendered)


if __name__ == "__main__":
    unittest.main()
