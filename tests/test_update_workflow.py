import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from cursor_usage_lens.update_workflow import UpdateError, configured_path, latest_usage_csv


class UpdateWorkflowTests(unittest.TestCase):
    def test_selects_most_recent_matching_export(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            older = root / "usage-events-old.csv"
            newer = root / "usage-events-new.csv"
            ignored = root / "other.csv"
            for path in (older, newer, ignored):
                path.write_text("test", encoding="utf-8")
            os.utime(older, ns=(1, 1))
            os.utime(newer, ns=(2, 2))
            os.utime(ignored, ns=(3, 3))
            self.assertEqual(latest_usage_csv(root), newer)

    def test_reports_empty_directory(self) -> None:
        with TemporaryDirectory() as temporary:
            with self.assertRaises(UpdateError):
                latest_usage_csv(Path(temporary))

    def test_expands_configured_directory(self) -> None:
        with patch.dict(os.environ, {"CURSOR_USAGE_CSV_DIR": "~/Downloads"}):
            self.assertEqual(configured_path("CURSOR_USAGE_CSV_DIR", "/tmp"), Path.home() / "Downloads")
