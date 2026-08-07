from __future__ import annotations

import os
from pathlib import Path


class UpdateError(RuntimeError):
    pass


def configured_path(variable: str, fallback: str) -> Path:
    return Path(os.environ.get(variable, fallback)).expanduser().resolve()


def latest_usage_csv(directory: Path, pattern: str = "usage-events*.csv") -> Path:
    if not directory.is_dir():
        raise UpdateError(f"usage CSV directory does not exist: {directory}")
    candidates = [path for path in directory.glob(pattern) if path.is_file()]
    if not candidates:
        raise UpdateError(f"no files matching {pattern!r} in {directory}")
    return max(candidates, key=lambda path: (path.stat().st_mtime_ns, path.name))
