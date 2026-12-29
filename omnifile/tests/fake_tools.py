"""Build real fake-tool executables that work on POSIX and Windows.

Each fake tool is a Python script plus a small launcher that ``subprocess``
can execute without a shell on the current OS. This keeps the subprocess
contract (argv list, no shell, real quoting) intact on every platform.
"""

from __future__ import annotations

import os
import stat
import sys
from pathlib import Path


def python_tool(tmp_path: Path, name: str, code: str) -> Path:
    """Write a fake tool and return the executable path to configure."""
    script = tmp_path / f"{name}_fake.py"
    script.write_text(code, encoding="utf-8")
    if os.name == "nt":
        launcher = tmp_path / f"{name}.cmd"
        launcher.write_text(f'@"{sys.executable}" "{script}" %*\r\n', encoding="utf-8")
        return launcher
    launcher = tmp_path / name
    launcher.write_text(
        f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8"
    )
    launcher.chmod(launcher.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return launcher
