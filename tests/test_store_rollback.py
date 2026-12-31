"""A write whose commit fails must be rolled back, not applied by the next successful write."""

from __future__ import annotations

import sqlite3

import pytest

from gds.store import Store


def _blocked_reader(path):
    """A second connection holding a read lock, as a backup or an open database shell would."""
    reader = sqlite3.connect(path, isolation_level=None)
    reader.execute("BEGIN")
    reader.execute("SELECT COUNT(*) FROM audit_events").fetchone()
    return reader


def test_refused_writes_are_not_applied_later(tmp_path):
    path = tmp_path / "gds.sqlite3"
    store = Store(path)
    store._conn.execute("PRAGMA busy_timeout = 50")
    store.insert_audit(request_id="first", ts_utc="2026-01-01T00:00:00Z", route="/r", status=None)
    reader = _blocked_reader(path)
    refused = (
        lambda: store.save_policy("mode: monitor", "refused", "2026-01-01T00:00:01Z"),
        lambda: store.insert_audit(request_id="refused", ts_utc="2026-01-01T00:00:01Z", route="/r", status=200),
        lambda: store.update_audit("first", status=200),
        lambda: store.save_report(ts_utc="t", kind="gate", status="pass", dataset_name="d", dataset_sha256="h", report={}),
    )
    for write in refused:
        with pytest.raises(sqlite3.OperationalError):
            write()
        assert not store._conn.in_transaction
    reader.execute("COMMIT")
    reader.close()

    store.insert_audit(request_id="later", ts_utc="2026-01-01T00:00:02Z", route="/r", status=200)

    rows = {r["request_id"]: r["status"] for r in store.query_audit(None, None)}
    assert rows == {"first": None, "later": 200}
    assert store.current_policy() is None
    assert store.list_reports() == []
