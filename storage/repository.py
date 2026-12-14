"""All SQL lives here. In-memory by default (nothing on disk); a file only for private installs."""
from __future__ import annotations

import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents(id TEXT PRIMARY KEY, workspace_id TEXT, filename TEXT, filetype TEXT,
 size INTEGER, sha256 TEXT, location TEXT, status TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS extraction_jobs(id TEXT PRIMARY KEY, workspace_id TEXT, document_id TEXT, status TEXT,
 error TEXT, preview TEXT, method TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS financial_statements(id TEXT PRIMARY KEY, workspace_id TEXT, document_id TEXT, data TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS analysis_runs(id TEXT PRIMARY KEY, workspace_id TEXT, kind TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS reports(id TEXT PRIMARY KEY, workspace_id TEXT, title TEXT, body TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS audit_events(id TEXT PRIMARY KEY, workspace_id TEXT, event TEXT, created TEXT);
"""
TABLES = ("documents", "extraction_jobs", "financial_statements", "analysis_runs", "reports", "audit_events")


class Repository:
    def __init__(self, path: Optional[Path] = None):
        self.path = Path(path) if path else None
        self._lock = threading.Lock()
        self._memory = None
        if self.path is None:
            self._memory = sqlite3.connect(":memory:", check_same_thread=False)
            self._memory.executescript(SCHEMA)
        else:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            con = sqlite3.connect(self.path)
            try:
                con.executescript(SCHEMA)
            finally:
                con.close()

    @staticmethod
    def _check(table: str) -> None:
        if table not in TABLES:
            raise ValueError("Unknown table")

    def _run(self, sql: str, args=()) -> List[Dict]:
        with self._lock:
            con = self._memory or sqlite3.connect(self.path)
            con.row_factory = sqlite3.Row
            try:
                with con:
                    return [dict(r) for r in con.execute(sql, args).fetchall()]
            finally:
                if self._memory is None:
                    con.close()

    def add(self, table: str, workspace: str, **values) -> str:
        self._check(table)
        row = {"id": uuid.uuid4().hex, "workspace_id": workspace,
               "created": datetime.now(timezone.utc).isoformat(timespec="seconds"), **values}
        self._run(f"INSERT INTO {table}({','.join(row)}) VALUES({','.join('?' * len(row))})", tuple(row.values()))
        return row["id"]

    def list(self, table: str, workspace: str) -> List[Dict]:
        self._check(table)
        return self._run(f"SELECT * FROM {table} WHERE workspace_id=? ORDER BY rowid DESC", (workspace,))

    def get(self, table: str, workspace: str, row_id: str) -> Optional[Dict]:
        self._check(table)
        rows = self._run(f"SELECT * FROM {table} WHERE workspace_id=? AND id=?", (workspace, row_id))
        return rows[0] if rows else None

    def update(self, table: str, workspace: str, row_id: str, **values) -> None:
        self._check(table)
        sets = ",".join(f"{k}=?" for k in values)
        self._run(f"UPDATE {table} SET {sets} WHERE workspace_id=? AND id=?", (*values.values(), workspace, row_id))

    def delete_workspace(self, workspace: str) -> List[str]:
        """Delete every row of a workspace. Returns stored file locations so the caller can remove them."""
        locations = [d["location"] for d in self.list("documents", workspace) if d.get("location")]
        for table in TABLES:
            self._run(f"DELETE FROM {table} WHERE workspace_id=?", (workspace,))
        return locations
