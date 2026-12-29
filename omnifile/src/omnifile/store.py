"""SQLite job store with transactional migrations and crash recovery."""

from __future__ import annotations

import json
import os
import socket
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from omnifile.errors import UsageError
from omnifile.models import (
    FormatId,
    JobItemRecord,
    JobRecord,
    JobStatus,
    OverwritePolicy,
)

MIGRATIONS: list[tuple[int, str]] = [
    (
        1,
        """
        CREATE TABLE jobs (
            id TEXT PRIMARY KEY,
            kind TEXT NOT NULL,
            status TEXT NOT NULL,
            target TEXT NOT NULL,
            request_json TEXT NOT NULL,
            allow_lossy INTEGER NOT NULL DEFAULT 0,
            overwrite TEXT NOT NULL,
            output_dir TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            cancel_requested INTEGER NOT NULL DEFAULT 0,
            config_hash TEXT,
            error TEXT
        );
        CREATE TABLE job_items (
            job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
            seq INTEGER NOT NULL,
            input_path TEXT NOT NULL,
            input_sha256 TEXT,
            input_size INTEGER,
            input_mtime REAL,
            status TEXT NOT NULL,
            output_path TEXT,
            output_sha256 TEXT,
            error TEXT,
            attempts INTEGER NOT NULL DEFAULT 1,
            result_json TEXT,
            updated_at TEXT,
            PRIMARY KEY (job_id, seq)
        );
        CREATE TABLE stages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id TEXT NOT NULL,
            item_seq INTEGER NOT NULL,
            name TEXT NOT NULL,
            adapter_id TEXT,
            started_at TEXT NOT NULL,
            duration_s REAL NOT NULL,
            status TEXT NOT NULL
        );
        CREATE TABLE outputs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id TEXT NOT NULL,
            item_seq INTEGER NOT NULL,
            path TEXT NOT NULL,
            format TEXT NOT NULL,
            size INTEGER NOT NULL,
            sha256 TEXT NOT NULL,
            validation_level TEXT NOT NULL,
            validation_passed INTEGER NOT NULL
        );
        CREATE TABLE adapter_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id TEXT NOT NULL,
            item_seq INTEGER NOT NULL,
            adapter_id TEXT NOT NULL,
            version TEXT,
            started_at TEXT NOT NULL,
            duration_s REAL NOT NULL,
            status TEXT NOT NULL,
            error_code TEXT
        );
        """,
    ),
    (
        2,
        """
        ALTER TABLE jobs ADD COLUMN owner_pid INTEGER;
        ALTER TABLE jobs ADD COLUMN owner_host TEXT;
        """,
    ),
    (
        3,
        """
        ALTER TABLE jobs ADD COLUMN owner_started TEXT;
        CREATE TABLE IF NOT EXISTS workspaces (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id TEXT NOT NULL,
            item_seq INTEGER,
            path TEXT NOT NULL UNIQUE,
            owner_pid INTEGER,
            owner_host TEXT,
            owner_started TEXT,
            created_at TEXT NOT NULL
        );
        """,
    ),
]


WINDOWS_ERROR_ACCESS_DENIED = 5


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class _WinKernel32:
    """Typed ctypes boundary for the Windows process checks."""

    def __init__(self) -> None:
        import ctypes
        from ctypes import wintypes

        self.ctypes = ctypes
        self.wintypes = wintypes
        win_dll = getattr(ctypes, "WinDLL")  # noqa: B009 - Windows only
        self.api = win_dll("kernel32", use_last_error=True)
        self.api.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        self.api.OpenProcess.restype = wintypes.HANDLE
        self.api.GetExitCodeProcess.argtypes = [
            wintypes.HANDLE,
            ctypes.POINTER(wintypes.DWORD),
        ]
        self.api.GetExitCodeProcess.restype = wintypes.BOOL
        self.api.GetProcessTimes.argtypes = [
            wintypes.HANDLE,
            ctypes.POINTER(wintypes.FILETIME),
            ctypes.POINTER(wintypes.FILETIME),
            ctypes.POINTER(wintypes.FILETIME),
            ctypes.POINTER(wintypes.FILETIME),
        ]
        self.api.GetProcessTimes.restype = wintypes.BOOL
        self.api.CloseHandle.argtypes = [wintypes.HANDLE]
        self.api.CloseHandle.restype = wintypes.BOOL
        self.api.GetLastError = getattr(ctypes, "get_last_error")  # noqa: B009

    def __getattr__(self, name: str):
        return getattr(self.api, name)


def _windows_process_info(pid: int, kernel32=None) -> tuple[bool, str | None]:
    """Return (alive, creation token) for a Windows PID.

    Access denied or an unknown API error counts as alive: another process must
    never take over a job that may still run under a stronger user.
    """
    if kernel32 is None:
        kernel32 = _WinKernel32()
    ctypes = kernel32.ctypes
    wintypes = kernel32.wintypes
    process_query_limited_information = 0x1000
    still_active = 259
    handle = kernel32.OpenProcess(process_query_limited_information, False, pid)
    if not handle:
        if kernel32.GetLastError() == WINDOWS_ERROR_ACCESS_DENIED:
            return True, None
        return False, None
    try:
        code = wintypes.DWORD()
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return kernel32.GetLastError() == WINDOWS_ERROR_ACCESS_DENIED, None
        if code.value != still_active:
            return False, None
        created = wintypes.FILETIME()
        exited = wintypes.FILETIME()
        kernel = wintypes.FILETIME()
        user = wintypes.FILETIME()
        if not kernel32.GetProcessTimes(
            handle,
            ctypes.byref(created),
            ctypes.byref(exited),
            ctypes.byref(kernel),
            ctypes.byref(user),
        ):
            return True, None
        token = (int(created.dwHighDateTime) << 32) | int(created.dwLowDateTime)
        return True, str(token)
    finally:
        kernel32.CloseHandle(handle)


def _posix_process_info(pid: int) -> tuple[bool, str | None]:
    stat_path = Path(f"/proc/{pid}/stat")
    try:
        text = stat_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        # No procfs (or the process exited). Fall back to the signal probe.
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False, None
        except PermissionError:
            return True, None
        except OSError:
            return False, None
        return True, None
    try:
        fields = text.rsplit(")", 1)[1].split()
    except IndexError:
        return True, None
    if fields and fields[0] == "Z":
        return False, None
    token = fields[19] if len(fields) > 19 else None
    return True, token


def process_info(pid: int, kernel32=None) -> tuple[bool, str | None]:
    """Return (process is alive, start token) for the current OS."""
    if pid <= 0:
        return False, None
    if os.name == "nt":
        return _windows_process_info(pid, kernel32=kernel32)
    return _posix_process_info(pid)


def process_start_token(pid: int) -> str | None:
    return process_info(pid)[1]


def _pid_alive(pid: int) -> bool:
    """Return True when a process with this PID exists on this machine."""
    return process_info(pid)[0]


def _same_host(first: str | None, second: str | None) -> bool:
    if not first or not second:
        return True
    left = first.rstrip(".").split(".", 1)[0].casefold()
    right = second.rstrip(".").split(".", 1)[0].casefold()
    return left == right


def job_owner_state(
    owner_pid: int | None,
    owner_host: str | None,
    owner_started: str | None = None,
) -> str:
    """Return 'alive', 'dead' or 'unknown' for a recorded job owner.

    A different host or an unreadable owner is 'unknown' and must not be
    treated as dead, so no process takes over a job that can still run.
    """
    if owner_pid is None:
        return "dead"
    if not _same_host(owner_host, socket.gethostname()):
        return "unknown"
    alive, current_start = process_info(int(owner_pid))
    if not alive:
        return "dead"
    if owner_started and current_start and owner_started != current_start:
        # The PID was reused by a different process.
        return "dead"
    if owner_started and current_start is None:
        return "unknown"
    return "alive"


def job_owner_alive(
    owner_pid: int | None,
    owner_host: str | None,
    owner_started: str | None = None,
) -> bool:
    """Return True when the offered owner token is still the live owner."""
    return job_owner_state(owner_pid, owner_host, owner_started) != "dead"


class JobStore:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(
            str(self.db_path), timeout=30, isolation_level=None
        )
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._migrate()

    def close(self) -> None:
        self._conn.close()

    @contextmanager
    def _tx(self) -> Iterator[None]:
        self._conn.execute("BEGIN IMMEDIATE")
        try:
            yield
        except Exception:
            self._conn.execute("ROLLBACK")
            raise
        else:
            self._conn.execute("COMMIT")

    def _migrate(self) -> None:
        with self._tx():
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations ("
                "version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)"
            )
            applied = {
                row["version"]
                for row in self._conn.execute("SELECT version FROM schema_migrations")
            }
            for version, sql in MIGRATIONS:
                if version in applied:
                    continue
                for statement in sql.split(";"):
                    if statement.strip():
                        self._conn.execute(statement)
                self._conn.execute(
                    "INSERT INTO schema_migrations(version, applied_at) VALUES (?, ?)",
                    (version, now_iso()),
                )

    def schema_version(self) -> int:
        row = self._conn.execute(
            "SELECT MAX(version) AS v FROM schema_migrations"
        ).fetchone()
        return int(row["v"] or 0)

    def recover(self) -> int:
        """Mark jobs left running by a dead process as interrupted.

        A job that records a live owner process on this machine is left alone,
        so a second CLI process cannot interrupt an active conversion.
        """
        with self._tx():
            rows = self._conn.execute(
                "SELECT id, owner_pid, owner_host, owner_started FROM jobs "
                "WHERE status IN (?, ?)",
                (JobStatus.RUNNING.value, JobStatus.VERIFYING.value),
            ).fetchall()
            stale = [
                row["id"]
                for row in rows
                if job_owner_state(
                    row["owner_pid"], row["owner_host"], row["owner_started"]
                )
                == "dead"
            ]
            if not stale:
                return 0
            stamp = now_iso()
            placeholders = ",".join("?" for _ in stale)
            job_sql = f"UPDATE jobs SET status = ?, updated_at = ? WHERE id IN ({placeholders})"  # noqa: S608 - placeholders only
            item_sql = f"UPDATE job_items SET status = ?, updated_at = ? WHERE status IN (?, ?) AND job_id IN ({placeholders})"  # noqa: S608 - placeholders only
            self._conn.execute(job_sql, (JobStatus.INTERRUPTED.value, stamp, *stale))
            self._conn.execute(
                item_sql,
                (
                    JobStatus.INTERRUPTED.value,
                    stamp,
                    JobStatus.RUNNING.value,
                    JobStatus.VERIFYING.value,
                    *stale,
                ),
            )
        return len(stale)

    def claim_job(
        self,
        job_id: str,
        *,
        owner_pid: int,
        owner_host: str,
        owner_started: str | None,
    ) -> JobRecord:
        """Atomically claim a job for this process for resume.

        Runs inside one BEGIN IMMEDIATE transaction. Exactly one process can
        claim a resumable job. A live, unknown or foreign owner is never
        overwritten.
        """
        with self._tx():
            row = self._conn.execute(
                "SELECT * FROM jobs WHERE id = ?", (job_id,)
            ).fetchone()
            if row is None:
                raise UsageError(f"Job not found: {job_id}")
            status = JobStatus(row["status"])
            same_owner = (
                row["owner_pid"] == owner_pid
                and row["owner_host"] == owner_host
                and row["owner_started"] == owner_started
            )
            if status in (JobStatus.RUNNING, JobStatus.VERIFYING) and not same_owner:
                state = job_owner_state(
                    row["owner_pid"], row["owner_host"], row["owner_started"]
                )
                if state != "dead":
                    if state == "alive":
                        reason = "still running in another process"
                    else:
                        reason = "owned by another host or by a process that cannot be checked"
                    raise UsageError(
                        f"Job {job_id} is {reason}. Wait for it or cancel it first.",
                        details={
                            "job_id": job_id,
                            "owner_pid": row["owner_pid"],
                            "owner_state": state,
                        },
                    )
            stamp = now_iso()
            self._conn.execute(
                "UPDATE jobs SET status = ?, cancel_requested = 0, owner_pid = ?, "
                "owner_host = ?, owner_started = ?, updated_at = ? WHERE id = ?",
                (
                    JobStatus.RUNNING.value,
                    owner_pid,
                    owner_host,
                    owner_started,
                    stamp,
                    job_id,
                ),
            )
        record = self.get_job(job_id)
        if record is None:  # pragma: no cover - defensive
            raise UsageError(f"Job not found: {job_id}")
        return record

    # Workspaces
    def add_workspace(
        self,
        job_id: str,
        path: str,
        *,
        seq: int | None,
        owner_pid: int,
        owner_host: str,
        owner_started: str | None,
    ) -> None:
        with self._tx():
            self._conn.execute(
                "INSERT OR REPLACE INTO workspaces(job_id, item_seq, path, owner_pid, "
                "owner_host, owner_started, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    job_id,
                    seq,
                    path,
                    owner_pid,
                    owner_host,
                    owner_started,
                    now_iso(),
                ),
            )

    def remove_workspace(self, path: str) -> None:
        with self._tx():
            self._conn.execute("DELETE FROM workspaces WHERE path = ?", (path,))

    def list_workspaces(self) -> list[dict]:
        rows = self._conn.execute("SELECT * FROM workspaces").fetchall()
        return [dict(row) for row in rows]

    def remove_workspace_by_id(self, workspace_id: int) -> None:
        with self._tx():
            self._conn.execute("DELETE FROM workspaces WHERE id = ?", (workspace_id,))

    # Jobs
    def create_job(
        self,
        *,
        job_id: str,
        kind: str,
        target: FormatId,
        request_json: str,
        allow_lossy: bool,
        overwrite: OverwritePolicy,
        output_dir: str | None,
        config_hash: str | None,
        owner_pid: int | None = None,
        owner_host: str | None = None,
        owner_started: str | None = None,
    ) -> JobRecord:
        stamp = now_iso()
        with self._tx():
            self._conn.execute(
                "INSERT INTO jobs(id, kind, status, target, request_json, allow_lossy, "
                "overwrite, output_dir, created_at, updated_at, config_hash, "
                "owner_pid, owner_host, owner_started) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    job_id,
                    kind,
                    JobStatus.QUEUED.value,
                    target.value,
                    request_json,
                    int(allow_lossy),
                    overwrite.value,
                    output_dir,
                    stamp,
                    stamp,
                    config_hash,
                    owner_pid,
                    owner_host,
                    owner_started,
                ),
            )
        record = self.get_job(job_id)
        if record is None:  # pragma: no cover - defensive
            raise RuntimeError(f"Job insert failed: {job_id}")
        return record

    def _row_to_job(self, row: sqlite3.Row) -> JobRecord:
        try:
            request = json.loads(row["request_json"])
        except (TypeError, json.JSONDecodeError):
            request = {}
        options = request.get("options") if isinstance(request, dict) else {}
        return JobRecord(
            id=row["id"],
            kind=row["kind"],
            status=JobStatus(row["status"]),
            target=FormatId(row["target"]),
            options=options if isinstance(options, dict) else {},
            allow_lossy=bool(row["allow_lossy"]),
            overwrite=OverwritePolicy(row["overwrite"]),
            output_dir=row["output_dir"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            cancel_requested=bool(row["cancel_requested"]),
            config_hash=row["config_hash"],
            error=row["error"],
            owner_pid=row["owner_pid"],
            owner_host=row["owner_host"],
            owner_started=row["owner_started"],
        )

    def get_job(self, job_id: str) -> JobRecord | None:
        row = self._conn.execute(
            "SELECT * FROM jobs WHERE id = ?", (job_id,)
        ).fetchone()
        return self._row_to_job(row) if row is not None else None

    def get_request_json(self, job_id: str) -> dict:
        row = self._conn.execute(
            "SELECT request_json FROM jobs WHERE id = ?", (job_id,)
        ).fetchone()
        if row is None:
            raise UsageError(f"Job not found: {job_id}")
        return json.loads(row["request_json"])

    def list_jobs(self, limit: int = 50) -> list[JobRecord]:
        rows = self._conn.execute(
            "SELECT * FROM jobs ORDER BY created_at DESC, rowid DESC LIMIT ?", (limit,)
        ).fetchall()
        return [self._row_to_job(row) for row in rows]

    def update_job(self, job_id: str, **fields) -> None:
        allowed = {
            "status",
            "error",
            "cancel_requested",
            "output_dir",
            "config_hash",
            "owner_pid",
            "owner_host",
            "owner_started",
        }
        updates = {key: value for key, value in fields.items() if key in allowed}
        if not updates:
            return
        if "status" in updates and isinstance(updates["status"], JobStatus):
            updates["status"] = updates["status"].value
        assignments = ", ".join(f"{key} = ?" for key in updates)
        values = list(updates.values())
        with self._tx():
            self._conn.execute(
                f"UPDATE jobs SET {assignments}, updated_at = ? WHERE id = ?",  # noqa: S608
                (*values, now_iso(), job_id),
            )

    def request_cancel(self, job_id: str) -> bool:
        with self._tx():
            count = self._conn.execute(
                "UPDATE jobs SET cancel_requested = 1, updated_at = ? "
                "WHERE id = ? AND status IN (?, ?, ?)",
                (
                    now_iso(),
                    job_id,
                    JobStatus.QUEUED.value,
                    JobStatus.RUNNING.value,
                    JobStatus.VERIFYING.value,
                ),
            ).rowcount
        return bool(count)

    def is_cancel_requested(self, job_id: str) -> bool:
        row = self._conn.execute(
            "SELECT cancel_requested FROM jobs WHERE id = ?", (job_id,)
        ).fetchone()
        return bool(row["cancel_requested"]) if row is not None else False

    # Items
    def add_item(
        self,
        job_id: str,
        seq: int,
        input_path: str,
        *,
        status: JobStatus = JobStatus.QUEUED,
        output_path: str | None = None,
    ) -> None:
        with self._tx():
            self._conn.execute(
                "INSERT INTO job_items(job_id, seq, input_path, status, output_path, "
                "updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                (job_id, seq, input_path, status.value, output_path, now_iso()),
            )

    def _row_to_item(self, row: sqlite3.Row) -> JobItemRecord:
        return JobItemRecord(
            job_id=row["job_id"],
            seq=row["seq"],
            input_path=row["input_path"],
            input_sha256=row["input_sha256"],
            input_size=row["input_size"],
            input_mtime=row["input_mtime"],
            status=JobStatus(row["status"]),
            output_path=row["output_path"],
            output_sha256=row["output_sha256"],
            error=row["error"],
            attempts=row["attempts"],
            updated_at=row["updated_at"],
        )

    def get_items(self, job_id: str) -> list[JobItemRecord]:
        rows = self._conn.execute(
            "SELECT * FROM job_items WHERE job_id = ? ORDER BY seq", (job_id,)
        ).fetchall()
        return [self._row_to_item(row) for row in rows]

    def get_item_result_json(self, job_id: str, seq: int) -> str | None:
        row = self._conn.execute(
            "SELECT result_json FROM job_items WHERE job_id = ? AND seq = ?",
            (job_id, seq),
        ).fetchone()
        return row["result_json"] if row is not None else None

    def update_item(self, job_id: str, seq: int, **fields) -> None:
        allowed = {
            "input_sha256",
            "input_size",
            "input_mtime",
            "status",
            "output_path",
            "output_sha256",
            "error",
            "attempts",
            "result_json",
        }
        updates = {key: value for key, value in fields.items() if key in allowed}
        if not updates:
            return
        if "status" in updates and isinstance(updates["status"], JobStatus):
            updates["status"] = updates["status"].value
        assignments = ", ".join(f"{key} = ?" for key in updates)
        values = list(updates.values())
        with self._tx():
            self._conn.execute(
                f"UPDATE job_items SET {assignments}, updated_at = ? "  # noqa: S608
                "WHERE job_id = ? AND seq = ?",
                (*values, now_iso(), job_id, seq),
            )

    def bump_attempts(self, job_id: str, seq: int) -> int:
        with self._tx():
            self._conn.execute(
                "UPDATE job_items SET attempts = attempts + 1, updated_at = ? "
                "WHERE job_id = ? AND seq = ?",
                (now_iso(), job_id, seq),
            )
        row = self._conn.execute(
            "SELECT attempts FROM job_items WHERE job_id = ? AND seq = ?",
            (job_id, seq),
        ).fetchone()
        return int(row["attempts"]) if row is not None else 0

    # Runs and outputs
    def add_stage(
        self,
        job_id: str,
        item_seq: int,
        name: str,
        *,
        adapter_id: str | None,
        started_at: str,
        duration_s: float,
        status: str,
    ) -> None:
        with self._tx():
            self._conn.execute(
                "INSERT INTO stages(job_id, item_seq, name, adapter_id, started_at, "
                "duration_s, status) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (job_id, item_seq, name, adapter_id, started_at, duration_s, status),
            )

    def add_output(
        self,
        job_id: str,
        item_seq: int,
        *,
        path: str,
        format: str,
        size: int,
        sha256: str,
        validation_level: str,
        validation_passed: bool,
    ) -> None:
        with self._tx():
            self._conn.execute(
                "INSERT INTO outputs(job_id, item_seq, path, format, size, sha256, "
                "validation_level, validation_passed) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    job_id,
                    item_seq,
                    path,
                    format,
                    size,
                    sha256,
                    validation_level,
                    int(validation_passed),
                ),
            )

    def add_adapter_run(
        self,
        job_id: str,
        item_seq: int,
        *,
        adapter_id: str,
        version: str | None,
        started_at: str,
        duration_s: float,
        status: str,
        error_code: str | None = None,
    ) -> None:
        with self._tx():
            self._conn.execute(
                "INSERT INTO adapter_runs(job_id, item_seq, adapter_id, version, "
                "started_at, duration_s, status, error_code) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    job_id,
                    item_seq,
                    adapter_id,
                    version,
                    started_at,
                    duration_s,
                    status,
                    error_code,
                ),
            )

    def adapter_versions(self, job_id: str) -> dict[str, str | None]:
        rows = self._conn.execute(
            "SELECT DISTINCT adapter_id, version FROM adapter_runs WHERE job_id = ?",
            (job_id,),
        )
        return {row["adapter_id"]: row["version"] for row in rows}

    def count_outputs(self, job_id: str) -> int:
        row = self._conn.execute(
            "SELECT COUNT(*) AS c FROM outputs WHERE job_id = ?", (job_id,)
        ).fetchone()
        return int(row["c"])
