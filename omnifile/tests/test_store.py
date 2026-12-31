from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from omnifile.errors import UsageError
from omnifile.models import FormatId, JobStatus, OverwritePolicy
from omnifile.store import JobStore


def _store(tmp_path: Path) -> JobStore:
    return JobStore(tmp_path / "state" / "jobs.sqlite")


def test_migrations_are_idempotent(tmp_path: Path) -> None:
    first = _store(tmp_path)
    assert first.schema_version() == 3
    first.close()
    second = _store(tmp_path)
    assert second.schema_version() == 3
    second.close()


def test_job_and_item_lifecycle(tmp_path: Path) -> None:
    store = _store(tmp_path)
    try:
        job = store.create_job(
            job_id="job1",
            kind="single",
            target=FormatId.PNG,
            request_json='{"input": "a.md", "target": "png", "options": {"k": "v"}}',
            allow_lossy=True,
            overwrite=OverwritePolicy.ERROR,
            output_dir=str(tmp_path),
            config_hash="hash",
        )
        assert job.status == JobStatus.QUEUED
        assert job.options == {"k": "v"}
        store.add_item("job1", 0, "/in/a.md", output_path="/out/a.png")
        store.add_item("job1", 1, "/in/b.md")
        store.update_job("job1", status=JobStatus.RUNNING)
        store.update_item(
            "job1",
            0,
            status=JobStatus.SUCCEEDED,
            input_sha256="abc",
            output_sha256="def",
            result_json="{}",
        )
        store.add_stage(
            "job1",
            0,
            "convert",
            adapter_id="pillow",
            started_at="t",
            duration_s=1.2,
            status="succeeded",
        )
        store.add_adapter_run(
            "job1",
            0,
            adapter_id="pillow",
            version="13.0.0",
            started_at="t",
            duration_s=1.2,
            status="succeeded",
        )
        store.add_output(
            "job1",
            0,
            path="/out/a.png",
            format="png",
            size=10,
            sha256="def",
            validation_level="reopen",
            validation_passed=True,
        )
        assert store.count_outputs("job1") == 1
        items = store.get_items("job1")
        assert [item.seq for item in items] == [0, 1]
        assert items[0].status == JobStatus.SUCCEEDED
        assert store.get_item_result_json("job1", 0) == "{}"
        assert store.get_request_json("job1")["options"] == {"k": "v"}
        assert len(store.list_jobs()) == 1
    finally:
        store.close()


def test_cancel_request_flag(tmp_path: Path) -> None:
    store = _store(tmp_path)
    try:
        store.create_job(
            job_id="j",
            kind="single",
            target=FormatId.PNG,
            request_json="{}",
            allow_lossy=False,
            overwrite=OverwritePolicy.ERROR,
            output_dir=None,
            config_hash=None,
        )
        assert store.request_cancel("j") is True
        assert store.is_cancel_requested("j") is True
        store.update_job("j", status=JobStatus.SUCCEEDED)
        assert store.request_cancel("j") is False
    finally:
        store.close()


def test_recovery_marks_running_jobs_interrupted(tmp_path: Path) -> None:
    store = _store(tmp_path)
    try:
        store.create_job(
            job_id="j1",
            kind="batch",
            target=FormatId.PNG,
            request_json="{}",
            allow_lossy=False,
            overwrite=OverwritePolicy.ERROR,
            output_dir=None,
            config_hash=None,
        )
        store.add_item("j1", 0, "/in/a.md")
        store.update_job("j1", status=JobStatus.RUNNING)
        store.update_item("j1", 0, status=JobStatus.RUNNING)
        store.create_job(
            job_id="j2",
            kind="single",
            target=FormatId.PNG,
            request_json="{}",
            allow_lossy=False,
            overwrite=OverwritePolicy.ERROR,
            output_dir=None,
            config_hash=None,
        )
        store.update_job("j2", status=JobStatus.VERIFYING)
    finally:
        store.close()
    reopened = _store(tmp_path)
    try:
        changed = reopened.recover()
        assert changed == 2
        assert reopened.get_job("j1").status == JobStatus.INTERRUPTED
        assert reopened.get_job("j2").status == JobStatus.INTERRUPTED
        assert reopened.get_items("j1")[0].status == JobStatus.INTERRUPTED
    finally:
        reopened.close()


def test_database_migrates_from_version_1(tmp_path: Path) -> None:
    from omnifile.store import MIGRATIONS

    db = tmp_path / "old.sqlite"
    conn = sqlite3.connect(str(db))
    conn.execute(
        "CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)"
    )
    for statement in MIGRATIONS[0][1].split(";"):
        if statement.strip():
            conn.execute(statement)
    conn.execute(
        "INSERT INTO schema_migrations(version, applied_at) VALUES (1, '2026-01-01')"
    )
    conn.execute(
        "INSERT INTO jobs(id, kind, status, target, request_json, allow_lossy, "
        "overwrite, output_dir, created_at, updated_at, config_hash, error) "
        "VALUES ('old','single','succeeded','png','{}',0,'error',NULL,'t','t',NULL,NULL)"
    )
    conn.commit()
    conn.close()
    store = JobStore(db)
    try:
        assert store.schema_version() == 3
        job = store.get_job("old")
        assert job is not None and job.id == "old"
        assert job.owner_pid is None and job.owner_started is None
        assert store.list_workspaces() == []
        assert store._conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        store.close()


def test_missing_job_request_raises(tmp_path: Path) -> None:
    store = _store(tmp_path)
    try:
        with pytest.raises(UsageError):
            store.get_request_json("nope")
    finally:
        store.close()
