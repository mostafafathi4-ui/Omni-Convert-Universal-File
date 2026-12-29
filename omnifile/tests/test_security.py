from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path

import pytest

from omnifile.adapters.base import CancelToken, run_tool
from omnifile.config import Settings
from omnifile.errors import (
    CancelledError,
    ToolFailedError,
    ToolMissingError,
    ToolTimeoutError,
)
from omnifile.models import JobStatus
from omnifile.verify import verify_file
from tests.helpers import make_png, request, write


def test_run_tool_nonzero_exit_and_stderr() -> None:
    with pytest.raises(ToolFailedError) as info:
        run_tool(
            [
                sys.executable,
                "-c",
                "import sys; print('bad', file=sys.stderr); sys.exit(3)",
            ],
            timeout=20,
        )
    assert info.value.retryable is True
    assert info.value.details["returncode"] == 3
    assert "bad" in info.value.details["stderr"]


def test_run_tool_missing_executable() -> None:
    with pytest.raises(ToolMissingError):
        run_tool(["definitely-not-a-real-tool-xyz"], timeout=5)


def test_run_tool_output_is_bounded() -> None:
    run = run_tool(
        [
            sys.executable,
            "-c",
            "import sys; sys.stdout.write('a' * 50000); sys.stderr.write('b' * 50000)",
        ],
        timeout=20,
        max_output=1024,
    )
    assert len(run.stdout) <= 1024 + 32
    assert run.stdout.endswith("[truncated]")
    assert len(run.stderr) <= 1024 + 32


def test_run_tool_timeout_stops_process_tree(tmp_path: Path) -> None:
    if os.name == "nt":
        pytest.skip("POSIX process groups are tested here")
    pid_file = tmp_path / "child.pid"
    script = (
        "import subprocess, sys, time\n"
        "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
        f"open({str(pid_file)!r}, 'w').write(str(child.pid))\n"
        "time.sleep(60)\n"
    )
    started = time.monotonic()
    with pytest.raises(ToolTimeoutError):
        run_tool([sys.executable, "-c", script], timeout=1.0)
    elapsed = time.monotonic() - started
    assert elapsed < 12
    assert pid_file.is_file()
    child_pid = int(pid_file.read_text())
    deadline = time.monotonic() + 5
    alive = True
    while time.monotonic() < deadline:
        if not _process_alive(child_pid):
            alive = False
            break
        time.sleep(0.1)
    assert alive is False


def _process_alive(pid: int) -> bool:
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


def test_run_tool_cancel_token(tmp_path: Path) -> None:
    if os.name == "nt":
        pytest.skip("POSIX process groups are tested here")
    token = CancelToken()
    threading.Timer(0.4, token.set).start()
    started = time.monotonic()
    with pytest.raises(CancelledError):
        run_tool(
            [sys.executable, "-c", "import time; time.sleep(60)"],
            timeout=30,
            cancel=token,
        )
    assert time.monotonic() - started < 12


def test_pre_cancelled_token_prevents_process_start() -> None:
    token = CancelToken()
    token.set()
    with pytest.raises(CancelledError):
        run_tool([sys.executable, "-c", "print('never')"], timeout=5, cancel=token)


def test_unicode_spaces_and_shell_characters_in_filenames(
    manager, tmp_path: Path
) -> None:
    weird_name = "پرونده; touch pwned.txt $(id) تست.png"
    source = tmp_path / weird_name
    make_png(source)
    out = tmp_path / "out.bmp"
    result = manager.run_file(request(source, "bmp", out))
    assert result.status == JobStatus.SUCCEEDED
    assert out.is_file()
    assert not (tmp_path / "pwned.txt").exists()
    assert not (Path.cwd() / "pwned.txt").exists()


def test_long_unicode_path(tmp_path: Path) -> None:
    deep = tmp_path
    if os.name == "nt":
        # Python on Windows needs the extended-length prefix for >260 chars.
        resolved = str(deep.resolve())
        if not resolved.startswith("\\\\?\\"):
            deep = Path("\\\\?\\" + resolved)
    for index in range(6):
        deep = deep / (f"پوشه بسیار طولانی شماره {index} " * 2)
    deep.mkdir(parents=True, exist_ok=True)
    source = deep / "فایل تصویری.png"
    make_png(source)
    evidence = verify_file(source)
    assert evidence.passed is True


def test_xml_external_entity_is_not_expanded(tmp_path: Path) -> None:
    secret = tmp_path / "secret.txt"
    write(secret, "TOPSECRET")
    xml = write(
        tmp_path / "xxe.xml",
        '<?xml version="1.0"?>'
        f'<!DOCTYPE foo [<!ENTITY xxe SYSTEM "file://{secret}">]>'
        "<root>&xxe;</root>",
    )
    result = verify_file(xml)
    assert result.passed is False
    assert "TOPSECRET" not in str(result.to_dict())


def test_defaults_disable_network_and_unknown_parsers() -> None:
    settings = Settings()
    assert settings.security.network_fetch is False
    assert settings.security.allow_symlinks is False
    assert settings.routing.allow_lossy is False
    assert settings.routing.max_hops == 2


def test_cancelled_token_blocks_runner_before_adapter(tmp_path: Path, registry) -> None:
    from omnifile.config import Settings
    from omnifile.runner import JobManager

    settings = Settings(
        storage={
            "db_path": str(tmp_path / "state.sqlite"),
            "artifacts_dir": str(tmp_path / "artifacts"),
        }
    )
    source = make_png(tmp_path / "a.png")
    out = tmp_path / "a.bmp"
    with JobManager(settings, registry=registry) as manager:
        token = CancelToken()
        token.set()
        request_obj = request(source, "bmp", out)
        with pytest.raises(CancelledError):
            manager._run_item("no-job", 0, request_obj, batch=False, cancel=token)
        assert not out.exists()
