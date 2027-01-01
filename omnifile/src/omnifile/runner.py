"""Job manager: single and batch conversion, atomic output, job store, resume."""

from __future__ import annotations

import errno
import hashlib
import json
import os
import shutil
import socket
import tempfile
import time
import uuid
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from omnifile.adapters.base import AdapterContext, CancelToken
from omnifile.config import Settings, default_paths, settings_to_dict
from omnifile.detection import detect_format
from omnifile.errors import (
    CancelledError,
    ConfigChangedError,
    ConversionFailedError,
    DiskFullError,
    InputChangedError,
    InvalidInputError,
    OmniFileError,
    OutputAccessDeniedError,
    OutputExistsError,
    OutputLockedError,
    PathTooLongError,
    ProtectedFileError,
    SecurityError,
    ToolMissingError,
    UnsupportedFormatError,
    UnsupportedRouteError,
    UsageError,
    ValidationFailedError,
)
from omnifile.errors import InterruptedError as OmniInterruptedError
from omnifile.formats import extension_for, get_spec
from omnifile.logging import get_logger, log_event
from omnifile.models import (
    SCHEMA_VERSION,
    ConversionRequest,
    ConversionResult,
    ErrorInfo,
    FormatId,
    JobStatus,
    OutputArtifact,
    OverwritePolicy,
    SourceMetadata,
    Timings,
    ValidationEvidence,
    ValidationLevel,
    WarningInfo,
)
from omnifile.planner import (
    aggregate_lossiness,
    aggregate_metadata,
    estimate_route,
    plan_route,
)
from omnifile.registry import CapabilityRegistry
from omnifile.store import (
    JobStore,
    job_owner_state,
    now_iso,
    process_start_token,
)
from omnifile.verify import sha256_file

_ALIAS_FORMATS = {
    frozenset({FormatId.MD, FormatId.TXT}),
    frozenset({FormatId.ASS, FormatId.SSA}),
    # Ogg Opus shares the Ogg container signature with Ogg Vorbis.
    frozenset({FormatId.OGG, FormatId.OPUS}),
}

# Windows error codes mapped to clear user errors (P15-T03-S02/S03).
_WINERROR_ACCESS_DENIED = 5
_WINERROR_SHARING_VIOLATION = 32
_WINERROR_LOCK_VIOLATION = 33
_WINERROR_INVALID_NAME = 123
_WINERROR_FILENAME_EXCED_RANGE = 206


def _translate_fs_error(
    exc: OSError, path: Path | str | None = None
) -> OmniFileError | None:
    """Map a locked-file or long-path Windows OSError to a clear error."""
    winerror = getattr(exc, "winerror", None)
    target = str(path or getattr(exc, "filename", "") or "")
    if winerror in (
        _WINERROR_ACCESS_DENIED,
        _WINERROR_SHARING_VIOLATION,
        _WINERROR_LOCK_VIOLATION,
    ):
        return OutputLockedError(
            f"Cannot write {target}: the file is locked or access is denied. "
            "Close the program that uses this file (antivirus or a viewer) and "
            "retry, or run 'omnifile jobs resume <job_id>'.",
            details={"path": target, "winerror": winerror, "error": str(exc)},
        )
    if winerror in (_WINERROR_FILENAME_EXCED_RANGE, _WINERROR_INVALID_NAME):
        return PathTooLongError(
            f"Path is too long or has a name that is not valid for Windows: {target}. "
            "Use a shorter output folder or file name.",
            details={"path": target, "winerror": winerror, "error": str(exc)},
        )
    if winerror == 19:
        return OutputAccessDeniedError(
            f"Cannot write {target}: the location is write-protected or read-only. "
            "Choose a writable output folder.",
            details={"path": target, "winerror": winerror, "error": str(exc)},
        )
    if winerror == 112:
        return DiskFullError(
            f"Cannot write {target}: the disk is full. Free space and retry.",
            details={"path": target, "winerror": winerror, "error": str(exc)},
        )
    if exc.errno == errno.ENAMETOOLONG:
        return PathTooLongError(
            f"Path is too long: {target}. Use a shorter output folder or file name.",
            details={"path": target, "errno": exc.errno, "error": str(exc)},
        )
    if isinstance(exc, PermissionError) or exc.errno in (
        errno.EACCES,
        errno.EPERM,
        errno.EROFS,
    ):
        return OutputAccessDeniedError(
            f"Cannot write {target}: permission denied or the location is read-only. "
            "Choose a writable output folder.",
            details={"path": target, "errno": exc.errno, "error": str(exc)},
        )
    if exc.errno == errno.ENOSPC:
        return DiskFullError(
            f"Cannot write {target}: the disk is full. Free space and retry.",
            details={"path": target, "errno": exc.errno, "error": str(exc)},
        )
    return None


def _norm_path(path: Path | str) -> str:
    """Normalize a path for equality checks (case-insensitive on Windows)."""
    return os.path.normcase(os.path.abspath(str(path)))


def _owner_identity() -> tuple[int, str, str | None]:
    pid = os.getpid()
    return pid, socket.gethostname(), process_start_token(pid)


def _rmtree_quiet(path: Path) -> None:
    """Remove a workspace even when a file is read-only (Windows)."""
    if not path.exists() or path.is_symlink():
        return

    def _clear_readonly(func, name: str, _exc: BaseException) -> None:
        try:
            os.chmod(name, 0o700)
            func(name)
        except OSError:
            pass

    shutil.rmtree(path, onexc=_clear_readonly)


def _publish_file(src: Path, dst: Path) -> None:
    """Move a finished output into place, including across volumes."""
    try:
        os.replace(src, dst)
        return
    except OSError as exc:
        cross_device = exc.errno == errno.EXDEV or getattr(exc, "winerror", None) == 17
        if not cross_device:
            raise
    tmp = dst.with_name(f".omnifile-publish-{uuid.uuid4().hex[:10]}.tmp")
    try:
        shutil.copyfile(src, tmp)
        # Windows fsync needs a writable handle; the file is ours and closed.
        with tmp.open("r+b") as handle:
            os.fsync(handle.fileno())
        os.replace(tmp, dst)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


def _backup_path(dst: Path) -> Path:
    return dst.with_name(f".omnifile-backup-{uuid.uuid4().hex[:10]}.tmp")


def _publish_batch(entries: list[tuple[Path, Path]]) -> None:
    """Publish every file or restore the previous state on error.

    Files that already exist are moved to a temporary backup first. If a later
    publish fails, new files are removed and backups are restored. A failure
    never leaves a partial output set behind.
    """
    published: list[tuple[Path, Path | None]] = []
    try:
        for src, dst in entries:
            backup: Path | None = None
            if dst.is_file():
                backup = _backup_path(dst)
                os.replace(dst, backup)
            try:
                _publish_file(src, dst)
            except BaseException:
                if backup is not None:
                    with suppress(OSError):
                        os.replace(backup, dst)
                raise
            published.append((dst, backup))
    except BaseException:
        for dst, backup in reversed(published):
            with suppress(OSError):
                dst.unlink(missing_ok=True)
                if backup is not None:
                    os.replace(backup, dst)
        raise
    for _dst, backup in published:
        if backup is not None:
            with suppress(OSError):
                backup.unlink(missing_ok=True)


@dataclass
class BatchSummary:
    job_id: str
    status: JobStatus
    total: int = 0
    succeeded: int = 0
    failed: int = 0
    cancelled: int = 0
    items: list[ConversionResult] = field(default_factory=list)
    manifest_path: str | None = None
    report_path: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "job_id": self.job_id,
            "kind": "batch",
            "status": self.status.value,
            "total": self.total,
            "succeeded": self.succeeded,
            "failed": self.failed,
            "cancelled": self.cancelled,
            "manifest_path": self.manifest_path,
            "report_path": self.report_path,
            "items": [item.model_dump(mode="json") for item in self.items],
        }


def _unique_path(path: Path) -> Path:
    stem = path.stem
    suffix = path.suffix
    for index in range(1, 10000):
        candidate = path.with_name(f"{stem} ({index}){suffix}")
        if not candidate.exists():
            return candidate
    raise OutputExistsError(f"Cannot find a free output name for {path}")


def _check_allowed_roots(path: Path, roots: list[str] | None) -> None:
    if not roots:
        return
    resolved = path.expanduser().resolve()
    resolved_key = _norm_path(resolved)
    for root in roots:
        root_path = Path(root).expanduser().resolve()
        root_key = _norm_path(root_path)
        if resolved_key == root_key or resolved_key.startswith(root_key + os.sep):
            return
    raise SecurityError(
        "Path is outside the configured allowed roots.",
        details={"path": str(path)},
    )


class JobManager:
    """Execute conversion requests and persist job state."""

    def __init__(
        self,
        settings: Settings,
        *,
        registry: CapabilityRegistry | None = None,
        store: JobStore | None = None,
        use_cache: bool = False,
    ) -> None:
        self.settings = settings
        self.paths = default_paths()
        self.logger = get_logger()
        self._owns_store = store is None
        db_path = (
            Path(settings.storage.db_path)
            if settings.storage.db_path
            else self.paths.data_dir / "jobs.sqlite"
        )
        self.store = store or JobStore(db_path)
        if store is None:
            self.store.recover()
            self._cleanup_orphan_workspaces()
        self.registry = registry or CapabilityRegistry(settings, use_cache=use_cache)
        self.registry.probe_all()
        # Adapters used for execution take their options from this manager's
        # settings. A shared registry keeps the capability and probe cache.
        self._adapters = {}
        for adapter in self.registry.adapters:
            if registry is None:
                self._adapters[adapter.adapter_id] = adapter
            else:
                self._adapters[adapter.adapter_id] = type(adapter)(settings)

    def close(self) -> None:
        for adapter in self._adapters.values():
            adapter.release()
        if self._owns_store:
            self.store.close()

    def _cleanup_orphan_workspaces(self) -> None:
        """Remove workspaces recorded in the store whose owner is dead."""
        for record in self.store.list_workspaces():
            state = job_owner_state(
                record["owner_pid"], record["owner_host"], record["owner_started"]
            )
            if state != "dead":
                continue
            path = Path(record["path"])
            try:
                resolved = path.resolve()
            except OSError:
                continue
            if (
                not resolved.name.startswith(".omnifile-")
                or not resolved.is_dir()
                or path.is_symlink()
                or (hasattr(path, "is_junction") and path.is_junction())
            ):
                continue
            marker = resolved / ".omnifile-workspace.json"
            try:
                meta = json.loads(marker.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if (
                not isinstance(meta, dict)
                or meta.get("schema_version") != 1
                or meta.get("job_id") != record["job_id"]
                or meta.get("path") != str(resolved)
            ):
                continue
            _rmtree_quiet(resolved)
            if not resolved.exists():
                self.store.remove_workspace_by_id(int(record["id"]))

    def _sleep_with_cancel(self, delay: float, cancel: CancelToken) -> None:
        deadline = time.monotonic() + delay
        while time.monotonic() < deadline:
            cancel.raise_if_cancelled()
            time.sleep(min(0.05, max(deadline - time.monotonic(), 0.0)))

    def __enter__(self) -> JobManager:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    # Paths
    def _artifacts_dir(self) -> Path:
        if self.settings.storage.artifacts_dir:
            return Path(self.settings.storage.artifacts_dir)
        return self.paths.artifacts_dir

    def _reports_dir(self) -> Path:
        return self._artifacts_dir() / "reports"

    def _manifests_dir(self) -> Path:
        return self._artifacts_dir() / "manifests"

    def _write_json_atomic(self, path: Path, payload: dict[str, Any]) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )
        tmp.replace(path)
        return path

    def _config_hash(
        self, target: FormatId, options: dict[str, Any], allow_lossy: bool
    ) -> str:
        payload = {
            "settings": settings_to_dict(self.settings),
            "target": target.value,
            "options": options,
            "allow_lossy": allow_lossy,
        }
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
        ).hexdigest()

    def _make_cancel_token(self, job_id: str) -> CancelToken:
        return CancelToken(check=lambda: self.store.is_cancel_requested(job_id))

    def request_cancel(self, job_id: str) -> bool:
        return self.store.request_cancel(job_id)

    # Input and output paths
    def _inspect_input(self, path: Path) -> tuple[SourceMetadata, list[WarningInfo]]:
        if not path.exists():
            raise InvalidInputError(f"Input file not found: {path}")
        if not path.is_file():
            raise InvalidInputError(f"Input is not a regular file: {path}")
        _check_allowed_roots(path, self.settings.security.allowed_roots)
        stat = path.stat()
        if stat.st_size == 0:
            raise InvalidInputError("Input file is empty.")
        if stat.st_size > self.settings.resources.max_file_size:
            raise SecurityError(
                "Input file exceeds the configured size limit.",
                details={
                    "size": stat.st_size,
                    "limit": self.settings.resources.max_file_size,
                },
            )
        detection = detect_format(path)
        if detection.format is None:
            raise UnsupportedFormatError(
                "Cannot detect the input format from content.",
                details={"evidence": detection.evidence},
            )
        spec = get_spec(detection.format)
        metadata = SourceMetadata(
            path=str(path.resolve()),
            filename=path.name,
            size=stat.st_size,
            sha256=sha256_file(path),
            mtime=stat.st_mtime,
            format=detection.format,
            mime=spec.mimes[0] if spec.mimes else None,
            evidence=detection.evidence,
        )
        return metadata, list(detection.warnings)

    def _resolve_output(
        self,
        input_path: Path,
        target: FormatId,
        output: str | None,
        overwrite: OverwritePolicy,
        *,
        batch: bool,
    ) -> Path:
        ext = extension_for(target)
        if output is not None and str(output).strip():
            out = Path(output).expanduser()
            if out.is_dir() or str(output).endswith(("/", os.sep)):
                out = out / f"{input_path.stem}.{ext}"
        else:
            out = input_path.parent / f"{input_path.stem}.{ext}"
        out = out.resolve()
        input_resolved = input_path.expanduser().resolve()
        if _norm_path(out) == _norm_path(input_resolved):
            raise SecurityError(
                "Output path equals the input path; refusing to overwrite the input."
            )
        if out.exists():
            if overwrite == OverwritePolicy.OVERWRITE:
                pass
            elif overwrite == OverwritePolicy.RENAME or batch:
                out = _unique_path(out)
            else:
                raise OutputExistsError(
                    f"Output already exists: {out}. Use --overwrite-policy overwrite or rename."
                )
        return out

    # One conversion item
    def _run_item(
        self,
        job_id: str,
        seq: int,
        request: ConversionRequest,
        *,
        batch: bool,
        cancel: CancelToken,
    ) -> ConversionResult:
        started = time.monotonic()
        stages: dict[str, float] = {}
        input_path = Path(request.input).expanduser()
        try:
            metadata, detection_warnings = self._inspect_input(input_path)
        except OmniFileError:
            # Keep the input fingerprint even when the input is rejected, so
            # the manifest records what was examined.
            if input_path.is_file():
                stat = input_path.stat()
                self.store.update_item(
                    job_id,
                    seq,
                    input_sha256=sha256_file(input_path),
                    input_size=stat.st_size,
                    input_mtime=stat.st_mtime,
                )
            raise
        self.store.update_item(
            job_id,
            seq,
            input_sha256=metadata.sha256,
            input_size=metadata.size,
            input_mtime=metadata.mtime,
        )
        source = metadata.format
        if source is None:
            raise InvalidInputError("Cannot detect the input format from content.")
        if request.profile is not None and request.profile not in (
            "economy",
            "balanced",
            "quality",
        ):
            raise UsageError(
                f"Unknown resource profile: {request.profile!r}. "
                "Use economy, balanced or quality."
            )
        if request.pdf_profile is not None and request.pdf_profile not in (
            "native",
            "standard",
        ):
            raise UsageError(
                f"Unknown PDF profile: {request.pdf_profile!r}. Use native or standard."
            )
        log_event(
            self.logger,
            "item_started",
            job_id=job_id,
            source_format=source.value,
            target_format=request.target.value,
        )
        plan = plan_route(
            self.registry,
            source,
            request.target,
            allow_lossy=request.allow_lossy,
            allow_multistep=self.settings.routing.allow_multistep,
            max_hops=request.max_hops or self.settings.routing.max_hops,
            allow_unverified_direct=self.settings.routing.allow_unverified_direct,
        )
        if plan is None:
            raise UnsupportedRouteError(
                f"No usable route from {source.value} to {request.target.value}.",
                details={
                    "source": source.value,
                    "target": request.target.value,
                    "hint": "Run 'omnifile capabilities' to see available targets.",
                },
            )
        plan = estimate_route(plan, input_size=metadata.size)
        if not plan.allowed:
            raise UnsupportedRouteError(
                plan.explanation or "This route needs explicit lossy opt-in.",
                details={"route": plan.model_dump(mode="json")},
            )
        output_path = self._resolve_output(
            input_path, request.target, request.output, request.overwrite, batch=batch
        )
        _check_allowed_roots(output_path, self.settings.security.allowed_roots)
        workspace_parent = (
            output_path.parent
            if self.settings.conversion.atomic_publish
            else Path(self.settings.conversion.temp_dir or tempfile.gettempdir())
        )
        try:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            workspace_parent.mkdir(parents=True, exist_ok=True)
            workspace = Path(
                tempfile.mkdtemp(prefix=".omnifile-", dir=str(workspace_parent))
            )
            owner_pid, owner_host, owner_started = _owner_identity()
            workspace_path = str(workspace.resolve())
            marker = workspace / ".omnifile-workspace.json"
            marker.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "job_id": job_id,
                        "seq": seq,
                        "path": workspace_path,
                        "owner_pid": owner_pid,
                        "owner_host": owner_host,
                        "owner_started": owner_started,
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            self.store.add_workspace(
                job_id,
                workspace_path,
                seq=seq,
                owner_pid=owner_pid,
                owner_host=owner_host,
                owner_started=owner_started,
            )
        except OSError as exc:
            translated = _translate_fs_error(exc, workspace_parent)
            if translated is not None:
                raise translated from exc
            raise
        except Exception:
            raise
        warnings: list[WarningInfo] = list(detection_warnings)
        engine_metadata: dict[str, Any] = {}
        loss_overrides = []
        meta_overrides = []
        current = input_path
        last_step = None
        last_step_dir: Path | None = None
        aux_files: list[Path] = []
        evidence: ValidationEvidence | None = None
        try:
            for index, step in enumerate(plan.steps, 1):
                cancel.raise_if_cancelled()
                adapter = self._adapters.get(step.adapter_id) or self.registry.adapter(
                    step.adapter_id
                )
                if adapter is None:
                    raise ConversionFailedError(
                        f"Adapter is not registered: {step.adapter_id}"
                    )
                step_dir = workspace / f"step{index}"
                step_dir.mkdir(parents=True, exist_ok=True)
                ctx = AdapterContext(
                    job_id=job_id,
                    workspace=step_dir,
                    settings=self.settings,
                    logger=self.logger,
                    cancel=cancel,
                )
                step_request = request.model_copy(update={"input": str(current)})
                step_started = time.monotonic()
                started_iso = now_iso()
                retries = 0
                while True:
                    try:
                        outcome = adapter.convert(step_request, step, ctx)
                        break
                    except Exception as exc:
                        retryable = isinstance(exc, OmniFileError) and getattr(
                            exc, "retryable", False
                        )
                        if (
                            retryable
                            and retries < self.settings.resources.max_retries
                            and not cancel.is_set()
                        ):
                            retries += 1
                            delay = self.settings.resources.retry_backoff_seconds * (
                                2 ** (retries - 1)
                            )
                            self._sleep_with_cancel(delay, cancel)
                            shutil.rmtree(step_dir, ignore_errors=True)
                            step_dir.mkdir(parents=True, exist_ok=True)
                            continue
                        duration = time.monotonic() - step_started
                        self.store.add_stage(
                            job_id,
                            seq,
                            f"convert:{step.adapter_id}",
                            adapter_id=step.adapter_id,
                            started_at=started_iso,
                            duration_s=duration,
                            status="failed",
                        )
                        self.store.add_adapter_run(
                            job_id,
                            seq,
                            adapter_id=step.adapter_id,
                            version=step.engine_version,
                            started_at=started_iso,
                            duration_s=duration,
                            status="failed",
                            error_code=getattr(exc, "code", type(exc).__name__),
                        )
                        raise
                if retries:
                    retry_log = engine_metadata.setdefault("retries", [])
                    retry_log.append(
                        {
                            "adapter": step.adapter_id,
                            "attempts": retries + 1,
                        }
                    )
                duration = time.monotonic() - step_started
                stages[f"step{index}:{step.adapter_id}"] = duration
                self.store.add_stage(
                    job_id,
                    seq,
                    f"convert:{step.adapter_id}",
                    adapter_id=step.adapter_id,
                    started_at=started_iso,
                    duration_s=duration,
                    status="succeeded",
                )
                self.store.add_adapter_run(
                    job_id,
                    seq,
                    adapter_id=step.adapter_id,
                    version=step.engine_version,
                    started_at=started_iso,
                    duration_s=duration,
                    status="succeeded",
                )
                if not outcome.files:
                    raise ConversionFailedError(
                        f"Adapter {step.adapter_id} produced no output file."
                    )
                current = Path(outcome.files[0])
                if not current.is_file():
                    raise ConversionFailedError(
                        f"Adapter {step.adapter_id} output file is missing."
                    )
                aux_files = [Path(p) for p in outcome.files[1:]]
                last_step_dir = step_dir
                warnings.extend(outcome.warnings)
                engine_metadata.update(outcome.metadata)
                if outcome.lossiness is not None:
                    loss_overrides.append(outcome.lossiness)
                if outcome.metadata_preservation is not None:
                    meta_overrides.append(outcome.metadata_preservation)
                last_step = step
            if last_step is None:
                raise ConversionFailedError("Route has no steps.")
            last_adapter = self._adapters.get(
                last_step.adapter_id
            ) or self.registry.adapter(last_step.adapter_id)
            if last_adapter is None:
                raise ConversionFailedError(
                    f"Adapter is not registered: {last_step.adapter_id}"
                )
            self.store.update_job(job_id, status=JobStatus.VERIFYING)
            verify_started = time.monotonic()
            evidence = last_adapter.validate(current, plan.target_format, request)
            stages["validate"] = time.monotonic() - verify_started
            if not evidence.passed:
                raise ValidationFailedError(
                    "Output validation failed for "
                    f"{plan.target_format.value}: "
                    f"{evidence.details.get('error', 'unknown error')}",
                    details={"evidence": evidence.model_dump(mode="json")},
                )
            detected = detect_format(current)
            if (
                detected.format is not None
                and detected.format != plan.target_format
                and frozenset({detected.format, plan.target_format})
                not in _ALIAS_FORMATS
            ):
                raise ValidationFailedError(
                    f"Output content looks like {detected.format.value}, "
                    f"expected {plan.target_format.value}.",
                    details={
                        "evidence": evidence.model_dump(mode="json"),
                        "detected": detected.format.value,
                        "evidence_detail": detected.evidence,
                    },
                )
            dest = output_path
            publish_plan: list[tuple[Path, Path]] = []
            if current.resolve() != dest.resolve():
                if dest.exists() and request.overwrite != OverwritePolicy.OVERWRITE:
                    if batch:
                        dest = _unique_path(dest)
                    else:
                        raise OutputExistsError(
                            f"Output already exists: {dest}",
                            details={"path": str(dest)},
                        )
                publish_plan.append((current, dest))
            aux_dests: list[Path] = []
            if aux_files and last_step_dir is not None:
                base_dir = last_step_dir.resolve()
                for aux in aux_files:
                    resolved = aux.resolve()
                    try:
                        rel = resolved.relative_to(base_dir)
                    except ValueError as exc:
                        raise SecurityError(
                            "Auxiliary output is outside the job workspace.",
                            details={"path": str(aux)},
                        ) from exc
                    aux_dest = dest.parent / rel
                    aux_dest.parent.mkdir(parents=True, exist_ok=True)
                    if aux_dest.exists():
                        if batch or request.overwrite == OverwritePolicy.RENAME:
                            aux_dest = _unique_path(aux_dest)
                        elif request.overwrite != OverwritePolicy.OVERWRITE:
                            raise OutputExistsError(
                                f"Auxiliary output already exists: {aux_dest}",
                                details={"path": str(aux_dest)},
                            )
                    publish_plan.append((resolved, aux_dest))
                    aux_dests.append(aux_dest)
            if publish_plan:
                try:
                    _publish_batch(publish_plan)
                except OSError as exc:
                    translated = _translate_fs_error(exc, publish_plan[-1][1])
                    if translated is not None:
                        raise translated from exc
                    raise
            output_size = dest.stat().st_size
            output_sha = sha256_file(dest)
            spec = get_spec(plan.target_format)
            artifact = OutputArtifact(
                path=str(dest),
                format=plan.target_format,
                mime=spec.mimes[0] if spec.mimes else None,
                size=output_size,
                sha256=output_sha,
                validation_level=evidence.level,
                validation_passed=evidence.passed,
            )
            artifacts = [artifact]
            for aux_dest in aux_dests:
                aux_detected = detect_format(aux_dest).format
                aux_spec = get_spec(aux_detected) if aux_detected else None
                aux_size = aux_dest.stat().st_size
                aux_sha = sha256_file(aux_dest)
                artifacts.append(
                    OutputArtifact(
                        path=str(aux_dest),
                        format=aux_detected or FormatId.PNG,
                        mime=aux_spec.mimes[0] if aux_spec and aux_spec.mimes else None,
                        size=aux_size,
                        sha256=aux_sha,
                        validation_level=ValidationLevel.EXISTENCE,
                        validation_passed=aux_size > 0,
                    )
                )
                self.store.add_output(
                    job_id,
                    seq,
                    path=str(aux_dest),
                    format=(aux_detected or FormatId.PNG).value,
                    size=aux_size,
                    sha256=aux_sha,
                    validation_level=ValidationLevel.EXISTENCE.value,
                    validation_passed=aux_size > 0,
                )
            final_loss = (
                aggregate_lossiness([plan.lossiness, *loss_overrides])
                if loss_overrides
                else plan.lossiness
            )
            final_meta = (
                aggregate_metadata([plan.metadata_preservation, *meta_overrides])
                if meta_overrides
                else plan.metadata_preservation
            )
            engines: list[str] = []
            for step in plan.steps:
                label = step.engine or step.adapter_id
                if label not in engines:
                    engines.append(label)
            total = time.monotonic() - started
            timings = Timings(
                total_seconds=round(total, 4),
                stages={key: round(value, 4) for key, value in stages.items()},
            )
            result = ConversionResult(
                job_id=job_id,
                status=JobStatus.SUCCEEDED,
                operation_kind=plan.steps[-1].operation_kind,
                source_format=source,
                target_format=plan.target_format,
                engine=", ".join(engines),
                adapter_id=(
                    last_step.adapter_id
                    if len(plan.steps) == 1
                    else "+".join(step.adapter_id for step in plan.steps)
                ),
                adapter_version=last_step.engine_version,
                lossiness=final_loss,
                metadata_preservation=final_meta,
                validation_level=evidence.level,
                outputs=artifacts,
                warnings=warnings,
                metadata=metadata,
                timings=timings,
                route=plan,
                engine_metadata=engine_metadata,
            )
            self.store.add_output(
                job_id,
                seq,
                path=str(dest),
                format=plan.target_format.value,
                size=output_size,
                sha256=output_sha,
                validation_level=evidence.level.value,
                validation_passed=evidence.passed,
            )
            log_event(
                self.logger,
                "item_succeeded",
                job_id=job_id,
                output=str(dest),
                seconds=round(total, 4),
            )
            return result
        finally:
            if not self.settings.conversion.keep_temp:
                _rmtree_quiet(workspace)
                if not workspace.exists():
                    self.store.remove_workspace(workspace_path)
            else:
                self.store.remove_workspace(workspace_path)

    @staticmethod
    def _error_result(
        job_id: str,
        request: ConversionRequest,
        exc: BaseException,
    ) -> ConversionResult:
        translated = _translate_fs_error(exc) if isinstance(exc, OSError) else None
        if isinstance(exc, OmniFileError):
            info = ErrorInfo(**exc.to_error_info())
        elif translated is not None:
            info = ErrorInfo(**translated.to_error_info())
        else:
            info = ErrorInfo(
                code="INTERNAL_ERROR",
                message=f"{type(exc).__name__}: {exc}",
                retryable=False,
            )
        if isinstance(exc, CancelledError):
            status = JobStatus.CANCELLED
        elif isinstance(exc, (OmniInterruptedError, KeyboardInterrupt)):
            status = JobStatus.INTERRUPTED
        elif isinstance(
            exc,
            (
                UnsupportedRouteError,
                UnsupportedFormatError,
                ToolMissingError,
                ProtectedFileError,
            ),
        ):
            status = JobStatus.BLOCKED
        else:
            status = JobStatus.FAILED
        return ConversionResult(
            job_id=job_id,
            status=status,
            target_format=request.target,
            outputs=[],
            errors=[info],
        )

    def _report_path(self, job_id: str) -> Path:
        return self._reports_dir() / f"{job_id}.json"

    @staticmethod
    def _report_warning(code: str, path: Path, exc: OSError) -> WarningInfo:
        translated = _translate_fs_error(exc, path)
        message = translated.message if translated else str(exc)
        return WarningInfo(
            code=code,
            message=f"Result is valid but the {code.split('_', 1)[0].lower()} file was not written: {message}",
            details={"path": str(path), "error": str(exc)},
        )

    def _finish_single(
        self, job_id: str, seq: int, result: ConversionResult
    ) -> ConversionResult:
        report_path = self._report_path(job_id)
        try:
            self._write_json_atomic(report_path, result.model_dump(mode="json"))
            result.report_path = str(report_path)
        except OSError as exc:
            # A report write failure must not hide a finished conversion or
            # leave the job in RUNNING state.
            result.report_path = None
            result.warnings.append(
                self._report_warning("REPORT_WRITE_FAILED", report_path, exc)
            )
        self.store.update_job(
            job_id,
            status=result.status.value,
            error=result.errors[0].message if result.errors else None,
        )
        item_fields: dict[str, Any] = {
            "status": result.status.value,
            "error": result.errors[0].message if result.errors else None,
            "result_json": result.model_dump_json(),
        }
        if result.outputs:
            item_fields["output_path"] = result.outputs[0].path
            item_fields["output_sha256"] = result.outputs[0].sha256
        self.store.update_item(job_id, seq, **item_fields)
        return result

    def run_file(self, request: ConversionRequest) -> ConversionResult:
        job_id = uuid.uuid4().hex[:12]
        input_path = str(Path(request.input).expanduser())
        output_dir = (
            str(Path(request.output).expanduser().parent) if request.output else None
        )
        self.store.create_job(
            job_id=job_id,
            kind="single",
            target=request.target,
            request_json=request.model_dump_json(),
            allow_lossy=request.allow_lossy,
            overwrite=request.overwrite,
            output_dir=output_dir,
            config_hash=self._config_hash(
                request.target, request.options, request.allow_lossy
            ),
            owner_pid=os.getpid(),
            owner_host=socket.gethostname(),
            owner_started=process_start_token(os.getpid()),
        )
        self.store.add_item(
            job_id,
            0,
            input_path,
            output_path=str(request.output) if request.output else None,
        )
        self.store.update_job(job_id, status=JobStatus.RUNNING)
        self.store.update_item(job_id, 0, status=JobStatus.RUNNING)
        cancel = self._make_cancel_token(job_id)
        try:
            result = self._run_item(job_id, 0, request, batch=False, cancel=cancel)
        except KeyboardInterrupt:
            result = self._error_result(
                job_id, request, OmniInterruptedError("Job was interrupted.")
            )
        except Exception as exc:
            result = self._error_result(job_id, request, exc)
        return self._finish_single(job_id, 0, result)

    # Batch
    def _scan_batch_inputs(
        self, root: Path, out_dir: Path, recursive: bool
    ) -> list[Path]:
        files: list[Path] = []
        visited: set[Path] = set()

        def walk(directory: Path) -> None:
            resolved = directory.resolve()
            if resolved in visited:
                return
            visited.add(resolved)
            try:
                entries = sorted(os.scandir(directory), key=lambda e: e.name.lower())
            except OSError as exc:
                log_event(
                    self.logger,
                    "batch_scan_error",
                    level=40,
                    directory=str(directory),
                    error=str(exc),
                )
                return
            for entry in entries:
                if entry.name.startswith(".") or entry.name == "__pycache__":
                    continue
                entry_path = Path(entry.path)
                if entry.is_symlink():
                    continue
                if entry.is_dir(follow_symlinks=False):
                    if recursive and entry_path.resolve() != out_dir:
                        walk(entry_path)
                    continue
                if entry.is_file(follow_symlinks=False):
                    files.append(entry_path.resolve())

        walk(root)
        return files

    def _finish_item(self, job_id: str, seq: int, result: ConversionResult) -> None:
        fields: dict[str, Any] = {
            "status": result.status.value,
            "error": result.errors[0].message if result.errors else None,
            "result_json": result.model_dump_json(),
        }
        if result.outputs:
            fields["output_path"] = result.outputs[0].path
            fields["output_sha256"] = result.outputs[0].sha256
        self.store.update_item(job_id, seq, **fields)

    def _write_manifest(
        self,
        job_id: str,
        *,
        input_dir: str,
        output_dir: str,
        target: FormatId,
        status: JobStatus,
        results: list[ConversionResult] | None = None,
    ) -> Path:
        items = self.store.get_items(job_id)
        entries = []
        for item in items:
            stored_result = self.store.get_item_result_json(job_id, item.seq)
            result = json.loads(stored_result) if stored_result else None
            entries.append(
                {
                    "seq": item.seq,
                    "input_path": item.input_path,
                    "input_sha256": item.input_sha256,
                    "status": item.status.value,
                    "output_path": item.output_path,
                    "output_sha256": item.output_sha256,
                    "error": item.error,
                    "result": result,
                }
            )
        manifest = {
            "schema_version": SCHEMA_VERSION,
            "job_id": job_id,
            "kind": "batch",
            "status": status.value,
            "input_dir": input_dir,
            "output_dir": output_dir,
            "target_format": target.value,
            "total": len(entries),
            "succeeded": sum(1 for e in entries if e["status"] == "succeeded"),
            "failed": sum(
                1
                for e in entries
                if e["status"] in ("failed", "blocked", "interrupted")
            ),
            "cancelled": sum(1 for e in entries if e["status"] == "cancelled"),
            "items": entries,
        }
        return self._write_json_atomic(
            self._manifests_dir() / f"{job_id}.json", manifest
        )

    def _batch_status(self, job_id: str, *, cancel_requested: bool) -> JobStatus:
        items = self.store.get_items(job_id)
        if cancel_requested or any(i.status == JobStatus.CANCELLED for i in items):
            return JobStatus.CANCELLED
        if items and all(i.status == JobStatus.SUCCEEDED for i in items):
            return JobStatus.SUCCEEDED
        if items and all(i.status == JobStatus.BLOCKED for i in items):
            return JobStatus.BLOCKED
        return JobStatus.FAILED

    def _batch_summary(
        self,
        job_id: str,
        *,
        status: JobStatus,
        results: list[ConversionResult],
        input_dir: str,
        output_dir: str,
        target: FormatId,
    ) -> BatchSummary:
        manifest_path: str | None = None
        manifest_warning: WarningInfo | None = None
        try:
            manifest = self._write_manifest(
                job_id,
                input_dir=input_dir,
                output_dir=output_dir,
                target=target,
                status=status,
                results=results,
            )
            manifest_path = str(manifest)
        except OSError as exc:
            manifest_warning = self._report_warning(
                "MANIFEST_WRITE_FAILED", self._manifests_dir() / f"{job_id}.json", exc
            )
        items = self.store.get_items(job_id)
        report_path = self._report_path(job_id)
        summary = BatchSummary(
            job_id=job_id,
            status=status,
            total=len(items),
            succeeded=sum(1 for i in items if i.status == JobStatus.SUCCEEDED),
            failed=sum(
                1
                for i in items
                if i.status
                in (
                    JobStatus.FAILED,
                    JobStatus.BLOCKED,
                    JobStatus.INTERRUPTED,
                )
            ),
            cancelled=sum(1 for i in items if i.status == JobStatus.CANCELLED),
            items=results,
            manifest_path=manifest_path,
            report_path=str(report_path),
        )
        if manifest_warning is not None:
            for item in summary.items:
                item.warnings.append(manifest_warning)
        try:
            self._write_json_atomic(report_path, summary.to_dict())
        except OSError as exc:
            summary.report_path = None
            report_warning = self._report_warning(
                "REPORT_WRITE_FAILED", report_path, exc
            )
            for item in summary.items:
                item.warnings.append(report_warning)
        self.store.update_job(
            job_id,
            status=status.value,
            error=None
            if status == JobStatus.SUCCEEDED
            else "batch finished with non-success items",
        )
        return summary

    def run_batch(
        self,
        *,
        input_dir: str | Path,
        target: FormatId,
        output_dir: str | Path,
        options: dict[str, Any] | None = None,
        overwrite: OverwritePolicy = OverwritePolicy.ERROR,
        allow_lossy: bool = False,
        recursive: bool = True,
        profile: str | None = None,
    ) -> BatchSummary:
        in_dir = Path(input_dir).expanduser().resolve()
        out_dir = Path(output_dir).expanduser().resolve()
        if not in_dir.is_dir():
            raise UsageError(f"Input directory not found: {in_dir}")
        _check_allowed_roots(in_dir, self.settings.security.allowed_roots)
        _check_allowed_roots(out_dir, self.settings.security.allowed_roots)
        if _norm_path(in_dir) == _norm_path(out_dir):
            raise SecurityError(
                "Output directory must be different from the input directory."
            )
        files = self._scan_batch_inputs(in_dir, out_dir, recursive)
        if not files:
            raise UsageError(f"Input directory has no files: {in_dir}")
        job_id = uuid.uuid4().hex[:12]
        options = dict(options or {})
        template = ConversionRequest(
            input=str(in_dir),
            target=target,
            options=options,
            overwrite=overwrite,
            allow_lossy=allow_lossy,
            profile=profile,
        )
        self.store.create_job(
            job_id=job_id,
            kind="batch",
            target=target,
            request_json=template.model_dump_json(),
            allow_lossy=allow_lossy,
            overwrite=overwrite,
            output_dir=str(out_dir),
            config_hash=self._config_hash(target, options, allow_lossy),
            owner_pid=os.getpid(),
            owner_host=socket.gethostname(),
            owner_started=process_start_token(os.getpid()),
        )
        ext = extension_for(target)
        used_outputs: set[Path] = set()
        plans: list[tuple[int, Path, Path]] = []
        for seq, file in enumerate(files):
            rel = file.relative_to(in_dir)
            desired = (out_dir / rel.parent / f"{file.stem}.{ext}").resolve()
            if desired in used_outputs or (
                desired.exists() and overwrite != OverwritePolicy.OVERWRITE
            ):
                desired = _unique_path(desired)
                while desired in used_outputs:
                    desired = _unique_path(desired)
            used_outputs.add(desired)
            self.store.add_item(job_id, seq, str(file), output_path=str(desired))
            plans.append((seq, file, desired))
        out_dir.mkdir(parents=True, exist_ok=True)
        self.store.update_job(job_id, status=JobStatus.RUNNING)
        cancel = self._make_cancel_token(job_id)
        results: list[ConversionResult] = []
        interrupted = False
        for seq, file, desired in plans:
            if cancel.is_set():
                self.store.update_item(
                    job_id,
                    seq,
                    status=JobStatus.CANCELLED,
                    error="Job was cancelled.",
                )
                continue
            self.store.update_item(job_id, seq, status=JobStatus.RUNNING)
            item_request = ConversionRequest(
                input=str(file),
                target=target,
                output=str(desired),
                options=options,
                overwrite=overwrite,
                allow_lossy=allow_lossy,
                profile=profile,
            )
            try:
                result = self._run_item(
                    job_id, seq, item_request, batch=True, cancel=cancel
                )
            except KeyboardInterrupt:
                interrupted = True
                result = self._error_result(
                    job_id, item_request, OmniInterruptedError("Job was interrupted.")
                )
            except Exception as exc:
                result = self._error_result(job_id, item_request, exc)
            self._finish_item(job_id, seq, result)
            results.append(result)
        status = self._batch_status(
            job_id,
            cancel_requested=cancel.is_set() or interrupted,
        )
        return self._batch_summary(
            job_id,
            status=status,
            results=results,
            input_dir=str(in_dir),
            output_dir=str(out_dir),
            target=target,
        )

    # Resume
    def _check_resume_compatibility(self, job) -> None:
        """Refuse resume when the config or a tool version changed."""
        current_hash = self._config_hash(job.target, job.options, job.allow_lossy)
        if job.config_hash and current_hash != job.config_hash:
            raise ConfigChangedError(
                "Settings or options changed since the job was created. Start a new job.",
                details={
                    "job_id": job.id,
                    "recorded_hash": job.config_hash,
                    "current_hash": current_hash,
                },
            )
        recorded = self.store.adapter_versions(job.id)
        probes = self.registry.probes()
        changed: dict[str, dict[str, str]] = {}
        for adapter_id, version in recorded.items():
            probe = probes.get(adapter_id)
            if (
                probe is not None
                and probe.version
                and version
                and probe.version != version
            ):
                changed[adapter_id] = {
                    "recorded": version,
                    "current": probe.version,
                }
        if changed:
            raise ConfigChangedError(
                "A tool version changed since the job was created. Start a new job.",
                details={"job_id": job.id, "changed": changed},
            )

    def resume_job(self, job_id: str) -> ConversionResult | BatchSummary:
        job = self.store.get_job(job_id)
        if job is None:
            raise UsageError(f"Job not found: {job_id}")
        self._check_resume_compatibility(job)
        base = ConversionRequest.model_validate(self.store.get_request_json(job_id))
        items = self.store.get_items(job_id)
        if not items:
            raise UsageError(f"Job has no items: {job_id}")
        owner_pid, owner_host, owner_started = _owner_identity()
        claimed = self.store.claim_job(
            job_id,
            owner_pid=owner_pid,
            owner_host=owner_host,
            owner_started=owner_started,
        )
        if claimed.kind == "single":
            return self._resume_single(claimed, base, items[0])
        return self._resume_batch(claimed, base, items)

    def _resume_single(self, job, base, item) -> ConversionResult:
        job_id = job.id
        request = base.model_copy(
            update={
                "input": item.input_path,
                "output": item.output_path or base.output,
                "overwrite": OverwritePolicy.OVERWRITE,
            }
        )
        stored = self.store.get_item_result_json(job_id, item.seq)
        if item.status == JobStatus.SUCCEEDED and stored and item.output_path:
            output = Path(item.output_path)
            if (
                output.is_file()
                and item.output_sha256
                and sha256_file(output) == item.output_sha256
            ):
                return ConversionResult.model_validate_json(stored)
        input_path = Path(item.input_path)
        if not input_path.is_file():
            raise InvalidInputError(f"Input file not found: {input_path}")
        current_sha = sha256_file(input_path)
        if item.input_sha256 and current_sha != item.input_sha256:
            raise InputChangedError(
                "Input file changed since the job was created. Start a new job.",
                details={
                    "job_id": job_id,
                    "expected_sha256": item.input_sha256,
                    "current_sha256": current_sha,
                },
            )
        owner_pid, owner_host, owner_started = _owner_identity()
        self.store.update_job(
            job_id,
            status=JobStatus.RUNNING,
            cancel_requested=0,
            owner_pid=owner_pid,
            owner_host=owner_host,
            owner_started=owner_started,
        )
        self.store.update_item(job_id, item.seq, status=JobStatus.RUNNING)
        self.store.bump_attempts(job_id, item.seq)
        cancel = self._make_cancel_token(job_id)
        try:
            result = self._run_item(
                job_id, item.seq, request, batch=False, cancel=cancel
            )
        except KeyboardInterrupt:
            result = self._error_result(
                job_id, request, OmniInterruptedError("Job was interrupted.")
            )
        except Exception as exc:
            result = self._error_result(job_id, request, exc)
        return self._finish_single(job_id, item.seq, result)

    def _resume_batch(self, job, base, items) -> BatchSummary:
        job_id = job.id
        out_dir = Path(job.output_dir or Path(items[0].input_path).parent)
        results: list[ConversionResult] = []
        owner_pid, owner_host, owner_started = _owner_identity()
        self.store.update_job(
            job_id,
            status=JobStatus.RUNNING,
            cancel_requested=0,
            owner_pid=owner_pid,
            owner_host=owner_host,
            owner_started=owner_started,
        )
        cancel = self._make_cancel_token(job_id)
        interrupted = False
        for item in items:
            if item.status == JobStatus.SUCCEEDED and item.output_path:
                output = Path(item.output_path)
                stored = self.store.get_item_result_json(job_id, item.seq)
                if (
                    output.is_file()
                    and item.output_sha256
                    and sha256_file(output) == item.output_sha256
                    and stored
                ):
                    results.append(ConversionResult.model_validate_json(stored))
                    continue
                self.store.update_item(
                    job_id,
                    item.seq,
                    status=JobStatus.QUEUED,
                    output_path=item.output_path,
                )
            if cancel.is_set():
                self.store.update_item(
                    job_id,
                    item.seq,
                    status=JobStatus.CANCELLED,
                    error="Job was cancelled.",
                )
                continue
            input_path = Path(item.input_path)
            expected_output = item.output_path
            if not expected_output:
                expected_output = str(
                    out_dir / f"{input_path.stem}.{extension_for(job.target)}"
                )
            item_request = ConversionRequest(
                input=str(input_path),
                target=job.target,
                output=expected_output,
                options=job.options,
                overwrite=OverwritePolicy.OVERWRITE,
                allow_lossy=job.allow_lossy,
                profile=base.profile,
                pdf_profile=base.pdf_profile,
            )
            if not input_path.is_file():
                result = self._error_result(
                    job_id,
                    item_request,
                    InvalidInputError(f"Input file not found: {input_path}"),
                )
            elif item.input_sha256 and sha256_file(input_path) != item.input_sha256:
                result = self._error_result(
                    job_id,
                    item_request,
                    InputChangedError(
                        "Input file changed since the job was created. Start a new job.",
                        details={"job_id": job_id, "seq": item.seq},
                    ),
                )
            else:
                self.store.update_item(job_id, item.seq, status=JobStatus.RUNNING)
                self.store.bump_attempts(job_id, item.seq)
                try:
                    result = self._run_item(
                        job_id, item.seq, item_request, batch=True, cancel=cancel
                    )
                except KeyboardInterrupt:
                    interrupted = True
                    result = self._error_result(
                        job_id,
                        item_request,
                        OmniInterruptedError("Job was interrupted."),
                    )
                except Exception as exc:
                    result = self._error_result(job_id, item_request, exc)
            self._finish_item(job_id, item.seq, result)
            results.append(result)
        status = self._batch_status(
            job_id, cancel_requested=cancel.is_set() or interrupted
        )
        return self._batch_summary(
            job_id,
            status=status,
            results=results,
            input_dir=base.input,
            output_dir=str(out_dir),
            target=job.target,
        )


def exit_code_for_result(result: ConversionResult) -> int:
    if result.status == JobStatus.SUCCEEDED:
        return 0
    mapping = {
        "USAGE_ERROR": 2,
        "CONFIG_ERROR": 2,
        "UNSUPPORTED_FORMAT": 3,
        "UNSUPPORTED_ROUTE": 3,
        "TOOL_MISSING": 3,
        "PROTECTED_FILE": 3,
        "VALIDATION_FAILED": 5,
        "OUTPUT_EXISTS": 6,
        "SECURITY_VIOLATION": 6,
        "CANCELLED": 7,
        "INTERRUPTED": 8,
    }
    if result.errors:
        return mapping.get(result.errors[0].code, 4)
    if result.status == JobStatus.CANCELLED:
        return 7
    if result.status == JobStatus.INTERRUPTED:
        return 8
    return 4
