"""Profile one text PDF conversion and one image conversion (P14-T03-S01).

Usage (from the omnifile folder):
    uv run --no-sync python ../artifacts/bench/profile_hotspots.py

Writes artifacts/bench/profile.txt with the top cumulative functions.
"""

from __future__ import annotations

import cProfile
import io
import pstats
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "omnifile"))

from omnifile.config import Settings  # noqa: E402
from omnifile.models import ConversionRequest, FormatId
from omnifile.registry import CapabilityRegistry
from omnifile.runner import JobManager
from tests.helpers import make_pdf, make_png

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "profile.txt"


def _profile_conversion(tmp: Path, source: Path, target: FormatId) -> str:
    settings = Settings(
        storage={
            "db_path": str(tmp / "jobs.sqlite"),
            "artifacts_dir": str(tmp / "artifacts"),
            "probe_cache_ttl_seconds": 0,
        },
        resources={"timeout_seconds": 120.0, "probe_timeout_seconds": 10.0},
    )
    registry = CapabilityRegistry(settings)
    registry.probe_all()
    profiler = cProfile.Profile()
    with JobManager(settings, registry=registry) as manager:
        request = ConversionRequest(
            input=str(source),
            target=target,
            output=str(tmp / f"out.{target.value}"),
        )
        profiler.enable()
        manager.run_file(request)
        profiler.disable()
    stream = io.StringIO()
    stats = pstats.Stats(profiler, stream=stream)
    stats.sort_stats("cumulative").print_stats(25)
    return stream.getvalue()


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="omnifile-profile-"))
    lines: list[str] = []
    try:
        pdf = make_pdf(tmp / "report.pdf", pages=1)
        png = make_png(tmp / "image.png", size=(256, 256))
        for label, source, target in (
            ("pdf_text_to_md", pdf, FormatId.MD),
            ("png_to_bmp", png, FormatId.BMP),
        ):
            report = _profile_conversion(tmp, source, target)
            lines.append(f"===== {label} =====")
            lines.append(report)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
