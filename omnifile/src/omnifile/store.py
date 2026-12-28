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
]


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _pid_alive(pid: int) -> bool:
    """Return True when a process with this PID exists on this machine."""
    if pid <= 0:
        return False
    if os.name == "nt":  # pragma: no cover - Windows path
        import ctypes

        process_query_limited_information = 0x1000
        still_active = 259
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(process_query_limited_information, False, pid)
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return False
            return code.value == still_active
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def job_owner_alive(owner_pid: int | None, owner_host: str | None) -> bool:
    """Return True when the recorded owner process can still be running."""
    if owner_pid is None:
        return False
    if owner_host and owner_host != socket.gethostname():
        return False
    return _pid_alive(int(owner_pid))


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
        rows = self._conn.execute(
            "SELECT id, owner_pid, owner_host FROM jobs WHERE status IN (?, ?)",
            (JobStatus.RUNNING.value, JobStatus.VERIFYING.value),
        ).fetchall()
        stale = [
            row["id"]
            for row in rows
            if not job_owner_alive(row["owner_pid"], row["owner_host"])
        ]
        if not stale:
            return 0
        stamp = now_iso()
        placeholders = ",".join("?" for _ in stale)
        job_sql = (
            f"UPDATE jobs SET status = ?, updated_at = ? WHERE id IN ({placeholders})"  # noqa: S608 - placeholders only
        )
        item_sql = f"UPDATE job_items SET status = ?, updated_at = ? WHERE status IN (?, ?) AND job_id IN ({placeholders})"  # noqa: S608 - placeholders only
        with self._tx():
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
    ) -> JobRecord:
        stamp = now_iso()
        with self._tx():
            self._conn.execute(
                "INSERT INTO jobs(id, kind, status, target, request_json, allow_lossy, "
                "overwrite, output_dir, created_at, updated_at, config_hash, "
                "owner_pid, owner_host) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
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
