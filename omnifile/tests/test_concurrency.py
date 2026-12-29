"""Two-process claim race and stale-owner recovery tests (H05-T01)."""

from __future__ import annotations

import multiprocessing
import os
import socket
from pathlib import Path

from omnifile.errors import UsageError
from omnifile.models import FormatId, JobStatus, OverwritePolicy
from omnifile.store import (
    JobStore,
    job_owner_alive,
    job_owner_state,
    process_start_token,
)


def _create_job(store: JobStore, job_id: str = "j1") -> None:
    store.create_job(
        job_id=job_id,
        kind="single",
        target=FormatId.PNG,
        request_json="{}",
        allow_lossy=False,
        overwrite=OverwritePolicy.ERROR,
        output_dir=None,
        config_hash=None,
    )


def _claim_worker(db_path: str, job_id: str, barrier, release, queue) -> None:
    store = JobStore(db_path)
    try:
        barrier.wait(timeout=30)
        try:
            record = store.claim_job(
                job_id,
                owner_pid=os.getpid(),
                owner_host=socket.gethostname(),
                owner_started=process_start_token(os.getpid()),
            )
        except UsageError as exc:
            queue.put(("error", exc.message, exc.details))
        except Exception as exc:  # pragma: no cover - unexpected failure
            queue.put(("unexpected", repr(exc), {}))
        else:
            queue.put(("ok", record.id, record.owner_pid))
            release.wait(timeout=30)
    finally:
        store.close()


def _exit_soon(queue) -> None:
    queue.put(os.getpid())


def _dead_pid() -> int:
    ctx = multiprocessing.get_context("spawn")
    queue = ctx.Queue()
    process = ctx.Process(target=_exit_soon, args=(queue,))
    process.start()
    pid = int(queue.get(timeout=30))
    process.join(timeout=30)
    assert process.exitcode == 0
    return pid


def test_two_process_claim_race_has_one_winner(tmp_path: Path) -> None:
    db_path = str(tmp_path / "state" / "jobs.sqlite")
    store = JobStore(db_path)
    try:
        _create_job(store)
    finally:
        store.close()

    ctx = multiprocessing.get_context("spawn")
    barrier = ctx.Barrier(2)
    release = ctx.Event()
    queue = ctx.Queue()
    workers = [
        ctx.Process(target=_claim_worker, args=(db_path, "j1", barrier, release, queue))
        for _ in range(2)
    ]
    for worker in workers:
        worker.start()
    try:
        results = [queue.get(timeout=60), queue.get(timeout=60)]
    finally:
        release.set()
        for worker in workers:
            worker.join(timeout=30)
            assert worker.exitcode == 0
    winners = [item for item in results if item[0] == "ok"]
    losers = [item for item in results if item[0] == "error"]
    assert not [item for item in results if item[0] == "unexpected"]
    assert len(winners) == 1, results
    assert len(losers) == 1, results
    assert "still running in another process" in losers[0][1]
    assert losers[0][2]["owner_state"] == "alive"
    reopened = JobStore(db_path)
    try:
        record = reopened.get_job("j1")
        assert record is not None and record.status == JobStatus.RUNNING
        assert record.owner_pid == winners[0][2]
    finally:
        reopened.close()


def test_recover_marks_dead_owner_interrupted(tmp_path: Path) -> None:
    db_path = tmp_path / "state" / "jobs.sqlite"
    store = JobStore(db_path)
    try:
        _create_job(store, "dead")
        store.update_job(
            "dead",
            status=JobStatus.RUNNING,
            owner_pid=_dead_pid(),
            owner_host=socket.gethostname(),
            owner_started=None,
        )
        assert store.recover() == 1
        assert store.get_job("dead").status == JobStatus.INTERRUPTED
        # A second recovery pass is idempotent.
        assert store.recover() == 0
        rows = store._conn.execute("PRAGMA integrity_check").fetchall()
        assert [row[0] for row in rows] == ["ok"]
    finally:
        store.close()


def test_pid_reuse_is_not_treated_as_live_owner(tmp_path: Path) -> None:
    pid = os.getpid()
    host = socket.gethostname()
    current = process_start_token(pid)
    assert current is not None
    stale_token = f"{current}-old"
    assert job_owner_state(pid, host, stale_token) == "dead"
    assert job_owner_alive(pid, host, stale_token) is False
    assert job_owner_state(pid, host, current) == "alive"

    store = JobStore(tmp_path / "state" / "jobs.sqlite")
    try:
        _create_job(store, "reused")
        store.update_job(
            "reused",
            status=JobStatus.RUNNING,
            owner_pid=pid,
            owner_host=host,
            owner_started=stale_token,
        )
        assert store.recover() == 1
        assert store.get_job("reused").status == JobStatus.INTERRUPTED
        claimed = store.claim_job(
            "reused",
            owner_pid=pid,
            owner_host=host,
            owner_started=current,
        )
        assert claimed.status == JobStatus.RUNNING
        assert claimed.owner_started == current
    finally:
        store.close()


def test_foreign_host_owner_is_unknown_and_not_stolen(tmp_path: Path) -> None:
    pid = os.getpid()
    host = socket.gethostname()
    current = process_start_token(pid)
    assert job_owner_state(pid, "other-host.invalid", current) == "unknown"
    assert job_owner_alive(pid, "other-host.invalid", current) is True

    store = JobStore(tmp_path / "state" / "jobs.sqlite")
    try:
        _create_job(store, "foreign")
        store.update_job(
            "foreign",
            status=JobStatus.RUNNING,
            owner_pid=pid,
            owner_host="other-host.invalid",
            owner_started=current,
        )
        assert store.recover() == 0
        assert store.get_job("foreign").status == JobStatus.RUNNING
        try:
            store.claim_job(
                "foreign",
                owner_pid=pid,
                owner_host=host,
                owner_started=current,
            )
        except UsageError as exc:
            assert exc.details["owner_state"] == "unknown"
            assert "another host" in exc.message
        else:  # pragma: no cover - the claim must be refused
            raise AssertionError("a foreign-host owner was stolen")
        assert store.get_job("foreign").status == JobStatus.RUNNING
    finally:
        store.close()


def test_missing_owner_process_is_dead(tmp_path: Path) -> None:
    host = socket.gethostname()
    assert job_owner_state(None, host, None) == "dead"
    assert job_owner_state(2**31 - 1, host, None) == "dead"
    assert job_owner_state(0, host, None) == "dead"
