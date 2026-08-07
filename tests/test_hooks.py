from pathlib import Path
from tempfile import TemporaryDirectory
import shutil
import unittest

from cursor_usage_lens.collector import CursorCollector
from cursor_usage_lens.paths import CursorPaths


FIXTURES = Path(__file__).parent / "fixtures"


class HookCollectorTests(unittest.TestCase):
    def test_preserves_missing_tokens_as_unknown(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            dot_cursor = root / ".cursor"
            usage = dot_cursor / "usage"
            usage.mkdir(parents=True)
            shutil.copy(FIXTURES / "hooks" / "events.jsonl", usage / "events.jsonl")
            collector = CursorCollector(
                CursorPaths(
                    application_support=root / "Application Support" / "Cursor",
                    dot_cursor=dot_cursor,
                )
            )

            result = collector.scan()
            by_id = {request.request_id: request for request in result.requests}

            self.assertEqual(by_id["request-1"].status, "completed")
            self.assertEqual(by_id["request-1"].conversation_id, "conversation-1")
            self.assertIsNone(by_id["request-1"].local_input_tokens)
            self.assertIsNone(by_id["request-1"].local_output_tokens)
            self.assertEqual(by_id["request-2"].status, "active")


if __name__ == "__main__":
    unittest.main()
