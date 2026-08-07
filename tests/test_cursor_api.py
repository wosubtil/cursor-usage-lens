import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from cursor_usage_lens.cursor_api import _normalize, probe
from cursor_usage_lens.env import load_dotenv


class CursorApiTests(unittest.TestCase):
    def test_probe_reports_shape_without_values(self) -> None:
        payload = {
            "totalUsageEventsCount": 1,
            "pagination": {"hasNextPage": False},
            "usageEvents": [
                {
                    "timestamp": "1786000000000",
                    "model": "auto",
                    "userEmail": "private@example.com",
                    "conversation_id": "conversation-1",
                }
            ],
        }
        with patch("cursor_usage_lens.cursor_api.fetch_page", return_value=payload):
            result = probe({"conversation-1"})
        self.assertEqual(result["conversation_fields"], ["conversation_id"])
        self.assertEqual(result["local_conversation_matches"], 1)
        self.assertNotIn("private@example.com", str(result))
        self.assertNotIn("conversation-1", str(result))

    def test_normalizes_api_token_usage(self) -> None:
        event = _normalize(
            {
                "timestamp": "1786000000000",
                "kind": "Usage-based",
                "model": "model-a",
                "maxMode": True,
                "conversationId": "conversation-1",
                "tokenUsage": {
                    "inputTokens": 10,
                    "outputTokens": 20,
                    "cacheWriteTokens": 30,
                    "cacheReadTokens": 40,
                    "totalCents": 1.5,
                },
            }
        )
        self.assertEqual(event.total_tokens, 100)
        self.assertEqual(event.conversation_id, "conversation-1")
        self.assertEqual(event.official_cost, "1.5")

    def test_preserves_missing_api_cost_as_unknown(self) -> None:
        event = _normalize(
            {
                "timestamp": "1786000000000",
                "kind": "Included",
                "model": "model-a",
                "tokenUsage": {"inputTokens": 10},
            }
        )
        self.assertIsNone(event.official_cost)

    def test_dotenv_does_not_override_process_environment(self) -> None:
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / ".env"
            path.write_text("CURSOR_ADMIN_API_KEY=file-value\n", encoding="utf-8")
            with patch.dict(os.environ, {"CURSOR_ADMIN_API_KEY": "process-value"}, clear=False):
                load_dotenv(path)
                self.assertEqual(os.environ["CURSOR_ADMIN_API_KEY"], "process-value")
