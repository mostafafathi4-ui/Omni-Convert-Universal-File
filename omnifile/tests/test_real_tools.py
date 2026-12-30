"""Optional real-tool tests. Each test skips when its tool is not installed.

The regular suite uses fake tool scripts so it is hermetic. These tests run the
real binaries and real Docling pipelines when they exist on the machine.
"""

from __future__ import annotations

import importlib.util
import os
import shutil
from pathlib import Path

import pytest

from omnifile.adapters.pandoc import PandocAdapter
from omnifile.config import Settings
from omnifile.models import JobStatus
from omnifile.pdfinfo import analyze_pdf
from omnifile.registry import CapabilityRegistry
from omnifile.runner import JobManager
from tests.helpers import (
    make_docx,
    make_epub,
    make_md,
    make_png,
    make_pptx,
    make_text_scan_pdf,
    make_xlsx,
    make_zip,
    request,
)


def _settings(tmp_path: Path, **kwargs) -> Settings:
    return Settings(
        storage={
            "db_path": str(tmp_path / "state.sqlite"),
            "artifacts_dir": str(tmp_path / "artifacts"),
            "probe_cache_ttl_seconds": 0,
        },
        resources={"timeout_seconds": 120.0, "probe_timeout_seconds": 15.0},
        **kwargs,
    )


def _real_registry(tmp_path: Path, **kwargs) -> tuple[Settings, CapabilityRegistry]:
    settings = _settings(tmp_path, **kwargs)
    registry = CapabilityRegistry(settings)
    registry.probe_all()
    return settings, registry


def _need(adapter_id: str, registry: CapabilityRegistry) -> None:
    if not registry.probes()[adapter_id].available:
        pytest.skip(f"real tool for {adapter_id} is not installed")


def test_real_pandoc_markup_routes(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    pandoc = PandocAdapter(settings)
    probe = pandoc.probe()
    if not probe.available:
        pytest.skip("real pandoc is not installed")
    registry = CapabilityRegistry(settings, adapters=[pandoc])
    registry.probe_all()
    source = make_md(tmp_path / "note.md")
    with JobManager(settings, registry=registry) as manager:
        html = tmp_path / "note.html"
        result = manager.run_file(request(source, "html", html))
        assert result.status == JobStatus.SUCCEEDED, result.errors
        assert result.adapter_id == "pandoc"
        assert "Sample Document" in html.read_text(encoding="utf-8")

        docx = tmp_path / "note.docx"
        result = manager.run_file(request(source, "docx", docx))
        assert result.status == JobStatus.SUCCEEDED, result.errors
        assert result.validation_level.value in ("magic", "reopen")

        back = tmp_path / "back.md"
        result = manager.run_file(request(html, "md", back))
        assert result.status == JobStatus.SUCCEEDED, result.errors
        assert "Sample Document" in back.read_text(encoding="utf-8")


def test_real_7z_archive_roundtrip(tmp_path: Path) -> None:
    settings, registry = _real_registry(tmp_path)
    _need("archive", registry)
    probe = registry.probes()["archive"]
    pytest.skip("7z is not installed") if not probe.details.get("seven_zip") else None
    source = make_zip(tmp_path / "in.zip", {"hello.txt": "hello 7z"})
    archive = tmp_path / "out.7z"
    with JobManager(settings, registry=registry) as manager:
        result = manager.run_file(request(source, "7z", archive))
        assert result.status == JobStatus.SUCCEEDED, result.errors
        assert archive.read_bytes().startswith(b"7z\xbc\xaf\x27\x1c")
        extracted = tmp_path / "back.zip"
        result = manager.run_file(request(archive, "zip", extracted))
        assert result.status == JobStatus.SUCCEEDED, result.errors
        assert extracted.is_file()


def _single_adapter_registry(tmp_path: Path, adapter_cls):
    settings = _settings(tmp_path)
    adapter = adapter_cls(settings)
    registry = CapabilityRegistry(settings, adapters=[adapter])
    registry.probe_all()
    return settings, registry


def test_real_imagemagick_heic_roundtrip(tmp_path: Path) -> None:
    from omnifile.adapters.imagemagick import ImageMagickAdapter

    # Use only the ImageMagick adapter so an installed pillow-heif plugin
    # cannot take over the route; this test covers the delegate path.
    settings, registry = _single_adapter_registry(tmp_path, ImageMagickAdapter)
    _need("imagemagick", registry)
    formats = registry.probes()["imagemagick"].details.get("formats", [])
    for codec in ("heic", "avif"):
        if codec not in formats:
            continue
        source = make_png(tmp_path / "source.png")
        encoded = tmp_path / f"out.{codec}"
        with JobManager(settings, registry=registry) as manager:
            result = manager.run_file(request(source, codec, encoded, allow_lossy=True))
            assert result.status == JobStatus.SUCCEEDED, result.errors
            assert result.adapter_id == "imagemagick"
            png = tmp_path / f"back-{codec}.png"
            result = manager.run_file(request(encoded, "png", png, allow_lossy=True))
            assert result.status == JobStatus.SUCCEEDED, result.errors
            assert result.adapter_id == "imagemagick"
            assert png.read_bytes().startswith(b"\x89PNG")
        if codec == "heic" and "heic" not in formats:
            pytest.skip("ImageMagick has no HEIC delegate on this machine")


def test_real_pillow_heif_roundtrip(tmp_path: Path) -> None:
    if importlib.util.find_spec("pillow_heif") is None:
        pytest.skip("pillow-heif is not installed")
    from omnifile.adapters.image import ImageAdapter

    settings, registry = _single_adapter_registry(tmp_path, ImageAdapter)
    formats = registry.probes()["pillow"].details.get("formats", [])
    if "heic" not in formats:
        pytest.skip("Pillow has no HEIF plugin on this machine")
    source = make_png(tmp_path / "source.png")
    heic = tmp_path / "out.heic"
    with JobManager(settings, registry=registry) as manager:
        result = manager.run_file(request(source, "heic", heic, allow_lossy=True))
        assert result.status == JobStatus.SUCCEEDED, result.errors
        assert result.adapter_id == "pillow"
        png = tmp_path / "back.png"
        result = manager.run_file(request(heic, "png", png, allow_lossy=True))
        assert result.status == JobStatus.SUCCEEDED, result.errors
        assert result.adapter_id == "pillow"
        assert png.read_bytes().startswith(b"\x89PNG")


def test_real_ocrmypdf_makes_searchable_pdf(tmp_path: Path) -> None:
    settings, registry = _real_registry(tmp_path)
    _need("ocrmypdf", registry)
    expected = "OmniFile OCR test 2026"
    source = make_text_scan_pdf(tmp_path / "scan.pdf", text=expected)
    original = source.read_bytes()
    out = tmp_path / "searchable.pdf"
    with JobManager(settings, registry=registry) as manager:
        result = manager.run_file(
            request(source, "pdf", out, allow_lossy=True, options={"language": "eng"})
        )
        assert result.status == JobStatus.SUCCEEDED, result.errors
        assert result.adapter_id == "ocrmypdf"
    assert out.exists() and out.resolve() != source.resolve()
    assert source.read_bytes() == original
    info = analyze_pdf(out)
    assert info.kind in ("text", "mixed")
    assert info.page_text_chars and info.page_text_chars[0] > 10
    import pypdfium2 as pdfium

    document = pdfium.PdfDocument(str(out))
    text = document[0].get_textpage().get_text_range()
    assert "OmniFile OCR" in text


def test_real_calibre_epub_to_azw3(tmp_path: Path) -> None:
    settings, registry = _real_registry(tmp_path)
    _need("calibre", registry)
    source = make_epub(tmp_path / "book.epub")
    out = tmp_path / "book.azw3"
    with JobManager(settings, registry=registry) as manager:
        result = manager.run_file(request(source, "azw3", out))
        assert result.status == JobStatus.SUCCEEDED, result.errors
        assert result.adapter_id == "calibre"
    assert b"BOOKMOBI" in out.read_bytes()[:100]


def test_real_libreoffice_office_routes(tmp_path: Path) -> None:
    settings, registry = _real_registry(tmp_path)
    _need("libreoffice", registry)
    docx = make_docx(tmp_path / "doc.docx")
    xlsx = make_xlsx(tmp_path / "sheet.xlsx")
    pptx = make_pptx(tmp_path / "deck.pptx")
    with JobManager(settings, registry=registry) as manager:
        for source in (docx, xlsx, pptx):
            pdf = tmp_path / f"{source.stem}.pdf"
            result = manager.run_file(request(source, "pdf", pdf, allow_lossy=True))
            assert result.status == JobStatus.SUCCEEDED, result.errors
            assert analyze_pdf(pdf).kind == "text"

        odt = tmp_path / "doc.odt"
        assert manager.run_file(request(docx, "odt", odt)).status == JobStatus.SUCCEEDED
        ods = tmp_path / "sheet.ods"
        assert manager.run_file(request(xlsx, "ods", ods)).status == JobStatus.SUCCEEDED
        odp = tmp_path / "deck.odp"
        assert manager.run_file(request(pptx, "odp", odp)).status == JobStatus.SUCCEEDED

        back_docx = tmp_path / "back.docx"
        result = manager.run_file(request(odt, "docx", back_docx))
        assert result.status == JobStatus.SUCCEEDED, result.errors
        from docx import Document

        text = " ".join(p.text for p in Document(str(back_docx)).paragraphs)
        assert "Project Plan" in text

        back_ods = tmp_path / "back.ods"
        assert (
            manager.run_file(request(xlsx, "ods", back_ods)).status
            == JobStatus.SUCCEEDED
        )
        back_pptx = tmp_path / "back.pptx"
        result = manager.run_file(request(odp, "pptx", back_pptx))
        assert result.status == JobStatus.SUCCEEDED, result.errors
        from pptx import Presentation

        deck = Presentation(str(back_pptx))
        text = " ".join(
            shape.text_frame.text
            for slide in deck.slides
            for shape in slide.shapes
            if shape.has_text_frame
        )
        assert "Synthetic Deck" in text


def _ocr_ready() -> bool:
    if os.environ.get("OMNIFILE_REAL_OCR") != "1":
        return False
    if shutil.which("tesseract") is None:
        return False
    return all(
        importlib.util.find_spec(name) is not None
        for name in ("torch", "docling_ibm_models", "rapidocr")
    )


@pytest.mark.skipif(
    not _ocr_ready(),
    reason="set OMNIFILE_REAL_OCR=1 with torch, docling-ibm-models and tesseract installed",
)
def test_real_docling_standard_ocr_scanned_pdf(tmp_path: Path) -> None:
    settings, registry = _real_registry(
        tmp_path,
        docling={
            "pdf_profile": "standard",
            "do_ocr": True,
            "ocr_engine": "tesseract_cli",
            "ocr_language": "en",
        },
    )
    expected = "OmniFile OCR test 2026 invoice 12345"
    source = make_text_scan_pdf(tmp_path / "scan.pdf", text=expected)
    out = tmp_path / "scan.md"
    with JobManager(settings, registry=registry) as manager:
        result = manager.run_file(request(source, "md", out))
        assert result.status == JobStatus.SUCCEEDED, result.errors
        assert result.adapter_id == "docling"
    text = out.read_text(encoding="utf-8")
    assert "OmniFile OCR test 2026" in text
    assert "12345" in text


@pytest.mark.skipif(
    not _ocr_ready(),
    reason="set OMNIFILE_REAL_OCR=1 with torch, docling-ibm-models and tesseract installed",
)
def test_real_docling_image_input(tmp_path: Path) -> None:
    settings, registry = _real_registry(
        tmp_path,
        docling={
            "pdf_profile": "standard",
            "do_ocr": True,
            "ocr_engine": "tesseract_cli",
            "ocr_language": "en",
        },
    )
    from PIL import Image, ImageDraw, ImageFont

    source = tmp_path / "text.png"
    image = Image.new("RGB", (1400, 300), "white")
    ImageDraw.Draw(image).text(
        (40, 100),
        "Image input test 2026",
        fill="black",
        font=ImageFont.load_default(size=56),
    )
    image.save(source)
    out = tmp_path / "text.md"
    with JobManager(settings, registry=registry) as manager:
        result = manager.run_file(request(source, "md", out))
        assert result.status == JobStatus.SUCCEEDED, result.errors
    assert "Image input test 2026" in out.read_text(encoding="utf-8")
