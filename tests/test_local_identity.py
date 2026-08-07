import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from cursor_usage_lens.collector import CursorCollector
from cursor_usage_lens.paths import CursorPaths


class LocalIdentityTests(unittest.TestCase):
    def test_links_request_to_repository_without_inventing_tokens(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            cursor_home = root / "Cursor"
            dot_cursor = root / ".cursor"
            global_storage = cursor_home / "User" / "globalStorage"
            workspace_storage = cursor_home / "User" / "workspaceStorage" / "workspace-1"
            usage = dot_cursor / "usage"
            tracking = dot_cursor / "ai-tracking"
            project = root / "project"

            for directory in (global_storage, workspace_storage, usage, tracking, project / ".git"):
                directory.mkdir(parents=True)

            (workspace_storage / "workspace.json").write_text(
                json.dumps({"folder": project.as_uri()}), encoding="utf-8"
            )
            (usage / "events.jsonl").write_text(
                "\n".join(
                    [
                        json.dumps(
                            {
                                "timestamp": "2026-08-06T11:57:52.378Z",
                                "event": "beforeSubmitPrompt",
                                "conversationId": "conversation-1",
                                "generationId": "request-1",
                                "model": "default",
                                "repositoryRoot": str(project),
                            }
                        ),
                        json.dumps(
                            {
                                "timestamp": "2026-08-06T11:59:50.938Z",
                                "event": "afterAgentResponse",
                                "conversationId": "conversation-1",
                                "generationId": "request-1",
                            }
                        ),
                    ]
                ),
                encoding="utf-8",
            )

            with sqlite3.connect(global_storage / "state.vscdb") as connection:
                connection.execute(
                    "CREATE TABLE composerHeaders (composerId TEXT, workspaceId TEXT, value TEXT)"
                )
                connection.execute(
                    "INSERT INTO composerHeaders VALUES (?, ?, ?)",
                    ("conversation-1", "workspace-1", json.dumps({"name": "Test"})),
                )
                connection.execute("CREATE TABLE cursorDiskKV (key TEXT, value TEXT)")
                connection.execute(
                    "INSERT INTO cursorDiskKV VALUES (?, ?)",
                    (
                        "bubbleId:conversation-1:bubble-1",
                        json.dumps(
                            {
                                "requestId": "request-1",
                                "createdAt": "2026-08-06T11:57:50.057Z",
                                "tokenCount": {"inputTokens": 0, "outputTokens": 0},
                            }
                        ),
                    ),
                )

            source_file = project / "source.py"
            source_file.write_text("pass\n", encoding="utf-8")
            with sqlite3.connect(tracking / "ai-code-tracking.db") as connection:
                connection.execute(
                    """
                    CREATE TABLE ai_code_hashes (
                        requestId TEXT, conversationId TEXT, fileName TEXT,
                        model TEXT, timestamp TEXT
                    )
                    """
                )
                connection.executemany(
                    "INSERT INTO ai_code_hashes VALUES (?, ?, ?, ?, ?)",
                    [
                        ("request-1", "conversation-1", str(source_file), "real-model", "1"),
                        ("request-1", "conversation-1", str(source_file), "real-model", "2"),
                    ],
                )

            collector = CursorCollector(CursorPaths(cursor_home, dot_cursor))
            result = collector.scan()
            request = next(item for item in result.requests if item.request_id == "request-1")

            self.assertEqual(request.conversation_id, "conversation-1")
            self.assertEqual(request.project_id, str(project.resolve()))
            self.assertEqual(request.status, "completed")
            self.assertIsNone(request.local_input_tokens)
            self.assertIsNone(request.local_output_tokens)
            tracking_evidence = [
                item for item in request.evidence if item.source == "ai_code_hashes"
            ]
            self.assertEqual(len(tracking_evidence), 2)
            self.assertIn("2 row(s)", tracking_evidence[0].detail)

            doctor = collector.doctor()
            self.assertTrue(doctor["capabilities"]["composer_headers"])
            self.assertTrue(doctor["capabilities"]["cursor_disk_kv"])
            self.assertTrue(doctor["capabilities"]["ai_code_hashes"])
            self.assertTrue(doctor["capabilities"]["hook_events"])


if __name__ == "__main__":
    unittest.main()
