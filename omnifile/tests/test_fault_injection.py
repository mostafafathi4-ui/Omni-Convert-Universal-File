"""Fault-injection tests for runner, store and process lifecycle (H15-T01)."""

from __future__ import annotations

import errno
import json
import os
import signal
import sqlite3
import threading
import time
from pathlib import Path

from omnifile.config import Settings
from omnifile.models import FormatId, JobStatus
from omnifile.registry import CapabilityRegistry
from omnifile.runner import JobManager
from omnifile.store import JobStore
from tests.helpers import make_docx, make_png, request
from tests.test_simulation import (
    cli_env,
    fake_soffice,
    run_cli,
    start_cli,
    wait_for,
)

pytest_posix_only = os.name == "nt"


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        storage={
            "db_path": str(tmp_path / "jobs.sqlite"),
            "artifacts_dir": str(tmp_path / "artifacts"),
            "probe_cache_ttl_seconds": 0,
        },
        resources={"timeout_seconds": 60.0, "probe_timeout_seconds": 10.0},
    )


def _real_registry(settings: Settings) -> CapabilityRegistry:
    registry = CapabilityRegistry(settings)
    registry.probe_all()
    return registry


def test_report_write_failure_keeps_conversion_and_marks_job(
    tmp_path: Path, monkeypatch
) -> None:
    settings = _settings(tmp_path)
    registry = _real_registry(settings)
    png = make_png(tmp_path / "photo.png")
    out = tmp_path / "photo.bmp"
    original = JobManager._write_json_atomic

    def failing_write(self, path: Path, payload):
        if "reports" in path.parts:
            raise OSError(errno.ENOSPC, "No space left on device")
        return original(self, path, payload)

    monkeypatch.setattr(JobManager, "_write_json_atomic", failing_write)
    with JobManager(settings, registry=registry) as manager:
        result = manager.run_file(request(png, "bmp", out))
    assert result.status == JobStatus.SUCCEEDED
    assert out.read_bytes().startswith(b"BM")
    assert result.report_path is None
    codes = [warning.code for warning in result.warnings]
    assert "REPORT_WRITE_FAILED" in codes
    with sqlite3.connect(settings.storage.db_path) as conn:
        status = conn.execute(
            "SELECT status FROM jobs WHERE id = ?", (result.job_id,)
        ).fetchone()[0]
    assert status == "succeeded"


def test_batch_manifest_and_report_write_failure_keeps_items(
    tmp_path: Path, monkeypatch
) -> None:
    settings = _settings(tmp_path)
    registry = _real_registry(settings)
    in_dir = tmp_path / "in"
    in_dir.mkdir()
    make_png(in_dir / "a.png")
    make_png(in_dir / "b.png")
    out_dir = tmp_path / "out"
    original = JobManager._write_json_atomic

    def failing_write(self, path: Path, payload):
        if "manifests" in path.parts or "reports" in path.parts:
            raise OSError(errno.ENOSPC, "No space left on device")
        return original(self, path, payload)

    monkeypatch.setattr(JobManager, "_write_json_atomic", failing_write)
    with JobManager(settings, registry=registry) as manager:
        summary = manager.run_batch(
            input_dir=in_dir, target=FormatId.BMP, output_dir=out_dir
        )
    assert summary.status == JobStatus.SUCCEEDED
    assert summary.succeeded == 2
    assert summary.manifest_path is None
    assert summary.report_path is None
    codes = {warning.code for item in summary.items for warning in item.warnings}
    assert {"MANIFEST_WRITE_FAILED", "REPORT_WRITE_FAILED"} <= codes
    for name in ("a.bmp", "b.bmp"):
        assert (out_dir / name).read_bytes().startswith(b"BM")


def test_db_lock_waits_and_then_completes(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    registry = _real_registry(settings)
    png = make_png(tmp_path / "photo.png")
    out = tmp_path / "photo.bmp"
    with JobManager(settings, registry=registry) as manager:
        pass
    locker = sqlite3.connect(
        str(settings.storage.db_path),
        timeout=5,
        isolation_level=None,
        check_same_thread=False,
    )
    locker.execute("BEGIN IMMEDIATE")
    released = threading.Event()

    def hold() -> None:
        time.sleep(1.5)
        locker.execute("COMMIT")
        locker.close()
        released.set()

    thread = threading.Thread(target=hold)
    thread.start()
    started = time.monotonic()
    try:
        with JobManager(settings, registry=registry) as manager:
            result = manager.run_file(request(png, "bmp", out))
    finally:
        thread.join(timeout=10)
    elapsed = time.monotonic() - started
    assert released.is_set()
    assert result.status == JobStatus.SUCCEEDED
    assert elapsed >= 1.4
    assert out.read_bytes().startswith(b"BM")


def test_corrupt_database_reports_clean_error_without_traceback(
    tmp_path: Path,
) -> None:
    db = tmp_path / "jobs.sqlite"
    db.write_bytes(b"not a sqlite database" * 100)
    settings = _settings(tmp_path)
    settings.storage.db_path = str(db)
    with pytest_raises_database_error():
        JobStore(db)


class pytest_raises_database_error:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        assert exc_type is sqlite3.DatabaseError, exc
        return True


def test_corrupt_database_cli_reports_internal_error(tmp_path: Path) -> None:
    config, env = cli_env(tmp_path, tmp_path / "missing-soffice")
    payload = json.loads(config.read_text(encoding="utf-8"))
    db = tmp_path / "corrupt.sqlite"
    db.write_bytes(b"corrupt" * 100)
    payload["storage"]["db_path"] = str(db)
    config.write_text(json.dumps(payload), encoding="utf-8")
    proc = run_cli(config, env, "jobs", "list", "--json")
    assert proc.returncode == 4
    assert "Traceback (most recent call last)" not in proc.stdout + proc.stderr
    body = json.loads(proc.stdout)
    assert body["ok"] is False
    assert body["error"]["code"] == "INTERNAL_ERROR"


def test_sigterm_marks_interrupted_and_resume_finishes(tmp_path: Path) -> None:
    if pytest_posix_only:
        return
    log = tmp_path / "tool.log"
    started = tmp_path / "started"
    tool = fake_soffice(tmp_path, log=log, started=started, mode="slow_once")
    config, env = cli_env(tmp_path, tool)
    source = make_docx(tmp_path / "plan.docx")
    out = tmp_path / "out" / "plan.pdf"
    process = start_cli(
        config, env, "convert", str(source), "--to", "pdf", "-o", str(out), "--json"
    )
    try:
        wait_for(started.exists)
        time.sleep(0.2)
        process.send_signal(signal.SIGTERM)
        stdout, stderr = process.communicate(timeout=20)
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=10)
    assert process.returncode == 8, stderr
    body = json.loads(stdout)
    assert body["status"] == "interrupted"
    assert body["errors"][0]["code"] == "INTERRUPTED"
    assert body["errors"][0]["retryable"] is True
    assert not out.exists()
    job_id = body["job_id"]
    resumed = run_cli(config, env, "jobs", "resume", job_id, "--json")
    assert resumed.returncode == 0, resumed.stderr
    resumed_body = json.loads(resumed.stdout)
    assert resumed_body["status"] == "succeeded"
    assert out.read_bytes().startswith(b"%PDF-")


def test_batch_resume_after_input_change_or_delete(tmp_path: Path) -> None:
    if pytest_posix_only:
        return
    log = tmp_path / "tool.log"
    tool = fake_soffice(tmp_path, log=log, mode="ok")
    config, env = cli_env(tmp_path, tool)
    in_dir = tmp_path / "in"
    in_dir.mkdir()
    for name in ("a", "b", "c"):
        make_docx(in_dir / f"{name}.docx")
    out_dir = tmp_path / "out"
    process = start_cli(
        config,
        env,
        "batch",
        str(in_dir),
        "--to",
        "pdf",
        "--output-dir",
        str(out_dir),
        "--json",
    )
    try:
        wait_for(lambda: (out_dir / "a.pdf").is_file(), timeout=30)
        time.sleep(0.15)
        os.killpg(process.pid, signal.SIGKILL)
        process.wait(timeout=10)
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=10)
    listing = run_cli(config, env, "jobs", "list", "--json")
    job_id = json.loads(listing.stdout)["jobs"][0]["id"]
    with (in_dir / "b.docx").open("ab") as handle:
        handle.write(b"\n")
    (in_dir / "c.docx").unlink()
    resumed = run_cli(config, env, "jobs", "resume", job_id, "--json")
    assert resumed.returncode == 4, resumed.stderr
    summary = json.loads(resumed.stdout)
    assert summary["status"] == "failed"
    assert summary["total"] == 3
    assert summary["succeeded"] == 1
    assert summary["failed"] == 2
    errors = {item["errors"][0]["code"] for item in summary["items"] if item["errors"]}
    assert errors == {"INPUT_CHANGED", "INVALID_INPUT"}
    assert (out_dir / "a.pdf").read_bytes().startswith(b"%PDF-")
    assert not (out_dir / "b.pdf").exists()
    assert not (out_dir / "c.pdf").exists()
    with sqlite3.connect(tmp_path / "jobs.sqlite") as conn:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
