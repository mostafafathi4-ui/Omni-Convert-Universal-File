"""Tests for adapters of optional external tools.

The tools are fake executables (real child processes) so the process wiring,
argument construction, validation and capability status are tested without
installing LibreOffice, Pandoc, Calibre, OCRmyPDF or Tesseract.
"""

from __future__ import annotations

import os
import stat
import zipfile
from pathlib import Path

import pytest

from omnifile.adapters.calibre import CalibreAdapter
from omnifile.adapters.imagemagick import ImageMagickAdapter
from omnifile.adapters.ocr import OcrAdapter
from omnifile.adapters.office import OfficeAdapter
from omnifile.adapters.pandoc import PandocAdapter
from omnifile.config import Settings
from omnifile.models import (
    CapabilityStatus,
    FormatId,
    JobStatus,
)
from omnifile.planner import plan_route
from omnifile.registry import CapabilityRegistry
from omnifile.runner import JobManager
from tests.helpers import make_docx, make_md, make_pdf, make_png, make_zip, request

pytestmark = pytest.mark.skipif(
    os.name == "nt", reason="fake tools are POSIX shell scripts"
)


def fake_tool(tmp_path: Path, name: str, body: str) -> Path:
    path = tmp_path / name
    path.write_text("#!/bin/sh\n" + body, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


def _settings(tmp_path: Path, tools: dict[str, str], **kwargs) -> Settings:
    return Settings(
        tools=tools,
        storage={
            "db_path": str(tmp_path / "state.sqlite"),
            "artifacts_dir": str(tmp_path / "artifacts"),
            "probe_cache_ttl_seconds": 0,
        },
        resources={"timeout_seconds": 30.0, "probe_timeout_seconds": 10.0},
        **kwargs,
    )


SOFFICE = r"""
if [ "$1" = "--version" ]; then echo "LibreOffice 26.8.4 fake"; exit 0; fi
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
printf '%%PDF-1.4\n%% fake office\n' > "$out/$stem.$ext"
"""


def test_office_missing_tool_is_unavailable(tmp_path: Path) -> None:
    settings = _settings(tmp_path, {"soffice": str(tmp_path / "missing-soffice")})
    registry = CapabilityRegistry(settings, adapters=[OfficeAdapter(settings)])
    registry.probe_all()
    probe = registry.probes()["libreoffice"]
    assert probe.available is False
    caps = [c for c in registry.all_capabilities() if c.source_format == FormatId.DOCX]
    assert caps and all(c.status == CapabilityStatus.UNAVAILABLE for c in caps)
    assert plan_route(registry, FormatId.DOCX, FormatId.PDF) is None


def test_office_fake_tool_convert_and_optional_status(tmp_path: Path) -> None:
    tool = fake_tool(tmp_path, "soffice", SOFFICE)
    settings = _settings(tmp_path, {"soffice": str(tool)})
    registry = CapabilityRegistry(settings, adapters=[OfficeAdapter(settings)])
    registry.probe_all()
    probe = registry.probes()["libreoffice"]
    assert probe.available is True
    assert "LibreOffice 26.8.4" in probe.version
    plan = plan_route(registry, FormatId.DOCX, FormatId.PDF)
    assert plan is not None and plan.allowed
    assert plan.steps[0].adapter_id == "libreoffice"
    assert "optional" in " ".join(plan.warnings)
    with JobManager(settings, registry=registry) as manager:
        source = make_docx(tmp_path / "plan.docx")
        out = tmp_path / "plan.pdf"
        result = manager.run_file(request(source, "pdf", out))
        assert result.status == JobStatus.SUCCEEDED, result.errors
        assert out.read_bytes().startswith(b"%PDF-")
        assert result.adapter_id == "libreoffice"
        assert result.validation_level.value == "magic"


def test_office_warns_about_macros_links_formulas_and_fonts(tmp_path: Path) -> None:
    tool = fake_tool(tmp_path, "soffice", SOFFICE)
    settings = _settings(tmp_path, {"soffice": str(tool)})
    registry = CapabilityRegistry(settings, adapters=[OfficeAdapter(settings)])
    registry.probe_all()
    macro_docx = make_zip(
        tmp_path / "macro.docx",
        {
            "[Content_Types].xml": "<Types/>",
            "word/document.xml": "<w:document/>",
            "word/vbaProject.bin": b"macro",
            "word/_rels/document.xml.rels": (
                '<Relationships><Relationship TargetMode="External" '
                'Target="https://example.com"/></Relationships>'
            ),
        },
    )
    from openpyxl import Workbook

    workbook = Workbook()
    sheet = workbook.active
    sheet["A1"] = 2
    sheet["B1"] = 3
    sheet["C1"] = "=A1+B1"
    formula_xlsx = tmp_path / "formula.xlsx"
    workbook.save(formula_xlsx)
    with JobManager(settings, registry=registry) as manager:
        first = manager.run_file(request(macro_docx, "pdf", tmp_path / "macro.pdf"))
        assert first.status == JobStatus.SUCCEEDED, first.errors
        codes = {w.code for w in first.warnings}
        assert {
            "OFFICE_MACROS_PRESENT",
            "OFFICE_EXTERNAL_LINKS",
            "OFFICE_FONTS_UNKNOWN",
        } <= codes
        second = manager.run_file(
            request(formula_xlsx, "pdf", tmp_path / "formula.pdf")
        )
        assert second.status == JobStatus.SUCCEEDED, second.errors
        assert any(w.code == "OFFICE_FORMULAS_PRESENT" for w in second.warnings)


def test_office_probe_timeout_reports_unavailable(tmp_path: Path) -> None:
    tool = fake_tool(tmp_path, "soffice", "sleep 5\necho 'LibreOffice 1.0'\n")
    settings = Settings(
        tools={"soffice": str(tool)},
        storage={
            "db_path": str(tmp_path / "s.sqlite"),
            "artifacts_dir": str(tmp_path / "a"),
            "probe_cache_ttl_seconds": 0,
        },
        resources={"probe_timeout_seconds": 0.4, "timeout_seconds": 30.0},
    )
    probe = OfficeAdapter(settings).probe()
    assert probe.available is False
    assert "did not run" in probe.message


PANDOC = r"""
if [ "$1" = "--version" ]; then echo "pandoc 3.15"; exit 0; fi
if [ "$1" = "--list-input-formats" ] || [ "$1" = "--list-output-formats" ]; then
  printf 'markdown\nhtml\ndocx\nepub\n'; exit 0
fi
out=""; fmt=""
while [ $# -gt 0 ]; do
  case "$1" in
    -o) out="$2"; shift 2 ;;
    -t) fmt="$2"; shift 2 ;;
    -f) shift 2 ;;
    *) shift ;;
  esac
done
if [ "$fmt" = "html" ]; then
  printf '<!DOCTYPE html><html><body><h1>fake pandoc</h1></body></html>\n' > "$out"
else
  printf 'fake %s output\n' "$fmt" > "$out"
fi
"""


def test_pandoc_fake_tool_capabilities_and_convert(tmp_path: Path) -> None:
    tool = fake_tool(tmp_path, "pandoc", PANDOC)
    settings = _settings(tmp_path, {"pandoc": str(tool)})
    registry = CapabilityRegistry(settings, adapters=[PandocAdapter(settings)])
    registry.probe_all()
    probe = registry.probes()["pandoc"]
    assert probe.available is True and probe.version == "pandoc 3.15"
    assert {"markdown", "html"} <= set(probe.details["writers"])
    cap = [
        c
        for c in registry.all_capabilities()
        if c.source_format == FormatId.MD and c.target_format == FormatId.HTML
    ]
    assert len(cap) == 1
    assert cap[0].status == CapabilityStatus.OPTIONAL
    assert any(c.target_format == FormatId.DOCX for c in registry.all_capabilities())
    with JobManager(settings, registry=registry) as manager:
        source = make_md(tmp_path / "notes.md")
        out = tmp_path / "notes.html"
        result = manager.run_file(request(source, "html", out))
        assert result.status == JobStatus.SUCCEEDED, result.errors
        assert result.adapter_id == "pandoc"
        assert "<html>" in out.read_text(encoding="utf-8").lower()
        assert any(w.code == "FORMATTING_LOSS_RISK" for w in result.warnings)


CALIBRE = r"""
if [ "$1" = "--version" ]; then echo "calibre (9.21.0) [fake]"; exit 0; fi
src=""; dst=""
for a in "$@"; do src="$dst"; dst="$a"; done
python3 - "$dst" <<'PY'
import sys, zipfile
dst = sys.argv[1]
if dst.endswith(".epub"):
    with zipfile.ZipFile(dst, "w") as archive:
        archive.writestr("mimetype", "application/epub+zip")
else:
    data = b"fakebook" + b"\x00" * 60 + b"BOOKMOBI" + b"\x00" * 20
    open(dst, "wb").write(data)
PY
"""


def test_calibre_fake_tool_epub_to_mobi(tmp_path: Path) -> None:
    tool = fake_tool(tmp_path, "ebook-convert", CALIBRE)
    settings = _settings(tmp_path, {"ebook_convert": str(tool)})
    registry = CapabilityRegistry(settings, adapters=[CalibreAdapter(settings)])
    registry.probe_all()
    probe = registry.probes()["calibre"]
    assert probe.available is True and "9.21.0" in probe.version
    caps = registry.all_capabilities()
    pdf_epub = [
        c
        for c in caps
        if c.source_format == FormatId.PDF and c.target_format == FormatId.EPUB
    ]
    assert pdf_epub and pdf_epub[0].lossiness.value == "lossy"
    with JobManager(settings, registry=registry) as manager:
        epub = make_zip(tmp_path / "book.epub", {"mimetype": "application/epub+zip"})
        out = tmp_path / "book.mobi"
        result = manager.run_file(request(epub, "mobi", out))
        assert result.status == JobStatus.SUCCEEDED, result.errors
        assert b"BOOKMOBI" in out.read_bytes()

        # PDF -> EPUB is lossy and must be gated.
        pdf = make_pdf(tmp_path / "doc.pdf", pages=1)
        blocked = manager.run_file(request(pdf, "epub", tmp_path / "doc.epub"))
        assert blocked.status == JobStatus.BLOCKED
        allowed = manager.run_file(
            request(pdf, "epub", tmp_path / "doc.epub", allow_lossy=True)
        )
        assert allowed.status == JobStatus.SUCCEEDED, allowed.errors
        assert zipfile.is_zipfile(tmp_path / "doc.epub")
        assert any(w.code == "EBOOK_LAYOUT_RISK" for w in allowed.warnings)


OCRMYPDF = r"""
if [ "$1" = "--version" ]; then echo "17.15.1"; exit 0; fi
out=""
for a in "$@"; do out="$a"; done
printf '%%PDF-1.4\n%% ocr fake\n' > "$out"
"""

TESSERACT = r"""
if [ "$1" = "--version" ]; then echo "tesseract 5.5.6"; exit 0; fi
"""


def test_ocr_fake_tool_searchable_pdf(tmp_path: Path) -> None:
    ocr = fake_tool(tmp_path, "ocrmypdf", OCRMYPDF)
    tess = fake_tool(tmp_path, "tesseract", TESSERACT)
    settings = _settings(tmp_path, {"ocrmypdf": str(ocr), "tesseract": str(tess)})
    registry = CapabilityRegistry(settings, adapters=[OcrAdapter(settings)])
    registry.probe_all()
    probe = registry.probes()["ocrmypdf"]
    assert probe.available is True
    assert probe.version == "17.15.1"
    assert probe.details["tesseract_version"] == "tesseract 5.5.6"
    with JobManager(settings, registry=registry) as manager:
        source = make_pdf(tmp_path / "scan.pdf", pages=1)
        original = source.read_bytes()
        out = tmp_path / "scan.ocr.pdf"
        result = manager.run_file(
            request(source, "pdf", out, options={"language": "eng"})
        )
        assert result.status == JobStatus.SUCCEEDED, result.errors
        assert out.read_bytes().startswith(b"%PDF-")
        assert result.engine_metadata["language"] == "eng"
        assert source.read_bytes() == original
        assert result.adapter_id == "ocrmypdf"


def test_ocr_options_are_passed_to_the_tool(tmp_path: Path) -> None:
    args_file = tmp_path / "ocr_args.txt"
    body = (
        'if [ "$1" = "--version" ]; then echo "17.15.1"; exit 0; fi\n'
        f"printf '%s\\n' \"$@\" > {args_file}\n"
        'out=""; for a in "$@"; do out="$a"; done\n'
        "printf '%%PDF-1.4\\n' > \"$out\"\n"
    )
    ocr = fake_tool(tmp_path, "ocrmypdf", body)
    tess = fake_tool(tmp_path, "tesseract", TESSERACT)
    settings = _settings(tmp_path, {"ocrmypdf": str(ocr), "tesseract": str(tess)})
    registry = CapabilityRegistry(settings, adapters=[OcrAdapter(settings)])
    registry.probe_all()
    with JobManager(settings, registry=registry) as manager:
        source = make_pdf(tmp_path / "scan.pdf", pages=1)
        result = manager.run_file(
            request(
                source,
                "pdf",
                tmp_path / "scan.ocr.pdf",
                options={
                    "language": "eng+fas",
                    "deskew": True,
                    "rotate_pages": True,
                    "rotate_pages_threshold": 12.5,
                    "clean": True,
                    "clean_final": True,
                    "output_type": "pdfa",
                },
            )
        )
        assert result.status == JobStatus.SUCCEEDED, result.errors
        assert result.engine_metadata["clean"] is True
        assert result.engine_metadata["output_type"] == "pdfa"
    passed = args_file.read_text(encoding="utf-8").splitlines()
    assert "--deskew" in passed
    assert "--rotate-pages" in passed
    assert "--clean" in passed
    assert "--clean-final" in passed
    assert "--rotate-pages-threshold" in passed
    assert passed[passed.index("--output-type") + 1] == "pdfa"
    assert passed[passed.index("-l") + 1] == "eng+fas"

    bad = JobManager(settings, registry=registry)
    try:
        result = bad.run_file(
            request(
                source,
                "pdf",
                tmp_path / "bad.ocr.pdf",
                options={"output_type": "docx"},
            )
        )
    finally:
        bad.close()
    assert result.status == JobStatus.FAILED
    assert result.errors[0].code == "CONVERSION_FAILED"


IMAGEMAGICK = r"""
if [ "$1" = "-version" ]; then echo "Version: ImageMagick 7.1.1-40 fake"; exit 0; fi
if [ "$1" = "-list" ]; then
  printf '   Format  Mode  Description\n   BMP*  rw   Windows bitmap\n   PNG*  rw   Portable Network Graphics\n   JPEG* rw   JPEG\n'
  exit 0
fi
out=""
for a in "$@"; do out="$a"; done
python3 - "$out" <<'PY'
import struct, sys
name = sys.argv[1]
fmt, path = name.split(":", 1) if ":" in name else ("PNG", name)
if fmt == "BMP":
    row = b"\x00\x00\xff\x00"
    size = 54 + len(row)
    header = b"BM" + struct.pack("<IHHI", size, 0, 0, 54)
    info = struct.pack("<IiiHHIIiiII", 40, 1, -1, 1, 24, 0, len(row), 2835, 2835, 0, 0)
    open(path, "wb").write(header + info + row)
else:
    open(path, "wb").write(b"\x89PNG\r\n\x1a\n" + b"0" * 64)
PY
"""


def test_imagemagick_fake_fallback(tmp_path: Path) -> None:
    tool = fake_tool(tmp_path, "magick", IMAGEMAGICK)
    settings = _settings(tmp_path, {"magick": str(tool)})
    registry = CapabilityRegistry(settings, adapters=[ImageMagickAdapter(settings)])
    registry.probe_all()
    probe = registry.probes()["imagemagick"]
    assert probe.available is True
    assert "ImageMagick 7.1.1" in probe.version
    assert {"png", "bmp"} <= set(probe.details["formats"])
    caps = registry.all_capabilities()
    assert caps and all(c.status == CapabilityStatus.OPTIONAL for c in caps)
    plan = plan_route(registry, FormatId.PNG, FormatId.BMP)
    assert plan is not None and plan.steps[0].adapter_id == "imagemagick"
    with JobManager(settings, registry=registry) as manager:
        source = make_png(tmp_path / "source.png")
        out = tmp_path / "source.bmp"
        result = manager.run_file(request(source, "bmp", out, options={"quality": 80}))
        assert result.status == JobStatus.SUCCEEDED, result.errors
        assert result.adapter_id == "imagemagick"
        assert out.read_bytes().startswith(b"BM")
        assert result.validation_level.value == "reopen"


IMAGEMAGICK_IDENTIFY_ONLY = r"""
if [ "$1" = "-version" ]; then echo "Version: ImageMagick 7.1.1-40 fake"; exit 0; fi
if [ "$1" = "-list" ]; then
  printf '   Format  Mode  Description\n   PNG*  rw   Portable Network Graphics\n   JPEG* rw   JPEG\n'
  exit 0
fi
if [ "$1" = "identify" ]; then echo "JPEG 2 2"; exit 0; fi
out=""
for a in "$@"; do out="$a"; done
case "$out" in *:*) out="${out#*:}";; esac
printf 'not-a-pillow-image' > "$out"
"""


def test_imagemagick_validation_falls_back_to_identify(tmp_path: Path) -> None:
    tool = fake_tool(tmp_path, "magick", IMAGEMAGICK_IDENTIFY_ONLY)
    settings = _settings(tmp_path, {"magick": str(tool)})
    registry = CapabilityRegistry(settings, adapters=[ImageMagickAdapter(settings)])
    registry.probe_all()
    with JobManager(settings, registry=registry) as manager:
        source = make_png(tmp_path / "source.png")
        out = tmp_path / "source.jpg"
        req = request(source, "jpg", out, allow_lossy=True)
        result = manager.run_file(req)
        assert result.status == JobStatus.SUCCEEDED, result.errors
        assert result.adapter_id == "imagemagick"
        assert result.validation_level.value == "reopen"
        evidence = ImageMagickAdapter(settings).validate(out, FormatId.JPG, req)
        assert evidence.passed is True
        assert evidence.details["decoder"] == "magick"
        assert evidence.details["size"] == [2, 2]


def test_imagemagick_missing_tool_is_unavailable(tmp_path: Path) -> None:

    settings = _settings(tmp_path, {"magick": str(tmp_path / "missing-magick")})
    registry = CapabilityRegistry(settings, adapters=[ImageMagickAdapter(settings)])
    registry.probe_all()
    assert registry.probes()["imagemagick"].available is False
    assert registry.all_capabilities() == []


def test_ocr_missing_tesseract_is_unavailable(tmp_path: Path) -> None:
    ocr = fake_tool(tmp_path, "ocrmypdf", OCRMYPDF)
    settings = _settings(
        tmp_path,
        {"ocrmypdf": str(ocr), "tesseract": str(tmp_path / "missing-tesseract")},
    )
    registry = CapabilityRegistry(settings, adapters=[OcrAdapter(settings)])
    registry.probe_all()
    probe = registry.probes()["ocrmypdf"]
    assert probe.available is False
    assert "tesseract" in probe.message
    caps = registry.all_capabilities()
    assert caps and caps[0].status == CapabilityStatus.UNAVAILABLE
