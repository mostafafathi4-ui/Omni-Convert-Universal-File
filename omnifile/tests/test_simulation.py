"""Fault-injection and crash-recovery simulations.

The tests use real child processes and fake external tools that sleep, fail or
write partial output. They simulate a tool crash, a tool timeout with leftover
child process, a tool removed after probing, SIGINT (Ctrl+C), a hard process
kill with resume, corrupted output on disk and an unwritable output folder.
"""

from __future__ import annotations

import json
import os
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import time
from pathlib import Path

import pytest

from omnifile.config import Settings
from omnifile.models import FormatId, JobStatus
from omnifile.runner import JobManager
from tests.helpers import make_docx, make_png, request, write

pytestmark = pytest.mark.skipif(
    os.name == "nt", reason="POSIX signals and shell fake tools are tested here"
)

FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")


def fake_soffice(
    directory: Path,
    *,
    log: Path,
    started: Path | None = None,
    child_pid: Path | None = None,
    mode: str = "ok",
) -> Path:
    """Create a fake LibreOffice tool.

    mode=ok: convert after a short pause and write a valid minimal PDF.
    mode=fail: write partial output, print to stderr and exit 3.
    mode=slow_once: the first conversion hangs for 10 s, later ones are fast.
    mode=hang: every conversion sleeps for 60 s (or 30 s when child_pid is set).
    """
    path = directory / "soffice"
    marker = f"touch {shlex.quote(str(started))}" if started else ":"
    child = (
        f"sleep 30 & echo $! > {shlex.quote(str(child_pid))}; wait"
        if child_pid
        else "sleep 10"
    )
    if mode == "fail":
        action = (
            'printf "partial" > "$out/$stem.$ext"\n'
            'echo "simulated tool crash" >&2\n'
            "exit 3\n"
        )
    elif mode == "slow_once":
        action = (
            'if [ "$(wc -l < '
            + shlex.quote(str(log))
            + ')" -le 1 ]; then sleep 10; fi\n'
            "printf '%%PDF-1.4\\n%% fake office\\n' > \"$out/$stem.$ext\"\n"
        )
    elif mode == "hang":
        action = (
            (f"{child}\nprintf '%%PDF-1.4\\n%% fake office\\n' > \"$out/$stem.$ext\"\n")
            if child_pid
            else (
                "sleep 60\n"
                "printf '%%PDF-1.4\\n%% fake office\\n' > \"$out/$stem.$ext\"\n"
            )
        )
    else:
        action = "printf '%%PDF-1.4\\n%% fake office\\n' > \"$out/$stem.$ext\"\n"
    body = f"""#!/bin/sh
if [ "$1" = "--version" ]; then echo "LibreOffice 26.8.4 fake"; exit 0; fi
echo "run" >> {shlex.quote(str(log))}
{marker}
sleep 0.4
to=""; out=""; input=""
while [ $# -gt 0 ]; do
  case "$1" in
    --convert-to) to="$2"; shift 2 ;;
    --outdir) out="$2"; shift 2 ;;
    -env:UserInstallation=*) shift ;;
    --*) shift ;;
    *) input="$1"; shift ;;
  esac
done
base=$(basename "$input")
stem=${{base%.*}}
ext=${{to%%:*}}
{action}
"""
    path.write_text(body, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


LONG_TIMEOUT_RESOURCES = {
    "timeout_seconds": 600.0,
    "probe_timeout_seconds": 10.0,
    "max_retries": 1,
    "retry_backoff_seconds": 0.05,
}


def cli_env(tmp_path: Path, tool: Path, **overrides: object) -> tuple[Path, dict]:
    env = os.environ.copy()
    for key in list(env):
        if key.startswith("OMNIFILE"):
            env.pop(key)
    for name, folder in (
        ("XDG_CACHE_HOME", "cache"),
        ("XDG_DATA_HOME", "data"),
        ("XDG_CONFIG_HOME", "config"),
    ):
        target = tmp_path / folder
        target.mkdir(parents=True, exist_ok=True)
        env[name] = str(target)
    config = tmp_path / "config.json"
    payload: dict = {
        "tools": {"soffice": str(tool)},
        "storage": {
            "db_path": str(tmp_path / "jobs.sqlite"),
            "artifacts_dir": str(tmp_path / "artifacts"),
            "probe_cache_ttl_seconds": 0,
        },
        "resources": {
            "timeout_seconds": 60.0,
            "probe_timeout_seconds": 10.0,
            "max_retries": 1,
            "retry_backoff_seconds": 0.05,
        },
    }
    payload.update(overrides)
    write(config, json.dumps(payload))
    return config, env


def run_cli(
    config: Path, env: dict, *args: str, timeout: float = 120.0
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "omnifile", "--config", str(config), *args],
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def start_cli(config: Path, env: dict, *args: str) -> subprocess.Popen[str]:
    return subprocess.Popen(
        [sys.executable, "-m", "omnifile", "--config", str(config), *args],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )


def wait_for(predicate, timeout: float = 30.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.1)
    raise AssertionError("timed out while waiting for simulated state")


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    stat_path = Path(f"/proc/{pid}/stat")
    if stat_path.is_file():
        try:
            state = stat_path.read_text().rsplit(")", 1)[1].split()[0]
        except (OSError, IndexError):
            return True
        return state != "Z"
    return True


def _temp_dirs(parent: Path) -> list[Path]:
    return [p for p in parent.iterdir() if p.name.startswith(".omnifile-")]


def test_simulation_tool_crash_retries_and_cleans_workspace(
    tmp_path: Path,
) -> None:
    log = tmp_path / "tool.log"
    tool = fake_soffice(tmp_path, log=log, mode="fail")
    config, env = cli_env(tmp_path, tool)
    source = make_docx(tmp_path / "plan.docx")
    out = tmp_path / "out" / "plan.pdf"
    completed = run_cli(
        config, env, "convert", str(source), "--to", "pdf", "-o", str(out), "--json"
    )
    assert completed.returncode == 4
    payload = json.loads(completed.stdout)
    assert payload["status"] == "failed"
    assert payload["errors"][0]["code"] == "TOOL_FAILED"
    assert "simulated tool crash" in payload["errors"][0]["message"].lower() or (
        "simulated tool crash" in json.dumps(payload["errors"][0].get("details", {}))
    )
    assert not out.exists()
    assert _temp_dirs(out.parent) == []
    # A retryable tool failure is retried once (max_retries=1).
    assert len(log.read_text(encoding="utf-8").splitlines()) == 2
    report = json.loads(Path(payload["report_path"]).read_text(encoding="utf-8"))
    assert report["status"] == "failed"


def test_simulation_tool_timeout_kills_child_tree(tmp_path: Path) -> None:
    log = tmp_path / "tool.log"
    child = tmp_path / "child.pid"
    tool = fake_soffice(tmp_path, log=log, child_pid=child, mode="hang")
    config, env = cli_env(
        tmp_path,
        tool,
        resources={
            "timeout_seconds": 0.8,
            "probe_timeout_seconds": 10.0,
            "max_retries": 1,
            "retry_backoff_seconds": 0.05,
        },
    )
    source = make_docx(tmp_path / "plan.docx")
    out = tmp_path / "out" / "plan.pdf"
    started = time.monotonic()
    completed = run_cli(
        config, env, "convert", str(source), "--to", "pdf", "-o", str(out), "--json"
    )
    elapsed = time.monotonic() - started
    assert completed.returncode == 4
    payload = json.loads(completed.stdout)
    assert payload["status"] == "failed"
    assert payload["errors"][0]["code"] == "TIMEOUT"
    assert elapsed < 20
    assert not out.exists()
    assert _temp_dirs(out.parent) == []
    assert len(log.read_text(encoding="utf-8").splitlines()) == 2
    assert child.is_file()
    pid = int(child.read_text(encoding="utf-8").strip())
    wait_for(lambda: not _alive(pid), timeout=5)


def test_simulation_tool_removed_after_probe_blocks_cleanly(
    tmp_path: Path,
) -> None:
    log = tmp_path / "tool.log"
    tool = fake_soffice(tmp_path, log=log)
    settings = Settings(
        tools={"soffice": str(tool)},
        storage={
            "db_path": str(tmp_path / "state.sqlite"),
            "artifacts_dir": str(tmp_path / "artifacts"),
            "probe_cache_ttl_seconds": 0,
        },
        resources={"timeout_seconds": 20.0, "probe_timeout_seconds": 10.0},
    )
    source = make_docx(tmp_path / "plan.docx")
    out = tmp_path / "plan.pdf"
    with JobManager(settings) as manager:
        assert manager.registry.probes()["libreoffice"].available is True
        tool.unlink()
        result = manager.run_file(request(source, "pdf", out))
    # The office adapter reports a clean conversion failure, not a crash.
    assert result.status == JobStatus.FAILED
    assert result.errors[0].code == "CONVERSION_FAILED"
    assert "not available" in result.errors[0].message
    assert not out.exists()


def test_simulation_cancel_running_job_from_second_process(tmp_path: Path) -> None:
    log = tmp_path / "tool.log"
    started = tmp_path / "started"
    tool = fake_soffice(tmp_path, log=log, started=started, mode="hang")
    config, env = cli_env(tmp_path, tool, resources=LONG_TIMEOUT_RESOURCES)
    source = make_docx(tmp_path / "plan.docx")
    out = tmp_path / "out" / "plan.pdf"
    process = start_cli(
        config, env, "convert", str(source), "--to", "pdf", "-o", str(out), "--json"
    )
    try:
        wait_for(started.exists)
        deadline = time.monotonic() + 20
        job_id = None
        while time.monotonic() < deadline:
            completed = run_cli(config, env, "jobs", "list", "--json")
            listing = json.loads(completed.stdout)
            jobs = [
                job for job in listing.get("jobs", []) if job["status"] == "running"
            ]
            if jobs:
                job_id = jobs[0]["id"]
                break
            time.sleep(0.1)
        assert job_id is not None
        cancelled = run_cli(config, env, "jobs", "cancel", job_id, "--json")
        assert cancelled.returncode == 0
        assert json.loads(cancelled.stdout)["cancel_requested"] is True
        stdout, stderr = process.communicate(timeout=20)
        assert process.returncode == 7, stderr
        payload = json.loads(stdout)
        assert payload["job_id"] == job_id
        assert payload["status"] == "cancelled"
        assert payload["errors"][0]["code"] == "CANCELLED"
        assert not out.exists()
        assert _temp_dirs(out.parent) == []
        report = json.loads(Path(payload["report_path"]).read_text(encoding="utf-8"))
        assert report["status"] == "cancelled"
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=10)


def test_simulation_sigint_marks_interrupted_and_resume_finishes(
    tmp_path: Path,
) -> None:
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
        process.send_signal(signal.SIGINT)
        stdout, stderr = process.communicate(timeout=20)
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=10)
    assert process.returncode == 8, stderr
    payload = json.loads(stdout)
    assert payload["status"] == "interrupted"
    assert payload["errors"][0]["code"] == "INTERRUPTED"
    assert not out.exists()
    assert _temp_dirs(out.parent) == []
    job_id = payload["job_id"]

    resumed = run_cli(config, env, "jobs", "resume", job_id, "--json")
    assert resumed.returncode == 0, resumed.stderr
    resumed_payload = json.loads(resumed.stdout)
    assert resumed_payload["status"] == "succeeded"
    assert out.read_bytes().startswith(b"%PDF-")
    assert _temp_dirs(out.parent) == []


def test_simulation_hard_kill_recovery_and_resume_batch(tmp_path: Path) -> None:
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

    jobs = run_cli(config, env, "jobs", "list", "--json")
    assert jobs.returncode == 0, jobs.stderr
    listing = json.loads(jobs.stdout)
    assert len(listing["jobs"]) == 1
    job_id = listing["jobs"][0]["id"]

    resumed = run_cli(config, env, "jobs", "resume", job_id, "--json")
    assert resumed.returncode == 0, resumed.stderr
    summary = json.loads(resumed.stdout)
    assert summary["status"] == "succeeded"
    assert summary["total"] == 3
    assert summary["succeeded"] == 3
    for name in ("a", "b", "c"):
        assert (out_dir / f"{name}.pdf").read_bytes().startswith(b"%PDF-")
    shown = run_cli(config, env, "jobs", "show", job_id, "--json")
    items = json.loads(shown.stdout)["items"]
    assert all(item["status"] == "succeeded" for item in items)
    # The completed first item is reused, not converted again. The killed item
    # may or may not have started its tool call, so the total is 3 or 4 runs.
    runs = len(log.read_text(encoding="utf-8").splitlines())
    assert 3 <= runs <= 4


def test_simulation_corrupted_output_is_rebuilt_on_resume(
    manager, tmp_path: Path
) -> None:
    source = make_png(tmp_path / "photo.png")
    out = tmp_path / "photo.bmp"
    result = manager.run_file(request(source, "bmp", out))
    assert result.status == JobStatus.SUCCEEDED
    out.write_bytes(b"corrupted on disk")
    resumed = manager.resume_job(result.job_id)
    assert resumed.status == JobStatus.SUCCEEDED
    assert out.read_bytes().startswith(b"BM")
    item = manager.store.get_items(result.job_id)[0]
    assert item.attempts == 2
    assert item.output_sha256


def test_simulation_unwritable_output_folder_fails_without_partial(
    manager, tmp_path: Path
) -> None:
    source = make_png(tmp_path / "photo.png")
    out_dir = tmp_path / "readonly"
    out_dir.mkdir()
    out_dir.chmod(0o555)
    out = out_dir / "photo.bmp"
    try:
        result = manager.run_file(request(source, "bmp", out))
    finally:
        out_dir.chmod(0o755)
    assert result.status == JobStatus.FAILED
    assert not out.exists()
    assert _temp_dirs(out_dir) == []
    report = json.loads(Path(result.report_path or "").read_text(encoding="utf-8"))
    assert report["status"] == "failed"


def test_simulation_media_tool_missing_at_runtime_blocks(tmp_path: Path) -> None:
    if not (FFMPEG and FFPROBE):
        pytest.skip("ffmpeg and ffprobe are not installed")
    # Configure a path that exists during probing and disappears before use.
    wrapper = tmp_path / "ffmpeg-wrapper"
    wrapper.write_text(f'#!/bin/sh\nexec {shlex.quote(str(FFMPEG))} "$@"\n')
    wrapper.chmod(wrapper.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    settings = Settings(
        tools={"ffmpeg": str(wrapper)},
        storage={
            "db_path": str(tmp_path / "state.sqlite"),
            "artifacts_dir": str(tmp_path / "artifacts"),
            "probe_cache_ttl_seconds": 0,
        },
        resources={"timeout_seconds": 20.0, "probe_timeout_seconds": 10.0},
    )
    from tests.helpers import make_wav

    source = make_wav(tmp_path / "tone.wav")
    out = tmp_path / "tone.flac"
    with JobManager(settings) as manager:
        assert manager.registry.probes()["ffmpeg"].available is True
        wrapper.unlink()
        result = manager.run_file(request(source, "flac", out))
    assert result.status == JobStatus.BLOCKED
    assert result.errors[0].code == "TOOL_MISSING"
    assert not out.exists()
    assert result.target_format == FormatId.FLAC


def test_simulation_resume_of_live_job_is_refused(tmp_path: Path) -> None:
    log = tmp_path / "tool.log"
    started = tmp_path / "started"
    tool = fake_soffice(tmp_path, log=log, started=started, mode="hang")
    # A long tool timeout keeps the job running while several slow CLI
    # processes list, show, resume and cancel it on a loaded machine.
    config, env = cli_env(tmp_path, tool, resources=LONG_TIMEOUT_RESOURCES)
    source = make_docx(tmp_path / "plan.docx")
    out = tmp_path / "out" / "plan.pdf"
    process = start_cli(
        config, env, "convert", str(source), "--to", "pdf", "-o", str(out), "--json"
    )
    try:
        wait_for(started.exists)
        deadline = time.monotonic() + 20
        job_id = None
        while time.monotonic() < deadline:
            completed = run_cli(config, env, "jobs", "list", "--json")
            listing = json.loads(completed.stdout)
            jobs = [
                job for job in listing.get("jobs", []) if job["status"] == "running"
            ]
            if jobs:
                job_id = jobs[0]["id"]
                break
            time.sleep(0.1)
        assert job_id is not None

        # A second process must not recover the live job or resume it.
        refused = run_cli(config, env, "jobs", "resume", job_id, "--json")
        assert refused.returncode == 2, refused.stderr
        error = json.loads(refused.stdout)["error"]
        assert error["code"] == "USAGE_ERROR"
        assert "still running" in error["message"].lower()
        shown = json.loads(
            run_cli(config, env, "jobs", "show", job_id, "--json").stdout
        )
        assert shown["job"]["status"] == "running"
        assert process.poll() is None
        assert not out.exists()

        cancelled = run_cli(config, env, "jobs", "cancel", job_id, "--json")
        assert cancelled.returncode == 0
        stdout, stderr = process.communicate(timeout=20)
        assert process.returncode == 7, stderr
        payload = json.loads(stdout)
        assert payload["status"] == "cancelled"
        assert not out.exists()
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=10)
