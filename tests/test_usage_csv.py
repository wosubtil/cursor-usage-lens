from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cursor_usage_lens.usage_csv import UsageCsvError, read_usage_csv


HEADER = "Date,Cloud Agent ID,Automation ID,Kind,Model,Max Mode,Input (w/ Cache Write),Input (w/o Cache Write),Cache Read,Output Tokens,Total Tokens,Cost\n"


class UsageCsvTests(unittest.TestCase):
    def test_normalizes_and_deduplicates_rows(self) -> None:
        row = "2026-08-06T11:57:52.978Z,,,Included,auto,No,0,100,20,5,125,Included\n"
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "usage.csv"
            path.write_text(HEADER + row + row, encoding="utf-8")
            events = read_usage_csv(path)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].total_tokens, 125)
        self.assertEqual(events[0].official_cost, "Included")
        self.assertFalse(events[0].max_mode)

    def test_rejects_unknown_schema(self) -> None:
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "usage.csv"
            path.write_text("Date,Model\nnow,auto\n", encoding="utf-8")
            with self.assertRaises(UsageCsvError):
                read_usage_csv(path)
