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


def test_magic_prefixes_in_plain_text_are_not_binary_formats(
    tmp_path: Path,
) -> None:
    cases = {
        "bmw.txt": "BMW is a fast car.\n",
        "id3.txt": "ID3 tags are metadata.\n",
        "bzip.txt": "BZh is not bzip2.\n",
    }
    for name, text in cases.items():
        result = detect_format(write(tmp_path / name, text))
        assert result.format == FormatId.TXT, (name, result.format, result.evidence)
        assert not any(w.code == "FORMAT_MISMATCH" for w in result.warnings)


def test_valid_bmp_id3_and_bzip2_headers_are_detected(tmp_path: Path) -> None:
    from PIL import Image

    bmp = tmp_path / "real.bmp"
    Image.new("RGB", (4, 4), (1, 2, 3)).save(bmp, format="BMP")
    assert detect_format(bmp).format == FormatId.BMP

    # Minimal ID3v2.3 header: version 03 00, flags 00, sync-safe size 0x10.
    id3 = write(
        tmp_path / "song.mp3", b"ID3\x03\x00\x00\x00\x00\x00\x10" + b"\x00" * 16
    )
    assert detect_format(id3).format == FormatId.MP3

    # bzip2 stream header: magic BZh followed by block size 1-9.
    bz2 = write(tmp_path / "data.tar.bz2", b"BZh91AY&SY" + b"\x00" * 16)
    assert detect_format(bz2).format == FormatId.TAR_BZ2


def test_truncated_id3_header_is_not_mp3(tmp_path: Path) -> None:
    for index, data in enumerate(
        (b"ID3", b"ID3\x03", b"ID3\x04\x00", b"ID3\x02\x00\x00\x00\x00")
    ):
        path = write(tmp_path / f"short{index}.bin", data)
        result = detect_format(path)
        assert result.format is None, (data, result.evidence)


def test_text_with_id3_bytes_after_magic_is_not_mp3(tmp_path: Path) -> None:
    path = write(tmp_path / "notes.txt", b"ID3 notes are plain text, not audio")
    result = detect_format(path)
    assert result.format == FormatId.TXT


def test_container_ambiguity_and_extension_only_fallback(tmp_path: Path) -> None:
    # EPUB mimetype wins over OOXML parts in the same ZIP container.
    epub_like = tmp_path / "book.zip"
    with zipfile.ZipFile(epub_like, "w") as archive:
        archive.writestr("mimetype", "application/epub+zip")
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", "<w:document/>")
    result = detect_format(epub_like)
    assert result.format == FormatId.EPUB
    assert any("mimetype" in item for item in result.evidence)
    assert any(w.code == "FORMAT_MISMATCH" for w in result.warnings)

    # A ZIP with only OOXML markers is DOCX when word/ exists.
    ooxml = tmp_path / "mixed.zip"
    with zipfile.ZipFile(ooxml, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", "<w:document/>")
        archive.writestr("xl/workbook.xml", "<workbook/>")
        archive.writestr("ppt/presentation.xml", "<p:presentation/>")
    assert detect_format(ooxml).format == FormatId.DOCX

    # A truncated ZIP with a .zip extension is reported from extension only.
    broken = write(tmp_path / "broken.zip", b"PK\x03\x04" + b"\x00" * 64)
    result = detect_format(broken)
    assert result.format == FormatId.ZIP
    assert any("without content proof" in item for item in result.evidence)
    assert any("format from extension only" in item for item in result.evidence)


def test_polyglot_content_wins_and_is_deterministic(tmp_path: Path) -> None:
    png_bytes = make_png(tmp_path / "base.png").read_bytes()
    polyglot = write(tmp_path / "photo.zip", png_bytes + b"PK\x03\x04" + b"\x00" * 32)
    first = detect_format(polyglot)
    second = detect_format(polyglot)
    assert first.format == second.format == FormatId.PNG
    assert first.evidence == second.evidence
    assert any(w.code == "FORMAT_MISMATCH" for w in first.warnings)

    # Truncated header: content still wins over the wrong extension.
    truncated = write(tmp_path / "cut.jpg", b"\x89PNG\r\n\x1a\n")
    result = detect_format(truncated)
    assert result.format == FormatId.PNG
    assert any("magic PNG" in item for item in result.evidence)
    assert any(w.code == "FORMAT_MISMATCH" for w in result.warnings)

    # A malformed ZIP container stays deterministic and never gains a false magic.
    zip_magic = write(tmp_path / "archive.zip", b"PK\x03\x04garbage")
    first = detect_format(zip_magic)
    second = detect_format(zip_magic)
    assert first.format == second.format == FormatId.ZIP
    assert first.evidence == second.evidence
    assert any("without content proof" in item for item in first.evidence)
    assert not any("magic PNG" in item for item in first.evidence)


def test_utf16_bom_and_unicode_text_detection(tmp_path: Path) -> None:
    vtt_utf16 = "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nسلام دنیا\n".encode("utf-16")  # noqa: RUF001
    path = write(tmp_path / "captions.bin", vtt_utf16)
    result = detect_format(path)
    assert result.format == FormatId.VTT
    assert any("WEBVTT" in item for item in result.evidence)

    srt_utf16 = "1\n00:00:01,000 --> 00:00:02,000\nПривет мир\n".encode("utf-16")  # noqa: RUF001
    path = write(tmp_path / "subtitles.dat", srt_utf16)
    assert detect_format(path).format == FormatId.SRT

    md_utf8_bom = "\ufeff# عنوان\n\nسلام **دنیا**\n".encode()  # noqa: RUF001
    path = write(tmp_path / "note.bin", md_utf8_bom)
    assert detect_format(path).format == FormatId.MD

    # Malformed JSON with a JSON extension stays deterministic and text based.
    bad_json = write(tmp_path / "broken.json", '{"a": [1, 2,')
    first = detect_format(bad_json)
    second = detect_format(bad_json)
    assert first.format == second.format == FormatId.JSON
    assert first.evidence == second.evidence
