from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def open_readonly(path: Path) -> Iterator[sqlite3.Connection]:
    """Open a SQLite database without authorizing writes."""
    uri = f"{path.resolve().as_uri()}?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA query_only = ON")
    try:
        yield connection
    finally:
        connection.close()


def table_names(path: Path) -> set[str]:
    if not path.exists():
        return set()
    with open_readonly(path) as connection:
        rows = connection.execute(
            "SELECT name FROM sqlite_master WHERE type IN ('table', 'view')"
        ).fetchall()
    return {str(row["name"]) for row in rows}

def column_names(path: Path, table: str) -> set[str]:
    if not path.exists() or table not in table_names(path):
        return set()
    safe_table = table.replace('"', '""')
    with open_readonly(path) as connection:
        rows = connection.execute(f'PRAGMA table_info("{safe_table}")').fetchall()
    return {str(row["name"]) for row in rows}
