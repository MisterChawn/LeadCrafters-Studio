"""SQLite store with forward-only, numbered migrations (engine/lcstudio/migrations/NNNN_name.sql).

All reads and writes for content go through `Scoped(conn, brand_id, workspace_id)`, which adds the brand and
workspace filter to every query, so one brand's ideas, research or metrics can never appear in another's
(see tests/test_contracts.py::test_second_brand_cannot_see_leadcrafters).
"""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

MIGRATIONS = Path(__file__).with_name("migrations")


def connect(path: Path | str) -> sqlite3.Connection:
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=30, isolation_level=None, check_same_thread=False)  # dashboard threads share it under a lock
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL") if str(path) != ":memory:" else None
    migrate(conn)
    return conn


def migrate(conn: sqlite3.Connection) -> list[str]:
    conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')))")
    done = {r[0] for r in conn.execute("SELECT version FROM schema_migrations")}
    applied = []
    for f in sorted(MIGRATIONS.glob("[0-9][0-9][0-9][0-9]_*.sql")):
        v = int(f.name[:4])
        if v in done:
            continue
        conn.execute("BEGIN")
        try:
            for stmt in _split(f.read_text("utf-8")):
                conn.execute(stmt)
            conn.execute("INSERT INTO schema_migrations(version, name) VALUES (?, ?)", (v, f.stem))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        applied.append(f.stem)
    return applied


def _split(sql: str) -> list[str]:
    sql = re.sub(r"--[^\n]*", "", sql)
    return [s.strip() for s in sql.split(";") if s.strip()]


class Scoped:
    """Brand + workspace scoped access. Every method filters on both ids."""

    def __init__(self, conn: sqlite3.Connection, brand_id: str, workspace_id: str):
        row = conn.execute("SELECT workspace_id FROM brands WHERE brand_id = ?", (brand_id,)).fetchone()
        if row is None:
            raise KeyError(f"unknown brand {brand_id!r}")
        if row["workspace_id"] != workspace_id:
            raise PermissionError(f"brand {brand_id!r} is not in workspace {workspace_id!r}")
        self.conn, self.brand_id, self.workspace_id = conn, brand_id, workspace_id

    @property
    def scope(self) -> tuple[str, str]:
        return (self.brand_id, self.workspace_id)

    def q(self, sql: str, args: tuple = ()) -> list[sqlite3.Row]:
        if "{scope}" not in sql:
            raise ValueError("scoped queries must include {scope}")
        return self.conn.execute(sql.replace("{scope}", "brand_id = ? AND workspace_id = ?"), (*self.scope, *args)).fetchall()

    def ideas(self, status: str | None = None) -> list[dict]:
        rows = self.q("SELECT * FROM ideas WHERE {scope}" + (" AND status = ?" if status else "") + " ORDER BY score DESC NULLS LAST, created_on DESC, id",
                      (status,) if status else ())
        return [dict(r) for r in rows]


def register_brand(conn: sqlite3.Connection, profile: dict) -> None:
    conn.execute("INSERT INTO brands(brand_id, workspace_id, name, profile_json) VALUES (?,?,?,?) "
                 "ON CONFLICT(brand_id) DO UPDATE SET name = excluded.name, profile_json = excluded.profile_json",
                 (profile["brandId"], profile["workspaceId"], profile.get("name", profile["brandId"]), json.dumps(profile)))
