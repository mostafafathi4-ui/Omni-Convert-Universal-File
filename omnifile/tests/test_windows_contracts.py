"""Cross-platform contract tests run on Linux (SIMULATED_WINDOWS lane).

They cover Windows path rules, typed WinAPI boundaries, atomic job claims,
orphan workspace cleanup, cross-volume publish and the 7z preflight policy.
Native Windows runs are recorded separately; these tests never replace them.
"""

from __future__ import annotations

import errno
import json
import os
import socket
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from omnifile import runner as runner_module
from omnifile.adapters.archive import safe_member_path
from omnifile.adapters.base import _taskkill_command, _windows_creationflags
from omnifile.config import Settings
from omnifile.errors import SecurityError, UsageError
from omnifile.models import FormatId, JobStatus, OverwritePolicy
from omnifile.runner import JobManager, _publish_file, _translate_fs_error
from omnifile.store import (
    JobStore,
    _windows_process_info,
    job_owner_state,
    process_start_token,
)
from omnifile.verify import verify_file
from tests.fake_tools import python_tool
from tests.helpers import request, write

_OVERWRITE = OverwritePolicy.OVERWRITE


class _FakeFiletime:
    def __init__(self, value: int = 0) -> None:
        self.dwLowDateTime = value & 0xFFFFFFFF
        self.dwHighDateTime = value >> 32


class _FakeDword:
    def __init__(self, value: int = 0) -> None:
        self.value = value


class _FakeKernel32:
    ctypes = SimpleNamespace(byref=lambda value: value)
    wintypes = SimpleNamespace(
        DWORD=_FakeDword, BOOL=int, HANDLE=int, FILETIME=_FakeFiletime
    )

    def __init__(
        self,
        *,
        handle: int = 0x1_0000_0002,
        open_error: int = 0,
        exit_code: int = 259,
        fail_exit: bool = False,
        fail_exit_error: int = 5,
        created: int = 0x1_0000_0002,
        fail_times: bool = False,
    ) -> None:
        self.handle = handle
        self.open_error = open_error
        self.exit_code = exit_code
        self.fail_exit = fail_exit
        self.fail_exit_error = fail_exit_error
        self.created = created
        self.fail_times = fail_times
        self.closed: list[int] = []
        self.last_error = 0
        self.opened_pid: int | None = None

    def OpenProcess(self, _access: int, _inherit: bool, pid: int) -> int:
        self.opened_pid = pid
        if not self.handle:
            self.last_error = self.open_error
        return self.handle

    def GetLastError(self) -> int:
        return self.last_error

    def GetExitCodeProcess(self, _handle: int, code) -> int:
        if self.fail_exit:
            self.last_error = self.fail_exit_error
            return 0
        code.value = self.exit_code
        return 1

    def GetProcessTimes(self, _handle: int, created, _exit, _kernel, _user) -> int:
        if self.fail_times:
            return 0
        created.dwLowDateTime = self.created & 0xFFFFFFFF
        created.dwHighDateTime = self.created >> 32
        return 1

    def CloseHandle(self, handle: int) -> int:
        self.closed.append(handle)
        return 1


def test_windows_pid_uses_64bit_handle_and_access_denied_is_alive() -> None:
    api = _FakeKernel32()
    alive, token = _windows_process_info(1234, kernel32=api)
    assert alive is True
    assert token == str(0x1_0000_0002)
    assert api.opened_pid == 1234
    assert api.closed == [0x1_0000_0002]

    denied = _FakeKernel32(handle=0, open_error=5)
    assert _windows_process_info(4321, kernel32=denied) == (True, None)
    missing = _FakeKernel32(handle=0, open_error=87)
    assert _windows_process_info(4321, kernel32=missing) == (False, None)

    exited = _FakeKernel32(exit_code=0)
    assert _windows_process_info(99, kernel32=exited) == (False, None)

    unknown = _FakeKernel32(fail_exit=True, fail_exit_error=5)
    assert _windows_process_info(99, kernel32=unknown) == (True, None)

    no_token = _FakeKernel32(fail_times=True)
    assert _windows_process_info(99, kernel32=no_token) == (True, None)


def test_job_owner_state_handles_hosts_reuse_and_unknown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    host = socket.gethostname()
    assert job_owner_state(None, host, None) == "dead"
    assert job_owner_state(10, "another-host", None) == "unknown"
    monkeypatch.setattr("omnifile.store.process_info", lambda pid: (True, "start-1"))
    assert job_owner_state(10, host, "start-1") == "alive"
    assert job_owner_state(10, host.upper() + ".", "start-1") == "alive"
    assert job_owner_state(10, host, "start-old") == "dead"
    monkeypatch.setattr("omnifile.store.process_info", lambda pid: (True, None))
    assert job_owner_state(10, host, "start-1") == "unknown"
    monkeypatch.setattr("omnifile.store.process_info", lambda pid: (False, None))
    assert job_owner_state(10, host, "start-1") == "dead"


def test_windows_command_helpers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    flags = _windows_creationflags()
    assert flags & 0x00000200
    assert flags & 0x08000000
    monkeypatch.delenv("SYSTEMROOT", raising=False)
    monkeypatch.delenv("SystemRoot", raising=False)
    monkeypatch.delenv("WINDIR", raising=False)
    assert _taskkill_command(42) == ["taskkill", "/PID", "42", "/T", "/F"]
    fake_root = tmp_path / "Win"
    (fake_root / "System32").mkdir(parents=True)
    exe = fake_root / "System32" / "taskkill.exe"
    exe.write_bytes(b"MZ")
    assert _taskkill_command(42, system_root=str(fake_root))[0] == str(exe)


@pytest.mark.parametrize(
    "name",
    [
        "file.txt:stream",
        "trailing.",
        "trailing ",
        "bad<name",
        "bad|name",
        "nested/CON",
        "nested/COM1 .txt",
        "nested/a\x01b",
        "\\\\server\\share\\x",
    ],
)
def test_windows_unsafe_member_names_are_rejected(tmp_path: Path, name: str) -> None:
    root = tmp_path / "root"
    root.mkdir()
    with pytest.raises(SecurityError):
        safe_member_path(name, root)


def test_safe_unicode_member_name_is_accepted(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    target, parts = safe_member_path("پوشه/فایل تست.txt", root)
    assert parts == ("پوشه", "فایل تست.txt")
    assert root.resolve() in target.parents


def test_zip_member_case_collision_is_rejected(manager, tmp_path: Path) -> None:
    archive = tmp_path / "collide.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr("Report.txt", "one")
        handle.writestr("report.txt", "two")
    result = manager.run_file(request(archive, "tar", tmp_path / "out.tar"))
    assert result.status == JobStatus.FAILED
    assert result.errors[0].code == "SECURITY_VIOLATION"
    assert not (tmp_path / "out.tar").exists()


def test_windows_error_numbers_map_to_clear_codes() -> None:
    protected = OSError(errno.EACCES, "write protected")
    protected.winerror = 19
    mapped = _translate_fs_error(protected, "out.bmp")
    assert mapped is not None and mapped.code == "OUTPUT_ACCESS_DENIED"
    full = OSError(errno.ENOSPC, "disk full")
    full.winerror = 112
    mapped = _translate_fs_error(full, "out.bmp")
    assert mapped is not None and mapped.code == "DISK_FULL"


def test_publish_falls_back_to_copy_across_volumes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    src = tmp_path / "work" / "output.bin"
    dst = tmp_path / "out" / "final.bin"
    src.parent.mkdir()
    dst.parent.mkdir()
    src.write_bytes(b"converted-data")
    real_replace = os.replace

    def replace(src_arg, dst_arg):
        if Path(src_arg) == src:
            raise OSError(errno.EXDEV, "Invalid cross-device link")
        return real_replace(src_arg, dst_arg)

    monkeypatch.setattr(runner_module.os, "replace", replace)
    _publish_file(src, dst)
    assert dst.read_bytes() == b"converted-data"
    assert list(dst.parent.glob(".omnifile-publish-*")) == []


def test_publish_batch_restores_existing_files_on_later_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    work = tmp_path / "work"
    out = tmp_path / "out"
    work.mkdir()
    out.mkdir()
    first_src = work / "doc.md"
    aux_src = work / "assets" / "img.png"
    aux_src.parent.mkdir(parents=True)
    first_src.write_text("new text", encoding="utf-8")
    aux_src.write_bytes(b"new image")
    first_dst = out / "doc.md"
    aux_dst = out / "assets" / "img.png"
    aux_dst.parent.mkdir(parents=True)
    first_dst.write_text("old text", encoding="utf-8")
    aux_dst.write_bytes(b"old image")
    real_publish = runner_module._publish_file

    def failing_publish(src: Path, dst: Path) -> None:
        if dst == aux_dst:
            raise OSError(errno.EIO, "simulated publish failure")
        real_publish(src, dst)

    monkeypatch.setattr(runner_module, "_publish_file", failing_publish)
    with pytest.raises(OSError):
        runner_module._publish_batch([(first_src, first_dst), (aux_src, aux_dst)])
    assert first_dst.read_text(encoding="utf-8") == "old text"
    assert aux_dst.read_bytes() == b"old image"
    assert list(out.rglob(".omnifile-backup-*")) == []


def test_publish_batch_removes_new_files_on_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    work = tmp_path / "work"
    out = tmp_path / "out"
    work.mkdir()
    out.mkdir()
    first_src = work / "doc.md"
    second_src = work / "extra.txt"
    first_src.write_text("new", encoding="utf-8")
    second_src.write_text("extra", encoding="utf-8")
    first_dst = out / "doc.md"
    second_dst = out / "extra.txt"
    real_publish = runner_module._publish_file

    def failing_publish(src: Path, dst: Path) -> None:
        if dst == second_dst:
            raise OSError(errno.ENOSPC, "simulated disk full")
        real_publish(src, dst)

    monkeypatch.setattr(runner_module, "_publish_file", failing_publish)
    with pytest.raises(OSError):
        runner_module._publish_batch([(first_src, first_dst), (second_src, second_dst)])
    assert not first_dst.exists()
    assert not second_dst.exists()
    assert list(out.iterdir()) == []


def test_auxiliary_publish_failure_rolls_back_primary_output(
    manager, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.helpers import make_docx_with_image

    source = make_docx_with_image(tmp_path / "report.docx")
    out = tmp_path / "out" / "report.md"
    out.parent.mkdir(parents=True)
    out.write_text("previous good output", encoding="utf-8")
    real_publish = runner_module._publish_file

    def failing_publish(src: Path, dst: Path) -> None:
        if "assets" in dst.parts:
            raise OSError(errno.EIO, "simulated asset publish failure")
        real_publish(src, dst)

    monkeypatch.setattr(runner_module, "_publish_file", failing_publish)
    result = manager.run_file(
        request(
            source,
            "md",
            out,
            options={"extract_images": True},
            overwrite=OverwritePolicy.OVERWRITE,
        )
    )
    assert result.status != JobStatus.SUCCEEDED
    assert out.read_text(encoding="utf-8") == "previous good output"
    assets = out.parent / "assets"
    assert not assets.exists() or list(assets.rglob("*")) == []
    assert list(out.parent.rglob(".omnifile-backup-*")) == []


def _create_job(store: JobStore, job_id: str = "job1") -> None:
    store.create_job(
        job_id=job_id,
        kind="single",
        target=FormatId.BMP,
        request_json="{}",
        allow_lossy=False,
        overwrite=OverwritePolicy.ERROR,
        output_dir=None,
        config_hash=None,
    )
    store.add_item(job_id, 0, "input.png", output_path="out.bmp")


def test_claim_job_is_atomic_and_refuses_live_or_foreign_owner(
    tmp_path: Path,
) -> None:
    store = JobStore(tmp_path / "jobs.sqlite")
    try:
        _create_job(store)
        store.update_job("job1", status=JobStatus.INTERRUPTED)
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        try:
            claimed = store.claim_job(
                "job1",
                owner_pid=child.pid,
                owner_host=socket.gethostname(),
                owner_started=None,
            )
            assert claimed.status == JobStatus.RUNNING
            assert claimed.owner_pid == child.pid

            with pytest.raises(UsageError, match="still running"):
                store.claim_job(
                    "job1",
                    owner_pid=os.getpid(),
                    owner_host=socket.gethostname(),
                    owner_started=process_start_token(os.getpid()),
                )
        finally:
            child.kill()
            child.wait(timeout=10)
        after_death = store.claim_job(
            "job1",
            owner_pid=os.getpid(),
            owner_host=socket.gethostname(),
            owner_started=process_start_token(os.getpid()),
        )
        assert after_death.owner_pid == os.getpid()
    finally:
        store.close()


def test_recover_respects_foreign_host_and_pid_reuse(tmp_path: Path) -> None:
    store = JobStore(tmp_path / "jobs.sqlite")
    host = socket.gethostname()
    try:
        _create_job(store, "foreign")
        store.update_job(
            "foreign",
            status=JobStatus.RUNNING,
            owner_pid=os.getpid(),
            owner_host="another-host",
        )
        assert store.recover() == 0
        assert store.get_job("foreign").status == JobStatus.RUNNING
        with pytest.raises(UsageError, match="another host"):
            store.claim_job(
                "foreign",
                owner_pid=os.getpid(),
                owner_host=host,
                owner_started=process_start_token(os.getpid()),
            )

        _create_job(store, "reused")
        store.update_job(
            "reused",
            status=JobStatus.RUNNING,
            owner_pid=os.getpid(),
            owner_host=host,
            owner_started="not-the-real-start-token",
        )
        assert store.recover() == 1
        assert store.get_job("reused").status == JobStatus.INTERRUPTED
    finally:
        store.close()


def test_orphan_workspace_cleanup_only_touches_owned_dead_markers(
    settings: Settings, registry, tmp_path: Path
) -> None:
    store = JobStore(settings.storage.db_path)
    dead = subprocess.Popen([sys.executable, "-c", "pass"])
    dead.wait(timeout=10)
    alive = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    host = socket.gethostname()
    out = tmp_path / "out"
    out.mkdir()
    dead_dir = out / ".omnifile-dead"
    alive_dir = out / ".omnifile-alive"
    forged_dir = out / ".omnifile-forged"
    sentinel = out / ".omnifile-sentinel"
    try:

        def make_dir(path: Path, job_id: str) -> None:
            path.mkdir()
            write(
                path / ".omnifile-workspace.json",
                json.dumps(
                    {"schema_version": 1, "job_id": job_id, "path": str(path.resolve())}
                ),
            )
            write(path / "work.txt", "data")

        make_dir(dead_dir, "deadjob")
        make_dir(alive_dir, "livejob")
        make_dir(forged_dir, "declared-job")
        sentinel.mkdir()
        write(sentinel / "keep.txt", "keep")
        write(
            forged_dir / ".omnifile-workspace.json",
            json.dumps(
                {
                    "schema_version": 1,
                    "job_id": "other",
                    "path": str(forged_dir.resolve()),
                }
            ),
        )
        store.add_workspace(
            "deadjob",
            str(dead_dir.resolve()),
            seq=0,
            owner_pid=dead.pid,
            owner_host=host,
            owner_started=None,
        )
        store.add_workspace(
            "livejob",
            str(alive_dir.resolve()),
            seq=0,
            owner_pid=alive.pid,
            owner_host=host,
            owner_started=None,
        )
        store.add_workspace(
            "declared-job",
            str(forged_dir.resolve()),
            seq=0,
            owner_pid=dead.pid,
            owner_host=host,
            owner_started=None,
        )
        store.close()
        with JobManager(settings, registry=registry):
            pass
        assert not dead_dir.exists()
        assert alive_dir.is_dir()
        assert forged_dir.is_dir()
        assert sentinel.is_dir()
    finally:
        alive.kill()
        alive.wait(timeout=10)


FAKE_7Z = """
import pathlib, sys
mode = sys.argv[1]
src = pathlib.Path(sys.argv[-1])
text = src.read_bytes().decode("ascii", "ignore")
if mode == "l":
    print("Path = ok.txt")
    print("Size = 5")
    print("Packed Size = 5")
    print("Attributes = A")
    print()
    if "ENC" in text:
        print("Path = secret.txt")
        print("Size = 5")
        print("Encrypted = +")
        print()
    if "EVIL" in text:
        print("Path = ../evil.txt")
        print("Size = 5")
        print("Packed Size = 5")
        print()
    if "LINK" in text:
        print("Path = link")
        print("Size = 5")
        print("Symbolic Link = target")
        print()
elif mode == "x":
    if "EVIL" in text:
        pathlib.Path({sentinel!r}).write_text("x")
    out = next(a[2:] for a in sys.argv if a.startswith("-o"))
    target = pathlib.Path(out)
    target.mkdir(parents=True, exist_ok=True)
    if "FLOOD" in text:
        (target / "big.bin").write_bytes(b"A" * 5000)
        raise SystemExit(0)
    if "MANY" in text:
        for index in range(20):
            (target / f"many{{index}}.txt").write_text("x", encoding="utf-8")
            import time

            time.sleep(0.02)
        raise SystemExit(0)
    if "SIZELIE" in text:
        (target / "ok.txt").write_text("X" * 50, encoding="utf-8")
        raise SystemExit(0)
    name, payload = ("extra.txt", "other") if "DIFF" in text else ("ok.txt", "hello")
    (target / name).write_text(payload, encoding="utf-8")
elif mode == "t":
    sys.exit(0 if "VALID" in text else 2)
"""


def _fake_7z(tmp_path: Path, sentinel: Path) -> Path:
    return python_tool(tmp_path, "7z", FAKE_7Z.format(sentinel=str(sentinel)))


def _seven_zip_settings(tmp_path: Path, tool: Path) -> Settings:
    return Settings(
        tools={"seven_zip": str(tool)},
        storage={
            "db_path": str(tmp_path / "state.sqlite"),
            "artifacts_dir": str(tmp_path / "artifacts"),
            "probe_cache_ttl_seconds": 0,
        },
        resources={"timeout_seconds": 30.0, "probe_timeout_seconds": 10.0},
    )


def test_7z_preflight_rejects_unsafe_or_mismatched_extraction(
    tmp_path: Path, registry
) -> None:
    sentinel = tmp_path / "INVOKED"
    tool = _fake_7z(tmp_path, sentinel)
    settings = _seven_zip_settings(tmp_path, tool)
    with JobManager(settings) as manager:
        src = tmp_path / "in.7z"
        src.write_bytes(b"7z\xbc\xaf\x27\x1cEVIL")
        result = manager.run_file(request(src, "zip", tmp_path / "out.zip"))
        assert result.status == JobStatus.FAILED
        assert result.errors[0].code == "SECURITY_VIOLATION"
        assert not sentinel.exists()
        assert not (tmp_path / "evil.txt").exists()
        assert not (tmp_path / "out.zip").exists()

        for marker, expected in (
            (b"7z\xbc\xaf\x27\x1cENC", "UNSUPPORTED_FORMAT"),
            (b"7z\xbc\xaf\x27\x1cLINK", "SECURITY_VIOLATION"),
            (b"7z\xbc\xaf\x27\x1cDIFF", "CONVERSION_FAILED"),
        ):
            src.write_bytes(marker)
            result = manager.run_file(request(src, "zip", tmp_path / "out.zip"))
            assert result.status != JobStatus.SUCCEEDED
            assert result.errors[0].code == expected
            assert not (tmp_path / "out.zip").exists()

        src.write_bytes(b"7z\xbc\xaf\x27\x1cVALID")
        out = tmp_path / "ok.zip"
        result = manager.run_file(request(src, "zip", out))
        assert result.status == JobStatus.SUCCEEDED, result.errors
        with zipfile.ZipFile(out) as archive:
            assert archive.read("ok.txt") == b"hello"


def test_7z_verify_uses_tool_and_never_claims_reopen_from_magic_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tool = _fake_7z(tmp_path, tmp_path / "sentinel")
    bad = tmp_path / "bad.7z"
    bad.write_bytes(b"7z\xbc\xaf\x27\x1cBAD")
    good = tmp_path / "good.7z"
    good.write_bytes(b"7z\xbc\xaf\x27\x1cVALID")

    monkeypatch.setenv("PATH", str(tmp_path))
    bad_result = verify_file(bad)
    assert bad_result.passed is False
    good_result = verify_file(good)
    assert good_result.passed is True
    assert good_result.level.value == "reopen"
    assert tool.is_file()

    monkeypatch.setenv("PATH", "")
    magic_only = verify_file(bad)
    assert magic_only.passed is True
    assert magic_only.level.value == "magic"
    assert "magic only" in magic_only.details["note"]


def _pid_alive(pid: int) -> bool:
    if os.name == "nt":
        from omnifile.store import _windows_process_info

        return _windows_process_info(pid)[0]
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    stat_path = Path(f"/proc/{pid}/stat")
    if stat_path.is_file():
        try:
            return stat_path.read_text().rsplit(")", 1)[1].split()[0] != "Z"
        except OSError:
            return False
    return True


def _wait_dead(pid: int, timeout: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not _pid_alive(pid):
            return True
        time.sleep(0.05)
    return not _pid_alive(pid)


def test_run_tool_kills_leftover_grandchild_after_parent_exit(tmp_path: Path) -> None:
    from omnifile.adapters.base import run_tool

    pid_file = tmp_path / "child.pid"
    script = (
        "import subprocess, sys\n"
        "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
        f"open({str(pid_file)!r}, 'w').write(str(child.pid))\n"
        "print('parent done', flush=True)\n"
    )
    run = run_tool([sys.executable, "-c", script], timeout=10)
    assert "parent done" in run.stdout
    child_pid = int(pid_file.read_text())
    assert _wait_dead(child_pid) is True


def test_run_tool_timeout_kills_children_and_grandchildren(tmp_path: Path) -> None:
    from omnifile.adapters.base import run_tool
    from omnifile.errors import ToolTimeoutError

    pid_file = tmp_path / "timeout-child.pid"
    script = (
        "import subprocess, sys, time\n"
        "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
        f"open({str(pid_file)!r}, 'w').write(str(child.pid))\n"
        "time.sleep(60)\n"
    )
    with pytest.raises(ToolTimeoutError):
        run_tool([sys.executable, "-c", script], timeout=1.5)
    child_pid = int(pid_file.read_text())
    assert _wait_dead(child_pid) is True


def test_7z_extraction_stops_lying_size_and_file_count(tmp_path: Path) -> None:
    sentinel = tmp_path / "INVOKED"
    tool = _fake_7z(tmp_path, sentinel)
    src = tmp_path / "in.7z"
    out = tmp_path / "out.zip"

    limited = _seven_zip_settings(tmp_path, tool)
    limited = limited.model_copy(
        update={
            "security": limited.security.model_copy(
                update={
                    "max_archive_total_bytes": 100,
                    "max_archive_member_bytes": 1_000_000,
                    "max_archive_ratio": 1000.0,
                }
            )
        }
    )
    with JobManager(limited) as manager:
        src.write_bytes(b"7z\xbc\xaf\x27\x1cFLOOD")
        result = manager.run_file(request(src, "zip", out))
        assert result.status == JobStatus.FAILED
        assert result.errors[0].code == "SECURITY_VIOLATION"
        assert not out.exists()

        many = limited.model_copy(
            update={
                "security": limited.security.model_copy(
                    update={
                        "max_archive_members": 2,
                        "max_archive_total_bytes": 1_000_000,
                    }
                )
            }
        )
    with JobManager(many) as manager:
        src.write_bytes(b"7z\xbc\xaf\x27\x1cMANY")
        result = manager.run_file(request(src, "zip", out))
        assert result.status == JobStatus.FAILED
        assert result.errors[0].code == "SECURITY_VIOLATION"
        assert not out.exists()

    generous = _seven_zip_settings(tmp_path, tool).model_copy(
        update={
            "security": Settings().security.model_copy(
                update={"max_archive_total_bytes": 1_000_000}
            )
        }
    )
    with JobManager(generous) as manager:
        src.write_bytes(b"7z\xbc\xaf\x27\x1cSIZELIE")
        result = manager.run_file(request(src, "zip", out))
        assert result.status == JobStatus.FAILED
        assert result.errors[0].code == "SECURITY_VIOLATION"
        assert not out.exists()


def test_loudnorm_chain_rechunks_frames_for_flac() -> None:
    from omnifile.adapters.media import _LOUDNORM

    # FFmpeg 9: loudnorm sends 76800-sample frames and FLAC rejects them.
    assert "asetnsamples=n=4096" in _LOUDNORM


def test_ffmpeg_filter_parser_accepts_two_and_three_flag_rows() -> None:
    from omnifile.adapters.media import _FILTER_RE

    old = " TSC aap               AA->A      Apply Affine Projection"
    new = " TS scale             V->V       Scale the input video"
    audio = " .. loudnorm          A->A       EBU R128 loudness"
    header = "  T.. = Timeline support"
    assert _FILTER_RE.match(old).group(1) == "aap"
    assert _FILTER_RE.match(new).group(1) == "scale"
    assert _FILTER_RE.match(audio).group(1) == "loudnorm"
    assert _FILTER_RE.match(header) is None


def test_native_windows_unicode_spaces_drive_and_long_paths(tmp_path: Path) -> None:
    if os.name != "nt":
        pytest.skip("native Windows filesystem behavior")
    from tests.helpers import make_png

    settings = Settings(
        storage={
            "db_path": str(tmp_path / "native.sqlite"),
            "artifacts_dir": str(tmp_path / "artifacts"),
            "probe_cache_ttl_seconds": 0,
        }
    )
    names = [
        "with space.bmp",
        "فایل فارسی.bmp",
        "ملف عربي.bmp",
        "中文文件.bmp",
        "emoji-\U0001f680.bmp",
        "combining-e\u0301.bmp",
    ]
    with JobManager(settings) as manager:
        for name in names:
            source = make_png(tmp_path / f"src-{name}")
            out = tmp_path / "out" / name
            result = manager.run_file(request(source, "bmp", out, overwrite=_OVERWRITE))
            assert result.status == JobStatus.SUCCEEDED, (name, result.errors)
            assert out.is_file() and out.stat().st_size > 0
        # An absolute path with a drive letter and a deep long path.
        deep = tmp_path / ("d" * 60) / ("e" * 60) / ("f" * 60) / "long.bmp"
        result = manager.run_file(
            request(make_png(tmp_path / "long-src.png"), "bmp", str(deep.resolve()))
        )
        assert result.status == JobStatus.SUCCEEDED, result.errors
        assert deep.is_file()
        long_component = "x" * 300 + ".bmp"
        result = manager.run_file(
            request(
                make_png(tmp_path / "toolong-src.png"),
                "bmp",
                tmp_path / "longname" / long_component,
            )
        )
        assert result.status == JobStatus.FAILED, result.errors
        assert result.errors[0].code == "PATH_TOO_LONG", result.errors[0].message


def test_native_windows_junction_and_readonly_output(tmp_path: Path) -> None:
    if os.name != "nt":
        pytest.skip("native Windows reparse point and file lock behavior")
    from tests.helpers import make_png

    outside = tmp_path / "outside"
    outside.mkdir()
    root = tmp_path / "root"
    root.mkdir()
    junction = root / "link"
    made = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(junction), str(outside)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert made.returncode == 0, made.stderr
    with pytest.raises(SecurityError):
        safe_member_path("link/evil.txt", root)

    settings = Settings(
        storage={
            "db_path": str(tmp_path / "native.sqlite"),
            "artifacts_dir": str(tmp_path / "artifacts"),
            "probe_cache_ttl_seconds": 0,
        }
    )
    import ctypes
    from ctypes import wintypes

    source = make_png(tmp_path / "ro-src.png")
    out = tmp_path / "locked.bmp"
    out.write_bytes(b"old")
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
    kernel32.CreateFileW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    ]
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel32.CreateFileW(str(out), 0x80000000, 0, None, 3, 0x80, None)
    assert handle not in (None, ctypes.c_void_p(-1).value)
    try:
        with JobManager(settings) as manager:
            result = manager.run_file(request(source, "bmp", out, overwrite=_OVERWRITE))
        assert result.status == JobStatus.FAILED, result.errors
        assert result.errors[0].code == "OUTPUT_LOCKED"
    finally:
        kernel32.CloseHandle(handle)

    unc_root = Path(f"\\\\localhost\\{Path(tmp_path).drive.rstrip(':')}$")
    if unc_root.exists():
        unc_out = (
            unc_root
            / tmp_path.resolve().relative_to(Path(tmp_path.drive + "\\"))
            / "unc.bmp"
        )
        with JobManager(settings) as manager:
            result = manager.run_file(request(source, "bmp", unc_out))
        assert result.status == JobStatus.SUCCEEDED, result.errors
        assert unc_out.is_file()


def test_windows_console_error_uses_utf8_without_traceback(tmp_path: Path) -> None:
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "cp1252"
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "omnifile",
            "--config",
            str(tmp_path / "no.toml"),
            "doctor",
            "--json",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        timeout=60,
    )
    assert completed.returncode == 2
    payload = json.loads(completed.stdout)
    assert payload["ok"] is False
    assert payload["error"]["code"] == "CONFIG_ERROR"
