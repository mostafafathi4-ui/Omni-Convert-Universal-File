"""Subprocess end-to-end tests through the real CLI entry point.

These tests start a new Python process for every command, use isolated XDG
folders and a temporary config file, and run from a temporary working
directory. They cover the user flow inspect -> convert -> verify, multi-step
routes, batch isolation, job reports and the installed console script.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

from tests.helpers import (
    make_docx,
    make_png,
    make_srt,
    make_wav,
    make_zip,
    write,
)

FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")
requires_ffmpeg = pytest.mark.skipif(
    not (FFMPEG and FFPROBE), reason="ffmpeg and ffprobe are not installed"
)


class Cli:
    """Run ``python -m omnifile`` with an isolated environment."""

    def __init__(self, tmp_path: Path) -> None:
        self.tmp_path = tmp_path
        env = os.environ.copy()
        for key in list(env):
            if key.startswith("OMNIFILE"):
                env.pop(key)
        for name, folder in (
            ("XDG_CACHE_HOME", "cache"),
            ("XDG_DATA_HOME", "data"),
            ("XDG_CONFIG_HOME", "config"),
        ):
            target = tmp_path / folder
            target.mkdir(parents=True, exist_ok=True)
            env[name] = str(target)
        self.env = env
        self.config = tmp_path / "config.json"
        write(
            self.config,
            json.dumps(
                {
                    "storage": {
                        "db_path": str(tmp_path / "jobs.sqlite"),
                        "artifacts_dir": str(tmp_path / "artifacts"),
                        "probe_cache_ttl_seconds": 0,
                    },
                    "resources": {
                        "timeout_seconds": 120.0,
                        "probe_timeout_seconds": 15.0,
                    },
                }
            ),
        )

    def run(
        self, *args: str, timeout: float = 180.0
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "omnifile", "--config", str(self.config), *args],
            cwd=self.tmp_path,
            env=self.env,
            capture_output=True,
            text=True,
            timeout=timeout,
        )

    def json(self, *args: str, timeout: float = 180.0) -> tuple[int, dict, str]:
        completed = self.run(*args, timeout=timeout)
        payload = json.loads(completed.stdout) if completed.stdout.strip() else {}
        return completed.returncode, payload, completed.stderr


@pytest.fixture
def cli(tmp_path: Path) -> Cli:
    return Cli(tmp_path)


def test_e2e_image_inspect_convert_verify_jobs_and_entry_point(
    cli: Cli, tmp_path: Path
) -> None:
    source = make_png(tmp_path / "photo.png")
    code, inspected, err = cli.json("inspect", str(source), "--json")
    assert code == 0, err
    assert inspected["format"] == "png"
    assert inspected["sha256"]
    assert "bmp" in {item["target"] for item in inspected["targets"]}

    out = tmp_path / "out" / "photo.bmp"
    code, result, err = cli.json(
        "convert", str(source), "--to", "bmp", "-o", str(out), "--json"
    )
    assert code == 0, err
    assert result["status"] == "succeeded"
    assert result["adapter_id"] == "pillow"
    assert result["outputs"][0]["path"] == str(out.resolve())
    assert out.read_bytes().startswith(b"BM")
    job_id = result["job_id"]

    report_path = Path(result["report_path"])
    assert report_path.is_file()
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["job_id"] == job_id
    assert report["status"] == "succeeded"
    assert report["outputs"][0]["sha256"] == result["outputs"][0]["sha256"]

    code, verified, err = cli.json("verify", str(out), "--json")
    assert code == 0, err
    assert verified["passed"] is True
    assert verified["format"] == "bmp"

    code, shown, err = cli.json("jobs", "show", job_id, "--json")
    assert code == 0, err
    assert shown["job"]["status"] == "succeeded"
    assert shown["items"][0]["status"] == "succeeded"

    code, listing, err = cli.json("jobs", "list", "--json")
    assert code == 0, err
    assert job_id in {job["id"] for job in listing["jobs"]}

    code, report_json, err = cli.json("report", job_id, "--json")
    assert code == 0, err
    assert report_json["job_id"] == job_id

    # Existing output is refused without overwrite, and renamed with policy.
    code, blocked, err = cli.json(
        "convert", str(source), "--to", "bmp", "-o", str(out), "--json"
    )
    assert code == 6, err
    assert blocked["errors"][0]["code"] == "OUTPUT_EXISTS"
    code, _renamed, err = cli.json(
        "convert",
        str(source),
        "--to",
        "bmp",
        "-o",
        str(out),
        "--overwrite-policy",
        "rename",
        "--json",
    )
    assert code == 0, err
    assert (out.parent / "photo (1).bmp").read_bytes().startswith(b"BM")

    # The installed console script uses the same code.
    scripts_dir = Path(sys.executable).parent
    candidates = [scripts_dir / "omnifile.exe", scripts_dir / "omnifile"]
    console = next((path for path in candidates if path.is_file()), None)
    assert console is not None, "console script was not installed in the venv"
    completed = subprocess.run(
        [str(console), "--config", str(cli.config), "doctor", "--json"],
        cwd=tmp_path,
        env=cli.env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    assert completed.returncode == 0, completed.stderr
    doctor = json.loads(completed.stdout)
    assert doctor["docling_version"] == "2.159.2"
    assert doctor["capability_counts"]["supported"] > 0


def test_e2e_multistep_content_and_archive_routes(cli: Cli, tmp_path: Path) -> None:
    srt = make_srt(tmp_path / "subs.srt")
    markdown = tmp_path / "subs.md"
    code, result, err = cli.json(
        "convert", str(srt), "--to", "md", "-o", str(markdown), "--json"
    )
    assert code == 0, err
    assert result["adapter_id"] == "pysubs2+docling"
    assert len(result["route"]["steps"]) == 2
    text = markdown.read_text(encoding="utf-8")
    assert "Hello world" in text
    assert "سلام دنیا" in text

    docx = make_docx(tmp_path / "plan.docx")
    content = tmp_path / "plan.md"
    code, result, err = cli.json(
        "convert", str(docx), "--to", "md", "-o", str(content), "--json"
    )
    assert code == 0, err
    assert result["adapter_id"] == "docling"
    assert "Project Plan" in content.read_text(encoding="utf-8")
    assert "Widgets" in content.read_text(encoding="utf-8")

    archive = make_zip(
        tmp_path / "bundle.zip",
        {"a.txt": "alpha\n", "nested/b.txt": "beta\n", "unicode-فارسی.txt": "gamma\n"},
    )
    tar_path = tmp_path / "bundle.tar"
    code, result, err = cli.json(
        "convert", str(archive), "--to", "tar", "-o", str(tar_path), "--json"
    )
    assert code == 0, err
    assert result["adapter_id"] == "archive"
    with tarfile.open(tar_path, "r") as tar:
        names = set(tar.getnames())
        assert {"a.txt", "nested/b.txt", "unicode-فارسی.txt"} <= names


def test_e2e_batch_mixed_inputs_and_manifest(cli: Cli, tmp_path: Path) -> None:
    in_dir = tmp_path / "in"
    in_dir.mkdir()
    (in_dir / "nested").mkdir()
    make_png(in_dir / "a.png")
    make_png(in_dir / "nested" / "b.png")
    write(in_dir / "unknown.bin", bytes(range(256)) * 4)
    out_dir = tmp_path / "out"
    code, summary, err = cli.json(
        "batch", str(in_dir), "--to", "bmp", "--output-dir", str(out_dir), "--json"
    )
    assert code == 4, err
    assert summary["total"] == 3
    assert summary["succeeded"] == 2
    assert summary["failed"] == 1
    assert (out_dir / "a.bmp").read_bytes().startswith(b"BM")
    assert (out_dir / "nested" / "b.bmp").read_bytes().startswith(b"BM")
    assert not (out_dir / "unknown.bmp").exists()

    manifest_path = Path(summary["manifest_path"])
    report_path = Path(summary["report_path"])
    assert manifest_path.is_file() and report_path.is_file()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["total"] == 3
    statuses = sorted(item["status"] for item in manifest["items"])
    assert statuses == ["blocked", "succeeded", "succeeded"]
    for item in manifest["items"]:
        assert item["input_sha256"]

    code, shown, err = cli.json("jobs", "show", summary["job_id"], "--json")
    assert code == 0, err
    assert shown["job"]["kind"] == "batch"
    assert len(shown["items"]) == 3


def test_e2e_capabilities_inspect_convert_verify_and_report(
    cli: Cli, tmp_path: Path
) -> None:
    source = make_png(tmp_path / "photo.png")
    code, caps, err = cli.json("capabilities", str(source), "--json")
    assert code == 0, err
    assert caps["source"] == "png"
    bmp_caps = [c for c in caps["capabilities"] if c["target_format"] == "bmp"]
    assert any(
        c["adapter_id"] == "pillow"
        and c["status"] == "supported"
        and c["verified"] is True
        for c in bmp_caps
    )
    code, formats, err = cli.json("formats", "list", "--json")
    assert code == 0, err
    assert any(item["format"] == "png" for item in formats["formats"])

    out = tmp_path / "photo.bmp"
    code, converted, err = cli.json(
        "convert", str(source), "--to", "bmp", "-o", str(out), "--json"
    )
    assert code == 0, err
    code, report, err = cli.json("report", converted["job_id"], "--json")
    assert code == 0, err
    assert report["status"] == "succeeded"
    assert report["outputs"][0]["sha256"]
    code, verified, err = cli.json("verify", str(out), "--json")
    assert code == 0, err
    assert verified["passed"] is True

    # A corrupted output fails verify with the documented exit code.
    out.write_bytes(b"BM" + b"broken" * 10)
    code, failed, err = cli.json("verify", str(out), "--json")
    assert code == 5, err
    assert failed["passed"] is False


def _ffprobe(path: Path) -> dict:
    completed = subprocess.run(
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
    return json.loads(completed.stdout)


@requires_ffmpeg
def test_e2e_real_media_pipeline(cli: Cli, tmp_path: Path) -> None:
    wav = make_wav(tmp_path / "tone.wav", seconds=0.4)
    flac = tmp_path / "tone.flac"
    code, result, err = cli.json(
        "convert", str(wav), "--to", "flac", "-o", str(flac), "--json"
    )
    assert code == 0, err
    streams = {s["codec_type"]: s for s in _ffprobe(flac)["streams"]}
    assert streams["audio"]["codec_name"] == "flac"

    # Lossy audio is gated, then allowed with explicit quality option.
    mp3 = tmp_path / "tone.mp3"
    code, _blocked, err = cli.json(
        "convert", str(wav), "--to", "mp3", "-o", str(mp3), "--json"
    )
    assert code == 3, err
    assert not mp3.exists()
    code, _allowed, err = cli.json(
        "convert",
        str(wav),
        "--to",
        "mp3",
        "-o",
        str(mp3),
        "--allow-lossy",
        "--option",
        "bitrate=96k",
        "--json",
    )
    assert code == 0, err
    audio = {s["codec_type"]: s for s in _ffprobe(mp3)["streams"]}["audio"]
    assert audio["codec_name"] == "mp3"

    clip = tmp_path / "clip.mp4"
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
            "testsrc=duration=0.6:size=64x48:rate=10",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=0.6",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            str(clip),
        ],
        check=True,
        capture_output=True,
        timeout=120,
    )
    container = tmp_path / "clip.mkv"
    code, result, err = cli.json(
        "convert", str(clip), "--to", "mkv", "-o", str(container), "--json"
    )
    assert code == 0, err
    kinds = {s["codec_type"] for s in _ffprobe(container)["streams"]}
    assert {"video", "audio"} <= kinds

    frame = tmp_path / "frame.png"
    code, result, err = cli.json(
        "convert",
        str(clip),
        "--to",
        "png",
        "-o",
        str(frame),
        "--option",
        "frame_time=0.1",
        "--json",
    )
    assert code == 0, err
    assert result["operation_kind"] == "frame_extraction"
    assert frame.read_bytes().startswith(b"\x89PNG")
    from PIL import Image

    with Image.open(frame) as image:
        assert image.size == (64, 48)
