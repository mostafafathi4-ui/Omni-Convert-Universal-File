from __future__ import annotations

import zipfile
from pathlib import Path

from omnifile.detection import detect_format
from omnifile.models import FormatId
from tests.helpers import (
    make_docx,
    make_gif,
    make_jpg,
    make_md,
    make_pdf,
    make_png,
    make_png_alpha,
    make_pptx,
    make_srt,
    make_tsv,
    make_xlsx,
    write,
)


def test_detects_content_not_only_extension(tmp_path: Path) -> None:
    # PNG bytes with a wrong .jpg name: content must win.
    fake = make_png(tmp_path / "photo.jpg")
    result = detect_format(fake)
    assert result.format == FormatId.PNG
    assert any(w.code == "FORMAT_MISMATCH" for w in result.warnings)
    assert any("magic PNG" in item for item in result.evidence)

    # PDF bytes hidden behind .txt.
    fake_pdf = make_pdf(tmp_path / "report.txt", pages=1)
    result = detect_format(fake_pdf)
    assert result.format == FormatId.PDF
    assert any(w.code == "FORMAT_MISMATCH" for w in result.warnings)


def test_detects_binary_formats(tmp_path: Path) -> None:
    assert detect_format(make_png(tmp_path / "a.png")).format == FormatId.PNG
    assert detect_format(make_png_alpha(tmp_path / "alpha.png")).format == FormatId.PNG
    assert detect_format(make_jpg(tmp_path / "a.jpg")).format == FormatId.JPG
    assert detect_format(make_gif(tmp_path / "a.gif")).format == FormatId.GIF
    assert detect_format(make_pdf(tmp_path / "a.pdf", pages=1)).format == FormatId.PDF
    assert detect_format(make_docx(tmp_path / "a.docx")).format == FormatId.DOCX
    assert detect_format(make_xlsx(tmp_path / "a.xlsx")).format == FormatId.XLSX
    assert detect_format(make_pptx(tmp_path / "a.pptx")).format == FormatId.PPTX


def test_detects_text_formats_and_encoding(tmp_path: Path) -> None:
    assert detect_format(make_md(tmp_path / "a.md")).format == FormatId.MD
    assert (
        detect_format(write(tmp_path / "a.html", "<html><body>x</body></html>")).format
        == FormatId.HTML
    )
    assert (
        detect_format(write(tmp_path / "a.json", '{"a": [1, 2, 3]}')).format
        == FormatId.JSON
    )
    assert detect_format(write(tmp_path / "a.csv", "a,b\n1,2\n")).format == FormatId.CSV
    assert detect_format(make_tsv(tmp_path / "a.tsv")).format == FormatId.TSV
    assert (
        detect_format(write(tmp_path / "a.txt", "hello there\nsecond line\n")).format
        == FormatId.TXT
    )
    assert detect_format(make_srt(tmp_path / "a.srt")).format == FormatId.SRT
    assert (
        detect_format(
            write(tmp_path / "a.vtt", "WEBVTT\n\n00:01.000 --> 00:02.000\nHi\n")
        ).format
        == FormatId.VTT
    )
    assert (
        detect_format(write(tmp_path / "a.xml", "<?xml version='1.0'?><root/>")).format
        == FormatId.XML
    )
    # UTF-16 BOM text is still text.
    utf16 = tmp_path / "u16.txt"
    utf16.write_bytes("hello utf16".encode("utf-16"))
    assert detect_format(utf16).format == FormatId.TXT


def test_detects_archives_and_compound_containers(tmp_path: Path) -> None:
    plain_zip = tmp_path / "plain.zip"
    with zipfile.ZipFile(plain_zip, "w") as archive:
        archive.writestr("a.txt", "alpha")
    assert detect_format(plain_zip).format == FormatId.ZIP

    epub = tmp_path / "book.epub"
    with zipfile.ZipFile(epub, "w") as archive:
        archive.writestr("mimetype", "application/epub+zip")
    assert detect_format(epub).format == FormatId.EPUB

    odt = tmp_path / "doc.odt"
    with zipfile.ZipFile(odt, "w") as archive:
        archive.writestr("mimetype", "application/vnd.oasis.opendocument.text")
    assert detect_format(odt).format == FormatId.ODT

    gz = write(tmp_path / "x.tar.gz", b"\x1f\x8b\x08\x00" + b"\x00" * 20)
    assert detect_format(gz).format == FormatId.TAR_GZ

    wav = write(
        tmp_path / "tone.wav", b"RIFF" + b"\x00" * 4 + b"WAVEfmt " + b"\x00" * 20
    )
    assert detect_format(wav).format == FormatId.WAV

    seven = write(tmp_path / "x.7z", b"7z\xbc\xaf\x27\x1c" + b"\x00" * 20)
    assert detect_format(seven).format == FormatId.SEVEN_ZIP


def test_empty_and_unknown_files(tmp_path: Path) -> None:
    empty = write(tmp_path / "empty.bin", b"")
    result = detect_format(empty)
    assert result.format is None
    assert "empty file" in result.evidence

    binary = write(tmp_path / "blob.bin", bytes(range(256)) * 4)
    result = detect_format(binary)
    assert result.format is None

    missing = detect_format(tmp_path / "missing.pdf")
    assert missing.format is None
