"""Real media conversions with FFmpeg and ffprobe.

These tests are skipped when the tools are not installed. When they pass on a
machine with FFmpeg, the media capabilities are marked verified in the adapter.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from omnifile.models import FormatId, JobStatus
from tests.helpers import make_srt, make_wav, request

pytestmark = pytest.mark.requires_tool

FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")
requires_ffmpeg = pytest.mark.skipif(
    not (FFMPEG and FFPROBE), reason="ffmpeg and ffprobe are not installed"
)

AUDIO_TARGETS = ["mp3", "flac", "aac", "m4a", "ogg", "opus"]
VIDEO_TARGETS = ["mkv", "webm", "avi", "mov"]


def _ffprobe(path: Path) -> dict:
    run = subprocess.run(
        [
            str(FFPROBE),
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    return json.loads(run.stdout)


def _make_video(path: Path, *, seconds: float = 0.6) -> Path:
    subprocess.run(
        [
            str(FFMPEG),
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"testsrc=duration={seconds}:size=64x48:rate=10",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=440:duration={seconds}",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            str(path),
        ],
        check=True,
        capture_output=True,
        timeout=120,
    )
    return path


def _streams(info: dict) -> dict[str, dict]:
    return {s.get("codec_type"): s for s in info.get("streams", [])}


@requires_ffmpeg
def test_audio_matrix_all_formats(manager, tmp_path: Path) -> None:
    source = make_wav(tmp_path / "tone.wav")
    for target in AUDIO_TARGETS:
        out = tmp_path / f"tone.{target}"
        result = manager.run_file(request(source, target, out, allow_lossy=True))
        assert result.status == JobStatus.SUCCEEDED, (target, result.errors)
        assert result.adapter_id == "ffmpeg"
        assert result.validation_level.value == "reopen"
        info = _ffprobe(out)
        assert "audio" in _streams(info), target
        duration = float(info["format"]["duration"])
        assert 0.1 < duration < 2.0, (target, duration)

        # Every produced format can also be decoded back to WAV.
        back = tmp_path / f"back-{target}.wav"
        result = manager.run_file(request(out, "wav", back, allow_lossy=True))
        assert result.status == JobStatus.SUCCEEDED, (target, result.errors)
        info = _ffprobe(back)
        assert "audio" in _streams(info)


@requires_ffmpeg
def test_lossy_audio_requires_opt_in(manager, tmp_path: Path) -> None:
    source = make_wav(tmp_path / "tone.wav")
    result = manager.run_file(request(source, "mp3", tmp_path / "tone.mp3"))
    assert result.status == JobStatus.BLOCKED
    assert "allow-lossy" in result.errors[0].message.lower()
    assert not (tmp_path / "tone.mp3").exists()

    lossless = manager.run_file(request(source, "flac", tmp_path / "tone.flac"))
    assert lossless.status == JobStatus.SUCCEEDED


@requires_ffmpeg
def test_audio_options_bitrate_and_sample_rate(manager, tmp_path: Path) -> None:
    source = make_wav(tmp_path / "tone.wav")
    out = tmp_path / "tone.mp3"
    result = manager.run_file(
        request(
            source,
            "mp3",
            out,
            allow_lossy=True,
            options={"bitrate": "128k", "sample_rate": 22050, "channels": 1},
        )
    )
    assert result.status == JobStatus.SUCCEEDED, result.errors
    audio = _streams(_ffprobe(out))["audio"]
    assert int(audio["sample_rate"]) == 22050
    assert int(audio["channels"]) == 1


@requires_ffmpeg
def test_video_container_matrix_and_extraction(manager, tmp_path: Path) -> None:
    source = _make_video(tmp_path / "clip.mp4")
    for target in VIDEO_TARGETS:
        out = tmp_path / f"clip.{target}"
        result = manager.run_file(request(source, target, out))
        assert result.status == JobStatus.SUCCEEDED, (target, result.errors)
        info = _ffprobe(out)
        streams = _streams(info)
        assert "video" in streams and "audio" in streams, target
        video = streams["video"]
        assert (int(video["width"]), int(video["height"])) == (64, 48)

        back = tmp_path / f"back-{target}.mp4"
        result = manager.run_file(request(out, "mp4", back))
        assert result.status == JobStatus.SUCCEEDED, (target, result.errors)
        assert "video" in _streams(_ffprobe(back))

        # Audio extraction from each video container.
        audio = tmp_path / f"audio-{target}.mp3"
        result = manager.run_file(request(out, "mp3", audio, allow_lossy=True))
        assert result.status == JobStatus.SUCCEEDED, (target, result.errors)
        assert "audio" in _streams(_ffprobe(audio))
        assert "video" not in _streams(_ffprobe(audio))


@requires_ffmpeg
def test_video_scale_option_and_stream_copy(manager, tmp_path: Path) -> None:
    source = _make_video(tmp_path / "clip.mp4")
    scaled = tmp_path / "scaled.mkv"
    result = manager.run_file(
        request(source, "mkv", scaled, options={"scale": "32:24", "fps": 5})
    )
    assert result.status == JobStatus.SUCCEEDED, result.errors
    video = _streams(_ffprobe(scaled))["video"]
    assert (int(video["width"]), int(video["height"])) == (32, 24)

    copied = tmp_path / "copied.mkv"
    result = manager.run_file(
        request(source, "mkv", copied, options={"stream_copy": True})
    )
    assert result.status == JobStatus.SUCCEEDED, result.errors
    assert result.engine_metadata["stream_copy"] is True
    assert "video" in _streams(_ffprobe(copied))


@requires_ffmpeg
def test_probe_reports_muxers_demuxers_and_filters(registry) -> None:
    details = registry.probes()["ffmpeg"].details
    assert details["muxer_count"] > 0 and details["demuxer_count"] > 0
    assert details["filter_count"] > 0
    assert {"mp4", "matroska", "wav", "mp3"} <= set(details["muxers"])
    assert {"mp4", "matroska", "wav", "mp3"} <= set(details["demuxers"])
    assert {"scale", "loudnorm"} <= set(details["filters"])
    caps = [c for c in registry.all_capabilities() if c.adapter_id == "ffmpeg"]
    frame_caps = [c for c in caps if c.operation_kind.value == "frame_extraction"]
    assert frame_caps
    assert all("select" in details["filters"] for _ in frame_caps)


@requires_ffmpeg
def test_audio_quality_normalize_and_codec_options(manager, tmp_path: Path) -> None:
    source = make_wav(tmp_path / "tone.wav")
    out = tmp_path / "tone.mp3"
    result = manager.run_file(
        request(
            source,
            "mp3",
            out,
            allow_lossy=True,
            options={
                "quality": 4,
                "normalize": True,
                "codec": "libmp3lame",
                "sample_rate": 16000,
            },
        )
    )
    assert result.status == JobStatus.SUCCEEDED, result.errors
    assert result.engine_metadata["normalized"] is True
    assert result.engine_metadata["codec"] == "libmp3lame"
    audio = _streams(_ffprobe(out))["audio"]
    assert audio["codec_name"] == "mp3"
    assert int(audio["sample_rate"]) == 16000

    bad = manager.run_file(
        request(
            source,
            "mp3",
            tmp_path / "bad.mp3",
            allow_lossy=True,
            options={"codec": "bad;codec"},
        )
    )
    assert bad.status == JobStatus.FAILED
    assert bad.errors[0].code == "CONVERSION_FAILED"


@requires_ffmpeg
def test_video_codec_preset_crf_options(manager, tmp_path: Path) -> None:
    source = _make_video(tmp_path / "clip.mp4")
    out = tmp_path / "custom.mkv"
    result = manager.run_file(
        request(
            source,
            "mkv",
            out,
            options={
                "codec": "libx264",
                "preset": "ultrafast",
                "crf": 30,
                "audio_codec": "aac",
            },
        )
    )
    assert result.status == JobStatus.SUCCEEDED, result.errors
    info = _ffprobe(out)
    streams = _streams(info)
    assert streams["video"]["codec_name"] == "h264"
    assert streams["audio"]["codec_name"] == "aac"


@requires_ffmpeg
def test_audio_video_codec_decode_and_duration_tolerances(
    manager, tmp_path: Path
) -> None:
    wav = make_wav(tmp_path / "tone.wav")
    source_duration = float(_ffprobe(wav)["format"]["duration"])
    expected_audio = {
        "mp3": "mp3",
        "flac": "flac",
        "aac": "aac",
        "m4a": "aac",
        "ogg": "vorbis",
        "opus": "opus",
    }
    for target, codec in expected_audio.items():
        out = tmp_path / f"tone.{target}"
        result = manager.run_file(request(wav, target, out, allow_lossy=True))
        assert result.status == JobStatus.SUCCEEDED, (target, result.errors)
        info = _ffprobe(out)
        audio = _streams(info)["audio"]
        assert audio["codec_name"] == codec, target
        assert abs(float(info["format"]["duration"]) - source_duration) <= 0.25, target
        assert int(audio["sample_rate"]) == (48000 if target == "opus" else 44100)
        decode = subprocess.run(
            [str(FFMPEG), "-v", "error", "-nostdin", "-i", str(out), "-f", "null", "-"],
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert decode.returncode == 0, (target, decode.stderr)

    source = _make_video(tmp_path / "clip.mp4")
    source_info = _ffprobe(source)
    source_duration = float(source_info["format"]["duration"])
    expected_video = {
        "mkv": ("h264", "aac"),
        "mov": ("h264", "aac"),
        "avi": ("mpeg4", "mp3"),
        "webm": ("vp9", "opus"),
    }
    for target, (vcodec, acodec) in expected_video.items():
        out = tmp_path / f"clip.{target}"
        result = manager.run_file(request(source, target, out))
        assert result.status == JobStatus.SUCCEEDED, (target, result.errors)
        info = _ffprobe(out)
        streams = _streams(info)
        assert streams["video"]["codec_name"] == vcodec, target
        assert streams["audio"]["codec_name"] == acodec, target
        assert (
            int(streams["video"]["width"]),
            int(streams["video"]["height"]),
        ) == (64, 48)
        assert abs(float(info["format"]["duration"]) - source_duration) <= 0.25
        decode = subprocess.run(
            [str(FFMPEG), "-v", "error", "-nostdin", "-i", str(out), "-f", "null", "-"],
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert decode.returncode == 0, (target, decode.stderr)


def _make_multitrack_video(path: Path, srt: Path) -> Path:
    subprocess.run(
        [
            str(FFMPEG),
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
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=660:duration=0.8",
            "-i",
            str(srt),
            "-map",
            "0:v",
            "-map",
            "1:a",
            "-map",
            "2:a",
            "-map",
            "3:s",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-c:s",
            "mov_text",
            "-metadata",
            "title=SyntheticClip",
            "-shortest",
            str(path),
        ],
        check=True,
        capture_output=True,
        timeout=120,
    )
    return path


@requires_ffmpeg
def test_multi_audio_subtitle_tracks_and_metadata_are_kept(
    manager, tmp_path: Path
) -> None:
    srt = make_srt(tmp_path / "subs.srt")
    source = _make_multitrack_video(tmp_path / "multi.mov", srt)
    before = _ffprobe(source)
    assert sum(1 for s in before["streams"] if s["codec_type"] == "audio") == 2
    assert sum(1 for s in before["streams"] if s["codec_type"] == "subtitle") == 1

    out = tmp_path / "kept.mkv"
    result = manager.run_file(request(source, "mkv", out, options={"map_all": True}))
    assert result.status == JobStatus.SUCCEEDED, result.errors
    assert result.engine_metadata["map_all"] is True
    after = _ffprobe(out)
    kinds = [s["codec_type"] for s in after["streams"]]
    assert kinds.count("audio") == 2
    assert kinds.count("subtitle") == 1
    assert after["format"]["tags"].get("title") == "SyntheticClip"

    mp4 = tmp_path / "subs.mp4"
    result = manager.run_file(
        request(source, "mp4", mp4, options={"subtitle_stream": 0})
    )
    assert result.status == JobStatus.SUCCEEDED, result.errors
    mp4_info = _ffprobe(mp4)
    subtitle = _streams(mp4_info).get("subtitle")
    assert subtitle is not None and subtitle["codec_name"] == "mov_text"

    no_sub = tmp_path / "nosubs.mkv"
    result = manager.run_file(
        request(source, "mkv", no_sub, options={"subtitle_stream": "none"})
    )
    assert result.status == JobStatus.SUCCEEDED, result.errors
    assert "subtitle" not in _streams(_ffprobe(no_sub))


@requires_ffmpeg
def test_frame_and_thumbnail_extraction(manager, tmp_path: Path) -> None:
    from PIL import Image

    source = _make_video(tmp_path / "clip.mp4")
    png = tmp_path / "frame.png"
    result = manager.run_file(
        request(
            source,
            "png",
            png,
            options={"frame_time": 0.2, "scale": "32:24"},
        )
    )
    assert result.status == JobStatus.SUCCEEDED, result.errors
    assert result.operation_kind.value == "frame_extraction"
    assert result.engine_metadata["frame_extraction"] is True
    with Image.open(png) as image:
        assert image.format == "PNG"
        assert image.size == (32, 24)

    jpg = tmp_path / "frame.jpg"
    result = manager.run_file(
        request(source, "jpg", jpg, options={"frame_index": 3}, allow_lossy=True)
    )
    assert result.status == JobStatus.SUCCEEDED, result.errors
    with Image.open(jpg) as image:
        assert image.format == "JPEG"
        assert image.size == (64, 48)

    bad = manager.run_file(
        request(source, "png", tmp_path / "bad.png", options={"frame_index": -1})
    )
    assert bad.status == JobStatus.FAILED
    assert bad.errors[0].code == "CONVERSION_FAILED"


@requires_ffmpeg
def test_media_capabilities_are_verified(registry) -> None:
    caps = [c for c in registry.all_capabilities() if c.adapter_id == "ffmpeg"]
    assert caps, "ffmpeg capabilities should be listed"
    for cap in caps:
        assert cap.verified is True
        assert cap.status.value == "supported"
    pairs = {(c.source_format, c.target_format) for c in caps}
    for target in AUDIO_TARGETS:
        assert (FormatId.WAV, FormatId(target)) in pairs
        assert (FormatId(target), FormatId.WAV) in pairs
    for target in VIDEO_TARGETS:
        assert (FormatId(template_video := FormatId.MP4), FormatId(target)) in pairs
        assert (FormatId(target), template_video) in pairs
        assert (FormatId(target), FormatId.MP3) in pairs


@requires_ffmpeg
def test_string_boolean_options_and_clear_media_option_errors(
    manager, tmp_path: Path
) -> None:
    wav = make_wav(tmp_path / "tone.wav")
    plain = tmp_path / "plain.flac"
    result = manager.run_file(
        request(wav, "flac", plain, options={"normalize": "false"})
    )
    assert result.status == JobStatus.SUCCEEDED, result.errors
    assert result.engine_metadata["normalized"] is False

    normalized = tmp_path / "normalized.flac"
    result = manager.run_file(
        request(wav, "flac", normalized, options={"normalize": "true"})
    )
    assert result.status == JobStatus.SUCCEEDED, result.errors
    assert result.engine_metadata["normalized"] is True

    for bad_options, option_name in (
        ({"sample_rate": "abc"}, "sample_rate"),
        ({"channels": "0"}, "channels"),
        ({"quality": "loud"}, "quality"),
    ):
        bad = manager.run_file(
            request(
                wav,
                "mp3",
                tmp_path / f"bad-{option_name}.mp3",
                allow_lossy=True,
                options=bad_options,
            )
        )
        assert bad.status == JobStatus.FAILED
        assert bad.errors[0].code == "CONVERSION_FAILED"
        assert option_name in bad.errors[0].message

    clip = _make_video(tmp_path / "clip.mp4")
    silent = tmp_path / "silent.mkv"
    result = manager.run_file(
        request(clip, "mkv", silent, options={"include_audio": "false"})
    )
    assert result.status == JobStatus.SUCCEEDED, result.errors
    kinds = {s["codec_type"] for s in _ffprobe(silent)["streams"]}
    assert "video" in kinds and "audio" not in kinds

    recoded = tmp_path / "recoded.mkv"
    result = manager.run_file(
        request(clip, "mkv", recoded, options={"stream_copy": "false"})
    )
    assert result.status == JobStatus.SUCCEEDED, result.errors
    assert result.engine_metadata["stream_copy"] is False

    bad_frame = manager.run_file(
        request(
            clip,
            "png",
            tmp_path / "bad-frame.png",
            options={"frame_index": "first"},
        )
    )
    assert bad_frame.status == JobStatus.FAILED
    assert bad_frame.errors[0].code == "CONVERSION_FAILED"
    assert "frame_index" in bad_frame.errors[0].message
