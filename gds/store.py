"""SQLite storage: policy versions, audit metadata and evaluation runs.

Privacy rule: the audit table accepts only the columns in AUDIT_COLUMNS. No column can hold message text,
detected values, placeholder maps or provider replies. Tests assert this.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any

AUDIT_COLUMNS = (
    "request_id",
    "ts_utc",
    "route",
    "status",
    "provider",
    "model",
    "policy_version",
    "mode",
    "languages",
    "entity_counts",
    "action_counts",
    "restored_count",
    "unrestored_count",
    "reply_redacted_count",
    "latency_ms",
    "error_code",
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS policy_versions (
    version INTEGER PRIMARY KEY AUTOINCREMENT,
    sha256 TEXT NOT NULL,
    yaml_text TEXT NOT NULL,
    created_utc TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id TEXT NOT NULL,
    ts_utc TEXT NOT NULL,
    route TEXT NOT NULL,
    status INTEGER,
    provider TEXT,
    model TEXT,
    policy_version INTEGER,
    mode TEXT,
    languages TEXT,
    entity_counts TEXT,
    action_counts TEXT,
    restored_count INTEGER,
    unrestored_count INTEGER,
    latency_ms REAL,
    error_code TEXT
);
CREATE INDEX IF NOT EXISTS audit_ts ON audit_events (ts_utc);
CREATE TABLE IF NOT EXISTS eval_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_utc TEXT NOT NULL,
    dataset_sha256 TEXT NOT NULL,
    dataset_name TEXT NOT NULL,
    policy_version INTEGER,
    seed INTEGER,
    metrics_json TEXT NOT NULL,
    environment_json TEXT NOT NULL
);
"""


class Store:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA)
        self._migrate()
        self._conn.commit()
        try:
            path.chmod(0o600)
        except OSError:
            pass

    def _migrate(self) -> None:
        """Add columns introduced after the first schema. Only additive changes; no data is rewritten."""
        existing = {row["name"] for row in self._conn.execute("PRAGMA table_info(audit_events)")}
        for name in ("reply_redacted_count",):
            if name not in existing:
                self._conn.execute(f"ALTER TABLE audit_events ADD COLUMN {name} INTEGER")

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # policy -----------------------------------------------------------------
    def save_policy(self, yaml_text: str, sha256: str, created_utc: str) -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO policy_versions (sha256, yaml_text, created_utc) VALUES (?, ?, ?)",
                (sha256, yaml_text, created_utc),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def current_policy(self) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT version, sha256, yaml_text, created_utc FROM policy_versions ORDER BY version DESC LIMIT 1"
            ).fetchone()
        return dict(row) if row else None

    def list_policy_versions(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT version, sha256, created_utc FROM policy_versions ORDER BY version"
            ).fetchall()
        return [dict(r) for r in rows]

    # audit ------------------------------------------------------------------
    def insert_audit(self, **fields: Any) -> None:
        unknown = set(fields) - set(AUDIT_COLUMNS)
        if unknown:
            raise ValueError(f"audit fields not allowed: {sorted(unknown)}")
        for key in ("entity_counts", "action_counts"):
            if key in fields and not isinstance(fields[key], str):
                fields[key] = json.dumps(fields[key], sort_keys=True)
        columns = ", ".join(fields)
        placeholders = ", ".join("?" for _ in fields)
        with self._lock:
            self._conn.execute(
                f"INSERT INTO audit_events ({columns}) VALUES ({placeholders})", tuple(fields.values())
            )
            self._conn.commit()

    def update_audit(self, request_id: str, **fields: Any) -> None:
        unknown = set(fields) - set(AUDIT_COLUMNS)
        if unknown:
            raise ValueError(f"audit fields not allowed: {sorted(unknown)}")
        for key in ("entity_counts", "action_counts"):
            if key in fields and not isinstance(fields[key], str):
                fields[key] = json.dumps(fields[key], sort_keys=True)
        assignments = ", ".join(f"{k} = ?" for k in fields)
        with self._lock:
            self._conn.execute(
                f"UPDATE audit_events SET {assignments} WHERE request_id = ?",
                (*fields.values(), request_id),
            )
            self._conn.commit()

    def query_audit(self, start_utc: str | None, end_utc: str | None, limit: int = 200) -> list[dict[str, Any]]:
        clauses, params = [], []
        if start_utc:
            clauses.append("ts_utc >= ?")
            params.append(start_utc)
        if end_utc:
            clauses.append("ts_utc < ?")
            params.append(end_utc)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._lock:
            rows = self._conn.execute(
                f"SELECT {', '.join(AUDIT_COLUMNS)} FROM audit_events {where} ORDER BY id DESC LIMIT ?",
                (*params, limit),
            ).fetchall()
        return [_decode_audit(dict(r)) for r in rows]

    # evaluation -------------------------------------------------------------
    def save_eval_run(self, **fields: Any) -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO eval_runs (ts_utc, dataset_sha256, dataset_name, policy_version, seed, metrics_json, environment_json)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    fields["ts_utc"],
                    fields["dataset_sha256"],
                    fields["dataset_name"],
                    fields["policy_version"],
                    fields["seed"],
                    json.dumps(fields["metrics"], sort_keys=True),
                    json.dumps(fields["environment"], sort_keys=True),
                ),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def list_eval_runs(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, ts_utc, dataset_sha256, dataset_name, policy_version, seed, metrics_json, environment_json"
                " FROM eval_runs ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        out = []
        for row in rows:
            item = dict(row)
            item["metrics"] = json.loads(item.pop("metrics_json"))
            item["environment"] = json.loads(item.pop("environment_json"))
            out.append(item)
        return out


def _decode_audit(row: dict[str, Any]) -> dict[str, Any]:
    for key in ("entity_counts", "action_counts"):
        if row.get(key):
            row[key] = json.loads(row[key])
    return row
