"""Runner and store edge contracts for error paths and resume logic.

These tests use a substituted route plan and a fake adapter so that every
publish, validation and resume branch runs without external tools. Real
conversions cover the input validation and batch scanning paths.
"""

from __future__ import annotations

import contextlib
import errno
import os
from pathlib import Path

import pytest

from omnifile.adapters.base import AdapterOutcome
from omnifile.config import Settings
from omnifile.errors import (
    CancelledError,
    ConfigChangedError,
    InvalidInputError,
    OutputExistsError,
    ProtectedFileError,
    SecurityError,
    UnsupportedFormatError,
    UsageError,
)
from omnifile.errors import InterruptedError as OmniInterruptedError
from omnifile.formats import extension_for
from omnifile.models import (
    ConversionRequest,
    FormatId,
    JobStatus,
    Lossiness,
    MetadataPreservation,
    OperationKind,
    OverwritePolicy,
    RoutePlan,
    RouteStep,
    ValidationEvidence,
    ValidationLevel,
)
from omnifile.runner import JobManager, _publish_file, _unique_path
from tests.helpers import make_jpg, make_png, request, write


def _plan(
    adapter_id: str,
    target: FormatId,
    *,
    steps: list[RouteStep] | None = None,
    lossiness: Lossiness = Lossiness.LOSSLESS,
    metadata: MetadataPreservation = MetadataPreservation.PARTIAL,
    allowed: bool = True,
    explanation: str = "",
) -> RoutePlan:
    step = RouteStep(
        adapter_id=adapter_id,
        capability_id=f"fake:{target.value}",
        source_format=FormatId.PNG,
        target_format=target,
        operation_kind=OperationKind.BINARY_CONVERSION,
        lossiness=lossiness,
        metadata_preservation=metadata,
    )
    return RoutePlan(
        source_format=FormatId.PNG,
        target_format=target,
        steps=[step] if steps is None else steps,
        lossiness=lossiness,
        metadata_preservation=metadata,
        allowed=allowed,
        explanation=explanation,
    )


def _install_plan(monkeypatch: pytest.MonkeyPatch, plan: RoutePlan) -> None:
    import omnifile.runner as runner_module

    monkeypatch.setattr(runner_module, "plan_route", lambda *a, **k: plan)
    monkeypatch.setattr(runner_module, "estimate_route", lambda p, **k: p)


class _FakeAdapter:
    adapter_id = "fake"

    def __init__(self, produce, validate=None) -> None:
        self._produce = produce
        self._validate = validate

    def release(self) -> None:
        return None

    def convert(self, conversion_request, step, ctx) -> AdapterOutcome:
        return self._produce(conversion_request, step, ctx)

    def validate(self, path, target, conversion_request) -> ValidationEvidence:
        if self._validate is not None:
            return self._validate(path, target, conversion_request)
        return ValidationEvidence(
            level=ValidationLevel.REOPEN,
            validator="fake",
            passed=True,
            details={},
        )


def _copy_png(source: Path, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(source.read_bytes())
    return dest


def _run_fake(
    manager: JobManager,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    source: Path,
    *,
    name: str = "out",
    target: FormatId = FormatId.PNG,
    adapter_id: str = "fake",
    produce,
    validate=None,
    plan: RoutePlan | None = None,
    input_path: Path | None = None,
    overwrite: OverwritePolicy = OverwritePolicy.ERROR,
    install: bool = True,
    register: bool = True,
):
    out = tmp_path / "out" / f"{name}.{extension_for(target)}"
    if install:
        _install_plan(monkeypatch, plan or _plan(adapter_id, target))
    if register and adapter_id not in manager._adapters:
        manager._adapters[adapter_id] = _FakeAdapter(produce, validate)
    req = request(input_path or source, target, out, overwrite=overwrite)
    return manager.run_file(req), out


def test_fake_route_rejects_bad_adapter_outcomes(
    manager, tmp_path, monkeypatch
) -> None:
    source = make_png(tmp_path / "source.png")

    def ok(request_obj, step, ctx):
        return AdapterOutcome(
            files=[_copy_png(source, ctx.workspace / "result.png")],
        )

    # Adapter produced no files.
    result, _ = _run_fake(
        manager,
        monkeypatch,
        tmp_path,
        source,
        name="empty",
        adapter_id="fake-empty",
        produce=lambda r, s, c: AdapterOutcome(files=[]),
    )
    assert result.status == JobStatus.FAILED
    assert "produced no output file" in result.errors[0].message

    # Adapter reported a file that does not exist.
    result, _ = _run_fake(
        manager,
        monkeypatch,
        tmp_path,
        source,
        name="missing-out",
        adapter_id="fake-missing",
        produce=lambda r, s, c: AdapterOutcome(files=[c.workspace / "gone.png"]),
    )
    assert result.status == JobStatus.FAILED
    assert "output file is missing" in result.errors[0].message

    # Plan names an unregistered adapter.
    result, _ = _run_fake(
        manager,
        monkeypatch,
        tmp_path,
        source,
        name="ghost",
        adapter_id="ghost",
        produce=ok,
        register=False,
    )
    assert result.status == JobStatus.FAILED
    assert "Adapter is not registered: ghost" in result.errors[0].message

    # Plan with no steps.
    result, _ = _run_fake(
        manager,
        monkeypatch,
        tmp_path,
        source,
        name="no-steps",
        produce=ok,
        plan=_plan("fake", FormatId.PNG, steps=[]),
    )
    assert result.status == JobStatus.FAILED
    assert "Route has no steps" in result.errors[0].message

    # Adapter validates as failed.
    result, _ = _run_fake(
        manager,
        monkeypatch,
        tmp_path,
        source,
        name="bad-validate",
        adapter_id="fake-badval",
        produce=ok,
        validate=lambda p, t, r: ValidationEvidence(
            level=ValidationLevel.REOPEN,
            validator="fake",
            passed=False,
            details={"error": "broken payload"},
        ),
    )
    assert result.status == JobStatus.FAILED
    assert result.errors[0].code == "VALIDATION_FAILED"
    assert "broken payload" in result.errors[0].message

    # Content does not match the target format.
    result, _ = _run_fake(
        manager,
        monkeypatch,
        tmp_path,
        source,
        name="mismatch",
        target=FormatId.BMP,
        adapter_id="fake-mismatch",
        produce=ok,
    )
    assert result.status == JobStatus.FAILED
    assert result.errors[0].code == "VALIDATION_FAILED"
    assert "looks like png" in result.errors[0].message


def test_fake_route_applies_outcome_overrides_and_lossy_gate(
    manager, tmp_path, monkeypatch
) -> None:
    source = make_png(tmp_path / "source.png")

    def produce(request_obj, step, ctx):
        out = _copy_png(source, ctx.workspace / "result.png")
        return AdapterOutcome(
            files=[out],
            lossiness=Lossiness.LOSSY,
            metadata_preservation=MetadataPreservation.FULL,
        )

    plan = _plan(
        "fake-override",
        FormatId.PNG,
        lossiness=Lossiness.LOSSLESS,
        metadata=MetadataPreservation.PARTIAL,
    )
    result, out = _run_fake(
        manager,
        monkeypatch,
        tmp_path,
        source,
        name="override",
        adapter_id="fake-override",
        produce=produce,
        plan=plan,
    )
    assert result.status == JobStatus.SUCCEEDED, result.errors
    assert out.is_file()
    assert result.lossiness == Lossiness.LOSSY
    # The aggregate keeps the weaker metadata preservation value.
    assert result.metadata_preservation == MetadataPreservation.PARTIAL

    # A plan that is not allowed reports its explanation.
    blocked = _plan(
        "fake-blocked", FormatId.PNG, allowed=False, explanation="needs opt-in"
    )
    result, out = _run_fake(
        manager,
        monkeypatch,
        tmp_path,
        source,
        name="blocked",
        adapter_id="fake-blocked",
        produce=produce,
        plan=blocked,
    )
    assert result.status == JobStatus.BLOCKED
    assert "needs opt-in" in result.errors[0].message
    assert not out.exists()


def test_fake_route_publish_race_and_auxiliary_files(
    manager, tmp_path, monkeypatch
) -> None:
    source = make_png(tmp_path / "source.png")

    # Single job: output appears after planning and before publish.
    def write_dest(request_obj, step, ctx):
        out = _copy_png(source, ctx.workspace / "result.png")
        _copy_png(source, Path(request_obj.output))
        return AdapterOutcome(files=[out])

    result, _ = _run_fake(
        manager,
        monkeypatch,
        tmp_path,
        source,
        name="race",
        adapter_id="fake-race",
        produce=write_dest,
    )
    assert result.status == JobStatus.FAILED
    assert result.errors[0].code == "OUTPUT_EXISTS"

    # Auxiliary file outside the job workspace is rejected.
    outside = write(tmp_path / "outside.txt", "escape")

    def aux_outside(request_obj, step, ctx):
        out = _copy_png(source, ctx.workspace / "result.png")
        return AdapterOutcome(files=[out, outside])

    result, _ = _run_fake(
        manager,
        monkeypatch,
        tmp_path,
        source,
        name="aux-outside",
        adapter_id="fake-aux-outside",
        produce=aux_outside,
    )
    assert result.status == JobStatus.FAILED
    assert result.errors[0].code == "SECURITY_VIOLATION"
    assert "Auxiliary output is outside" in result.errors[0].message

    # Existing auxiliary destination: ERROR refuses, RENAME keeps both files.
    aux_dir = tmp_path / "aux-out"
    aux_dir.mkdir()
    write(tmp_path / "out" / "extra.txt", "old")

    def aux_inside(request_obj, step, ctx):
        out = _copy_png(source, ctx.workspace / "result.png")
        aux = write(ctx.workspace / "extra.txt", "new")
        return AdapterOutcome(files=[out, aux])

    result, _ = _run_fake(
        manager,
        monkeypatch,
        tmp_path,
        source,
        name="aux-error",
        adapter_id="fake-aux-error",
        produce=aux_inside,
        overwrite=OverwritePolicy.ERROR,
    )
    assert result.status == JobStatus.FAILED
    assert result.errors[0].code == "OUTPUT_EXISTS"
    assert "Auxiliary output already exists" in result.errors[0].message

    write(aux_dir / "extra.txt", "old")
    renamed_out = aux_dir / "merged.png"
    _install_plan(monkeypatch, _plan("fake-aux-rename", FormatId.PNG))
    manager._adapters["fake-aux-rename"] = _FakeAdapter(aux_inside)
    result = manager.run_file(
        request(source, "png", renamed_out, overwrite=OverwritePolicy.RENAME)
    )
    assert result.status == JobStatus.SUCCEEDED, result.errors
    assert (aux_dir / "extra (1).txt").is_file()
    assert (aux_dir / "extra (1).txt").read_text(encoding="utf-8") == "new"
    assert len(result.outputs) == 2
    assert result.outputs[1].path == str(aux_dir / "extra (1).txt")


def test_batch_publish_race_renames_existing_dest(
    manager, tmp_path, monkeypatch
) -> None:
    source = make_png(tmp_path / "source.png")
    in_dir = tmp_path / "in"
    in_dir.mkdir()
    make_png(in_dir / "source.png")
    out_dir = tmp_path / "out"

    def write_dest(request_obj, step, ctx):
        out = _copy_png(source, ctx.workspace / "result.png")
        _copy_png(source, Path(request_obj.output))
        return AdapterOutcome(files=[out])

    _install_plan(monkeypatch, _plan("fake-batch-race", FormatId.PNG))
    manager._adapters["fake-batch-race"] = _FakeAdapter(write_dest)
    summary = manager.run_batch(
        input_dir=in_dir, target=FormatId.PNG, output_dir=out_dir
    )
    assert summary.status == JobStatus.SUCCEEDED, summary.items[0].errors
    assert (out_dir / "source (1).png").is_file()


def test_keep_temp_workspace_and_creation_errors(
    tmp_path, registry, monkeypatch
) -> None:
    import omnifile.runner as runner_module

    source = make_png(tmp_path / "source.png")
    keep_settings = Settings(
        storage={
            "db_path": str(tmp_path / "keep" / "jobs.sqlite"),
            "artifacts_dir": str(tmp_path / "keep" / "artifacts"),
            "probe_cache_ttl_seconds": 0,
        },
        conversion={"keep_temp": True},
    )
    with JobManager(keep_settings, registry=registry) as manager:
        out = tmp_path / "out" / "source.bmp"
        result = manager.run_file(request(source, "bmp", out))
        assert result.status == JobStatus.SUCCEEDED, result.errors
        assert manager.store.list_workspaces() == []
    kept = [p for p in out.parent.iterdir() if p.name.startswith(".omnifile-")]
    assert len(kept) == 1
    assert (kept[0] / "step1").is_dir()

    error_settings = Settings(
        storage={
            "db_path": str(tmp_path / "err" / "jobs.sqlite"),
            "artifacts_dir": str(tmp_path / "err" / "artifacts"),
            "probe_cache_ttl_seconds": 0,
        },
        resources={"timeout_seconds": 30.0, "probe_timeout_seconds": 5.0},
    )

    def fake_mkdtemp(*args, **kwargs):
        raise OSError(errno.ENOSPC, "No space left on device")

    with JobManager(error_settings, registry=registry) as manager:
        with monkeypatch.context() as patch:
            patch.setattr(runner_module.tempfile, "mkdtemp", fake_mkdtemp)
            result = manager.run_file(
                request(source, "bmp", tmp_path / "err" / "out1.bmp")
            )
        assert result.status == JobStatus.FAILED
        assert result.errors[0].code == "DISK_FULL"

        def io_mkdtemp(*args, **kwargs):
            raise OSError(errno.EIO, "I/O error")

        with monkeypatch.context() as patch:
            patch.setattr(runner_module.tempfile, "mkdtemp", io_mkdtemp)
            result = manager.run_file(
                request(source, "bmp", tmp_path / "err" / "out2.bmp")
            )
        assert result.status == JobStatus.FAILED
        assert result.errors[0].code == "INTERNAL_ERROR"

        def broken_mkdtemp(*args, **kwargs):
            raise RuntimeError("workspace failed")

        with monkeypatch.context() as patch:
            patch.setattr(runner_module.tempfile, "mkdtemp", broken_mkdtemp)
            result = manager.run_file(
                request(source, "bmp", tmp_path / "err" / "out3.bmp")
            )
        assert result.status == JobStatus.FAILED
        assert result.errors[0].code == "INTERNAL_ERROR"
        assert "workspace failed" in result.errors[0].message


def test_input_validation_errors_and_directory_output(
    manager, tmp_path, registry
) -> None:
    source = make_png(tmp_path / "source.png")
    target = tmp_path / "out.bmp"

    folder = tmp_path / "folder"
    folder.mkdir()
    result = manager.run_file(request(folder, "bmp", target))
    assert result.status == JobStatus.FAILED
    assert result.errors[0].code == "INVALID_INPUT"
    assert "not a regular file" in result.errors[0].message

    empty = write(tmp_path / "empty.png", b"")
    result = manager.run_file(request(empty, "bmp", target))
    assert result.status == JobStatus.FAILED
    assert result.errors[0].code == "INVALID_INPUT"
    assert "empty" in result.errors[0].message

    unknown = write(tmp_path / "unknown.bin", bytes(range(256)) * 8)
    result = manager.run_file(request(unknown, "bmp", target))
    assert result.status == JobStatus.BLOCKED
    assert result.errors[0].code == "UNSUPPORTED_FORMAT"

    small = Settings(
        storage={
            "db_path": str(tmp_path / "small" / "jobs.sqlite"),
            "artifacts_dir": str(tmp_path / "small" / "artifacts"),
            "probe_cache_ttl_seconds": 0,
        },
        resources={"max_file_size": 10, "timeout_seconds": 30.0},
    )
    with JobManager(small, registry=registry) as limited:
        result = limited.run_file(request(source, "bmp", target))
    assert result.status == JobStatus.FAILED
    assert result.errors[0].code == "SECURITY_VIOLATION"
    assert "exceeds the configured size limit" in result.errors[0].message

    # A trailing separator selects a directory output with the input stem.
    out_dir = tmp_path / "dir-out"
    result = manager.run_file(request(source, "bmp", f"{out_dir}{os.sep}"))
    assert result.status == JobStatus.SUCCEEDED, result.errors
    assert result.outputs[0].path == str((out_dir / "source.bmp").resolve())


def test_batch_usage_errors_scan_filters_and_blocked_status(
    manager, tmp_path, monkeypatch
) -> None:
    import omnifile.runner as runner_module

    with pytest.raises(UsageError):
        manager.run_batch(
            input_dir=tmp_path / "missing-dir",
            target=FormatId.BMP,
            output_dir=tmp_path / "out",
        )

    empty = tmp_path / "empty-dir"
    empty.mkdir()
    with pytest.raises(UsageError):
        manager.run_batch(
            input_dir=empty, target=FormatId.BMP, output_dir=tmp_path / "out"
        )
    with pytest.raises(SecurityError):
        manager.run_batch(input_dir=empty, target=FormatId.BMP, output_dir=empty)

    blocked_dir = tmp_path / "blocked-in"
    write(blocked_dir / "unknown.bin", bytes(range(256)) * 4)
    summary = manager.run_batch(
        input_dir=blocked_dir, target=FormatId.BMP, output_dir=tmp_path / "blocked-out"
    )
    assert summary.status == JobStatus.BLOCKED
    assert summary.failed == 1

    scan_dir = tmp_path / "scan"
    scan_dir.mkdir()
    make_png(scan_dir / "a.png")
    write(scan_dir / ".hidden.png", (scan_dir / "a.png").read_bytes())
    write(scan_dir / "__pycache__" / "cached.png", (scan_dir / "a.png").read_bytes())
    with contextlib.suppress(OSError):
        (scan_dir / "link.png").symlink_to(scan_dir / "a.png")
    write(scan_dir / "deny" / "secret.png", (scan_dir / "a.png").read_bytes())
    nested_dir = scan_dir / "nested"
    nested_dir.mkdir()
    make_png(nested_dir / "b.png")

    real_scandir = os.scandir

    def guarded_scandir(path):
        if not isinstance(path, int) and Path(path).name == "deny":
            raise PermissionError(13, "denied", str(path))
        return real_scandir(path)

    with monkeypatch.context() as patch:
        patch.setattr(runner_module.os, "scandir", guarded_scandir)
        summary = manager.run_batch(
            input_dir=scan_dir, target=FormatId.BMP, output_dir=tmp_path / "scan-out"
        )
    assert summary.total == 2
    assert summary.succeeded == 2
    assert (tmp_path / "scan-out" / "a.bmp").is_file()
    assert (tmp_path / "scan-out" / "nested" / "b.bmp").is_file()

    dup_dir = tmp_path / "dup-in"
    dup_dir.mkdir()
    make_png(dup_dir / "same.png")
    make_jpg(dup_dir / "same.jpg")
    dup_out = tmp_path / "dup-out"
    summary = manager.run_batch(
        input_dir=dup_dir, target=FormatId.BMP, output_dir=dup_out
    )
    assert summary.succeeded == 2
    assert (dup_out / "same.bmp").is_file()
    assert (dup_out / "same (1).bmp").is_file()

    def interrupted(*args, **kwargs):
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(manager, "_run_item", interrupted)
        summary = manager.run_batch(
            input_dir=dup_dir, target=FormatId.BMP, output_dir=tmp_path / "int-out"
        )
    assert summary.status == JobStatus.CANCELLED
    assert summary.failed == 2


def test_resume_errors_and_interrupt_paths(manager, tmp_path, monkeypatch) -> None:
    with pytest.raises(UsageError):
        manager.resume_job("no-such-job")

    source = make_png(tmp_path / "source.png")
    out = tmp_path / "out.bmp"
    req = request(source, "bmp", out, overwrite=OverwritePolicy.ERROR)
    manager.store.create_job(
        job_id="no-items",
        kind="single",
        target=FormatId.BMP,
        request_json=req.model_dump_json(),
        allow_lossy=False,
        overwrite=OverwritePolicy.ERROR,
        output_dir=str(tmp_path),
        config_hash=None,
    )
    with pytest.raises(UsageError):
        manager.resume_job("no-items")

    missing = tmp_path / "absent.png"
    manager.store.create_job(
        job_id="missing-input",
        kind="single",
        target=FormatId.BMP,
        request_json=req.model_dump_json(),
        allow_lossy=False,
        overwrite=OverwritePolicy.ERROR,
        output_dir=str(tmp_path),
        config_hash=None,
    )
    manager.store.add_item("missing-input", 0, str(missing), output_path=str(out))
    with pytest.raises(InvalidInputError):
        manager.resume_job("missing-input")

    # KeyboardInterrupt in a resumed single job becomes INTERRUPTED.
    manager.store.create_job(
        job_id="interrupt-single",
        kind="single",
        target=FormatId.BMP,
        request_json=req.model_dump_json(),
        allow_lossy=False,
        overwrite=OverwritePolicy.ERROR,
        output_dir=str(tmp_path),
        config_hash=None,
    )
    manager.store.add_item("interrupt-single", 0, str(source), output_path=str(out))

    def raise_interrupt(*args, **kwargs):
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(manager, "_run_item", raise_interrupt)
        result = manager.resume_job("interrupt-single")
    assert result.status == JobStatus.INTERRUPTED
    assert result.errors[0].code == "INTERRUPTED"

    # An unexpected error becomes a FAILED result, not an exception.
    manager.store.create_job(
        job_id="crash-single",
        kind="single",
        target=FormatId.BMP,
        request_json=req.model_dump_json(),
        allow_lossy=False,
        overwrite=OverwritePolicy.ERROR,
        output_dir=str(tmp_path),
        config_hash=None,
    )
    manager.store.add_item("crash-single", 0, str(source), output_path=str(out))

    def raise_runtime(*args, **kwargs):
        raise RuntimeError("adapter crashed")

    with monkeypatch.context() as patch:
        patch.setattr(manager, "_run_item", raise_runtime)
        result = manager.resume_job("crash-single")
    assert result.status == JobStatus.FAILED
    assert result.errors[0].code == "INTERNAL_ERROR"


def test_resume_batch_per_item_outcomes_and_cancel(
    manager, tmp_path, monkeypatch
) -> None:
    in_dir = tmp_path / "in"
    in_dir.mkdir()
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    a = make_png(in_dir / "a.png")
    b = make_png(in_dir / "b.png")
    c = make_png(in_dir / "c.png")
    d = make_png(in_dir / "d.png")
    base = ConversionRequest(
        input=str(in_dir),
        target=FormatId.PNG,
        options={},
        overwrite=OverwritePolicy.ERROR,
    )

    def make_batch_job(job_id: str) -> None:
        manager.store.create_job(
            job_id=job_id,
            kind="batch",
            target=FormatId.PNG,
            request_json=base.model_dump_json(),
            allow_lossy=False,
            overwrite=OverwritePolicy.ERROR,
            output_dir=str(out_dir),
            config_hash=None,
        )

    # Job 1: succeeded item with a missing output reruns; missing input, changed
    # input and a missing output path are reported per item.
    make_batch_job("batch-1")
    manager.store.add_item(
        "batch-1",
        0,
        str(a),
        status=JobStatus.SUCCEEDED,
        output_path=str(out_dir / "a.png"),
    )
    manager.store.add_item(
        "batch-1",
        1,
        str(tmp_path / "missing.png"),
        output_path=str(out_dir / "missing.png"),
    )
    manager.store.add_item("batch-1", 2, str(b), output_path=str(out_dir / "b.png"))
    manager.store.update_item("batch-1", 2, input_sha256="0" * 64)
    manager.store.add_item(
        "batch-1", 3, str(c), status=JobStatus.QUEUED, output_path=None
    )

    def produce(request_obj, step, ctx):
        out = _copy_png(Path(request_obj.input), ctx.workspace / "result.png")
        return AdapterOutcome(files=[out])

    _install_plan(monkeypatch, _plan("fake-resume", FormatId.PNG))
    manager._adapters["fake-resume"] = _FakeAdapter(produce)
    summary = manager.resume_job("batch-1")
    assert summary.total == 4
    statuses = [item.status for item in summary.items]
    assert statuses == [
        JobStatus.SUCCEEDED,
        JobStatus.FAILED,
        JobStatus.FAILED,
        JobStatus.SUCCEEDED,
    ]
    assert summary.items[1].errors[0].code == "INVALID_INPUT"
    assert summary.items[2].errors[0].code == "INPUT_CHANGED"
    assert (out_dir / "a.png").is_file()
    assert (out_dir / "c.png").is_file()

    # Job 2: cancel requested during the first rerun cancels the second item.
    make_batch_job("batch-2")
    manager.store.add_item("batch-2", 0, str(a), output_path=str(out_dir / "a2.png"))
    manager.store.add_item("batch-2", 1, str(b), output_path=str(out_dir / "b2.png"))

    def produce_then_cancel(request_obj, step, ctx):
        outcome = produce(request_obj, step, ctx)
        manager.store.request_cancel(ctx.job_id)
        return outcome

    manager._adapters["fake-rcancel"] = _FakeAdapter(produce_then_cancel)
    _install_plan(monkeypatch, _plan("fake-rcancel", FormatId.PNG))
    manager._adapters["fake-rcancel"] = _FakeAdapter(produce_then_cancel)
    summary = manager.resume_job("batch-2")
    assert summary.status == JobStatus.CANCELLED
    assert [item.status for item in summary.items] == [JobStatus.SUCCEEDED]
    assert summary.cancelled == 1
    assert (out_dir / "a2.png").is_file()
    assert not (out_dir / "b2.png").exists()

    # Job 3: KeyboardInterrupt marks the batch cancelled and the item interrupted.
    make_batch_job("batch-3")
    manager.store.add_item("batch-3", 0, str(d), output_path=str(out_dir / "d.png"))

    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(manager, "_run_item", interrupt)
        summary = manager.resume_job("batch-3")
    assert summary.status == JobStatus.CANCELLED
    assert summary.items[0].status == JobStatus.INTERRUPTED

    # Job 4: an unexpected error marks the item failed.
    make_batch_job("batch-4")
    manager.store.add_item("batch-4", 0, str(d), output_path=str(out_dir / "d4.png"))

    def crash(*args, **kwargs):
        raise RuntimeError("batch crash")

    with monkeypatch.context() as patch:
        patch.setattr(manager, "_run_item", crash)
        summary = manager.resume_job("batch-4")
    assert summary.items[0].status == JobStatus.FAILED
    assert summary.items[0].errors[0].code == "INTERNAL_ERROR"


def test_resume_refuses_changed_config_hash(manager, tmp_path) -> None:
    source = make_png(tmp_path / "source.png")
    req = request(source, "bmp", tmp_path / "out.bmp", overwrite=OverwritePolicy.ERROR)
    manager.store.create_job(
        job_id="changed",
        kind="single",
        target=FormatId.BMP,
        request_json=req.model_dump_json(),
        allow_lossy=False,
        overwrite=OverwritePolicy.ERROR,
        output_dir=str(tmp_path),
        config_hash="stale-hash",
    )
    manager.store.add_item("changed", 0, str(source))
    with pytest.raises(ConfigChangedError):
        manager.resume_job("changed")


def test_error_result_mapping_and_publish_helpers(tmp_path, monkeypatch) -> None:
    import omnifile.runner as runner_module

    req = request("x.png", "png")
    error_result = JobManager._error_result
    assert error_result("j", req, CancelledError("stop")).status == (
        JobStatus.CANCELLED
    )
    assert error_result("j", req, OmniInterruptedError("stop")).status == (
        JobStatus.INTERRUPTED
    )
    assert error_result("j", req, ProtectedFileError("secret")).status == (
        JobStatus.BLOCKED
    )
    assert error_result("j", req, UnsupportedFormatError("unknown")).status == (
        JobStatus.BLOCKED
    )
    crash = error_result("j", req, RuntimeError("boom"))
    assert crash.status == JobStatus.FAILED
    assert crash.errors[0].code == "INTERNAL_ERROR"

    # A missing workspace and a symlink workspace are left alone.
    runner_module._rmtree_quiet(tmp_path / "not-there")
    real = write(tmp_path / "real.txt", "keep")
    link = tmp_path / "link"
    try:
        link.symlink_to(real)
    except OSError:
        link = None
    if link is not None:
        runner_module._rmtree_quiet(link)
        assert link.is_symlink() and real.is_file()

    # A cross-device publish removes its temporary copy when the second
    # replace fails.
    src = write(tmp_path / "src.bin", b"payload")
    dst = tmp_path / "dst.bin"

    def always_exdev(first, second):
        raise OSError(errno.EXDEV, "Invalid cross-device link")

    with monkeypatch.context() as patch:
        patch.setattr(runner_module.os, "replace", always_exdev)
        with pytest.raises(OSError):
            _publish_file(src, dst)
    assert list(tmp_path.glob(".omnifile-publish-*.tmp")) == []

    # Suffix exhaustion raises OutputExistsError instead of looping forever.
    target = write(tmp_path / "dup.bmp", b"BM")
    with monkeypatch.context() as patch:
        patch.setattr(Path, "exists", lambda self: True)
        with pytest.raises(OutputExistsError):
            _unique_path(target)


def test_store_owner_helpers_and_corrupt_request_row(manager, monkeypatch) -> None:
    import omnifile.store as store_module

    assert store_module.job_owner_state(None, "host") == "dead"
    assert store_module.job_owner_state(123, "other-host") == "unknown"
    assert store_module._same_host("", "host") is True
    assert store_module._pid_alive(os.getpid()) is True

    with monkeypatch.context() as patch:
        patch.setattr(store_module, "process_info", lambda pid: (True, "start-b"))
        assert store_module.job_owner_state(123, None, "start-a") == "dead"

    with monkeypatch.context() as patch:
        patch.setattr(store_module, "process_info", lambda pid: (True, None))
        assert store_module.job_owner_state(123, None, "start-a") == "unknown"

    with pytest.raises(UsageError):
        manager.store.get_request_json("no-such-job")

    manager.store._conn.execute(
        "INSERT INTO jobs(id, kind, status, target, request_json, allow_lossy, "
        "overwrite, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ("corrupt", "single", "queued", "png", "not-json", 0, "error", "t", "t"),
    )
    job = manager.store.get_job("corrupt")
    assert job is not None and job.options == {}
