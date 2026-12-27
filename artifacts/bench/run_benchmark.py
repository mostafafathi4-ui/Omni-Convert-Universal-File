"""Small repeatable benchmark for OmniFile Engine (CPU-only, sequential).

Usage (from the omnifile folder):
    uv run --no-sync python ../artifacts/bench/run_benchmark.py

It writes artifacts/bench/baseline.json with wall time, peak RSS and output
size for one conversion of each main family, plus a small batch run.
"""

from __future__ import annotations

import json
import platform
import resource
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "omnifile"))

from omnifile.config import Settings  # noqa: E402
from omnifile.models import ConversionRequest, FormatId
from omnifile.registry import CapabilityRegistry
from omnifile.runner import JobManager
from tests.helpers import make_png, make_wav

ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / "artifacts" / "corpus"
OUT = Path(__file__).resolve().parent / "baseline.json"
if "--out" in sys.argv:
    OUT = Path(sys.argv[sys.argv.index("--out") + 1]).resolve()


def peak_rss_mb() -> float:
    usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if sys.platform == "darwin":
        return round(usage / (1024 * 1024), 2)
    return round(usage / 1024, 2)


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="omnifile-bench-"))
    try:
        settings = Settings(
            storage={
                "db_path": str(tmp / "jobs.sqlite"),
                "artifacts_dir": str(tmp / "artifacts"),
                "probe_cache_ttl_seconds": 0,
            },
            resources={"timeout_seconds": 120.0},
            docling={"max_pages": 50},
        )
        registry = CapabilityRegistry(settings)
        registry.probe_all()
        ffmpeg = shutil.which("ffmpeg")
        video = tmp / "clip.mp4"
        if ffmpeg:
            subprocess.run(  # noqa: S603
                [
                    ffmpeg,
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "testsrc=duration=1:size=160x120:rate=10",
                    "-f",
                    "lavfi",
                    "-i",
                    "sine=frequency=440:duration=1",
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    "-c:a",
                    "aac",
                    "-shortest",
                    str(video),
                ],
                check=True,
                timeout=60,
            )
        cases: list[tuple[str, Path, FormatId, dict, bool]] = [
            ("pdf_text_to_md", CORPUS / "report.pdf", FormatId.MD, {}, False),
            ("docx_to_md", CORPUS / "plan.docx", FormatId.MD, {}, False),
            ("xlsx_to_md", CORPUS / "sales.xlsx", FormatId.MD, {}, False),
            ("pptx_to_md", CORPUS / "deck.pptx", FormatId.MD, {}, False),
            ("html_to_md", CORPUS / "page.html", FormatId.MD, {}, False),
            ("png_to_webp", CORPUS / "red.png", FormatId.WEBP, {"quality": 80}, False),
            ("wav_to_mp3", CORPUS / "tone.wav", FormatId.MP3, {}, True),
        ]
        if video.is_file():
            cases.append(("mp4_to_mkv", video, FormatId.MKV, {}, False))
        results = []
        with JobManager(settings, registry=registry) as manager:
            for name, source, target, options, lossy in cases:
                if not source.is_file():
                    results.append({"case": name, "skipped": "source missing"})
                    continue
                out = tmp / "out" / f"{name}.{target.value}"
                request = ConversionRequest(
                    input=str(source),
                    target=target,
                    output=str(out),
                    options=options,
                    allow_lossy=lossy,
                )
                before = peak_rss_mb()
                started = time.perf_counter()
                result = manager.run_file(request)
                seconds = time.perf_counter() - started
                after = peak_rss_mb()
                results.append(
                    {
                        "case": name,
                        "status": result.status.value,
                        "seconds": round(seconds, 3),
                        "peak_rss_mb_after": after,
                        "peak_rss_mb_before": before,
                        "input_bytes": source.stat().st_size,
                        "output_bytes": out.stat().st_size if out.is_file() else None,
                        "engine": result.engine,
                    }
                )
            # Batch: 8 PNG files to BMP in sequence.
            batch_dir = tmp / "batch-in"
            batch_dir.mkdir()
            for index in range(8):
                make_png(batch_dir / f"img{index}.png")
            started = time.perf_counter()
            summary = manager.run_batch(
                input_dir=batch_dir,
                target=FormatId.BMP,
                output_dir=tmp / "batch-out",
            )
            results.append(
                {
                    "case": "batch_png_to_bmp_8",
                    "status": summary.status.value,
                    "seconds": round(time.perf_counter() - started, 3),
                    "items": summary.total,
                    "succeeded": summary.succeeded,
                    "peak_rss_mb_after": peak_rss_mb(),
                }
            )
        payload = {
            "schema": "omnifile-benchmark/1",
            "python": platform.python_version(),
            "platform": platform.platform(),
            "cpu_only": True,
            "max_workers": 1,
            "peak_rss_mb_process": peak_rss_mb(),
            "cases": results,
        }
        OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(json.dumps(payload, indent=2))
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
