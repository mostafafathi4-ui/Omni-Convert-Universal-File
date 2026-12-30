#!/usr/bin/env python3
"""Clean-install recovery drill for a built wheel (H15-T04).

Usage (from the omnifile folder):
    .venv/bin/python scripts/recovery_drill.py \
        --wheel ../artifacts/test-reports/local-tools/wheel/omnifile_engine-0.1.0-py3-none-any.whl \
        --out ../artifacts/test-reports/local-tools/recovery-drill/recovery.json

The script:
1. Creates a clean venv at a path with a space and Persian characters.
2. Installs only the built wheel into that venv and checks that the module is
   imported from site-packages (not the repository source tree).
3. Runs doctor / inspect / convert / verify with the installed console script.
4. Starts a batch conversion with a slow fake office tool, kills the process
   with SIGKILL after the first output, starts a new process (simulated
   reboot) and resumes the job to completion.
5. Runs an interrupted single conversion (SIGTERM), resumes it, and checks
   JSON manifests/reports and the SQLite integrity check.

POSIX only for the signal and shell-tool parts; Windows prints N/A.
"""

from __future__ import annotations

import argparse
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
import venv
from pathlib import Path

VERSION = "0.1.0"


def _write(path: Path, data: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data, encoding="utf-8")
    return path


def fake_soffice(directory: Path) -> Path:
    path = directory / "fake-soffice"
    body = """#!/bin/sh
if [ "$1" = "--version" ]; then echo "LibreOffice 26.8.4 fake"; exit 0; fi
echo run >> "$(dirname "$0")/tool.log"
sleep 1.2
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
stem=${base%.*}
ext=${to%%:*}
printf '%%PDF-1.4\\n%% recovery drill\\n' > "$out/$stem.$ext"
"""
    _write(path, body)
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


def make_docx(path: Path, text: str) -> Path:
    from docx import Document

    document = Document()
    document.add_paragraph(text)
    path.parent.mkdir(parents=True, exist_ok=True)
    document.save(str(path))
    return path


def run_cli(bin_dir: Path, config: Path, env: dict[str, str], *args: str):
    return subprocess.run(  # noqa: S603 - trusted venv binary
        [str(bin_dir / "omnifile"), "--config", str(config), *args],
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )


def start_cli(bin_dir: Path, config: Path, env: dict[str, str], *args: str):
    return subprocess.Popen(  # noqa: S603 - trusted venv binary
        [str(bin_dir / "omnifile"), "--config", str(config), *args],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )


def wait_for(predicate, timeout: float = 40.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.1)
    raise AssertionError("timed out waiting for drill state")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    wheel = args.wheel.resolve()
    report: dict[str, object] = {
        "schema": "omnifile-recovery-drill/1",
        "wheel": str(wheel),
        "wheel_bytes": wheel.stat().st_size,
        "platform": sys.platform,
        "steps": [],
        "problems": [],
    }
    if os.name == "nt":
        report["status"] = "N/A"
        report["reason"] = "POSIX signal and shell fake tool drill is Linux only"
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))
        return 0

    import signal

    work = Path(tempfile.mkdtemp(prefix="omni-drill-"))
    venv_dir = work / "clean venv تست"
    venv.EnvBuilder(with_pip=True).create(venv_dir)
    bin_dir = venv_dir / "bin"
    python = bin_dir / "python"
    install = subprocess.run(  # noqa: S603 - trusted venv pip
        [str(python), "-m", "pip", "install", "-q", str(wheel)],
        capture_output=True,
        text=True,
        timeout=600,
    )
    report["install"] = {
        "venv": str(venv_dir),
        "returncode": install.returncode,
        "stderr_tail": install.stderr[-400:],
    }
    if install.returncode != 0:
        report["problems"].append("pip install failed")
        report["status"] = "FAILED"
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))
        return 1

    module_check = subprocess.run(  # noqa: S603 - trusted venv python
        [
            str(python),
            "-c",
            "import omnifile; print(omnifile.__file__)",
        ],
        capture_output=True,
        text=True,
        cwd=str(work),
        timeout=60,
    )
    module_path = module_check.stdout.strip()
    report["module_path"] = module_path
    normalized = module_path.replace("\\", "/")
    repo_root = str(Path(__file__).resolve().parents[1])
    if "/site-packages/omnifile/" not in normalized or normalized.startswith(
        (repo_root, "/workspace/chats")
    ):
        report["problems"].append(f"module not from site-packages: {module_path}")

    env = os.environ.copy()
    for key in list(env):
        if key.startswith("OMNIFILE"):
            env.pop(key)
    for name, folder in (
        ("XDG_CACHE_HOME", "cache"),
        ("XDG_DATA_HOME", "data"),
        ("XDG_CONFIG_HOME", "config"),
    ):
        target = work / folder
        target.mkdir(parents=True, exist_ok=True)
        env[name] = str(target)
    env["HOME"] = str(work / "home")
    (work / "home").mkdir(exist_ok=True)
    env["PYTHONIOENCODING"] = "utf-8"
    env.pop("PYTHONPATH", None)

    tools_dir = work / "tools"
    tools_dir.mkdir()
    tool = fake_soffice(tools_dir)
    config = _write(
        work / "config.json",
        json.dumps(
            {
                "tools": {"soffice": str(tool)},
                "storage": {
                    "db_path": str(work / "jobs.sqlite"),
                    "artifacts_dir": str(work / "artifacts"),
                    "probe_cache_ttl_seconds": 0,
                },
                "resources": {
                    "timeout_seconds": 60.0,
                    "probe_timeout_seconds": 10.0,
                    "max_retries": 1,
                    "retry_backoff_seconds": 0.05,
                },
            }
        ),
    )

    # Step 1: fresh CLI checks with the installed console script.
    png = work / "in" / "файл تست.png"
    png.parent.mkdir(parents=True)
    from PIL import Image

    Image.new("RGB", (16, 16), (20, 120, 220)).save(png, format="PNG")
    out_bmp = work / "out" / "image.bmp"
    doctor = run_cli(bin_dir, config, env, "doctor", "--json")
    inspect = run_cli(bin_dir, config, env, "inspect", str(png), "--json")
    convert = run_cli(
        bin_dir,
        config,
        env,
        "convert",
        str(png),
        "--to",
        "bmp",
        "-o",
        str(out_bmp),
        "--json",
    )
    verify = run_cli(bin_dir, config, env, "verify", str(out_bmp), "--json")
    report["steps"].append(
        {
            "step": "installed_cli",
            "doctor": doctor.returncode,
            "inspect": inspect.returncode,
            "convert": convert.returncode,
            "verify": verify.returncode,
            "doctor_schema": json.loads(doctor.stdout).get("schema_version")
            if doctor.returncode == 0
            else None,
            "inspect_format": json.loads(inspect.stdout).get("format")
            if inspect.returncode == 0
            else None,
            "verify_passed": json.loads(verify.stdout).get("passed")
            if verify.returncode in (0, 5)
            else None,
        }
    )
    for name, proc in (
        ("doctor", doctor),
        ("inspect", inspect),
        ("convert", convert),
        ("verify", verify),
    ):
        if proc.returncode != 0:
            report["problems"].append(f"{name} returned {proc.returncode}")
    if not out_bmp.is_file():
        report["problems"].append("convert did not write output")

    # Step 2: batch hard-kill, new process resume (simulated reboot).
    batch_in = work / "batch-in"
    for name, text in (("a", "Alpha"), ("b", "Beta"), ("c", "Gamma")):
        make_docx(batch_in / f"{name}.docx", text)
    batch_out = work / "batch-out"
    process = start_cli(
        bin_dir,
        config,
        env,
        "batch",
        str(batch_in),
        "--to",
        "pdf",
        "--output-dir",
        str(batch_out),
        "--json",
    )
    try:
        wait_for(lambda: (batch_out / "a.pdf").is_file(), timeout=40)
        time.sleep(0.15)
        os.killpg(process.pid, signal.SIGKILL)
        process.wait(timeout=10)
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=10)
    listing = run_cli(bin_dir, config, env, "jobs", "list", "--json")
    job_id = json.loads(listing.stdout)["jobs"][0]["id"]
    resumed = run_cli(bin_dir, config, env, "jobs", "resume", job_id, "--json")
    resumed_payload = json.loads(resumed.stdout) if resumed.returncode in (0, 4) else {}
    report["steps"].append(
        {
            "step": "batch_kill_resume",
            "killed_after_first_output": (batch_out / "a.pdf").is_file(),
            "resume_exit": resumed.returncode,
            "status": resumed_payload.get("status"),
            "succeeded": resumed_payload.get("succeeded"),
            "total": resumed_payload.get("total"),
            "outputs": sorted(p.name for p in batch_out.iterdir())
            if batch_out.is_dir()
            else [],
            "temp_dirs": sorted(
                p.name for p in batch_out.iterdir() if p.name.startswith(".omnifile-")
            )
            if batch_out.is_dir()
            else [],
        }
    )
    if resumed.returncode != 0 or resumed_payload.get("succeeded") != 3:
        report["problems"].append("batch resume did not finish all items")
    if any(p.name.startswith(".omnifile-") for p in batch_out.iterdir()):
        report["problems"].append("orphan workspace remained after resume")

    # Step 3: interrupted single job with SIGTERM, then resume.
    single_in = work / "single.docx"
    make_docx(single_in, "Interrupted")
    single_out = work / "single-out" / "single.pdf"
    (tools_dir / "tool.log").unlink(missing_ok=True)
    process = start_cli(
        bin_dir,
        config,
        env,
        "convert",
        str(single_in),
        "--to",
        "pdf",
        "-o",
        str(single_out),
        "--json",
    )
    try:
        wait_for(lambda: (tools_dir / "tool.log").exists(), timeout=20)
        time.sleep(0.25)
        process.send_signal(signal.SIGTERM)
        stdout, stderr = process.communicate(timeout=20)
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=10)
    interrupted_payload = {}
    try:
        interrupted_payload = json.loads(stdout)
    except json.JSONDecodeError:
        report["problems"].append(f"interrupted output is not JSON: {stderr[:200]}")
    resumed_single = run_cli(
        bin_dir,
        config,
        env,
        "jobs",
        "resume",
        interrupted_payload.get("job_id", "x"),
        "--json",
    )
    report["steps"].append(
        {
            "step": "sigterm_interrupt_resume",
            "exit": process.returncode,
            "status": interrupted_payload.get("status"),
            "error_codes": [
                error.get("code") for error in interrupted_payload.get("errors", [])
            ],
            "resume_exit": resumed_single.returncode,
            "output": single_out.is_file(),
        }
    )
    if process.returncode != 8 or interrupted_payload.get("status") != "interrupted":
        report["problems"].append(
            "SIGTERM did not mark the job interrupted with exit 8"
        )
    if resumed_single.returncode != 0 or not single_out.is_file():
        report["problems"].append("resume after SIGTERM did not finish the job")

    # Step 4: stored JSON files and database integrity.
    import sqlite3

    artifacts = work / "artifacts"
    json_files = sorted(artifacts.rglob("*.json"))
    json_ok = 0
    for path in json_files:
        try:
            json.loads(path.read_text(encoding="utf-8"))
            json_ok += 1
        except (OSError, json.JSONDecodeError):
            report["problems"].append(f"invalid JSON artifact: {path.name}")
    with sqlite3.connect(work / "jobs.sqlite") as conn:
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
    report["steps"].append(
        {
            "step": "artifacts_and_db",
            "json_files": len(json_files),
            "json_valid": json_ok,
            "integrity_check": integrity,
        }
    )
    if integrity != "ok":
        report["problems"].append(f"integrity_check returned {integrity}")

    report["status"] = "PASSED" if not report["problems"] else "FAILED"
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "PASSED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
