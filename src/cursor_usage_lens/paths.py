from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlparse


@dataclass(frozen=True, slots=True)
class CursorPaths:
    application_support: Path
    dot_cursor: Path

    @classmethod
    def macos_default(cls, home: Path | None = None) -> "CursorPaths":
        base = home or Path.home()
        return cls(
            application_support=base / "Library" / "Application Support" / "Cursor",
            dot_cursor=base / ".cursor",
        )

    @property
    def global_state_db(self) -> Path:
        return self.application_support / "User" / "globalStorage" / "state.vscdb"

    @property
    def conversation_search_db(self) -> Path:
        return self.application_support / "User" / "globalStorage" / "conversation-search.db"

    @property
    def workspace_storage(self) -> Path:
        return self.application_support / "User" / "workspaceStorage"

    @property
    def ai_tracking_db(self) -> Path:
        return self.dot_cursor / "ai-tracking" / "ai-code-tracking.db"

    @property
    def hooks_events(self) -> Path:
        return self.dot_cursor / "usage" / "events.jsonl"


def decode_file_uri(value: str) -> Path | None:
    try:
        parsed = urlparse(value)
        if parsed.scheme != "file":
            return None
        return Path(unquote(parsed.path))
    except (TypeError, ValueError):
        return None


def workspace_folder(workspace_json: Path) -> Path | None:
    try:
        payload = json.loads(workspace_json.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    folder = payload.get("folder")
    return decode_file_uri(folder) if isinstance(folder, str) else None


def find_git_root(path: Path) -> Path | None:
    candidate = path if path.is_dir() else path.parent
    for current in (candidate, *candidate.parents):
        if (current / ".git").exists():
            return current
    return None
