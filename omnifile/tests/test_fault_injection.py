"""Fault-injection tests for runner, store and process lifecycle (H15-T01)."""

from __future__ import annotations

import errno
import json
import os
import signal
import sqlite3
import subprocess
import sys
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
    LONG_TIMEOUT_RESOURCES,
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


def test_nested_batch_cancel_then_resume_writes_nested_outputs_and_report(
    tmp_path: Path,
) -> None:
    if pytest_posix_only:
        return
    log = tmp_path / "tool.log"
    started = tmp_path / "started"
    tool = fake_soffice(tmp_path, log=log, started=started, mode="hang")
    config, env = cli_env(tmp_path, tool, resources=LONG_TIMEOUT_RESOURCES)
    in_dir = tmp_path / "in"
    (in_dir / "sub" / "deep").mkdir(parents=True)
    for relative in ("a.docx", "sub/b.docx", "sub/deep/c.docx"):
        make_docx(in_dir / relative)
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
        wait_for(started.exists)
        deadline = time.monotonic() + 20
        job_id = None
        while time.monotonic() < deadline:
            listing = json.loads(run_cli(config, env, "jobs", "list", "--json").stdout)
            running = [
                job for job in listing.get("jobs", []) if job["status"] == "running"
            ]
            if running:
                job_id = running[0]["id"]
                break
            time.sleep(0.1)
        assert job_id is not None
        cancelled = run_cli(config, env, "jobs", "cancel", job_id, "--json")
        assert cancelled.returncode == 0
        stdout, stderr = process.communicate(timeout=20)
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=10)
    assert process.returncode == 7, stderr
    payload = json.loads(stdout)
    assert payload["status"] == "cancelled"
    assert payload["job_id"] == job_id
    assert not any(out_dir.rglob("*.pdf")) if out_dir.exists() else True

    # The same tool version resumes and finishes all nested items.
    fake_soffice(tmp_path, log=log, mode="ok")
    resumed = run_cli(config, env, "jobs", "resume", job_id, "--json")
    assert resumed.returncode == 0, resumed.stderr
    summary = json.loads(resumed.stdout)
    assert summary["status"] == "succeeded"
    assert summary["total"] == 3 and summary["succeeded"] == 3
    for relative in ("a.pdf", "sub/b.pdf", "sub/deep/c.pdf"):
        assert (out_dir / relative).read_bytes().startswith(b"%PDF-")
    manifest = json.loads(Path(summary["manifest_path"]).read_text(encoding="utf-8"))
    assert manifest["total"] == 3
    report = json.loads(Path(summary["report_path"]).read_text(encoding="utf-8"))
    assert report["kind"] == "batch"
    assert report["manifest_path"] == summary["manifest_path"]
    with sqlite3.connect(tmp_path / "jobs.sqlite") as conn:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_resume_refuses_config_change_between_runs(tmp_path: Path) -> None:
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
    job_id = json.loads(stdout)["job_id"]

    payload = json.loads(config.read_text(encoding="utf-8"))
    payload["resources"]["timeout_seconds"] = 61.0
    config.write_text(json.dumps(payload), encoding="utf-8")
    refused = run_cli(config, env, "jobs", "resume", job_id, "--json")
    assert refused.returncode == 4, refused.stderr
    body = json.loads(refused.stdout)
    assert body["ok"] is False
    assert body["error"]["code"] == "CONFIG_CHANGED"
    assert not out.exists()

    payload["resources"]["timeout_seconds"] = 60.0
    config.write_text(json.dumps(payload), encoding="utf-8")
    resumed = run_cli(config, env, "jobs", "resume", job_id, "--json")
    assert resumed.returncode == 0, resumed.stderr
    assert json.loads(resumed.stdout)["status"] == "succeeded"
    assert out.read_bytes().startswith(b"%PDF-")


def test_recovery_after_crash_between_publish_and_commit(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    registry = _real_registry(settings)
    png = make_png(tmp_path / "photo.png")
    out = tmp_path / "photo.bmp"
    with JobManager(settings, registry=registry) as manager:
        result = manager.run_file(request(png, "bmp", out))
    assert result.status == JobStatus.SUCCEEDED
    assert out.read_bytes().startswith(b"BM")
    dead = subprocess.Popen([sys.executable, "-c", "pass"])
    dead.wait(timeout=30)
    # Simulate process death after the output publish but before the commit
    # that marks the job and item succeeded.
    with sqlite3.connect(settings.storage.db_path) as conn:
        conn.execute(
            "UPDATE jobs SET status = 'verifying', owner_pid = ? WHERE id = ?",
            (dead.pid, result.job_id),
        )
        conn.execute(
            "UPDATE job_items SET status = 'running', output_sha256 = NULL, "
            "result_json = NULL WHERE job_id = ?",
            (result.job_id,),
        )
    with JobManager(settings, registry=registry) as manager:
        job = manager.store.get_job(result.job_id)
        assert job is not None and job.status == JobStatus.INTERRUPTED
        resumed = manager.resume_job(result.job_id)
        assert resumed.status == JobStatus.SUCCEEDED
        assert out.read_bytes().startswith(b"BM")
        item = manager.store.get_items(result.job_id)[0]
        assert item.attempts == 2
        assert item.output_sha256
        assert manager.store.count_outputs(result.job_id) >= 2
    with sqlite3.connect(settings.storage.db_path) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_hard_kill_leaves_orphan_workspace_and_next_manager_cleans_it(
    tmp_path: Path,
) -> None:
    """Forced termination (SIGKILL on POSIX, TerminateProcess on Windows)."""
    from tests.fake_tools import python_tool

    started = tmp_path / "started"
    tool_code = (
        "import pathlib, sys, time\n"
        "if sys.argv[1:2] == ['--version']:\n"
        "    print('LibreOffice 26.8.4 native kill test')\n"
        "    raise SystemExit(0)\n"
        f"pathlib.Path({str(started)!r}).write_text('1', encoding='utf-8')\n"
        "time.sleep(60)\n"
    )
    tool = python_tool(tmp_path, "soffice", tool_code)
    settings = Settings(
        tools={"soffice": str(tool)},
        storage={
            "db_path": str(tmp_path / "jobs.sqlite"),
            "artifacts_dir": str(tmp_path / "artifacts"),
            "probe_cache_ttl_seconds": 0,
        },
        resources={"timeout_seconds": 120.0, "probe_timeout_seconds": 10.0},
    )
    source = make_docx(tmp_path / "plan.docx")
    out = tmp_path / "out" / "plan.pdf"
    out.parent.mkdir()
    child_script = (
        "from pathlib import Path\n"
        "from omnifile.config import Settings\n"
        "from omnifile.models import ConversionRequest, FormatId, OverwritePolicy\n"
        "from omnifile.runner import JobManager\n"
        f"settings = Settings.model_validate_json(Path({str(tmp_path / 'settings.json')!r}).read_text(encoding='utf-8'))\n"
        "with JobManager(settings) as manager:\n"
        f"    manager.run_file(ConversionRequest(input={str(source)!r}, target=FormatId.PDF, output={str(out)!r}, allow_lossy=True, overwrite=OverwritePolicy.OVERWRITE))\n"
    )
    (tmp_path / "settings.json").write_text(
        settings.model_dump_json(), encoding="utf-8"
    )
    env = os.environ.copy()
    for key in list(env):
        if key.startswith("OMNIFILE"):
            env.pop(key)
    process = subprocess.Popen(
        [sys.executable, "-c", child_script],
        cwd=str(Path(__file__).resolve().parents[1]),
        env=env,
        start_new_session=os.name != "nt",
    )
    try:
        wait_for(started.exists, timeout=30)
        if os.name == "nt":
            process.kill()
        else:
            os.killpg(process.pid, signal.SIGKILL)
        process.wait(timeout=15)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=10)
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                capture_output=True,
                check=False,
            )
    orphans = [p for p in out.parent.iterdir() if p.name.startswith(".omnifile-")]
    assert orphans, "a hard kill must leave the workspace marker for recovery"
    with JobManager(settings):
        pass
    assert [p for p in out.parent.iterdir() if p.name.startswith(".omnifile-")] == []
    with sqlite3.connect(settings.storage.db_path) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert not out.exists()


def test_cli_corrupted_output_is_rebuilt_on_resume(tmp_path: Path) -> None:
    config, env = cli_env(tmp_path, tmp_path / "missing-soffice")
    source = make_png(tmp_path / "photo.png")
    out = tmp_path / "photo.bmp"
    completed = run_cli(
        config, env, "convert", str(source), "--to", "bmp", "-o", str(out), "--json"
    )
    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    out.write_bytes(b"corrupted on disk")
    resumed = run_cli(config, env, "jobs", "resume", payload["job_id"], "--json")
    assert resumed.returncode == 0, resumed.stderr
    body = json.loads(resumed.stdout)
    assert body["status"] == "succeeded"
    assert out.read_bytes().startswith(b"BM")
    shown = json.loads(
        run_cli(config, env, "jobs", "show", payload["job_id"], "--json").stdout
    )
    assert shown["items"][0]["attempts"] == 2
