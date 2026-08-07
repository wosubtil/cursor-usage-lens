from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from .models import Conversation, Evidence, Project, Request, ScanResult, Workspace
from .paths import CursorPaths, find_git_root, workspace_folder
from .sqlite_reader import open_readonly, table_names


class CursorCollector:
    def __init__(self, paths: CursorPaths):
        self.paths = paths

    def doctor(self) -> dict[str, Any]:
        global_tables = table_names(self.paths.global_state_db)
        tracking_tables = table_names(self.paths.ai_tracking_db)
        return {
            "paths": {
                "global_state_db": str(self.paths.global_state_db),
                "workspace_storage": str(self.paths.workspace_storage),
                "ai_tracking_db": str(self.paths.ai_tracking_db),
                "hooks_events": str(self.paths.hooks_events),
            },
            "sources": {
                "global_state_db": self.paths.global_state_db.exists(),
                "workspace_storage": self.paths.workspace_storage.exists(),
                "ai_tracking_db": self.paths.ai_tracking_db.exists(),
                "hooks_events": self.paths.hooks_events.exists(),
            },
            "capabilities": {
                "composer_headers": "composerHeaders" in global_tables,
                "cursor_disk_kv": "cursorDiskKV" in global_tables,
                "ai_code_hashes": "ai_code_hashes" in tracking_tables,
                "hook_events": self.paths.hooks_events.exists(),
            },
        }

    def scan(self) -> ScanResult:
        result = ScanResult()
        workspace_map, projects = self._read_workspaces()
        result.workspaces.extend(workspace_map.values())
        result.projects.extend(projects.values())

        conversations = self._read_composer_headers(workspace_map)
        requests = self._read_hooks()
        self._read_bubbles(requests, conversations)
        self._read_ai_tracking(requests, conversations, projects)

        for request in requests.values():
            if request.conversation_id and request.conversation_id in conversations:
                conversation = conversations[request.conversation_id]
                request.project_id = request.project_id or conversation.project_id
                if conversation.project_id:
                    request.evidence.append(
                        Evidence("conversation", "project inherited from conversation")
                    )

        result.conversations.extend(conversations.values())
        result.requests.extend(requests.values())
        result.capabilities = self.doctor()["capabilities"]
        result.projects.sort(key=lambda item: item.project_id)
        result.workspaces.sort(key=lambda item: item.workspace_id)
        result.conversations.sort(key=lambda item: item.conversation_id)
        result.requests.sort(key=lambda item: (item.started_at_hook or "", item.request_id))
        return result

    def _read_workspaces(self) -> tuple[dict[str, Workspace], dict[str, Project]]:
        workspaces: dict[str, Workspace] = {}
        projects: dict[str, Project] = {}
        root = self.paths.workspace_storage
        if not root.exists():
            return workspaces, projects

        for directory in root.iterdir():
            if not directory.is_dir():
                continue
            folder = workspace_folder(directory / "workspace.json")
            git_root = find_git_root(folder) if folder and folder.exists() else None
            project_path = git_root or folder
            project_id = str(project_path.resolve()) if project_path else None
            workspace = Workspace(
                workspace_id=directory.name,
                path=str(folder) if folder else None,
                project_id=project_id,
                evidence=[Evidence("workspace.json", str(directory / "workspace.json"))],
            )
            workspaces[workspace.workspace_id] = workspace
            if project_path and project_id not in projects:
                projects[project_id] = Project(
                    project_id=project_id,
                    path=str(project_path),
                    display_name=project_path.name,
                    is_git_repository=git_root is not None,
                    evidence=[Evidence("workspace.json", workspace.workspace_id)],
                )
        return workspaces, projects

    def _read_composer_headers(
        self, workspaces: dict[str, Workspace]
    ) -> dict[str, Conversation]:
        conversations: dict[str, Conversation] = {}
        path = self.paths.global_state_db
        if not path.exists() or "composerHeaders" not in table_names(path):
            return conversations
        with open_readonly(path) as connection:
            rows = connection.execute(
                "SELECT composerId, workspaceId, value FROM composerHeaders"
            ).fetchall()
        for row in rows:
            conversation_id = str(row["composerId"])
            workspace_id = str(row["workspaceId"]) if row["workspaceId"] else None
            workspace = workspaces.get(workspace_id or "")
            title = None
            if row["value"]:
                try:
                    value = json.loads(row["value"])
                    title = value.get("name") or value.get("title")
                except (TypeError, json.JSONDecodeError):
                    pass
            conversations[conversation_id] = Conversation(
                conversation_id=conversation_id,
                workspace_id=workspace_id,
                project_id=workspace.project_id if workspace else None,
                title=title,
                evidence=[Evidence("composerHeaders", "global state database")],
            )
        return conversations

    def _read_hooks(self) -> dict[str, Request]:
        requests: dict[str, Request] = {}
        path = self.paths.hooks_events
        if not path.exists():
            return requests
        for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            request_id = event.get("generationId") or event.get("generation_id")
            if not request_id:
                continue
            request = requests.setdefault(str(request_id), Request(request_id=str(request_id)))
            request.conversation_id = (
                event.get("conversationId")
                or event.get("conversation_id")
                or request.conversation_id
            )
            request.model_selected = event.get("model") or request.model_selected
            request.repository_hint = (
                event.get("repositoryRoot")
                or event.get("repository")
                or request.repository_hint
            )
            event_name = event.get("event")
            if event_name == "beforeSubmitPrompt":
                request.started_at_hook = event.get("timestamp")
                request.status = "active"
            elif event_name == "afterAgentResponse":
                request.finished_at_hook = event.get("timestamp")
                request.status = "completed"
            request.evidence.append(Evidence("hooks", f"line {line_number}: {event_name}"))
        return requests

    def _read_bubbles(
        self,
        requests: dict[str, Request],
        conversations: dict[str, Conversation],
    ) -> None:
        path = self.paths.global_state_db
        if not path.exists() or "cursorDiskKV" not in table_names(path):
            return
        with open_readonly(path) as connection:
            rows = connection.execute(
                "SELECT key, value FROM cursorDiskKV WHERE key LIKE 'bubbleId:%'"
            ).fetchall()
        for row in rows:
            parts = str(row["key"]).split(":")
            if len(parts) < 3:
                continue
            conversation_id = parts[1]
            try:
                bubble = json.loads(row["value"])
            except (TypeError, json.JSONDecodeError):
                continue
            request_id = bubble.get("requestId")
            if not request_id:
                continue
            request = requests.setdefault(str(request_id), Request(request_id=str(request_id)))
            request.conversation_id = request.conversation_id or conversation_id
            request.started_at_bubble = bubble.get("createdAt") or request.started_at_bubble
            model_info = bubble.get("modelInfo")
            if isinstance(model_info, dict):
                request.model_selected = (
                    request.model_selected
                    or model_info.get("modelName")
                    or model_info.get("name")
                )
            token_count = bubble.get("tokenCount")
            if isinstance(token_count, dict):
                input_tokens = token_count.get("inputTokens")
                output_tokens = token_count.get("outputTokens")
                if isinstance(input_tokens, int) and input_tokens > 0:
                    request.local_input_tokens = input_tokens
                if isinstance(output_tokens, int) and output_tokens > 0:
                    request.local_output_tokens = output_tokens
            request.evidence.append(Evidence("bubble", str(row["key"])))
            conversations.setdefault(
                conversation_id,
                Conversation(
                    conversation_id=conversation_id,
                    evidence=[Evidence("bubble", "conversation inferred from key")],
                ),
            )

    def _read_ai_tracking(
        self,
        requests: dict[str, Request],
        conversations: dict[str, Conversation],
        projects: dict[str, Project],
    ) -> None:
        path = self.paths.ai_tracking_db
        if not path.exists() or "ai_code_hashes" not in table_names(path):
            return
        with open_readonly(path) as connection:
            rows = connection.execute(
                """
                SELECT requestId, conversationId, fileName, model, timestamp
                FROM ai_code_hashes
                WHERE requestId IS NOT NULL OR conversationId IS NOT NULL
                """
            ).fetchall()

        roots_by_request: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        rows_by_request: dict[str, int] = defaultdict(int)
        observed_conversations: set[str] = set()
        for row in rows:
            request_id = str(row["requestId"]) if row["requestId"] else None
            conversation_id = (
                str(row["conversationId"]) if row["conversationId"] else None
            )
            file_name = row["fileName"]
            if request_id:
                request = requests.setdefault(request_id, Request(request_id=request_id))
                request.conversation_id = request.conversation_id or conversation_id
                request.model_selected = request.model_selected or row["model"]
                rows_by_request[request_id] += 1
            if conversation_id and conversation_id not in observed_conversations:
                conversations.setdefault(
                    conversation_id,
                    Conversation(
                        conversation_id=conversation_id,
                        evidence=[Evidence("ai_code_hashes", "conversation observed")],
                    ),
                )
                observed_conversations.add(conversation_id)
            if request_id and file_name:
                file_path = Path(str(file_name))
                root = find_git_root(file_path) if file_path.exists() else None
                if root:
                    roots_by_request[request_id][str(root.resolve())] += 1

        for request_id, row_count in rows_by_request.items():
            requests[request_id].evidence.append(
                Evidence("ai_code_hashes", f"request observed in {row_count} row(s)")
            )

        for request_id, root_counts in roots_by_request.items():
            project_id = max(root_counts, key=root_counts.get)
            request = requests[request_id]
            request.project_id = project_id
            matching_rows = root_counts[project_id]
            request.evidence.append(
                Evidence(
                    "ai_code_hashes",
                    f"dominant git root in {matching_rows} file row(s)",
                )
            )
            if project_id not in projects:
                project_path = Path(project_id)
                projects[project_id] = Project(
                    project_id=project_id,
                    path=project_id,
                    display_name=project_path.name,
                    is_git_repository=True,
                    evidence=[Evidence("ai_code_hashes", request_id)],
                )
