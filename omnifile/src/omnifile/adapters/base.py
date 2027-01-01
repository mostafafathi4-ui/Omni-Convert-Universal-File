"""Shared Adapter contract and safe subprocess helpers.

An Adapter never reads the CLI or global configuration directly. It receives a
ConversionRequest and an AdapterContext. External programs always run with an
argument list (never a shell), with a timeout and with a cancel token.
"""

from __future__ import annotations

import logging
import os
import shutil
import signal
import stat
import subprocess
import threading
import time
from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, ClassVar

from omnifile.config import Settings
from omnifile.errors import (
    CancelledError,
    ConversionFailedError,
    OmniFileError,
    SecurityError,
    ToolFailedError,
    ToolMissingError,
    ToolTimeoutError,
)
from omnifile.models import (
    AdapterProbe,
    Capability,
    ConversionRequest,
    FormatFamily,
    FormatId,
    Lossiness,
    MetadataPreservation,
    OperationKind,
    RouteStep,
    ValidationEvidence,
    ValidationLevel,
    WarningInfo,
)

MAX_TOOL_OUTPUT_BYTES = 64 * 1024
# Validation level implemented by each adapter's validate() method.
_VALIDATION_BY_ADAPTER: dict[str, ValidationLevel] = {
    "pillow": ValidationLevel.REOPEN,
    "docling": ValidationLevel.REOPEN,
    "ffmpeg": ValidationLevel.REOPEN,
    "pysubs2": ValidationLevel.REOPEN,
    "archive": ValidationLevel.REOPEN,
    "textdata": ValidationLevel.REOPEN,
    "libreoffice": ValidationLevel.MAGIC,
    "pandoc": ValidationLevel.MAGIC,
    "calibre": ValidationLevel.MAGIC,
    "ocrmypdf": ValidationLevel.MAGIC,
}


class CancelToken:
    """Cancellation signal shared between the job manager and adapters."""

    def __init__(
        self,
        event: threading.Event | None = None,
        check: Callable[[], bool] | None = None,
    ) -> None:
        self._event = event or threading.Event()
        self._check = check

    def is_set(self) -> bool:
        if self._event.is_set():
            return True
        if self._check is not None:
            try:
                if self._check():
                    self._event.set()
                    return True
            except Exception:  # pragma: no cover - defensive, check must not crash
                return False
        return False

    def raise_if_cancelled(self) -> None:
        if self.is_set():
            raise CancelledError("Operation was cancelled.")

    def set(self) -> None:
        self._event.set()


@dataclass
class AdapterContext:
    job_id: str
    workspace: Path
    settings: Settings
    logger: logging.Logger
    cancel: CancelToken = field(default_factory=CancelToken)
    progress: Callable[[str], None] | None = None

    def report(self, message: str) -> None:
        if self.progress is not None:
            self.progress(message)
        self.logger.debug(
            message, extra={"job_id": self.job_id, "data": {"event": "progress"}}
        )


@dataclass
class AdapterOutcome:
    files: list[Path]
    warnings: list[WarningInfo] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    lossiness: Lossiness | None = None
    metadata_preservation: MetadataPreservation | None = None


@dataclass
class ToolRun:
    args: list[str]
    returncode: int
    stdout: str
    stderr: str
    duration: float


def build_capability(
    *,
    adapter_id: str,
    engine: str,
    source: FormatId,
    target: FormatId,
    operation_kind: OperationKind,
    lossiness: Lossiness,
    metadata_preservation: MetadataPreservation,
    verified: bool,
    priority: int,
    requires: Sequence[str] = (),
    quality_notes: Sequence[str] = (),
    supported_options: Sequence[str] = (),
    test_id: str | None = None,
    engine_version: str | None = None,
) -> Capability:
    return Capability(
        capability_id=(
            f"{adapter_id}:{source.value}:{target.value}:{operation_kind.value}"
        ),
        source_format=source,
        target_format=target,
        adapter_id=adapter_id,
        engine=engine,
        engine_version=engine_version,
        operation_kind=operation_kind,
        direct=True,
        lossiness=lossiness,
        metadata_preservation=metadata_preservation,
        validation_level=_VALIDATION_BY_ADAPTER.get(adapter_id, ValidationLevel.NONE),
        quality_notes=list(quality_notes),
        requires=list(requires),
        supported_options=list(supported_options),
        test_id=test_id,
        verified=verified,
        priority=priority,
    )


def format_family(fmt: FormatId) -> FormatFamily:
    from omnifile.formats import get_spec

    return get_spec(fmt).family


def resolve_executable(configured: str | None, names: Sequence[str]) -> Path | None:
    """Find a tool by configured path or by name on PATH."""
    if configured:
        candidate = Path(configured).expanduser()
        if candidate.is_file():
            return candidate
        found = shutil.which(configured)
        if found:
            return Path(found)
        return None
    for name in names:
        found = shutil.which(name)
        if found:
            return Path(found)
    return None


def _read_bounded(stream: Any, holder: list[bytes], limit: int) -> None:
    chunks: list[bytes] = []
    total = 0
    try:
        while True:
            chunk = stream.read(4096)
            if not chunk:
                break
            if total < limit:
                take = chunk[: limit - total]
                chunks.append(take)
                total += len(take)
                if total >= limit:
                    chunks.append(b"...[truncated]")
    except (OSError, ValueError):
        pass
    finally:
        holder.append(b"".join(chunks))


@dataclass(frozen=True)
class RunLimits:
    """Runtime limits applied to one external tool process and its output tree."""

    memory_bytes: int | None = None
    cpu_seconds: int | None = None
    file_size_bytes: int | None = None
    max_open_files: int | None = None
    workspace: Path | None = None
    max_workspace_bytes: int | None = None
    max_workspace_files: int | None = None

    def has_process_limits(self) -> bool:
        return any(
            value is not None
            for value in (
                self.memory_bytes,
                self.cpu_seconds,
                self.file_size_bytes,
                self.max_open_files,
            )
        )

    def has_workspace_limits(self) -> bool:
        return self.workspace is not None and (
            self.max_workspace_bytes is not None or self.max_workspace_files is not None
        )


def _posix_limit_callback(limits: RunLimits):
    """Return a preexec_fn that sets hard OS limits in the child process."""
    import resource

    memory = limits.memory_bytes
    cpu = limits.cpu_seconds
    file_size = limits.file_size_bytes
    open_files = limits.max_open_files

    def apply() -> None:
        if cpu is not None:
            resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu))
        if memory is not None:
            resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
        if file_size is not None:
            resource.setrlimit(resource.RLIMIT_FSIZE, (file_size, file_size))
        if open_files is not None:
            resource.setrlimit(resource.RLIMIT_NOFILE, (open_files, open_files))

    return apply


def _workspace_usage(root: Path) -> tuple[int, int]:
    """Return (file count, total bytes) without following links."""
    count = 0
    total = 0
    for base, _dirs, files in os.walk(root, followlinks=False):
        for name in files:
            try:
                info = os.lstat(os.path.join(base, name))
            except OSError:
                continue
            if stat.S_ISREG(info.st_mode):
                count += 1
                total += info.st_size
    return count, total


def _check_workspace_limits(limits: RunLimits | None) -> None:
    """Raise SecurityError when the live workspace exceeds its quota."""
    if limits is None or not limits.has_workspace_limits():
        return
    workspace = limits.workspace
    if workspace is None:  # pragma: no cover - guarded by has_workspace_limits
        return
    count, total = _workspace_usage(workspace)
    if limits.max_workspace_files is not None and count > limits.max_workspace_files:
        raise SecurityError(
            "Tool output created too many files; extraction was stopped.",
            details={
                "files": count,
                "limit": limits.max_workspace_files,
            },
        )
    if limits.max_workspace_bytes is not None and total > limits.max_workspace_bytes:
        raise SecurityError(
            "Tool output exceeded the disk size limit; extraction was stopped.",
            details={
                "bytes": total,
                "limit": limits.max_workspace_bytes,
            },
        )


_CREATE_SUSPENDED = 0x00000004
_JOB_OBJECT_LIMIT_JOB_TIME = 0x00000004
_JOB_OBJECT_LIMIT_PROCESS_MEMORY = 0x00000100
_JOB_OBJECT_LIMIT_JOB_MEMORY = 0x00000200
_JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
_JobObjectExtendedLimitInformation = 9


class _WindowsJob:  # pragma: no cover - exercised on native Windows lanes only
    """One Windows Job Object with kill-on-close and optional memory/time caps."""

    def __init__(
        self,
        *,
        memory_bytes: int | None = None,
        cpu_seconds: int | None = None,
    ) -> None:
        import ctypes
        from ctypes import wintypes

        class _BasicLimits(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_longlong),
                ("PerJobUserTimeLimit", ctypes.c_longlong),
                ("LimitFlags", wintypes.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t),
                ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD),
            ]

        class _IoCounters(ctypes.Structure):
            _fields_ = [
                (name, ctypes.c_ulonglong)
                for name in (
                    "ReadOperationCount",
                    "WriteOperationCount",
                    "OtherOperationCount",
                    "ReadTransferCount",
                    "WriteTransferCount",
                    "OtherTransferCount",
                )
            ]

        class _ExtendedLimits(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", _BasicLimits),
                ("IoInfo", _IoCounters),
                ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        self._ctypes = ctypes
        self.handles: list[int] = []
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
        kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        kernel32.SetInformationJobObject.argtypes = [
            wintypes.HANDLE,
            ctypes.c_int,
            ctypes.c_void_p,
            wintypes.DWORD,
        ]
        kernel32.SetInformationJobObject.restype = wintypes.BOOL
        kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        kernel32.AssignProcessToJobObject.restype = wintypes.BOOL
        kernel32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
        kernel32.TerminateJobObject.restype = wintypes.BOOL
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL
        self._kernel32 = kernel32

        handle = kernel32.CreateJobObjectW(None, None)
        if not handle:
            raise OSError(ctypes.get_last_error(), "CreateJobObjectW failed")
        self.handle: int | None = int(handle)

        info = _ExtendedLimits()
        flags = _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if memory_bytes is not None:
            flags |= _JOB_OBJECT_LIMIT_PROCESS_MEMORY | _JOB_OBJECT_LIMIT_JOB_MEMORY
            info.ProcessMemoryLimit = memory_bytes
            info.JobMemoryLimit = memory_bytes
        if cpu_seconds is not None:
            flags |= _JOB_OBJECT_LIMIT_JOB_TIME
            info.BasicLimitInformation.PerJobUserTimeLimit = (
                int(cpu_seconds) * 10_000_000
            )
        info.BasicLimitInformation.LimitFlags = flags
        ok = kernel32.SetInformationJobObject(
            handle,
            _JobObjectExtendedLimitInformation,
            ctypes.byref(info),
            ctypes.sizeof(info),
        )
        if not ok:
            error = ctypes.get_last_error()
            self.close()
            raise OSError(error, "SetInformationJobObject failed")

    def assign_and_resume(self, proc: subprocess.Popen[Any]) -> None:
        """Assign the suspended child to the job, then let it run."""
        if self.handle is None:
            raise OSError("Job object is closed")
        process_handle = int(proc._handle)  # type: ignore[attr-defined]
        ok = self._kernel32.AssignProcessToJobObject(self.handle, process_handle)
        if not ok:
            raise OSError(
                self._ctypes.get_last_error(), "AssignProcessToJobObject failed"
            )
        ntdll = self._ctypes.WinDLL("ntdll")  # type: ignore[attr-defined]
        ntdll.NtResumeProcess.argtypes = [self._ctypes.c_void_p]
        ntdll.NtResumeProcess.restype = self._ctypes.c_long
        status = ntdll.NtResumeProcess(process_handle)
        if status != 0:
            raise OSError(
                f"NtResumeProcess failed with NTSTATUS 0x{status & 0xFFFFFFFF:08x}"
            )

    def terminate(self) -> None:
        if self.handle is not None:
            with suppress(OSError):
                self._kernel32.TerminateJobObject(self.handle, 1)

    def close(self) -> None:
        if self.handle is not None:
            handle = self.handle
            self.handle = None
            with suppress(OSError):
                self._kernel32.CloseHandle(handle)


def _windows_creationflags() -> int:
    """Hide console windows and isolate the child group on Windows."""
    new_group = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
    no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    return int(new_group | no_window)


def _taskkill_command(pid: int, *, system_root: str | None = None) -> list[str]:
    """Build the Windows process-tree kill command with a trusted path."""
    root = system_root or os.environ.get("SYSTEMROOT") or os.environ.get("WINDIR")
    if root:
        trusted = Path(root) / "System32" / "taskkill.exe"
        if trusted.is_file():
            return [str(trusted), "/PID", str(pid), "/T", "/F"]
    return ["taskkill", "/PID", str(pid), "/T", "/F"]


def _terminate_process_tree(
    proc: subprocess.Popen[Any],
    *,
    pgid: int | None = None,
    job: _WindowsJob | None = None,
) -> None:
    """Stop the process and its children. Never uses a shell."""
    if os.name == "nt":  # pragma: no cover - Windows path
        if job is not None:
            job.terminate()
        if proc.poll() is None:
            with suppress(OSError, subprocess.SubprocessError):
                subprocess.run(  # noqa: S603
                    _taskkill_command(proc.pid),
                    capture_output=True,
                    timeout=15,
                    check=False,
                )
        with suppress(OSError):
            proc.kill()
        with suppress(subprocess.TimeoutExpired):
            proc.wait(timeout=5)
        return
    if pgid is None:
        try:
            pgid = os.getpgid(proc.pid)
        except ProcessLookupError:
            return
    if proc.poll() is not None:
        with suppress(ProcessLookupError, PermissionError, OSError):
            os.killpg(pgid, signal.SIGKILL)
        return
    with suppress(ProcessLookupError):
        os.killpg(pgid, signal.SIGTERM)
    deadline = time.monotonic() + 3.0
    while time.monotonic() < deadline:
        try:
            os.killpg(pgid, 0)
        except ProcessLookupError:
            break
        time.sleep(0.05)
    else:
        with suppress(ProcessLookupError):
            os.killpg(pgid, signal.SIGKILL)
    with suppress(subprocess.TimeoutExpired):
        proc.wait(timeout=5)


def run_tool(
    args: Sequence[str],
    *,
    timeout: float,
    cancel: CancelToken | None = None,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    max_output: int = MAX_TOOL_OUTPUT_BYTES,
    limits: RunLimits | None = None,
) -> ToolRun:
    """Run an external tool safely and return its result.

    Raises ToolFailedError for a non-zero exit code, ToolTimeoutError when the
    time limit is exceeded, CancelledError when the cancel token is set, and
    SecurityError when a runtime resource limit is exceeded.
    """
    argv = [str(arg) for arg in args]
    if not argv:
        raise ValueError("args must not be empty")
    if cancel is not None:
        cancel.raise_if_cancelled()
    started = time.monotonic()
    popen_kwargs: dict[str, Any] = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "shell": False,
        "cwd": str(cwd) if cwd is not None else None,
        "env": env,
    }
    job: _WindowsJob | None = None
    if os.name == "nt":  # pragma: no cover - Windows path
        creationflags = _windows_creationflags()
        if limits is not None and limits.has_process_limits():
            try:
                job = _WindowsJob(
                    memory_bytes=limits.memory_bytes,
                    cpu_seconds=limits.cpu_seconds,
                )
            except OSError as exc:
                raise ConversionFailedError(
                    "Cannot create a Windows Job Object for the tool.",
                    details={"tool": argv[0], "error": str(exc)},
                ) from exc
            creationflags |= _CREATE_SUSPENDED
        popen_kwargs["creationflags"] = creationflags
    else:
        popen_kwargs["start_new_session"] = True
        if limits is not None and limits.has_process_limits():
            popen_kwargs["preexec_fn"] = _posix_limit_callback(limits)
    try:
        proc = subprocess.Popen(argv, **popen_kwargs)  # noqa: S603
    except OSError as exc:
        if job is not None:
            job.close()
        raise ToolMissingError(
            f"Cannot start tool: {argv[0]}",
            details={"tool": argv[0], "error": str(exc)},
        ) from exc
    except subprocess.SubprocessError as exc:
        if job is not None:
            job.close()
        raise ConversionFailedError(
            "Cannot apply resource limits to the tool process.",
            details={"tool": argv[0], "error": str(exc)},
        ) from exc
    if job is not None:  # pragma: no cover - Windows path
        try:
            job.assign_and_resume(proc)
        except OSError as exc:
            job.terminate()
            job.close()
            with suppress(OSError):
                proc.kill()
            with suppress(subprocess.TimeoutExpired):
                proc.wait(timeout=5)
            raise ConversionFailedError(
                "Cannot assign the tool process to its Job Object.",
                details={"tool": argv[0], "error": str(exc)},
            ) from exc
    out_holder: list[bytes] = []
    err_holder: list[bytes] = []
    out_thread = threading.Thread(
        target=_read_bounded, args=(proc.stdout, out_holder, max_output), daemon=True
    )
    err_thread = threading.Thread(
        target=_read_bounded, args=(proc.stderr, err_holder, max_output), daemon=True
    )
    out_thread.start()
    err_thread.start()
    pgid: int | None = None
    if os.name != "nt":
        with suppress(ProcessLookupError, OSError):
            pgid = os.getpgid(proc.pid)
    deadline = started + timeout
    poll_interval = (
        0.05 if limits is not None and limits.has_workspace_limits() else 0.2
    )
    try:
        while True:
            if cancel is not None and cancel.is_set():
                _terminate_process_tree(proc, pgid=pgid, job=job)
                raise CancelledError(
                    "Tool run was cancelled.", details={"tool": argv[0]}
                )
            if limits is not None:
                try:
                    _check_workspace_limits(limits)
                except SecurityError:
                    _terminate_process_tree(proc, pgid=pgid, job=job)
                    raise
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                _terminate_process_tree(proc, pgid=pgid, job=job)
                raise ToolTimeoutError(
                    f"Tool timed out after {timeout:.1f}s: {argv[0]}",
                    details={"tool": argv[0], "timeout_seconds": timeout},
                )
            try:
                returncode = proc.wait(timeout=min(poll_interval, remaining))
                break
            except subprocess.TimeoutExpired:
                continue
    finally:
        if proc.poll() is None:
            _terminate_process_tree(proc, pgid=pgid, job=job)
        elif job is not None:
            # The parent exited early; a Job Object kills leftover descendants.
            job.terminate()
        elif pgid is not None:
            # The parent exited early; stop children that still hold pipes.
            with suppress(ProcessLookupError, PermissionError, OSError):
                os.killpg(pgid, signal.SIGKILL)
        if job is not None:
            job.close()
        out_thread.join(timeout=5)
        err_thread.join(timeout=5)
    stdout = (out_holder[0] if out_holder else b"").decode("utf-8", "replace")
    stderr = (err_holder[0] if err_holder else b"").decode("utf-8", "replace")
    duration = time.monotonic() - started
    run = ToolRun(
        args=argv,
        returncode=returncode,
        stdout=stdout,
        stderr=stderr,
        duration=duration,
    )
    if returncode != 0:
        raise ToolFailedError(
            f"Tool failed with exit code {returncode}: {Path(argv[0]).name}",
            details={
                "tool": argv[0],
                "returncode": returncode,
                "stderr": stderr[-2000:],
                "stdout": stdout[-500:],
            },
        )
    return run


def first_line(text: str) -> str:
    for line in text.splitlines():
        if line.strip():
            return line.strip()
    return ""


_TRUE_TEXT = {"1", "true", "yes", "on"}
_FALSE_TEXT = {"0", "false", "no", "off"}


def _bad_option(key: str, message: str, value: Any) -> ConversionFailedError:
    return ConversionFailedError(
        f"Invalid value for option {key}: {message}",
        details={"option": key, "value": value},
    )


def option_bool(options: dict[str, Any], key: str, *, default: bool = False) -> bool:
    """Read a boolean option that may arrive as a CLI string."""
    value = options.get(key)
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        text = value.strip().lower()
        if text in _TRUE_TEXT:
            return True
        if text in _FALSE_TEXT:
            return False
    raise _bad_option(key, "use true or false.", value)


def option_int(
    options: dict[str, Any],
    key: str,
    *,
    default: int | None = None,
    minimum: int | None = None,
    maximum: int | None = None,
) -> int | None:
    """Read an integer option with clear errors for bad text."""
    value = options.get(key)
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        raise _bad_option(key, "use an integer.", value)
    if isinstance(value, float) and not value.is_integer():
        raise _bad_option(key, "use an integer.", value)
    try:
        parsed = int(value)
    except (TypeError, ValueError) as exc:
        raise _bad_option(key, "use an integer.", value) from exc
    if minimum is not None and parsed < minimum:
        raise _bad_option(key, f"use an integer of at least {minimum}.", value)
    if maximum is not None and parsed > maximum:
        raise _bad_option(key, f"use an integer of at most {maximum}.", value)
    return parsed


def option_float(
    options: dict[str, Any],
    key: str,
    *,
    default: float | None = None,
    minimum: float | None = None,
) -> float | None:
    """Read a floating-point option with clear errors for bad text."""
    value = options.get(key)
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        raise _bad_option(key, "use a number.", value)
    try:
        parsed = float(value)
    except (TypeError, ValueError) as exc:
        raise _bad_option(key, "use a number.", value) from exc
    if minimum is not None and parsed < minimum:
        raise _bad_option(key, f"use a number of at least {minimum}.", value)
    return parsed


def make_probe(
    adapter_id: str,
    *,
    available: bool,
    version: str | None = None,
    path: str | None = None,
    message: str = "",
    details: dict[str, Any] | None = None,
) -> AdapterProbe:
    return AdapterProbe(
        adapter_id=adapter_id,
        available=available,
        version=version,
        path=path,
        message=message,
        details=details or {},
    )


class Adapter(ABC):
    """Base class for all OmniFile adapters."""

    adapter_id: ClassVar[str]
    display_name: ClassVar[str]

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    @abstractmethod
    def probe(self, *, timeout: float | None = None) -> AdapterProbe:
        """Detect the engine/tool and its version."""

    @abstractmethod
    def capabilities(self, probe: AdapterProbe) -> list[Capability]:
        """Return the real capabilities of this adapter for the probe result."""

    def estimate(self, request: ConversionRequest) -> dict[str, Any]:
        return {"seconds": None, "memory_mb": None}

    def release(self) -> None:
        """Release cached engine objects. The default keeps no state."""
        return None

    @abstractmethod
    def convert(
        self,
        request: ConversionRequest,
        step: RouteStep,
        ctx: AdapterContext,
    ) -> AdapterOutcome:
        """Convert the input file and write the result inside ctx.workspace."""

    @abstractmethod
    def validate(
        self, path: Path, target: FormatId, request: ConversionRequest
    ) -> ValidationEvidence:
        """Validate one output file."""

    # Shared helpers
    def _require_tool(self, path: str | None, tool_name: str) -> Path:
        if not path:
            raise ToolMissingError(f"Required tool is not available: {tool_name}")
        return Path(path)

    @staticmethod
    def _basic_validation(
        path: Path, *, level: ValidationLevel, validator: str, **details: Any
    ) -> ValidationEvidence:
        exists = path.is_file()
        size = path.stat().st_size if exists else 0
        passed = exists and size > 0
        details.setdefault("size", size)
        if not exists:
            details["error"] = "file does not exist"
        elif size == 0:
            details["error"] = "file is empty"
        return ValidationEvidence(
            level=level, validator=validator, passed=passed, details=details
        )

    @staticmethod
    def _fail(context: str, exc: Exception) -> OmniFileError:
        if isinstance(exc, OmniFileError):
            return exc
        return ToolFailedError(f"{context}: {exc}", details={"error": str(exc)})
