from __future__ import annotations

from datetime import datetime, timezone
from importlib.resources import files
import json
from pathlib import Path
import shutil
from typing import Any


EVENTS = ("beforeSubmitPrompt", "afterAgentResponse")
MANAGED_COMMAND = 'node "$HOME/.cursor/hooks/cursor-usage-lens-hook.mjs"'
LEGACY_COMMANDS = {'node "$HOME/.cursor/hooks/usage-tracker.mjs"'}


class HooksSetupError(RuntimeError):
    pass


def _config_path(dot_cursor: Path) -> Path:
    return dot_cursor / "hooks.json"


def _script_path(dot_cursor: Path) -> Path:
    return dot_cursor / "hooks" / "cursor-usage-lens-hook.mjs"


def _read_config(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"version": 1, "hooks": {}}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise HooksSetupError(f"invalid JSON in {path}: {error}") from error
    if not isinstance(value, dict) or not isinstance(value.get("hooks", {}), dict):
        raise HooksSetupError(f"unsupported hooks configuration in {path}")
    value.setdefault("version", 1)
    value.setdefault("hooks", {})
    return value


def _commands(config: dict[str, Any], event: str) -> list[str]:
    entries = config.get("hooks", {}).get(event, [])
    if not isinstance(entries, list):
        return []
    return [entry.get("command") for entry in entries if isinstance(entry, dict) and isinstance(entry.get("command"), str)]


def hooks_status(dot_cursor: Path) -> dict[str, Any]:
    config_path = _config_path(dot_cursor)
    try:
        config = _read_config(config_path)
        error = None
    except HooksSetupError as caught:
        config = {"hooks": {}}
        error = str(caught)
    managed_events = [event for event in EVENTS if MANAGED_COMMAND in _commands(config, event)]
    legacy_events = [
        event for event in EVENTS if any(command in LEGACY_COMMANDS for command in _commands(config, event))
    ]
    return {
        "installed": _script_path(dot_cursor).exists() and len(managed_events) == len(EVENTS),
        "node_available": shutil.which("node") is not None,
        "config_path": str(config_path),
        "script_path": str(_script_path(dot_cursor)),
        "managed_events": managed_events,
        "legacy_events": legacy_events,
        "config_error": error,
    }


def _backup(config_path: Path, dot_cursor: Path) -> str | None:
    if not config_path.exists():
        return None
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    directory = dot_cursor / "backups" / "cursor-usage-lens"
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f"hooks-{stamp}.json"
    suffix = 1
    while target.exists():
        target = directory / f"hooks-{stamp}-{suffix}.json"
        suffix += 1
    shutil.copy2(config_path, target)
    return str(target)


def _atomic_write(path: Path, content: str, mode: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(content, encoding="utf-8")
    if mode is not None:
        temporary.chmod(mode)
    temporary.replace(path)


def install_hooks(dot_cursor: Path) -> dict[str, Any]:
    if shutil.which("node") is None:
        raise HooksSetupError("Node.js is required to install the Cursor hook")
    config_path = _config_path(dot_cursor)
    config = _read_config(config_path)
    hooks = config["hooks"]
    migrated: list[str] = []
    changed = False
    for event in EVENTS:
        entries = hooks.setdefault(event, [])
        if not isinstance(entries, list):
            raise HooksSetupError(f"hook {event!r} must be a list")
        new_entries = []
        managed_seen = False
        for entry in entries:
            if isinstance(entry, dict) and entry.get("command") in LEGACY_COMMANDS:
                if not managed_seen:
                    new_entries.append({**entry, "command": MANAGED_COMMAND})
                    managed_seen = True
                migrated.append(event)
                changed = True
            elif isinstance(entry, dict) and entry.get("command") == MANAGED_COMMAND:
                if not managed_seen:
                    new_entries.append(entry)
                    managed_seen = True
                else:
                    changed = True
            else:
                new_entries.append(entry)
        if not managed_seen:
            new_entries.append({"command": MANAGED_COMMAND})
            changed = True
        hooks[event] = new_entries

    bundled = files("cursor_usage_lens.assets").joinpath("cursor-usage-lens-hook.mjs").read_text(encoding="utf-8")
    script_path = _script_path(dot_cursor)
    script_changed = not script_path.exists() or script_path.read_text(encoding="utf-8") != bundled
    backup = _backup(config_path, dot_cursor) if changed else None
    if changed:
        _atomic_write(config_path, json.dumps(config, indent=2, ensure_ascii=False) + "\n")
    if script_changed:
        _atomic_write(script_path, bundled, 0o700)
    return {
        "installed": True,
        "config_changed": changed,
        "script_changed": script_changed,
        "migrated_legacy_events": sorted(set(migrated)),
        "backup": backup,
        "restart_cursor_required": changed,
    }


def uninstall_hooks(dot_cursor: Path) -> dict[str, Any]:
    config_path = _config_path(dot_cursor)
    config = _read_config(config_path)
    changed = False
    for event in EVENTS:
        entries = config["hooks"].get(event, [])
        if not isinstance(entries, list):
            continue
        filtered = [
            entry
            for entry in entries
            if not (isinstance(entry, dict) and entry.get("command") == MANAGED_COMMAND)
        ]
        if len(filtered) != len(entries):
            config["hooks"][event] = filtered
            changed = True
    backup = _backup(config_path, dot_cursor) if changed else None
    if changed:
        _atomic_write(config_path, json.dumps(config, indent=2, ensure_ascii=False) + "\n")
    script_path = _script_path(dot_cursor)
    script_removed = False
    if script_path.exists():
        script_path.unlink()
        script_removed = True
    return {
        "uninstalled": True,
        "config_changed": changed,
        "script_removed": script_removed,
        "backup": backup,
        "restart_cursor_required": changed,
    }
