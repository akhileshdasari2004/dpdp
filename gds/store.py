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
CREATE TABLE IF NOT EXISTS eval_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_utc TEXT NOT NULL,
    kind TEXT NOT NULL,
    status TEXT NOT NULL,
    dataset_name TEXT NOT NULL,
    dataset_sha256 TEXT NOT NULL,
    report_json TEXT NOT NULL
);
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
        with self._lock, self._conn:  # commits, or rolls back if anything fails
            cur = self._conn.execute(
                "INSERT INTO policy_versions (sha256, yaml_text, created_utc) VALUES (?, ?, ?)",
                (sha256, yaml_text, created_utc),
            )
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
        with self._lock, self._conn:  # commits, or rolls back if anything fails
            self._conn.execute(
                f"INSERT INTO audit_events ({columns}) VALUES ({placeholders})", tuple(fields.values())
            )

    def update_audit(self, request_id: str, **fields: Any) -> None:
        unknown = set(fields) - set(AUDIT_COLUMNS)
        if unknown:
            raise ValueError(f"audit fields not allowed: {sorted(unknown)}")
        for key in ("entity_counts", "action_counts"):
            if key in fields and not isinstance(fields[key], str):
                fields[key] = json.dumps(fields[key], sort_keys=True)
        assignments = ", ".join(f"{k} = ?" for k in fields)
        with self._lock, self._conn:  # commits, or rolls back if anything fails
            self._conn.execute(
                f"UPDATE audit_events SET {assignments} WHERE request_id = ?",
                (*fields.values(), request_id),
            )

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

    # metrics ----------------------------------------------------------------
    def metric_aggregates(self, bucket_bounds_ms: tuple[float, ...]) -> dict[str, Any]:
        """Counts and timings over the audit table, aggregated inside SQLite. Reads metadata columns only."""
        with self._lock:
            conn = self._conn
            routes = [dict(r) for r in conn.execute(
                "SELECT route, status, error_code, COUNT(*) AS count FROM audit_events"
                " GROUP BY route, status, error_code ORDER BY route, status")]
            entities = {r["key"]: int(r["total"]) for r in conn.execute(
                "SELECT j.key AS key, SUM(j.value) AS total FROM audit_events, json_each(audit_events.entity_counts) j"
                " WHERE audit_events.entity_counts IS NOT NULL GROUP BY j.key")}
            decisions = {r["decision"]: r["count"] for r in conn.execute(
                "SELECT CASE WHEN json_extract(action_counts, '$.block') > 0 THEN 'block'"
                " WHEN json_extract(action_counts, '$.mask') > 0 THEN 'mask' ELSE 'allow' END AS decision,"
                " COUNT(*) AS count FROM audit_events WHERE action_counts IS NOT NULL GROUP BY decision")}
            count, total = conn.execute(
                "SELECT COUNT(latency_ms), COALESCE(SUM(latency_ms), 0) FROM audit_events").fetchone()
            buckets = [conn.execute(
                "SELECT COUNT(*) FROM audit_events WHERE latency_ms <= ?", (bound,)).fetchone()[0]
                for bound in bucket_bounds_ms]
            quantiles = []
            for share in (0.5, 0.95):
                row = conn.execute(
                    "SELECT latency_ms FROM audit_events WHERE latency_ms IS NOT NULL ORDER BY latency_ms"
                    " LIMIT 1 OFFSET ?", (round(share * (count - 1)) if count else 0,)).fetchone()
                quantiles.append(round(row[0], 3) if row else None)
        return {"routes": routes, "entities": entities, "decisions": decisions, "latency_count": count,
                "latency_sum_ms": round(total, 3), "bucket_counts": buckets,
                "p50_ms": quantiles[0], "p95_ms": quantiles[1]}

    def ready(self) -> bool:
        with self._lock:
            return self._conn.execute("SELECT 1").fetchone()[0] == 1

    # evaluation -------------------------------------------------------------
    def save_eval_run(self, **fields: Any) -> int:
        with self._lock, self._conn:  # commits, or rolls back if anything fails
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
            return int(cur.lastrowid)

    # comparison and gate reports: metrics, hashes and configuration only --------
    def save_report(self, ts_utc: str, kind: str, status: str, dataset_name: str, dataset_sha256: str,
                    report: dict[str, Any]) -> int:
        with self._lock, self._conn:  # commits, or rolls back if anything fails
            cur = self._conn.execute(
                "INSERT INTO eval_reports (ts_utc, kind, status, dataset_name, dataset_sha256, report_json)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (ts_utc, kind, status, dataset_name, dataset_sha256, json.dumps(report)),
            )
            return int(cur.lastrowid)

    def list_reports(self, limit: int = 30) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, ts_utc, kind, status, dataset_name, dataset_sha256 FROM eval_reports"
                " ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def get_report(self, report_id: int) -> dict[str, Any] | None:
        if not 0 < report_id < 2**62:
            return None
        with self._lock:
            row = self._conn.execute(
                "SELECT id, ts_utc, kind, status, dataset_name, dataset_sha256, report_json FROM eval_reports"
                " WHERE id = ?", (report_id,)).fetchone()
        if row is None:
            return None
        item = dict(row)
        item["report"] = json.loads(item.pop("report_json"))
        return item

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
