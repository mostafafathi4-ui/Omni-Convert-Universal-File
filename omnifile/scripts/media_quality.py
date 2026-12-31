"""FFmpeg audio/video tolerance and decode matrix (H11-T03).

Runs real conversions through the JobManager for every audio and video
format, then checks the output with ffprobe and a bounded full decode.
Writes a JSON report and prints a short Markdown summary.

Usage:
    python scripts/media_quality.py --ffmpeg /path/to/ffmpeg \
        --out ../artifacts/test-reports/local-tools/20261231-media/media-matrix.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from omnifile.config import Settings  # noqa: E402
from omnifile.models import ConversionRequest, FormatId, JobStatus  # noqa: E402
from omnifile.registry import CapabilityRegistry  # noqa: E402
from omnifile.runner import JobManager  # noqa: E402


def make_request(
    source: Path,
    target: str,
    out: Path,
    *,
    allow_lossy: bool = False,
    options: dict | None = None,
) -> ConversionRequest:
    return ConversionRequest(
        input=str(source),
        target=FormatId(target),
        output=str(out),
        allow_lossy=allow_lossy,
        options=options or {},
    )


AUDIO = {
    "mp3": "mp3",
    "flac": "flac",
    "aac": "aac",
    "m4a": "aac",
    "ogg": "vorbis",
    "opus": "opus",
}
VIDEO = {
    "mkv": ("matroska,webm", "h264", "aac"),
    "mov": ("mov,mp4,m4a,3gp,3g2,mj2", "h264", "aac"),
    "avi": ("avi", "mpeg4", "mp3"),
    "webm": ("matroska,webm", "vp9", "opus"),
}
DURATION_TOLERANCE_SECONDS = 0.25


def _run(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - fixed argv from the operator
        args, capture_output=True, text=True, timeout=120, check=False
    )


def _ffprobe(ffprobe: str, path: Path, count_frames: bool = False) -> dict:
    args = [
        ffprobe,
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
    ]
    if count_frames:
        args.append("-count_frames")
    args.append(str(path))
    completed = _run(args)
    if completed.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {completed.stderr.strip()}")
    return json.loads(completed.stdout)


def _decode(ffmpeg: str, path: Path) -> tuple[bool, str]:
    completed = _run(
        [ffmpeg, "-v", "error", "-nostdin", "-i", str(path), "-f", "null", "-"]
    )
    return completed.returncode == 0, completed.stderr.strip()


def _pcm_md5(ffmpeg: str, path: Path) -> str:
    completed = subprocess.run(  # noqa: S603 - fixed argv from the operator
        [ffmpeg, "-v", "error", "-nostdin", "-i", str(path), "-f", "s16le", "-"],
        capture_output=True,
        timeout=120,
        check=True,
    )
    return hashlib.sha256(completed.stdout).hexdigest()


def _make_wav(ffmpeg: str, path: Path) -> None:
    completed = _run(
        [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=0.5",
            "-ar",
            "44100",
            "-ac",
            "1",
            str(path),
        ]
    )
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr)


def _make_video(ffmpeg: str, path: Path) -> None:
    completed = _run(
        [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc=duration=0.8:size=64x48:rate=10",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=0.8",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            str(path),
        ]
    )
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ffmpeg", default=shutil.which("ffmpeg") or "ffmpeg")
    parser.add_argument("--ffprobe", default=shutil.which("ffprobe") or "ffprobe")
    parser.add_argument("--out", required=True)
    options = parser.parse_args()
    ffmpeg = options.ffmpeg
    ffprobe = options.ffprobe
    out_path = Path(options.out)

    rows: list[dict] = []
    problems: list[str] = []
    with tempfile.TemporaryDirectory(prefix="omnifile-media-") as tmp:
        base = Path(tmp)
        settings = Settings(
            storage={
                "db_path": str(base / "jobs.sqlite"),
                "artifacts_dir": str(base / "artifacts"),
                "probe_cache_ttl_seconds": 0,
            },
            resources={"timeout_seconds": 120.0, "probe_timeout_seconds": 15.0},
            tools={"ffmpeg": ffmpeg, "ffprobe": ffprobe},
        )
        registry = CapabilityRegistry(settings)
        registry.probe_all()
        wav = base / "tone.wav"
        _make_wav(ffmpeg, wav)
        video = base / "clip.mp4"
        _make_video(ffmpeg, video)
        source_wav_duration = float(_ffprobe(ffprobe, wav)["format"]["duration"])
        source_video_info = _ffprobe(ffprobe, video, count_frames=True)
        source_frame_count = int(
            next(s for s in source_video_info["streams"] if s["codec_type"] == "video")[
                "nb_read_frames"
            ]
        )
        source_video_duration = float(source_video_info["format"]["duration"])
        with JobManager(settings, registry=registry) as manager:
            # Audio matrix from WAV to each target and back.
            for target, expected_codec in AUDIO.items():
                out = base / f"tone.{target}"
                result = manager.run_file(
                    make_request(wav, target, out, allow_lossy=True)
                )
                row = {
                    "route": f"wav->{target}",
                    "status": result.status.value,
                    "codec_expected": expected_codec,
                    "lossiness": [
                        c.lossiness.value
                        for c in registry.all_capabilities()
                        if c.source_format == FormatId.WAV
                        and c.target_format == FormatId(target)
                        and c.adapter_id == "ffmpeg"
                        and c.operation_kind.value == "binary_conversion"
                    ],
                }
                if result.status != JobStatus.SUCCEEDED:
                    row["problems"] = [e.code for e in result.errors]
                    problems.append(f"wav->{target} failed: {result.errors}")
                    rows.append(row)
                    continue
                info = _ffprobe(ffprobe, out)
                streams = {s["codec_type"]: s for s in info["streams"]}
                audio = streams.get("audio", {})
                duration = float(info["format"]["duration"])
                decoded, decode_error = _decode(ffmpeg, out)
                row.update(
                    {
                        "codec": audio.get("codec_name"),
                        "sample_rate": int(audio.get("sample_rate", 0)),
                        "channels": audio.get("channels"),
                        "duration": round(duration, 4),
                        "duration_delta": round(abs(duration - source_wav_duration), 4),
                        "decoded": decoded,
                        "warnings": [w.code for w in result.warnings],
                    }
                )
                # libopus always encodes at 48 kHz; all other targets keep 44.1 kHz.
                expected_rate = 48000 if target == "opus" else 44100
                checks = [
                    audio.get("codec_name") == expected_codec,
                    int(audio.get("sample_rate", 0)) == expected_rate,
                    audio.get("channels") == 1,
                    abs(duration - source_wav_duration) <= DURATION_TOLERANCE_SECONDS,
                    decoded,
                ]
                if not all(checks):
                    row["problems"] = [
                        c
                        for c, ok in zip(
                            ["codec", "sample_rate", "channels", "duration", "decode"],
                            checks,
                            strict=False,
                        )
                        if not ok
                    ]
                    if decode_error:
                        row["decode_error"] = decode_error
                    problems.append(f"wav->{target}: {row['problems']}")
                if target in ("mp3", "ogg", "opus", "aac", "m4a") and (
                    not row["lossiness"] or row["lossiness"][0] != "lossy"
                ):
                    problems.append(f"wav->{target}: lossy capability not marked")
                rows.append(row)

                # Lossless check: FLAC -> WAV must match the source PCM exactly.
                if target == "flac":
                    back = base / "back-flac.wav"
                    back_result = manager.run_file(
                        make_request(out, "wav", back, allow_lossy=True)
                    )
                    equal = back_result.status == JobStatus.SUCCEEDED and _pcm_md5(
                        ffmpeg, back
                    ) == _pcm_md5(ffmpeg, wav)
                    rows.append(
                        {
                            "route": "flac->wav",
                            "status": back_result.status.value,
                            "pcm_matches_source": equal,
                        }
                    )
                    if not equal:
                        problems.append("flac->wav: PCM bytes differ from source")

            # Extract audio from the source video for every audio target.
            for target, expected_codec in AUDIO.items():
                out = base / f"extract.{target}"
                result = manager.run_file(
                    make_request(video, target, out, allow_lossy=True)
                )
                row = {"route": f"mp4->{target}", "status": result.status.value}
                if result.status != JobStatus.SUCCEEDED:
                    row["problems"] = [e.code for e in result.errors]
                    problems.append(f"mp4->{target} failed: {result.errors}")
                    rows.append(row)
                    continue
                info = _ffprobe(ffprobe, out)
                kinds = [s["codec_type"] for s in info["streams"]]
                audio = next(
                    (s for s in info["streams"] if s["codec_type"] == "audio"), {}
                )
                decoded, decode_error = _decode(ffmpeg, out)
                duration = float(info["format"]["duration"])
                row.update(
                    {
                        "codec": audio.get("codec_name"),
                        "stream_types": kinds,
                        "duration": round(duration, 4),
                        "duration_delta": round(
                            abs(duration - source_video_duration), 4
                        ),
                        "decoded": decoded,
                    }
                )
                checks = [
                    kinds == ["audio"],
                    audio.get("codec_name") == expected_codec,
                    abs(duration - source_video_duration) <= DURATION_TOLERANCE_SECONDS,
                    decoded,
                ]
                if not all(checks):
                    row["problems"] = [
                        c
                        for c, ok in zip(
                            ["streams", "codec", "duration", "decode"],
                            checks,
                            strict=False,
                        )
                        if not ok
                    ]
                    if decode_error:
                        row["decode_error"] = decode_error
                    problems.append(f"mp4->{target}: {row['problems']}")
                rows.append(row)

            # Video matrix from MP4 to each target and back to MP4.
            for target, (
                _format_name,
                expected_vcodec,
                expected_acodec,
            ) in VIDEO.items():
                out = base / f"clip.{target}"
                result = manager.run_file(make_request(video, target, out))
                row = {"route": f"mp4->{target}", "status": result.status.value}
                if result.status != JobStatus.SUCCEEDED:
                    row["problems"] = [e.code for e in result.errors]
                    problems.append(f"mp4->{target} failed: {result.errors}")
                    rows.append(row)
                    continue
                info = _ffprobe(ffprobe, out, count_frames=True)
                streams = {s["codec_type"]: s for s in info["streams"]}
                vstream = streams.get("video", {})
                astream = streams.get("audio", {})
                duration = float(info["format"]["duration"])
                frames = int(vstream.get("nb_read_frames", 0))
                decoded, decode_error = _decode(ffmpeg, out)
                row.update(
                    {
                        "format_name": info["format"]["format_name"],
                        "video_codec": vstream.get("codec_name"),
                        "audio_codec": astream.get("codec_name"),
                        "width": int(vstream.get("width", 0)),
                        "height": int(vstream.get("height", 0)),
                        "frame_count": frames,
                        "source_frame_count": source_frame_count,
                        "duration": round(duration, 4),
                        "duration_delta": round(
                            abs(duration - source_video_duration), 4
                        ),
                        "decoded": decoded,
                    }
                )
                checks = [
                    (int(vstream.get("width", 0)), int(vstream.get("height", 0)))
                    == (64, 48),
                    vstream.get("codec_name") == expected_vcodec,
                    astream.get("codec_name") == expected_acodec,
                    abs(frames - source_frame_count) <= 1,
                    abs(duration - source_video_duration) <= DURATION_TOLERANCE_SECONDS,
                    decoded,
                ]
                if not all(checks):
                    row["problems"] = [
                        c
                        for c, ok in zip(
                            [
                                "dimensions",
                                "video_codec",
                                "audio_codec",
                                "frames",
                                "duration",
                                "decode",
                            ],
                            checks,
                            strict=False,
                        )
                        if not ok
                    ]
                    if decode_error:
                        row["decode_error"] = decode_error
                    problems.append(f"mp4->{target}: {row['problems']}")
                rows.append(row)

                if target in ("mkv", "mov"):
                    back = base / f"back-{target}.mp4"
                    back_result = manager.run_file(make_request(out, "mp4", back))
                    back_row = {
                        "route": f"{target}->mp4",
                        "status": back_result.status.value,
                    }
                    if back_result.status == JobStatus.SUCCEEDED:
                        back_info = _ffprobe(ffprobe, back, count_frames=True)
                        back_video = next(
                            s
                            for s in back_info["streams"]
                            if s["codec_type"] == "video"
                        )
                        back_decoded, _ = _decode(ffmpeg, back)
                        back_row.update(
                            {
                                "video_codec": back_video.get("codec_name"),
                                "frame_count": int(back_video.get("nb_read_frames", 0)),
                                "decoded": back_decoded,
                            }
                        )
                        if back_video.get("codec_name") != "h264" or not back_decoded:
                            problems.append(
                                f"{target}->mp4: unexpected result {back_row}"
                            )
                    else:
                        back_row["problems"] = [e.code for e in back_result.errors]
                        problems.append(f"{target}->mp4 failed: {back_result.errors}")
                    rows.append(back_row)

            # Stream copy and frame extraction from the source video.
            copied = base / "copied.mkv"
            copy_result = manager.run_file(
                make_request(video, "mkv", copied, options={"stream_copy": True})
            )
            copy_decoded, _ = (
                _decode(ffmpeg, copied) if copied.exists() else (False, "")
            )
            copy_row = {
                "route": "mp4->mkv (stream_copy)",
                "status": copy_result.status.value,
                "stream_copy": copy_result.engine_metadata.get("stream_copy"),
                "decoded": copy_decoded,
            }
            if copy_result.status != JobStatus.SUCCEEDED or not copy_decoded:
                problems.append("mp4->mkv stream_copy failed or did not decode")
            rows.append(copy_row)

            for target, option_name in (("png", "frame_time"), ("jpg", "frame_index")):
                frame = base / f"frame.{target}"
                option = {option_name: 0.2 if option_name == "frame_time" else 2}
                frame_result = manager.run_file(
                    make_request(
                        video,
                        target,
                        frame,
                        allow_lossy=True,
                        options=option,
                    )
                )
                frame_row = {
                    "route": f"mp4->{target} ({option_name})",
                    "status": frame_result.status.value,
                    "operation_kind": frame_result.operation_kind.value,
                }
                if frame_result.status == JobStatus.SUCCEEDED:
                    frame_info = _ffprobe(ffprobe, frame)
                    vs = next(
                        s for s in frame_info["streams"] if s["codec_type"] == "video"
                    )
                    frame_decoded, _ = _decode(ffmpeg, frame)
                    frame_row.update(
                        {
                            "width": int(vs.get("width", 0)),
                            "height": int(vs.get("height", 0)),
                            "codec": vs.get("codec_name"),
                            "frame_count": int(vs.get("nb_read_frames", 1)),
                            "decoded": frame_decoded,
                        }
                    )
                    if (int(vs.get("width", 0)), int(vs.get("height", 0))) != (
                        64,
                        48,
                    ) or not frame_decoded:
                        problems.append(f"frame {target}: unexpected {frame_row}")
                else:
                    frame_row["problems"] = [e.code for e in frame_result.errors]
                    problems.append(f"frame {target} failed: {frame_result.errors}")
                rows.append(frame_row)

    report = {
        "schema_version": 1,
        "tool": "ffmpeg",
        "ffprobe": ffprobe,
        "ffmpeg_version": _run([ffmpeg, "-version"]).stdout.splitlines()[0],
        "duration_tolerance_seconds": DURATION_TOLERANCE_SECONDS,
        "rows": rows,
        "row_count": len(rows),
        "problems": problems,
        "status": "PASSED" if not problems else "FAILED",
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {"status": report["status"], "rows": len(rows), "problems": problems}
        )
    )
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
