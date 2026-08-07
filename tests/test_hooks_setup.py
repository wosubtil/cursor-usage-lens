import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from cursor_usage_lens.hooks_setup import (
    MANAGED_COMMAND,
    hooks_status,
    install_hooks,
    uninstall_hooks,
)


class HooksSetupTests(unittest.TestCase):
    def test_installs_and_preserves_existing_hooks(self) -> None:
        with TemporaryDirectory() as temporary:
            dot_cursor = Path(temporary) / ".cursor"
            dot_cursor.mkdir()
            config_path = dot_cursor / "hooks.json"
            config_path.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "hooks": {
                            "beforeSubmitPrompt": [
                                {"command": "node other-hook.mjs"},
                                {"command": 'node "$HOME/.cursor/hooks/usage-tracker.mjs"'},
                            ],
                            "afterAgentResponse": [
                                {"command": 'node "$HOME/.cursor/hooks/usage-tracker.mjs"'}
                            ],
                            "stop": [{"command": "node stop-hook.mjs"}],
                        },
                    }
                ),
                encoding="utf-8",
            )
            with patch("cursor_usage_lens.hooks_setup.shutil.which", return_value="/usr/bin/node"):
                first = install_hooks(dot_cursor)
                second = install_hooks(dot_cursor)

            installed = json.loads(config_path.read_text(encoding="utf-8"))
            self.assertTrue(first["config_changed"])
            self.assertEqual(first["migrated_legacy_events"], ["afterAgentResponse", "beforeSubmitPrompt"])
            self.assertIsNotNone(first["backup"])
            self.assertFalse(second["config_changed"])
            self.assertIsNone(second["backup"])
            self.assertEqual(installed["hooks"]["beforeSubmitPrompt"][0]["command"], "node other-hook.mjs")
            self.assertEqual(installed["hooks"]["beforeSubmitPrompt"][1]["command"], MANAGED_COMMAND)
            self.assertEqual(installed["hooks"]["stop"], [{"command": "node stop-hook.mjs"}])
            self.assertTrue((dot_cursor / "hooks" / "cursor-usage-lens-hook.mjs").exists())
            self.assertTrue(hooks_status(dot_cursor)["installed"])

    def test_uninstall_removes_only_managed_entries(self) -> None:
        with TemporaryDirectory() as temporary:
            dot_cursor = Path(temporary) / ".cursor"
            dot_cursor.mkdir()
            with patch("cursor_usage_lens.hooks_setup.shutil.which", return_value="/usr/bin/node"):
                install_hooks(dot_cursor)
            config_path = dot_cursor / "hooks.json"
            config = json.loads(config_path.read_text(encoding="utf-8"))
            config["hooks"]["beforeSubmitPrompt"].insert(0, {"command": "node keep-me.mjs"})
            config_path.write_text(json.dumps(config), encoding="utf-8")

            result = uninstall_hooks(dot_cursor)
            remaining = json.loads(config_path.read_text(encoding="utf-8"))
            self.assertTrue(result["script_removed"])
            self.assertEqual(remaining["hooks"]["beforeSubmitPrompt"], [{"command": "node keep-me.mjs"}])
            self.assertEqual(remaining["hooks"]["afterAgentResponse"], [])

    @unittest.skipUnless(shutil.which("node"), "Node.js is required")
    def test_bundled_hook_omits_prompt_and_response_content(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            usage = root / "usage"
            script = (
                Path(__file__).parents[1]
                / "src"
                / "cursor_usage_lens"
                / "assets"
                / "cursor-usage-lens-hook.mjs"
            )
            payload = {
                "hook_event_name": "beforeSubmitPrompt",
                "conversation_id": "conversation-1",
                "generation_id": "request-1",
                "model": "auto",
                "cursor_version": "3.15.6",
                "workspace_roots": [str(root)],
                "prompt": "must not be persisted",
                "text": "must not be persisted either",
                "user_email": "private@example.com",
            }
            environment = {**os.environ, "CURSOR_USAGE_LENS_USAGE_DIR": str(usage)}
            completed = subprocess.run(
                [shutil.which("node"), str(script)],
                input=json.dumps(payload),
                text=True,
                capture_output=True,
                env=environment,
                check=True,
            )
            event_text = (usage / "events.jsonl").read_text(encoding="utf-8")
            event = json.loads(event_text)
            self.assertEqual(json.loads(completed.stdout), {"continue": True})
            self.assertEqual(event["conversationId"], "conversation-1")
            self.assertEqual(event["generationId"], "request-1")
            self.assertNotIn("must not", event_text)
            self.assertNotIn("private@example.com", event_text)


if __name__ == "__main__":
    unittest.main()
