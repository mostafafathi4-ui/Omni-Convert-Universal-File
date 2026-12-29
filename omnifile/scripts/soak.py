#!/usr/bin/env python3
"""Bounded load, soak and resource-limit checks (H15-T02, H15-T03, H16-T03).

Usage (from the omnifile folder):
    .venv/bin/python scripts/soak.py --iterations 40 --out soak.json

The script runs sequential conversions, repeated batches, same-output
collisions, a descriptor-limit child process and an address-space-limit child
process. It fails when a conversion is not successful or when peak RSS grows
by more than the allowed threshold after warm-up.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import resource
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.helpers import make_docx, make_png, request  # noqa: E402

from omnifile.config import Settings  # noqa: E402
from omnifile.models import (  # noqa: E402
    FormatId,
    JobStatus,
    OverwritePolicy,
)
from omnifile.registry import CapabilityRegistry  # noqa: E402
from omnifile.runner import JobManager  # noqa: E402

ALLOWED_RSS_GROWTH_MB = 64.0


def _rss_mb() -> float:
    usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if sys.platform == "darwin":
        return round(usage / (1024 * 1024), 2)
    return round(usage / 1024, 2)


def _settings(tmp: Path) -> Settings:
    return Settings(
        storage={
            "db_path": str(tmp / "jobs.sqlite"),
            "artifacts_dir": str(tmp / "artifacts"),
            "probe_cache_ttl_seconds": 0,
        },
        resources={"timeout_seconds": 120.0, "probe_timeout_seconds": 10.0},
    )


CHILD = r"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from omnifile.config import Settings  # noqa: E402
from omnifile.models import FormatId, JobStatus
from omnifile.registry import CapabilityRegistry
from omnifile.runner import JobManager
from tests.helpers import make_png, request

tmp = Path(sys.argv[1])
count = int(sys.argv[2])
mode = sys.argv[3]
settings = Settings(
    storage={
        "db_path": str(tmp / ("jobs-" + mode + ".sqlite")),
        "artifacts_dir": str(tmp / ("artifacts-" + mode)),
        "probe_cache_ttl_seconds": 0,
    },
    resources={"timeout_seconds": 60.0, "probe_timeout_seconds": 10.0},
)
registry = CapabilityRegistry(settings)
registry.probe_all()
with JobManager(settings, registry=registry) as manager:
    for index in range(count):
        source = make_png(tmp / ("in-" + mode + "-" + str(index) + ".png"))
        out = tmp / ("out-" + mode + "-" + str(index) + ".bmp")
        result = manager.run_file(request(source, FormatId.BMP, out))
        if result.status != JobStatus.SUCCEEDED or not out.is_file():
            print(result.status, result.errors)
            raise SystemExit(1)
print("child ok", mode, count)
"""


def _run_child(tmp: Path, mode: str, count: int) -> dict:
    script = tmp / f"child-{mode}.py"
    script.write_text(CHILD, encoding="utf-8")
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(
        [
            str(Path(__file__).resolve().parents[1]),
            str(Path(__file__).resolve().parents[1] / "src"),
        ]
    )

    def limit() -> None:
        if mode == "nofile":
            resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
        elif mode == "as":
            limit_bytes = 1024 * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_AS, (limit_bytes, limit_bytes))

    started = time.perf_counter()
    proc = subprocess.run(  # noqa: S603 - fixed argv, own temp script
        [sys.executable, str(script), str(tmp), str(count), mode],
        capture_output=True,
        text=True,
        timeout=180,
        env=env,
        preexec_fn=limit,
        check=False,
    )
    seconds = round(time.perf_counter() - started, 3)
    if proc.returncode != 0:
        raise SystemExit(
            f"child {mode} failed rc={proc.returncode}: "
            f"{proc.stdout[-500:]} {proc.stderr[-500:]}"
        )
    return {
        "mode": mode,
        "count": count,
        "exit_code": proc.returncode,
        "seconds": seconds,
        "stdout": proc.stdout.strip().splitlines()[-1] if proc.stdout else "",
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--iterations", type=int, default=30)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    tmp = Path(tempfile.mkdtemp(prefix="omnifile-soak-"))
    started = time.perf_counter()
    summary: dict = {
        "schema": "omnifile-soak/1",
        "python": platform.python_version(),
        "platform": platform.platform(),
        "iterations": args.iterations,
        "started_epoch": int(time.time()),
    }
    try:
        settings = _settings(tmp)
        registry = CapabilityRegistry(settings)
        registry.probe_all()
        source_png = make_png(tmp / "source.png")
        source_docx = make_docx(tmp / "source.docx")
        out_dir = tmp / "out"
        out_dir.mkdir()
        rss_after_warmup = 0.0
        max_seconds = 0.0
        statuses: dict[str, int] = {}
        with JobManager(settings, registry=registry) as manager:
            # Warm up both engines (Pillow and Docling import) before measuring.
            for warm in range(1):
                manager.run_file(
                    request(source_png, FormatId.BMP, out_dir / f"warm-{warm}.bmp")
                )
                manager.run_file(
                    request(source_docx, FormatId.MD, out_dir / f"warm-{warm}.md")
                )
            rss_after_warmup = _rss_mb()
            for index in range(args.iterations + 2):
                started_case = time.perf_counter()
                if index % 5 == 4:
                    result = manager.run_file(
                        request(
                            source_docx,
                            FormatId.MD,
                            out_dir / f"doc-{index}.md",
                        )
                    )
                else:
                    result = manager.run_file(
                        request(
                            source_png,
                            FormatId.BMP,
                            out_dir / f"img-{index}.bmp",
                        )
                    )
                seconds = time.perf_counter() - started_case
                statuses[result.status.value] = statuses.get(result.status.value, 0) + 1
                if result.status != JobStatus.SUCCEEDED:
                    raise SystemExit(f"soak case {index} failed: {result.errors}")
                max_seconds = max(max_seconds, seconds)
            # Same output path without overwrite must fail, then succeed with overwrite.
            clash = out_dir / "clash.bmp"
            first = manager.run_file(request(source_png, FormatId.BMP, clash))
            second = manager.run_file(request(source_png, FormatId.BMP, clash))
            overwritten = manager.run_file(
                request(
                    source_png,
                    FormatId.BMP,
                    clash,
                    overwrite=OverwritePolicy.OVERWRITE,
                )
            )
            renamed = manager.run_file(
                request(
                    source_png,
                    FormatId.BMP,
                    clash,
                    overwrite=OverwritePolicy.RENAME,
                )
            )
            if (
                first.status != JobStatus.SUCCEEDED
                or second.status != JobStatus.FAILED
                or overwritten.status != JobStatus.SUCCEEDED
                or renamed.status != JobStatus.SUCCEEDED
            ):
                raise SystemExit("same-output collision policy failed")

            batch_in = tmp / "batch-in"
            batch_in.mkdir()
            for index in range(4):
                make_png(batch_in / f"b{index}.png")
            batch_seconds = []
            for round_index in range(3):
                batch_started = time.perf_counter()
                batch = manager.run_batch(
                    input_dir=batch_in,
                    target=FormatId.BMP,
                    output_dir=tmp / f"batch-out-{round_index}",
                )
                batch_seconds.append(round(time.perf_counter() - batch_started, 3))
                if batch.status != JobStatus.SUCCEEDED:
                    raise SystemExit(f"batch round {round_index} failed")
            rss_final = _rss_mb()
            summary.update(
                {
                    "iterations_done": args.iterations,
                    "statuses": statuses,
                    "rss_mb_after_warmup": rss_after_warmup,
                    "rss_mb_final": rss_final,
                    "rss_growth_mb": round(rss_final - rss_after_warmup, 2),
                    "allowed_rss_growth_mb": ALLOWED_RSS_GROWTH_MB,
                    "max_single_conversion_seconds": round(max_seconds, 3),
                    "batch_round_seconds": batch_seconds,
                    "same_output_policy": "ok",
                }
            )
            if rss_final - rss_after_warmup > ALLOWED_RSS_GROWTH_MB:
                raise SystemExit(f"RSS grew by {rss_final - rss_after_warmup:.2f} MB")

        summary["resource_children"] = [
            _run_child(tmp, "nofile", 30),
            _run_child(tmp, "as", 10),
        ]
        summary["seconds"] = round(time.perf_counter() - started, 3)
        summary["status"] = "passed"
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(summary, indent=2))
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
