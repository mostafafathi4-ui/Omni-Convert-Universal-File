from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path

import pytest

from omnifile.config import Settings
from omnifile.errors import ConfigChangedError, InputChangedError, ToolTimeoutError
from omnifile.models import FormatId, JobStatus
from omnifile.runner import JobManager, exit_code_for_result
from omnifile.verify import sha256_file
from tests.helpers import make_png, request, write


def test_single_job_persists_report_and_store(manager, tmp_path: Path) -> None:
    source = make_png(tmp_path / "source.png")
    out = tmp_path / "out" / "source.bmp"
    result = manager.run_file(request(source, "bmp", out))
    assert result.status == JobStatus.SUCCEEDED
    assert result.report_path and Path(result.report_path).is_file()
    report = json.loads(Path(result.report_path).read_text(encoding="utf-8"))
    assert report["job_id"] == result.job_id
    assert report["status"] == "succeeded"
    assert report["outputs"][0]["path"] == str(out)
    assert report["outputs"][0]["sha256"] == sha256_file(out)
    job = manager.store.get_job(result.job_id)
    assert job is not None and job.status == JobStatus.SUCCEEDED
    item = manager.store.get_items(result.job_id)[0]
    assert item.status == JobStatus.SUCCEEDED
    assert item.output_sha256 == sha256_file(out)
    assert manager.store.count_outputs(result.job_id) == 1
    leftovers = [p for p in out.parent.iterdir() if p.name.startswith(".omnifile-")]
    assert leftovers == []


def test_locked_output_maps_to_output_locked(
    manager, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = make_png(tmp_path / "source.png")
    out = tmp_path / "out" / "source.bmp"
    real_replace = os.replace

    def locked_replace(src, dst):
        if str(dst).endswith(".bmp"):
            err = PermissionError(13, "file is in use", str(dst))
            err.winerror = 32
            raise err
        return real_replace(src, dst)

    monkeypatch.setattr("omnifile.runner.os.replace", locked_replace)
    result = manager.run_file(request(source, "bmp", out))
    assert result.status == JobStatus.FAILED
    assert result.errors[0].code == "OUTPUT_LOCKED"
    assert "locked" in result.errors[0].message
    assert exit_code_for_result(result) == 4
    assert not out.exists()


def test_long_windows_path_maps_to_path_too_long(
    manager, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = make_png(tmp_path / "source.png")
    out = tmp_path / "out" / "source.bmp"
    real_replace = os.replace

    def long_replace(src, dst):
        if str(dst).endswith(".bmp"):
            err = OSError(206, "file name too long", str(dst))
            err.winerror = 206
            raise err
        return real_replace(src, dst)

    monkeypatch.setattr("omnifile.runner.os.replace", long_replace)
    result = manager.run_file(request(source, "bmp", out))
    assert result.status == JobStatus.FAILED
    assert result.errors[0].code == "PATH_TOO_LONG"
    assert "shorter output folder" in result.errors[0].message
    assert exit_code_for_result(result) == 4
    assert not out.exists()


def test_input_equals_output_is_refused(manager, tmp_path: Path) -> None:
    source = make_png(tmp_path / "source.png")
    original = source.read_bytes()
    result = manager.run_file(request(source, "bmp", source))
    assert result.status == JobStatus.FAILED
    assert result.errors[0].code == "SECURITY_VIOLATION"
    assert exit_code_for_result(result) == 6
    assert source.read_bytes() == original


def test_allowed_roots_block_outside_paths(tmp_path: Path, registry) -> None:
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    outside = make_png(tmp_path / "outside.png")
    settings = Settings(
        storage={
            "db_path": str(tmp_path / "state.sqlite"),
            "artifacts_dir": str(tmp_path / "artifacts"),
        },
        security={"allowed_roots": [str(allowed)]},
    )
    with JobManager(settings, registry=registry) as manager:
        result = manager.run_file(request(outside, "bmp", allowed / "out.bmp"))
        assert result.status == JobStatus.FAILED
        assert result.errors[0].code == "SECURITY_VIOLATION"
        assert not (allowed / "out.bmp").exists()


def test_default_output_path_and_parent_creation(manager, tmp_path: Path) -> None:
    source = make_png(tmp_path / "source.png")
    result = manager.run_file(request(source, "bmp"))
    assert result.status == JobStatus.SUCCEEDED
    assert result.outputs[0].path == str((tmp_path / "source.bmp").resolve())

    nested = tmp_path / "new" / "dir" / "x.bmp"
    result = manager.run_file(request(source, "bmp", nested))
    assert result.status == JobStatus.SUCCEEDED
    assert nested.is_file()


def test_batch_isolates_failures_and_writes_manifest(manager, tmp_path: Path) -> None:
    in_dir = tmp_path / "in"
    (in_dir / "nested").mkdir(parents=True)
    make_png(in_dir / "a.png")
    make_png(in_dir / "nested" / "b.png")
    write(in_dir / "unknown.bin", bytes(range(256)) * 4)
    write(in_dir / "notes.md", "# Hello\n\nSome text.\n")
    out_dir = tmp_path / "out"
    summary = manager.run_batch(
        input_dir=in_dir, target=FormatId.BMP, output_dir=out_dir
    )
    assert summary.status == JobStatus.FAILED
    assert summary.total == 4
    assert summary.succeeded == 2
    assert summary.failed == 2
    assert (out_dir / "a.bmp").is_file()
    assert (out_dir / "nested" / "b.bmp").is_file()
    assert summary.manifest_path and Path(summary.manifest_path).is_file()
    manifest = json.loads(Path(summary.manifest_path).read_text(encoding="utf-8"))
    assert manifest["total"] == 4
    statuses = sorted(item["status"] for item in manifest["items"])
    assert statuses == ["blocked", "blocked", "succeeded", "succeeded"]
    for item in manifest["items"]:
        assert item["input_sha256"]
        if item["status"] == "succeeded":
            assert item["output_sha256"]
    report = json.loads(Path(summary.report_path).read_text(encoding="utf-8"))
    assert report["kind"] == "batch"
    assert report["manifest_path"] == summary.manifest_path

    # A second batch never overwrites earlier outputs; it renames them.
    second = manager.run_batch(
        input_dir=in_dir, target=FormatId.BMP, output_dir=out_dir
    )
    assert second.succeeded == 2
    assert (out_dir / "a (1).bmp").is_file()
    assert (out_dir / "nested" / "b (1).bmp").is_file()


def test_batch_output_inside_input_is_excluded(manager, tmp_path: Path) -> None:
    in_dir = tmp_path / "in"
    in_dir.mkdir()
    make_png(in_dir / "a.png")
    out_dir = in_dir / "out"
    first = manager.run_batch(input_dir=in_dir, target=FormatId.BMP, output_dir=out_dir)
    assert first.total == 1 and first.succeeded == 1
    second = manager.run_batch(
        input_dir=in_dir, target=FormatId.BMP, output_dir=out_dir
    )
    assert second.total == 1 and second.succeeded == 1
    assert (out_dir / "a (1).bmp").is_file()


def test_batch_output_same_as_input_is_refused(manager, tmp_path: Path) -> None:
    from omnifile.errors import SecurityError

    in_dir = tmp_path / "in"
    in_dir.mkdir()
    make_png(in_dir / "a.png")
    with pytest.raises(SecurityError):
        manager.run_batch(input_dir=in_dir, target=FormatId.BMP, output_dir=in_dir)


def test_batch_non_recursive_skips_nested(manager, tmp_path: Path) -> None:
    in_dir = tmp_path / "in"
    (in_dir / "nested").mkdir(parents=True)
    make_png(in_dir / "a.png")
    make_png(in_dir / "nested" / "b.png")
    summary = manager.run_batch(
        input_dir=in_dir,
        target=FormatId.BMP,
        output_dir=tmp_path / "out",
        recursive=False,
    )
    assert summary.total == 1
    assert summary.succeeded == 1


def test_cancel_token_is_wired_to_store(manager, tmp_path: Path) -> None:
    from omnifile.errors import CancelledError

    manager.store.create_job(
        job_id="cancel-me",
        kind="single",
        target=FormatId.BMP,
        request_json="{}",
        allow_lossy=False,
        overwrite=value_error_policy(),
        output_dir=None,
        config_hash=None,
    )
    token = manager._make_cancel_token("cancel-me")
    assert token.is_set() is False
    assert manager.request_cancel("cancel-me") is True
    assert token.is_set() is True
    with pytest.raises(CancelledError):
        token.raise_if_cancelled()


def value_error_policy():
    from omnifile.models import OverwritePolicy

    return OverwritePolicy.ERROR


def test_single_resume_reuses_valid_output_and_reruns_deleted(
    manager, tmp_path: Path
) -> None:
    source = make_png(tmp_path / "source.png")
    out = tmp_path / "source.bmp"
    result = manager.run_file(request(source, "bmp", out))
    assert result.status == JobStatus.SUCCEEDED

    reused = manager.resume_job(result.job_id)
    assert reused.status == JobStatus.SUCCEEDED
    assert reused.job_id == result.job_id
    assert manager.store.get_items(result.job_id)[0].attempts == 1

    out.unlink()
    rerun = manager.resume_job(result.job_id)
    assert rerun.status == JobStatus.SUCCEEDED
    assert out.is_file()
    item = manager.store.get_items(result.job_id)[0]
    assert item.attempts == 2
    assert item.status == JobStatus.SUCCEEDED


def test_single_resume_refuses_changed_input(manager, tmp_path: Path) -> None:
    source = make_png(tmp_path / "source.png")
    out = tmp_path / "source.bmp"
    result = manager.run_file(request(source, "bmp", out))
    out.unlink()
    make_png(source, color=(1, 2, 3))
    with pytest.raises(InputChangedError):
        manager.resume_job(result.job_id)


def test_batch_resume_after_interruption(manager, tmp_path: Path) -> None:
    in_dir = tmp_path / "in"
    in_dir.mkdir()
    for name in ("a", "b", "c"):
        make_png(in_dir / f"{name}.png")
    out_dir = tmp_path / "out"
    summary = manager.run_batch(
        input_dir=in_dir, target=FormatId.BMP, output_dir=out_dir
    )
    assert summary.succeeded == 3
    # Simulate a crash: item "c" never finished and its report is gone.
    (out_dir / "c.bmp").unlink()
    manager.store.update_item(summary.job_id, 2, status=JobStatus.INTERRUPTED)
    manager.store.update_job(summary.job_id, status=JobStatus.INTERRUPTED)
    resumed = manager.resume_job(summary.job_id)
    assert resumed.status == JobStatus.SUCCEEDED
    assert (out_dir / "c.bmp").is_file()
    items = manager.store.get_items(summary.job_id)
    assert items[0].attempts == 1  # reused, not rerun
    assert items[1].attempts == 1
    assert items[2].attempts == 2
    assert all(item.status == JobStatus.SUCCEEDED for item in items)


def test_batch_resume_reports_changed_input(manager, tmp_path: Path) -> None:
    in_dir = tmp_path / "in"
    in_dir.mkdir()
    make_png(in_dir / "a.png")
    make_png(in_dir / "b.png")
    out_dir = tmp_path / "out"
    summary = manager.run_batch(
        input_dir=in_dir, target=FormatId.BMP, output_dir=out_dir
    )
    assert summary.succeeded == 2
    (out_dir / "b.bmp").unlink()
    manager.store.update_item(summary.job_id, 1, status=JobStatus.FAILED)
    make_png(in_dir / "b.png", color=(9, 9, 9))
    resumed = manager.resume_job(summary.job_id)
    assert resumed.status == JobStatus.FAILED
    items = manager.store.get_items(summary.job_id)
    assert items[0].status == JobStatus.SUCCEEDED
    assert items[0].attempts == 1
    assert items[1].status == JobStatus.FAILED
    assert "changed" in (items[1].error or "").lower() or "INPUT_CHANGED" in (
        items[1].error or ""
    )
    assert not (out_dir / "b.bmp").exists()


def test_retry_with_backoff_for_retryable_errors(manager, tmp_path: Path) -> None:
    source = make_png(tmp_path / "source.png")
    out = tmp_path / "source.bmp"
    inner = manager._adapters["pillow"]
    calls = {"count": 0}

    class FlakyAdapter:
        adapter_id = "pillow"

        def convert(self, item_request, step, ctx):
            calls["count"] += 1
            if calls["count"] == 1:
                raise ToolTimeoutError("transient tool timeout")
            return inner.convert(item_request, step, ctx)

        def validate(self, path, target, item_request):
            return inner.validate(path, target, item_request)

        def release(self) -> None:
            pass

    manager._adapters["pillow"] = FlakyAdapter()
    result = manager.run_file(request(source, "bmp", out))
    assert result.status == JobStatus.SUCCEEDED, result.errors
    assert calls["count"] == 2
    assert out.is_file()
    assert result.engine_metadata["retries"] == [{"adapter": "pillow", "attempts": 2}]


def test_non_retryable_error_is_not_retried(manager, tmp_path: Path) -> None:
    from omnifile.errors import ConversionFailedError

    source = make_png(tmp_path / "source.png")
    inner = manager._adapters["pillow"]
    calls = {"count": 0}

    class BrokenAdapter:
        adapter_id = "pillow"

        def convert(self, item_request, step, ctx):
            calls["count"] += 1
            raise ConversionFailedError("bad input")

        def validate(self, path, target, item_request):
            return inner.validate(path, target, item_request)

        def release(self) -> None:
            pass

    manager._adapters["pillow"] = BrokenAdapter()
    result = manager.run_file(request(source, "bmp", tmp_path / "out.bmp"))
    assert result.status == JobStatus.FAILED
    assert calls["count"] == 1


def test_resume_refuses_when_config_changes(
    manager, settings: Settings, tmp_path: Path, registry
) -> None:
    source = make_png(tmp_path / "source.png")
    out = tmp_path / "source.bmp"
    result = manager.run_file(request(source, "bmp", out))
    assert result.status == JobStatus.SUCCEEDED
    out.unlink()
    changed = settings.model_copy(
        update={"docling": settings.docling.model_copy(update={"max_pages": 2})}
    )
    with (
        JobManager(changed, registry=registry) as other,
        pytest.raises(ConfigChangedError) as excinfo,
    ):
        other.resume_job(result.job_id)
    assert excinfo.value.code == "CONFIG_CHANGED"
    assert not out.exists()


def test_resume_refuses_when_tool_version_changes(manager, tmp_path: Path) -> None:
    source = make_png(tmp_path / "source.png")
    out = tmp_path / "source.bmp"
    result = manager.run_file(request(source, "bmp", out))
    assert result.status == JobStatus.SUCCEEDED
    out.unlink()
    probe = manager.registry._probes["pillow"]
    original = probe.version
    probe.version = "0.0.0-changed"
    try:
        with pytest.raises(ConfigChangedError) as excinfo:
            manager.resume_job(result.job_id)
    finally:
        probe.version = original
    assert "changed" in excinfo.value.details["changed"]["pillow"]["current"] or (
        excinfo.value.details["changed"]["pillow"]["current"] == "0.0.0-changed"
    )


def test_profile_changes_quality_and_rejects_unknown(manager, tmp_path: Path) -> None:
    import numpy as np
    from PIL import Image

    x = np.arange(128, dtype=np.int32) * 2 % 256
    grid = (np.add.outer(x, x) % 256).astype(np.uint8)
    wide = grid.astype(np.int32)
    rgb = np.stack([wide, (wide * 5) % 256, (wide * 11) % 256], axis=-1).astype("uint8")
    source = tmp_path / "pattern.png"
    Image.fromarray(rgb, "RGB").save(source, format="PNG")
    economy = tmp_path / "economy.jpg"
    quality = tmp_path / "quality.jpg"
    low = manager.run_file(
        request(source, "jpg", economy, allow_lossy=True, profile="economy")
    )
    high = manager.run_file(
        request(source, "jpg", quality, allow_lossy=True, profile="quality")
    )
    assert low.status == JobStatus.SUCCEEDED and high.status == JobStatus.SUCCEEDED
    assert quality.stat().st_size > economy.stat().st_size

    bad = manager.run_file(
        request(source, "jpg", tmp_path / "bad.jpg", allow_lossy=True, profile="turbo")
    )
    assert bad.status == JobStatus.FAILED
    assert bad.errors[0].code == "USAGE_ERROR"
    assert exit_code_for_result(bad) == 2


def test_job_manager_releases_adapter_resources(settings: Settings, registry) -> None:
    with JobManager(settings, registry=registry) as manager:
        adapter = manager._adapters["docling"]
        adapter._get_converter("DOCX", "native")
        assert adapter._converters
    assert adapter._converters == {}


def test_recovery_marks_running_jobs_interrupted(tmp_path: Path, registry) -> None:
    settings = Settings(
        storage={
            "db_path": str(tmp_path / "state.sqlite"),
            "artifacts_dir": str(tmp_path / "artifacts"),
        }
    )
    source = make_png(tmp_path / "source.png")
    out = tmp_path / "source.bmp"
    with JobManager(settings, registry=registry) as manager:
        result = manager.run_file(request(source, "bmp", out))
        assert result.status == JobStatus.SUCCEEDED
    connection = sqlite3.connect(settings.storage.db_path)
    connection.execute(
        "UPDATE jobs SET status = 'running', owner_pid = NULL, owner_host = NULL "
        "WHERE id = ?",
        (result.job_id,),
    )
    connection.execute(
        "UPDATE job_items SET status = 'running' WHERE job_id = ?", (result.job_id,)
    )
    connection.commit()
    connection.close()
    out.unlink()
    with JobManager(settings, registry=registry) as recovered:
        job = recovered.store.get_job(result.job_id)
        assert job is not None and job.status == JobStatus.INTERRUPTED
        resumed = recovered.resume_job(result.job_id)
        assert resumed.status == JobStatus.SUCCEEDED
        assert out.is_file()


def test_failed_item_keeps_planned_path_and_nested_resume(
    manager: JobManager, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from omnifile.errors import ConversionFailedError

    in_dir = tmp_path / "in"
    (in_dir / "sub").mkdir(parents=True)
    make_png(in_dir / "sub" / "b.png")
    out_dir = tmp_path / "out"
    adapter = manager._adapters["pillow"]
    real_convert = adapter.convert
    calls = {"count": 0}

    def fail_once(item_request, step, ctx):
        calls["count"] += 1
        if calls["count"] == 1:
            raise ConversionFailedError("simulated failure")
        return real_convert(item_request, step, ctx)

    monkeypatch.setattr(adapter, "convert", fail_once)
    summary = manager.run_batch(
        input_dir=in_dir, target=FormatId.BMP, output_dir=out_dir
    )
    assert summary.status == JobStatus.FAILED
    assert summary.failed == 1 and summary.succeeded == 0
    item = manager.store.get_items(summary.job_id)[0]
    expected = out_dir / "sub" / "b.bmp"
    assert item.status == JobStatus.FAILED
    assert item.output_path == str(expected.resolve())

    resumed = manager.resume_job(summary.job_id)
    assert resumed.status == JobStatus.SUCCEEDED
    assert expected.is_file() and expected.read_bytes().startswith(b"BM")
    assert not (out_dir / "b.bmp").exists()


def test_requested_output_path_survives_single_failure(
    manager: JobManager, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from omnifile.errors import ConversionFailedError

    source = make_png(tmp_path / "source.png")
    out = tmp_path / "out" / "source.bmp"
    adapter = manager._adapters["pillow"]
    real_convert = adapter.convert
    calls = {"count": 0}

    def fail_once(item_request, step, ctx):
        calls["count"] += 1
        if calls["count"] == 1:
            raise ConversionFailedError("simulated failure")
        return real_convert(item_request, step, ctx)

    monkeypatch.setattr(adapter, "convert", fail_once)
    failed = manager.run_file(request(source, "bmp", out))
    assert failed.status == JobStatus.FAILED
    item = manager.store.get_items(failed.job_id)[0]
    assert item.output_path == str(out)

    resumed = manager.resume_job(failed.job_id)
    assert resumed.status == JobStatus.SUCCEEDED
    assert out.is_file() and out.read_bytes().startswith(b"BM")


def test_empty_batch_directory_is_refused(manager: JobManager, tmp_path: Path) -> None:
    from omnifile.errors import UsageError

    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(UsageError) as excinfo:
        manager.run_batch(
            input_dir=empty, target=FormatId.BMP, output_dir=tmp_path / "out"
        )
    assert "no files" in excinfo.value.message.lower()
    assert not (tmp_path / "out").exists()


def test_batch_cancel_marks_all_remaining_items_cancelled(
    manager: JobManager, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    in_dir = tmp_path / "in"
    in_dir.mkdir()
    for name in ("a", "b", "c"):
        make_png(in_dir / f"{name}.png")
    adapter = manager._adapters["pillow"]
    real_convert = adapter.convert

    def cancel_after_first(item_request, step, ctx):
        outcome = real_convert(item_request, step, ctx)
        manager.store.request_cancel(ctx.job_id)
        return outcome

    monkeypatch.setattr(adapter, "convert", cancel_after_first)
    summary = manager.run_batch(
        input_dir=in_dir,
        target=FormatId.BMP,
        output_dir=tmp_path / "out",
    )
    assert summary.status == JobStatus.CANCELLED
    assert summary.succeeded == 1
    assert summary.cancelled == 2
    assert summary.failed == 0
    items = manager.store.get_items(summary.job_id)
    assert [item.status for item in items] == [
        JobStatus.SUCCEEDED,
        JobStatus.CANCELLED,
        JobStatus.CANCELLED,
    ]
    assert all(item.status != JobStatus.QUEUED for item in items)


def test_posix_filesystem_errors_map_to_clear_codes(
    manager: JobManager, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import errno

    from omnifile import runner as runner_module

    source = make_png(tmp_path / "source.png")
    real_replace = os.replace
    cases = [
        (PermissionError(errno.EACCES, "Permission denied"), "OUTPUT_ACCESS_DENIED"),
        (OSError(errno.ENAMETOOLONG, "File name too long"), "PATH_TOO_LONG"),
        (OSError(errno.ENOSPC, "No space left on device"), "DISK_FULL"),
    ]
    for index, (error, expected_code) in enumerate(cases):
        out = tmp_path / f"out-{index}.bmp"

        def failing_replace(src, dst, _error=error):
            if str(dst).endswith(".bmp"):
                raise _error
            return real_replace(src, dst)

        monkeypatch.setattr(runner_module.os, "replace", failing_replace)
        result = manager.run_file(request(source, "bmp", out))
        assert result.status == JobStatus.FAILED
        assert result.errors[0].code == expected_code
        assert exit_code_for_result(result) == 4
        assert not out.exists()
        monkeypatch.undo()


def test_invalid_pdf_profile_is_a_usage_error(
    manager: JobManager, tmp_path: Path
) -> None:
    from omnifile.models import ConversionRequest

    source = make_png(tmp_path / "source.png")
    out = tmp_path / "source.bmp"
    bad = manager.run_file(
        ConversionRequest(
            input=str(source),
            target=FormatId.BMP,
            output=str(out),
            pdf_profile="fastest",
        )
    )
    assert bad.status == JobStatus.FAILED
    assert bad.errors[0].code == "USAGE_ERROR"
    assert exit_code_for_result(bad) == 2
    assert not out.exists()


def test_resume_refuses_live_owner_and_recovers_after_exit(
    settings: Settings, registry, tmp_path: Path
) -> None:
    import socket
    import subprocess
    import sys

    from omnifile.errors import UsageError

    source = make_png(tmp_path / "source.png")
    out = tmp_path / "source.bmp"
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        with JobManager(settings, registry=registry) as creator:
            creator.store.create_job(
                job_id="livejob",
                kind="single",
                target=FormatId.BMP,
                request_json=request(source, "bmp", out).model_dump_json(),
                allow_lossy=False,
                overwrite=value_error_policy(),
                output_dir=str(tmp_path),
                config_hash=None,
                owner_pid=child.pid,
                owner_host=socket.gethostname(),
            )
            creator.store.add_item("livejob", 0, str(source), output_path=str(out))
            creator.store.update_job("livejob", status=JobStatus.RUNNING)
            creator.store.update_item("livejob", 0, status=JobStatus.RUNNING)

        # A live owner on this host must not be marked interrupted.
        with JobManager(settings, registry=registry) as live:
            job = live.store.get_job("livejob")
            assert job is not None and job.status == JobStatus.RUNNING
            assert job.owner_pid == child.pid
            assert live.store.get_items("livejob")[0].status == JobStatus.RUNNING
            with pytest.raises(UsageError) as excinfo:
                live.resume_job("livejob")
            assert "still running" in excinfo.value.message.lower()
            assert not out.exists()
    finally:
        if child.poll() is None:
            child.kill()
        child.wait(timeout=10)

    # After the owner exits, recovery marks the job interrupted and resume works.
    with JobManager(settings, registry=registry) as recovered:
        job = recovered.store.get_job("livejob")
        assert job is not None and job.status == JobStatus.INTERRUPTED
        assert recovered.store.get_items("livejob")[0].status == (JobStatus.INTERRUPTED)
        resumed = recovered.resume_job("livejob")
        assert resumed.status == JobStatus.SUCCEEDED
        assert out.is_file() and out.read_bytes().startswith(b"BM")


def test_unicode_space_emoji_and_combining_filename_roundtrip(
    manager: JobManager, tmp_path: Path
) -> None:
    source = tmp_path / "گزارش نهایی ۱ 🚀 e\u0301.png"  # noqa: RUF001 - Persian digit test
    make_png(source)
    out = tmp_path / "خروجی نهایی e\u0301 🚀.bmp"
    result = manager.run_file(request(source, "bmp", out))
    assert result.status == JobStatus.SUCCEEDED, result.errors
    assert out.read_bytes().startswith(b"BM")
    report = json.loads(Path(result.report_path or "").read_text(encoding="utf-8"))
    assert report["outputs"][0]["path"] == str(out)


@pytest.mark.skipif(
    os.name == "nt",
    reason=(
        "Windows long-path policy and NTFS component limits vary by host; "
        "winerror 206 mapping is tested with test_long_windows_path_maps_to_path_too_long"
    ),
)
def test_overlong_filename_fails_cleanly_as_path_too_long(
    manager: JobManager, tmp_path: Path
) -> None:
    source = make_png(tmp_path / "source.png")
    out = tmp_path / ("x" * 300 + ".bmp")
    result = manager.run_file(request(source, "bmp", out))
    assert result.status == JobStatus.FAILED
    assert result.errors[0].code == "PATH_TOO_LONG"
    assert exit_code_for_result(result) == 4
    # A name above NAME_MAX cannot be stat'ed; no entry with that name exists.
    try:
        exists = out.exists()
    except OSError:
        exists = False
    assert not exists


def test_batch_resume_keeps_the_original_quality_profile(
    manager: JobManager, tmp_path: Path
) -> None:
    import numpy as np
    from PIL import Image

    x = np.arange(96, dtype=np.int32) * 2 % 256
    grid = (np.add.outer(x, x) % 256).astype(np.uint8)
    wide = grid.astype(np.int32)
    rgb = np.stack([wide, (wide * 5) % 256, (wide * 11) % 256], axis=-1).astype("uint8")
    in_dir = tmp_path / "in"
    in_dir.mkdir()
    for name in ("a", "b"):
        Image.fromarray(rgb, "RGB").save(in_dir / f"{name}.png", format="PNG")
    out_dir = tmp_path / "out"
    first = manager.run_batch(
        input_dir=in_dir,
        target=FormatId.JPG,
        output_dir=out_dir,
        allow_lossy=True,
        profile="quality",
    )
    assert first.succeeded == 2
    expected = (out_dir / "a.jpg").read_bytes()
    assert (out_dir / "b.jpg").read_bytes() == expected
    (out_dir / "b.jpg").unlink()
    manager.store.update_item(first.job_id, 1, status=JobStatus.FAILED)
    manager.store.update_job(first.job_id, status=JobStatus.INTERRUPTED)
    resumed = manager.resume_job(first.job_id)
    assert resumed.status == JobStatus.SUCCEEDED
    assert (out_dir / "b.jpg").read_bytes() == expected
