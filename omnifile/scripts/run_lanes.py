#!/usr/bin/env python3
"""Local test orchestrator for OmniFile Engine.

Runs the test lanes that are possible on the current host, keeps raw evidence
under artifacts/test-reports/<commit>/<platform>/<lane>/<run-id>/, and never
reports a blocked or failed lane as success.

Usage:
  python scripts/run_lanes.py --list
  python scripts/run_lanes.py --lane linux-base --lane simulated-windows
  python scripts/run_lanes.py --all
  python scripts/run_lanes.py --all --dry-run
  python scripts/run_lanes.py --all --resume
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # omnifile/
REPO = ROOT.parent
EVIDENCE = REPO / "artifacts" / "test-reports"
PYTHON = sys.executable
PYTEST = [PYTHON, "-m", "pytest"]


def _git(args: list[str]) -> str:
    try:
        return subprocess.run(  # noqa: S603 - fixed git command
            ["git", *args],  # noqa: S607
            cwd=REPO,
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        ).stdout.strip()
    except OSError:
        return ""


def _tool_env() -> dict[str, str]:
    env = os.environ.copy()
    ffmpeg_bin = Path("/opt/freebuff/ffmpeg/bin")
    if ffmpeg_bin.is_dir():
        env["PATH"] = f"{ffmpeg_bin}{os.pathsep}{env.get('PATH', '')}"
    return env


def _lane_commands(lane: str, ev: Path) -> tuple[str, list[list[str]], str]:
    """Return (status_hint, commands, note). Empty commands means blocked."""
    pytest_base = [*PYTEST, "-q", "--timeout=240"]
    if lane == "linux-base":
        if os.name == "nt":
            return "BLOCKED", [], "linux-base lane needs a Linux host"
        return (
            "RUN",
            [
                [
                    *pytest_base,
                    "-ra",
                    "--cov=omnifile",
                    "--cov-branch",
                    "--cov-report=term-missing",
                    f"--cov-report=xml:{ev / 'coverage.xml'}",
                    f"--cov-report=json:{ev / 'coverage.json'}",
                    f"--junitxml={ev / 'junit.xml'}",
                ]
            ],
            "Full test suite, coverage and JUnit",
        )
    if lane == "simulated-windows":
        return (
            "RUN",
            [
                [
                    *pytest_base,
                    "tests/test_windows_contracts.py",
                    "tests/test_config.py",
                    "tests/test_store.py",
                    "tests/test_security.py",
                    "tests/test_archive_adapter.py",
                    f"--junitxml={ev / 'junit.xml'}",
                ]
            ],
            "SIMULATED_WINDOWS contract lane; not native Windows evidence",
        )
    if lane == "linux-tools":
        return (
            "RUN",
            [
                [
                    *pytest_base,
                    "-ra",
                    "tests/test_real_tools.py",
                    "tests/test_media_adapter.py",
                    "tests/test_optional_adapters.py",
                    f"--junitxml={ev / 'junit.xml'}",
                ]
            ],
            "Real optional tools available on PATH; skips are recorded",
        )
    if lane == "security":
        return (
            "RUN",
            [
                [PYTHON, "-m", "ruff", "check", "src", "tests"],
                [PYTHON, "-m", "ruff", "format", "--check", "src", "tests"],
                [PYTHON, "-m", "pip_audit"],
            ],
            "Lint, format and dependency audit",
        )
    if lane == "benchmark":
        return (
            "RUN",
            [
                [
                    PYTHON,
                    str(REPO / "artifacts" / "bench" / "run_benchmark.py"),
                    "--out",
                    str(ev / "benchmark.json"),
                ]
            ],
            "Benchmark timing on a shared host is noisy; compare with baseline",
        )
    if lane == "packaging":
        return (
            "RUN",
            [
                ["uv", "lock", "--check"],
                ["uv", "build", "--out-dir", str(ev / "dist")],
            ],
            "Lock check and wheel/sdist build",
        )
    if lane in ("windows-native", "wine"):
        if os.name == "nt":
            return (
                "RUN",
                [[*pytest_base, "-ra", f"--junitxml={ev / 'junit.xml'}"]],
                "Native Windows full suite",
            )
        return (
            "BLOCKED",
            [],
            "No native Windows host here; use GitHub windows-latest or a Windows PC",
        )
    raise ValueError(lane)


LANES = [
    "linux-base",
    "simulated-windows",
    "linux-tools",
    "security",
    "benchmark",
    "packaging",
    "windows-native",
    "wine",
]


def _latest_passed(sha: str, plat: str, lane: str) -> bool:
    base = EVIDENCE / sha / plat / lane
    if not base.is_dir():
        return False
    for entry in sorted(base.iterdir(), reverse=True):
        meta = entry / "meta.json"
        try:
            data = json.loads(meta.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        return data.get("status") == "PASSED"
    return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lane", action="append", choices=LANES)
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--timeout", type=int, default=900)
    args = parser.parse_args(argv)
    if args.list:
        print("\n".join(LANES))
        return 0
    selected = LANES if args.all or not args.lane else args.lane
    sha = _git(["rev-parse", "--short", "HEAD"]) or "nogit"
    plat = f"{platform.system().lower()}-{platform.machine().lower()}"
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    env = _tool_env()
    summary = []
    failed = False
    for lane in selected:
        if args.resume and _latest_passed(sha, plat, lane):
            summary.append({"lane": lane, "status": "SKIPPED_PASSED"})
            print(f"{lane}: SKIPPED (passed evidence exists for {sha})")
            continue
        ev = EVIDENCE / sha / plat / lane / run_id
        hint, commands, note = _lane_commands(lane, ev)
        if hint == "BLOCKED":
            summary.append({"lane": lane, "status": "BLOCKED", "note": note})
            print(f"{lane}: BLOCKED - {note}")
            continue
        if args.dry_run:
            print(f"{lane}: would run {len(commands)} command(s) in {ev}")
            for command in commands:
                print("  ", " ".join(command))
            continue
        ev.mkdir(parents=True, exist_ok=True)
        started = time.monotonic()
        status = "PASSED"
        exits: list[int] = []
        for index, command in enumerate(commands, 1):
            log = ev / f"cmd{index}.log"
            with log.open("w", encoding="utf-8") as handle:
                handle.write(f"$ {' '.join(command)}\n")
                handle.flush()
                try:
                    done = subprocess.run(  # noqa: S603 - lane commands are fixed
                        command,
                        cwd=ROOT,
                        env=env,
                        stdout=handle,
                        stderr=subprocess.STDOUT,
                        timeout=args.timeout,
                        check=False,
                    )
                    code = done.returncode
                except subprocess.TimeoutExpired:
                    handle.write("\nTIMEOUT\n")
                    code = 124
            exits.append(code)
            if code != 0:
                status = "FAILED"
                break
        duration = round(time.monotonic() - started, 2)
        files = {}
        for path in sorted(ev.rglob("*")):
            if path.is_file():
                files[str(path.relative_to(ev))] = hashlib.sha256(
                    path.read_bytes()
                ).hexdigest()
        meta = {
            "lane": lane,
            "status": status,
            "commit": _git(["rev-parse", "HEAD"]),
            "platform": plat,
            "python": sys.version.split()[0],
            "run_id": run_id,
            "started_utc": run_id,
            "duration_s": duration,
            "commands": [" ".join(c) for c in commands],
            "exit_codes": exits,
            "note": note,
            "files_sha256": files,
        }
        (ev / "meta.json").write_text(
            json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        if status != "PASSED":
            failed = True
        summary.append(
            {"lane": lane, "status": status, "evidence": str(ev.relative_to(REPO))}
        )
        print(f"{lane}: {status} ({duration}s) -> {ev.relative_to(REPO)}")
    if not args.dry_run:
        summary_path = EVIDENCE / sha / plat / f"orchestrator-{run_id}.json"
        summary_path.write_text(
            json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
        )
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
