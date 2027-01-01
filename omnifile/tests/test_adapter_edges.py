"""Additional adapter and runner edge contracts.

Covers validation failure verdicts for content, subtitle, image and media
outputs, unavailable-probe branches and helper fallbacks that the integration
tests do not touch.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

import pytest

from omnifile.adapters.base import (
    AdapterContext,
    option_bool,
    option_float,
    option_int,
    resolve_executable,
    run_tool,
)
from omnifile.config import Settings
from omnifile.errors import ConversionFailedError, UnsupportedRouteError
from omnifile.models import (
    ConversionResult,
    ErrorInfo,
    FormatId,
    JobStatus,
    Lossiness,
    MetadataPreservation,
    OperationKind,
    RouteStep,
    ValidationLevel,
)
from omnifile.verify import _zip_mime, verify_file
from tests.helpers import make_png, make_srt, make_wav, request, write


def _step(source: FormatId, target: FormatId, **kwargs) -> RouteStep:
    return RouteStep(
        adapter_id=kwargs.pop("adapter_id", "test"),
        capability_id=f"test:{source.value}:{target.value}",
        source_format=source,
        target_format=target,
        operation_kind=kwargs.pop("operation_kind", OperationKind.BINARY_CONVERSION),
        lossiness=kwargs.pop("lossiness", Lossiness.LOSSLESS),
        metadata_preservation=MetadataPreservation.PARTIAL,
        **kwargs,
    )


def _context(tmp_path: Path, settings: Settings) -> AdapterContext:
    workspace = tmp_path / "ws"
    workspace.mkdir(exist_ok=True)
    return AdapterContext(
        job_id="job",
        workspace=workspace,
        settings=settings,
        logger=logging.getLogger("test"),
    )


# ---------------------------------------------------------------- content


def test_content_validate_verdicts(tmp_path: Path) -> None:
    from omnifile.adapters.content import DoclingAdapter

    adapter = DoclingAdapter(Settings())

    def check(name: str, data: bytes, target: FormatId):
        path = tmp_path / name
        path.write_bytes(data)
        return adapter.validate(path, target, request(path, target))

    good_json = check("ok.json", b'{"a": 1}', FormatId.JSON)
    assert good_json.passed is True and good_json.details["json_valid"] is True

    bad_json = check("bad.json", b'{"a":', FormatId.JSON)
    assert bad_json.passed is False
    assert "invalid JSON" in bad_json.details["error"]

    bad_vtt = check("bad.vtt", b"not a subtitle", FormatId.VTT)
    assert bad_vtt.passed is False
    assert "WebVTT header not found" in bad_vtt.details["error"]

    good_vtt = check(
        "ok.vtt", b"WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nHi\n", FormatId.VTT
    )
    assert good_vtt.passed is True and good_vtt.details["vtt_header"] is True

    empty_md = check("empty.md", b"   \n", FormatId.MD)
    assert empty_md.passed is False
    assert empty_md.details["error"] == "exported text is empty"

    missing_link = check("missing.md", b"![pic](assets/missing.png)", FormatId.MD)
    assert missing_link.passed is False
    assert missing_link.details["links_missing"] == ["assets/missing.png"]
    assert "missing local asset link" in missing_link.details["error"]

    external_only = check(
        "external.md", b"![pic](https://example.com/a.png)", FormatId.MD
    )
    assert external_only.passed is True
    assert external_only.details["links_checked"] == 0

    good_html = tmp_path / "good.html"
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "a.png").write_bytes(b"png")
    good_html.write_text('<p><img src="assets/a.png"></p>', encoding="utf-8")
    evidence = adapter.validate(good_html, FormatId.HTML, request(good_html, "html"))
    assert evidence.passed is True
    assert evidence.details["links_checked"] == 1

    bad_bytes = check("bad.md", b"\xff\xfe\xff", FormatId.MD)
    assert bad_bytes.passed is False

    missing = adapter.validate(
        tmp_path / "absent.md", FormatId.MD, request(tmp_path / "absent.md", "md")
    )
    assert missing.passed is False


def test_content_links_ocr_and_unavailable_probe(tmp_path: Path, monkeypatch) -> None:
    import omnifile.adapters.content as content

    adapter = content.DoclingAdapter(Settings(docling={"do_ocr": True}))
    assert content._local_links("text", FormatId.TXT) == []
    text = (
        "![a](assets/a.png)\n![b](https://example.com/b.png)\n"
        "![c](data:image/png;base64,xx)\n![d](#anchor)\n"
        "![e](mailto:a@example.com)\n"
    )
    assert content._local_links(text, FormatId.MD) == ["assets/a.png"]
    html = '<img src="assets/a.png"><img src="http://example.com/x.png"><img src="#id">'
    assert content._local_links(html, FormatId.HTML) == ["assets/a.png"]

    cli = adapter._ocr_options("tesseract_cli", "fa,en")
    assert cli is not None and cli.lang == ["fas", "eng"]
    blank_lang = adapter._ocr_options("rapidocr", " , ")
    assert blank_lang is not None and blank_lang.lang == ["en"]

    text_out, assets, warnings = content.DoclingAdapter._finalize_assets(
        "body", tmp_path, tmp_path / "missing-assets", FormatId.MD
    )
    assert (text_out, assets, warnings) == ("body", [], [])

    monkeypatch.setattr(content.importlib.util, "find_spec", lambda name: None)
    probe = adapter.probe()
    assert probe.available is False
    assert adapter.capabilities(probe) == []


# ---------------------------------------------------------------- subtitle


def test_subtitle_convert_and_validate_errors(tmp_path: Path) -> None:
    from omnifile.adapters.subtitle import SubtitleAdapter

    settings = Settings()
    adapter = SubtitleAdapter(settings)
    ctx = _context(tmp_path, settings)
    srt = make_srt(tmp_path / "subs.srt")

    with pytest.raises(UnsupportedRouteError):
        adapter.convert(
            request(srt, "txt"),
            _step(FormatId.SRT, FormatId.TXT, adapter_id="pysubs2"),
            ctx,
        )

    bad_bytes = write(tmp_path / "broken.srt", b"\xff\xfe\xfd")
    with pytest.raises(ConversionFailedError) as info:
        adapter.convert(
            request(bad_bytes, "vtt"),
            _step(FormatId.SRT, FormatId.VTT, adapter_id="pysubs2"),
            ctx,
        )
    assert "cannot read" in info.value.message

    bad_encoding = write(
        tmp_path / "persian.srt",
        srt.read_text(encoding="utf-8").replace("Hello world", "سلام"),
    )
    with pytest.raises(ConversionFailedError) as info:
        adapter.convert(
            request(
                bad_encoding,
                "vtt",
                options={"encoding": "ascii"},
            ),
            _step(FormatId.SRT, FormatId.VTT, adapter_id="pysubs2"),
            ctx,
        )
    assert "cannot write" in info.value.message

    missing = adapter.validate(
        tmp_path / "absent.srt", FormatId.SRT, request(tmp_path / "absent.srt", "srt")
    )
    assert missing.passed is False

    corrupt = adapter.validate(
        bad_bytes,
        FormatId.SRT,
        request(bad_bytes, "srt", options={"encoding": "utf-8"}),
    )
    assert corrupt.passed is False

    good = adapter.validate(srt, FormatId.SRT, request(srt, "srt"))
    assert good.passed is True
    assert good.details["cues"] == 3
    assert "first_start_ms" in good.details
    assert good.details["format_identifier"]


# ---------------------------------------------------------------- image


def test_image_validate_and_capability_branches(tmp_path: Path, monkeypatch) -> None:
    import omnifile.adapters.image as image_module
    from omnifile.adapters.image import ImageAdapter

    settings = Settings()
    adapter = ImageAdapter(settings)
    missing = adapter.validate(
        tmp_path / "absent.png",
        FormatId.PNG,
        request(tmp_path / "absent.png", "png"),
    )
    assert missing.passed is False
    assert missing.details["error"] == "file does not exist"

    png = make_png(tmp_path / "a.png")
    wrong = adapter.validate(png, FormatId.JPG, request(png, "jpg"))
    assert wrong.passed is False
    assert "expected JPEG, got PNG" in wrong.details["error"]

    good = adapter.validate(png, FormatId.PNG, request(png, "png"))
    assert good.passed is True
    assert good.details["format"] == "PNG"

    corrupt = write(tmp_path / "corrupt.png", b"\x89PNG\r\n\x1a\nbroken")
    bad = adapter.validate(corrupt, FormatId.PNG, request(corrupt, "png"))
    assert bad.passed is False

    from omnifile.adapters.base import make_probe

    assert adapter.capabilities(make_probe("pillow", available=False)) == []

    monkeypatch.setattr(
        image_module.importlib,
        "import_module",
        lambda name: (_ for _ in ()).throw(ImportError("missing")),
    )
    assert image_module._register_heif() is False

    if FormatId.HEIC not in adapter.supported():
        ctx = _context(tmp_path, settings)
        with pytest.raises(UnsupportedRouteError):
            adapter.convert(
                request(png, "heic"),
                _step(FormatId.PNG, FormatId.HEIC, adapter_id="pillow"),
                ctx,
            )


# ---------------------------------------------------------------- media


def _media_settings(tmp_path: Path, ffmpeg: Path, ffprobe: Path) -> Settings:
    return Settings(
        tools={"ffmpeg": str(ffmpeg), "ffprobe": str(ffprobe)},
        resources={"timeout_seconds": 10.0, "probe_timeout_seconds": 5.0},
    )


def test_media_probe_missing_and_failing_tools(tmp_path: Path, monkeypatch) -> None:
    import omnifile.adapters.media as media
    from omnifile.adapters.media import MediaAdapter
    from tests.fake_tools import python_tool

    adapter = MediaAdapter(_media_settings(tmp_path, tmp_path / "a", tmp_path / "b"))
    with monkeypatch.context() as patch:
        patch.setattr(media, "resolve_executable", lambda configured, names: None)
        probe = adapter.probe()
    assert probe.available is False
    assert probe.details["missing"] == ["ffmpeg", "ffprobe"]
    from omnifile.models import CapabilityStatus

    caps = adapter.capabilities(probe)
    assert caps
    assert all(cap.status in set(CapabilityStatus) for cap in caps)

    failing = python_tool(tmp_path, "ffmpeg", "import sys; sys.exit(1)\n")
    failing_probe = python_tool(tmp_path, "ffprobe", "import sys; sys.exit(1)\n")
    broken = MediaAdapter(_media_settings(tmp_path, failing, failing_probe)).probe()
    assert broken.available is False
    assert "did not run" in broken.message


def test_media_validate_branches(tmp_path: Path, monkeypatch) -> None:
    from omnifile.adapters.media import MediaAdapter

    source = make_wav(tmp_path / "tone.wav")
    missing_tools = MediaAdapter(
        _media_settings(tmp_path, tmp_path / "no-ffmpeg", tmp_path / "no-ffprobe")
    )
    evidence = missing_tools.validate(source, FormatId.WAV, request(source, "wav"))
    assert evidence.passed is False
    assert evidence.details["error"] == "ffprobe not available"

    from tests.fake_tools import python_tool

    probe_script = (
        "import os, sys\n"
        "if os.environ.get('FAKE_FFPROBE_FAIL'):\n"
        "    print('probe error', file=sys.stderr)\n"
        "    sys.exit(1)\n"
        "print(os.environ['FAKE_FFPROBE_JSON'])\n"
    )
    fake_probe = python_tool(tmp_path, "ffprobe-ok", probe_script)
    fake_ffmpeg = python_tool(tmp_path, "ffmpeg-ok", "print('ok')\n")
    adapter = MediaAdapter(_media_settings(tmp_path, fake_ffmpeg, fake_probe))

    valid_info = {
        "format": {"format_name": "wav", "duration": "0.4"},
        "streams": [{"codec_type": "audio", "codec_name": "pcm_s16le"}],
    }
    monkeypatch.setenv("FAKE_FFPROBE_JSON", json.dumps(valid_info))
    evidence = adapter.validate(source, FormatId.WAV, request(source, "wav"))
    assert evidence.passed is True
    assert evidence.details["stream_types"] == ["audio"]
    assert evidence.details["stream_count"] == 1

    mismatch = adapter.validate(source, FormatId.MP4, request(source, "mp4"))
    assert mismatch.passed is False
    assert "does not match" in mismatch.details["error"]

    video_only = {
        "format": {"format_name": "wav", "duration": "0.4"},
        "streams": [{"codec_type": "video", "codec_name": "h264"}],
    }
    monkeypatch.setenv("FAKE_FFPROBE_JSON", json.dumps(video_only))
    evidence = adapter.validate(source, FormatId.WAV, request(source, "wav"))
    assert evidence.passed is False
    assert evidence.details["error"] == "no audio stream found"

    audio_only_mp4 = {
        "format": {"format_name": "mp4", "duration": "0.4"},
        "streams": [{"codec_type": "audio", "codec_name": "aac"}],
    }
    monkeypatch.setenv("FAKE_FFPROBE_JSON", json.dumps(audio_only_mp4))
    evidence = adapter.validate(source, FormatId.MP4, request(source, "mp4"))
    assert evidence.passed is False
    assert evidence.details["error"] == "no video stream found"

    monkeypatch.setenv("FAKE_FFPROBE_FAIL", "1")
    evidence = adapter.validate(source, FormatId.WAV, request(source, "wav"))
    assert evidence.passed is False
    assert "ffprobe failed" in evidence.details["error"]

    missing_file = adapter.validate(
        tmp_path / "absent.wav", FormatId.WAV, request(tmp_path / "absent.wav", "wav")
    )
    assert missing_file.passed is False
    assert adapter.estimate(request(source, "wav")) == {
        "seconds": None,
        "memory_mb": None,
    }


# ---------------------------------------------------------------- base and verify


def test_base_helper_edge_cases(tmp_path: Path, monkeypatch) -> None:
    messages: list[str] = []
    ctx = AdapterContext(
        job_id="j",
        workspace=tmp_path,
        settings=Settings(),
        logger=logging.getLogger("test"),
        progress=messages.append,
    )
    ctx.report("progress")
    assert messages == ["progress"]
    quiet = AdapterContext(
        job_id="j",
        workspace=tmp_path,
        settings=Settings(),
        logger=logging.getLogger("test"),
    )
    quiet.report("no listener")

    assert option_bool({"flag": 1}, "flag") is True
    assert option_bool({"flag": 0}, "flag") is False
    with pytest.raises(ConversionFailedError):
        option_bool({"flag": 2}, "flag")
    assert option_int({"n": 2.0}, "n") == 2
    with pytest.raises(ConversionFailedError):
        option_int({"n": 1.5}, "n")
    with pytest.raises(ConversionFailedError):
        option_float({"x": True}, "x")
    assert option_float({"x": ""}, "x", default=None) is None
    assert option_int({"n": ""}, "n", default=3) == 3

    with pytest.raises(ValueError):
        run_tool([], timeout=1.0)

    from omnifile.adapters.textdata import TextDataAdapter

    adapter = TextDataAdapter(Settings())
    assert adapter._require_tool("some-tool", "x") == Path("some-tool")

    from tests.fake_tools import python_tool

    python_tool(tmp_path, "probe-tool", "print('ok')\n")
    monkeypatch.setenv("PATH", str(tmp_path))
    found = resolve_executable("probe-tool", ())
    assert found is not None and found.stem == "probe-tool"


def test_run_tool_memory_limit_stops_child(tmp_path: Path) -> None:
    import sys

    from omnifile.adapters.base import RunLimits
    from omnifile.errors import ToolFailedError

    script = "data = bytearray(600 * 1024 * 1024)\nprint('allocated', flush=True)\n"
    with pytest.raises(ToolFailedError):
        run_tool(
            [sys.executable, "-c", script],
            timeout=30,
            limits=RunLimits(memory_bytes=256 * 1024 * 1024),
        )


def test_run_tool_workspace_limits_stop_disk_and_file_flood(tmp_path: Path) -> None:
    import sys

    from omnifile.adapters.base import RunLimits
    from omnifile.errors import SecurityError

    workspace = tmp_path / "ws"
    workspace.mkdir()
    script = (
        "import pathlib, sys, time\n"
        "ws = pathlib.Path(sys.argv[1])\n"
        "for i in range(100):\n"
        "    (ws / f'f{i}.bin').write_bytes(b'x' * 10000)\n"
        "    time.sleep(0.02)\n"
        "(ws / 'done').write_text('done')\n"
    )
    with pytest.raises(SecurityError):
        run_tool(
            [sys.executable, "-c", script, str(workspace)],
            timeout=30,
            limits=RunLimits(workspace=workspace, max_workspace_bytes=20000),
        )
    assert not (workspace / "done").exists()

    second = tmp_path / "ws2"
    second.mkdir()
    with pytest.raises(SecurityError):
        run_tool(
            [sys.executable, "-c", script, str(second)],
            timeout=30,
            limits=RunLimits(workspace=second, max_workspace_files=2),
        )
    assert not (second / "done").exists()

    third = tmp_path / "ws3"
    third.mkdir()
    with pytest.raises(SecurityError):
        run_tool(
            [sys.executable, "-c", script, str(third)],
            timeout=30,
            limits=RunLimits(workspace=third, max_workspace_bytes=1),
        )


def test_run_tool_posix_file_size_limit(tmp_path: Path, monkeypatch) -> None:
    import sys

    from omnifile.adapters.base import RunLimits
    from omnifile.errors import ToolFailedError

    if os.name == "nt":
        pytest.skip("RLIMIT_FSIZE is POSIX only")
    target = tmp_path / "big.bin"
    script = f"open({str(target)!r}, 'wb').write(b'x' * 200000)\n"
    with pytest.raises(ToolFailedError):
        run_tool(
            [sys.executable, "-c", script],
            timeout=30,
            limits=RunLimits(file_size_bytes=1024),
        )
    assert target.stat().st_size <= 1024


def test_imagemagick_format_parser_accepts_module_column() -> None:
    from omnifile.adapters.imagemagick import _FORMAT_LINE

    six = "   BMP* rw   Microsoft Windows bitmap image"
    seven = "   BMP* BMP       rw   Microsoft Windows bitmap image"
    seven_ro = "   HEIC HEIC      r--   High Efficiency Image Format"
    assert _FORMAT_LINE.match(six).groups() == ("BMP", "rw")
    assert _FORMAT_LINE.match(seven).groups() == ("BMP", "rw")
    assert _FORMAT_LINE.match(seven_ro).groups() == ("HEIC", "r--")
    assert _FORMAT_LINE.match("   Format  Mode  Description") is None


def test_zip_mime_helper_direct(tmp_path: Path) -> None:
    no_mime = tmp_path / "plain.zip"
    import zipfile

    with zipfile.ZipFile(no_mime, "w") as archive:
        archive.writestr("a.txt", "alpha")
    assert _zip_mime(no_mime) is None

    with_mime = tmp_path / "mime.zip"
    with zipfile.ZipFile(with_mime, "w") as archive:
        archive.writestr("mimetype", "application/epub+zip")
    assert _zip_mime(with_mime) == "application/epub+zip"

    assert _zip_mime(write(tmp_path / "notzip.zip", b"plain bytes")) is None


@pytest.mark.skipif(os.name == "nt", reason="fake magick launcher is POSIX-only")
def test_verify_heic_uses_imagemagick_identify(tmp_path: Path, monkeypatch) -> None:
    from tests.fake_tools import python_tool

    python_tool(
        tmp_path,
        "magick",
        "print('HEIC 32x24 32x24+0+0 8-bit sRGB 100B 0.000u 0:00.000')\n",
    )
    monkeypatch.setenv("PATH", str(tmp_path))
    heic = write(tmp_path / "photo.heic", b"\x00\x00\x00\x18ftypheic" + b"\x00" * 32)
    result = verify_file(heic)
    assert result.passed is True
    assert result.level == ValidationLevel.REOPEN
    assert "HEIC 32x24" in result.details["imagemagick"]

    python_tool(tmp_path, "magick", "print('# only a comment')\n")
    result = verify_file(heic)
    assert result.passed is False
    assert "no image" in (result.error or "")


def test_exit_code_for_result_status_fallbacks() -> None:
    from omnifile.runner import exit_code_for_result

    def result(status: JobStatus, errors: list[ErrorInfo] | None = None):
        return ConversionResult(
            job_id="j",
            status=status,
            errors=errors or [],
        )

    assert exit_code_for_result(result(JobStatus.SUCCEEDED)) == 0
    assert exit_code_for_result(result(JobStatus.CANCELLED)) == 7
    assert exit_code_for_result(result(JobStatus.INTERRUPTED)) == 8
    assert exit_code_for_result(result(JobStatus.FAILED)) == 4
    assert (
        exit_code_for_result(
            result(
                JobStatus.FAILED,
                [ErrorInfo(code="VALIDATION_FAILED", message="bad")],
            )
        )
        == 5
    )
    assert (
        exit_code_for_result(
            result(JobStatus.FAILED, [ErrorInfo(code="UNKNOWN_CODE", message="x")])
        )
        == 4
    )
