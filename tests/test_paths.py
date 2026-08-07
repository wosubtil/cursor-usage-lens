from pathlib import Path
import unittest

from cursor_usage_lens.paths import decode_file_uri


class PathTests(unittest.TestCase):
    def test_decodes_file_uri(self) -> None:
        self.assertEqual(
            decode_file_uri("file:///Users/example/My%20Project"),
            Path("/Users/example/My Project"),
        )

    def test_rejects_non_file_uri(self) -> None:
        self.assertIsNone(decode_file_uri("https://example.com"))


if __name__ == "__main__":
    unittest.main()
