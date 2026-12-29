#!/usr/bin/env python3
"""Targeted mutation check for critical OmniFile logic (H14-T03).

Each mutant changes one source line in place, runs a focused pytest command
in a separate process, and restores the original file. A mutant is killed
when the focused tests fail. The report lists every mutant and its result.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # omnifile/


@dataclass(frozen=True)
class Mutant:
    mutant_id: str
    file: str
    old: str
    new: str
    tests: tuple[str, ...]


MUTANTS: tuple[Mutant, ...] = (
    Mutant(
        "DET-01",
        "src/omnifile/detection.py",
        'content, note = FormatId.PDF, "magic %PDF-"',
        'content, note = FormatId.PNG, "magic %PDF-"',
        ("tests/test_detection.py",),
    ),
    Mutant(
        "DET-02",
        "src/omnifile/detection.py",
        "if ext_format is not None and ext_format != content:",
        "if False and ext_format is not None and ext_format != content:",
        ("tests/test_detection.py", "tests/test_properties.py"),
    ),
    Mutant(
        "ARC-01",
        "src/omnifile/adapters/archive.py",
        'if any(part == ".." for part in parts):',
        "if False and any(part == '..' for part in parts):",
        ("tests/test_archive_adapter.py", "tests/test_properties.py"),
    ),
    Mutant(
        "ARC-02",
        "src/omnifile/adapters/archive.py",
        'if normalized.startswith("/") or _DRIVE_RE.match(normalized):',
        'if False and (normalized.startswith("/") or _DRIVE_RE.match(normalized)):',
        ("tests/test_archive_adapter.py",),
    ),
    Mutant(
        "OPT-01",
        "src/omnifile/adapters/base.py",
        "        if text in _TRUE_TEXT:\n            return True",
        "        if text in _TRUE_TEXT:\n            return False",
        ("tests/test_properties.py",),
    ),
    Mutant(
        "OPT-02",
        "src/omnifile/adapters/base.py",
        'if minimum is not None and parsed < minimum:\n        raise _bad_option(key, f"use an integer of at least {minimum}.", value)',
        'if False and minimum is not None and parsed < minimum:\n        raise _bad_option(key, f"use an integer of at least {minimum}.", value)',
        ("tests/test_properties.py",),
    ),
    Mutant(
        "OPT-03",
        "src/omnifile/adapters/base.py",
        'raise _bad_option(key, "use a number.", value) from exc',
        "raise _bad_option(key, 'use a number.', value)",
        ("tests/test_properties.py",),
    ),
    Mutant(
        "PLN-01",
        "src/omnifile/planner.py",
        "if plan.lossiness in _NEEDS_ALLOW and not allow_lossy:",
        "if False and plan.lossiness in _NEEDS_ALLOW and not allow_lossy:",
        ("tests/test_planner.py",),
    ),
    Mutant(
        "PLN-02",
        "src/omnifile/planner.py",
        "if not allow_multistep or max_hops < 2:",
        "if max_hops < 2:",
        ("tests/test_planner.py",),
    ),
    Mutant(
        "PLN-03",
        "src/omnifile/planner.py",
        "if nxt == node or nxt in visited:",
        "if nxt == node:",
        ("tests/test_planner.py",),
    ),
    Mutant(
        "PLN-04",
        "src/omnifile/planner.py",
        "    if cap.status == CapabilityStatus.SUPPORTED:\n        return True",
        "    if False and cap.status == CapabilityStatus.SUPPORTED:\n        return True",
        ("tests/test_planner.py",),
    ),
    Mutant(
        "STO-01",
        "src/omnifile/store.py",
        '                == "dead"\n            ]',
        '                == "alive"\n            ]',
        ("tests/test_store.py", "tests/test_concurrency.py"),
    ),
    Mutant(
        "STO-02",
        "src/omnifile/store.py",
        "if status in (JobStatus.RUNNING, JobStatus.VERIFYING) and not same_owner:",
        "if False and status in (JobStatus.RUNNING, JobStatus.VERIFYING) and not same_owner:",
        ("tests/test_concurrency.py", "tests/test_runner.py"),
    ),
    Mutant(
        "STO-03",
        "src/omnifile/store.py",
        "if owner_started and current_start and owner_started != current_start:",
        "if False and owner_started and current_start and owner_started != current_start:",
        ("tests/test_concurrency.py",),
    ),
    Mutant(
        "RUN-01",
        "src/omnifile/runner.py",
        "                dst.unlink(missing_ok=True)\n                if backup is not None:",
        "                dst.exists()\n                if backup is not None:",
        ("tests/test_windows_contracts.py",),
    ),
    Mutant(
        "RUN-02",
        "src/omnifile/runner.py",
        "                    with suppress(OSError):\n                        os.replace(backup, dst)\n                raise",
        "                    with suppress(OSError):\n                        backup.unlink(missing_ok=True)\n                raise",
        ("tests/test_windows_contracts.py",),
    ),
    Mutant(
        "VER-01",
        "src/omnifile/verify.py",
        'if head != b"%PDF-":',
        'if False and head != b"%PDF-":',
        ("tests/test_verify.py",),
    ),
    Mutant(
        "REG-01",
        "src/omnifile/registry.py",
        'if data.get("fingerprint") != self._cache_fingerprint():',
        'if False and data.get("fingerprint") != self._cache_fingerprint():',
        ("tests/test_registry.py",),
    ),
    Mutant(
        "REG-02",
        "src/omnifile/registry.py",
        "                if candidate.verified and (\n                    not candidate.test_id",
        "                if False and candidate.verified and (\n                    not candidate.test_id",
        ("tests/test_registry.py",),
    ),
    Mutant(
        "DET-03",
        "src/omnifile/detection.py",
        'if len(head) < 10 or not head.startswith(b"ID3"):',
        'if len(head) < 10 and not head.startswith(b"ID3"):',
        ("tests/test_detection.py",),
    ),
)


def _run(mutant: Mutant, timeout: int) -> dict:
    path = ROOT / mutant.file
    original = path.read_bytes()
    text = original.decode("utf-8")
    occurrences = text.count(mutant.old)
    if occurrences != 1:
        return {
            "id": mutant.mutant_id,
            "file": mutant.file,
            "result": "invalid",
            "reason": f"pattern matched {occurrences} times",
        }
    started = time.monotonic()
    try:
        path.write_text(text.replace(mutant.old, mutant.new, 1), encoding="utf-8")
        command = [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-x",
            "--timeout=120",
            "-p",
            "no:cacheprovider",
            *mutant.tests,
        ]
        completed = subprocess.run(  # noqa: S603 - fixed argv
            command,
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        result = "timeout"
    else:
        result = "killed" if completed.returncode == 1 else "survived"
        if completed.returncode not in (0, 1):
            result = f"error:{completed.returncode}"
    finally:
        path.write_bytes(original)
    return {
        "id": mutant.mutant_id,
        "file": mutant.file,
        "tests": list(mutant.tests),
        "result": result,
        "duration_s": round(time.monotonic() - started, 2),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, help="JSON report path")
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument("--only", nargs="*", default=None)
    args = parser.parse_args(argv)
    selected = [
        mutant
        for mutant in MUTANTS
        if not args.only or mutant.mutant_id in set(args.only)
    ]
    results = [_run(mutant, args.timeout) for mutant in selected]
    killed = sum(1 for item in results if item["result"] == "killed")
    survived = [item for item in results if item["result"] == "survived"]
    invalid = [item for item in results if item["result"] not in ("killed", "survived")]
    scored = killed + len(survived)
    payload = {
        "commit": subprocess.run(
            ["git", "rev-parse", "HEAD"],  # noqa: S607
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        ).stdout.strip(),
        "total": len(results),
        "killed": killed,
        "survived": len(survived),
        "invalid_or_error": len(invalid),
        "score": round(killed / scored, 4) if scored else 0.0,
        "results": results,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                k: payload[k]
                for k in ("total", "killed", "survived", "invalid_or_error", "score")
            }
        )
    )
    for item in results:
        if item["result"] != "killed":
            print(item["id"], item["result"], item.get("reason", ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
