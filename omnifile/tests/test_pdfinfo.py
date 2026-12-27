"""PDF inspection tests: text layer, scanned pages, bad OCR and protection."""

from __future__ import annotations

from pathlib import Path

from omnifile.cli import main as cli_main
from omnifile.models import JobStatus
from omnifile.pdfinfo import _looks_like_bad_ocr, analyze_pdf
from omnifile.runner import exit_code_for_result
from tests.helpers import (
    make_encrypted_pdf,
    make_pdf,
    make_scanned_pdf,
    request,
    write,
)


def test_text_pdf_analysis(tmp_path: Path) -> None:
    source = make_pdf(tmp_path / "report.pdf", pages=2)
    info = analyze_pdf(source)
    assert info.kind == "text"
    assert info.pages == 2
    assert info.text_pages == 2
    assert info.image_only_pages == 0
    assert info.image_only_ratio == 0.0
    assert info.text_density > 20
    assert info.ocr_quality == "good"
    assert info.encrypted is False
    assert len(info.page_text_chars) == 2


def test_scanned_pdf_analysis_reports_missing_text_layer(tmp_path: Path) -> None:
    source = make_scanned_pdf(tmp_path / "scan.pdf")
    info = analyze_pdf(source)
    assert info.kind == "scanned"
    assert info.image_only_pages == 1
    assert info.image_only_ratio == 1.0
    assert info.ocr_quality == "none"
    assert any("OCR" in note for note in info.notes)


def test_bad_ocr_heuristic() -> None:
    bad = "==== ----- +++++ ***** @@@@@ !!!!! $$$$$ ===== ----- +++++ *****"
    assert _looks_like_bad_ocr(bad)[0] is True
    good = "Revenue grew in the second quarter and the widget count reached 42."
    assert _looks_like_bad_ocr(good)[0] is False
    assert _looks_like_bad_ocr("short")[0] is False


def test_bad_ocr_pdf_is_flagged_and_warned(manager, tmp_path: Path) -> None:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    source = tmp_path / "garbled.pdf"
    document = canvas.Canvas(str(source), pagesize=A4)
    line = "===== ----- +++++ ***** @@@@@ !!!!! $$$$$ " * 2
    for index in range(4):
        document.drawString(40, 780 - index * 16, line)
    document.showPage()
    document.save()
    info = analyze_pdf(source)
    assert info.kind == "text"
    assert info.ocr_quality == "suspicious"
    assert info.bad_ocr_ratio == 1.0

    out = tmp_path / "garbled.md"
    result = manager.run_file(request(source, "md", out))
    if result.status == JobStatus.SUCCEEDED:
        assert any(w.code == "PDF_BAD_OCR" for w in result.warnings)
        assert result.engine_metadata["pdf_analysis"]["ocr_quality"] == "suspicious"


def test_scanned_pdf_warning_in_content_metadata(manager, tmp_path: Path) -> None:
    source = make_scanned_pdf(tmp_path / "scan.pdf")
    out = tmp_path / "scan.md"
    result = manager.run_file(request(source, "md", out))
    # The native pipeline handles text PDFs; a scanned PDF must not be claimed
    # as converted content without OCR.
    if result.status == JobStatus.SUCCEEDED:
        assert any(w.code == "PDF_NO_TEXT_LAYER" for w in result.warnings)
        assert result.engine_metadata["pdf_analysis"]["kind"] == "scanned"
    else:
        assert result.errors and not out.exists()


def test_encrypted_pdf_is_reported_without_bypass(manager, tmp_path: Path) -> None:
    source = make_encrypted_pdf(tmp_path / "locked.pdf")
    info = analyze_pdf(source)
    assert info.encrypted is True
    assert info.kind == "encrypted"
    assert any("not bypassed" in note for note in info.notes)

    out = tmp_path / "locked.md"
    result = manager.run_file(request(source, "md", out))
    assert result.status == JobStatus.BLOCKED
    assert result.errors[0].code == "PROTECTED_FILE"
    assert exit_code_for_result(result) == 3
    assert not out.exists()


def test_inspect_cli_reports_pdf_details(tmp_path: Path, monkeypatch, capsys) -> None:
    import json

    for name, folder in (
        ("XDG_CACHE_HOME", "cache"),
        ("XDG_DATA_HOME", "data"),
        ("XDG_CONFIG_HOME", "config"),
    ):
        target = tmp_path / folder
        target.mkdir()
        monkeypatch.setenv(name, str(target))
    monkeypatch.delenv("OMNIFILE_CONFIG", raising=False)
    config = tmp_path / "config.json"
    write(
        config,
        json.dumps(
            {
                "storage": {
                    "db_path": str(tmp_path / "jobs.sqlite"),
                    "artifacts_dir": str(tmp_path / "artifacts"),
                    "probe_cache_ttl_seconds": 0,
                }
            }
        ),
    )
    source = make_pdf(tmp_path / "report.pdf", pages=1)
    code = cli_main(["--config", str(config), "inspect", str(source), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["pdf"]["kind"] == "text"
    assert payload["pdf"]["pages"] == 1
