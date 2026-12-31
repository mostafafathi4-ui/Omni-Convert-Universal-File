from __future__ import annotations

import tarfile
from pathlib import Path

from omnifile.models import ValidationLevel
from omnifile.verify import verify_file
from tests.helpers import (
    make_csv,
    make_docx,
    make_gif,
    make_json_array,
    make_pdf,
    make_png,
    make_pptx,
    make_srt,
    make_tsv,
    make_xlsx,
    make_zip,
    write,
)


def test_verify_valid_files(tmp_path: Path) -> None:
    png = make_png(tmp_path / "a.png")
    result = verify_file(png)
    assert result.passed is True
    assert result.level == ValidationLevel.REOPEN
    assert result.format.value == "png"
    assert result.details["size"] == [32, 24]

    gif = make_gif(tmp_path / "a.gif", frames=2)
    assert verify_file(gif).details["frames"] == 2

    pdf = make_pdf(tmp_path / "a.pdf", pages=1)
    result = verify_file(pdf)
    assert result.passed is True and result.level == ValidationLevel.MAGIC

    docx = make_docx(tmp_path / "a.docx")
    assert verify_file(docx).passed is True
    xlsx = make_xlsx(tmp_path / "a.xlsx")
    assert verify_file(xlsx).passed is True
    pptx = make_pptx(tmp_path / "a.pptx")
    assert verify_file(pptx).passed is True

    srt = make_srt(tmp_path / "a.srt")
    result = verify_file(srt)
    assert result.passed is True and result.details["cues"] == 3

    csv_file = make_csv(tmp_path / "a.csv")
    assert verify_file(csv_file).details["rows"] == 4
    tsv_file = make_tsv(tmp_path / "a.tsv")
    assert verify_file(tsv_file).passed is True
    json_file = make_json_array(tmp_path / "a.json")
    assert verify_file(json_file).passed is True

    zip_file = make_zip(tmp_path / "a.zip", {"a.txt": "alpha"})
    result = verify_file(zip_file)
    assert result.passed is True and result.details["members"] == 1

    tar_file = tmp_path / "a.tar.gz"
    with tarfile.open(tar_file, "w:gz") as archive:
        source = tmp_path / "inner.txt"
        write(source, "data")
        archive.add(source, arcname="inner.txt")
    result = verify_file(tar_file)
    assert result.passed is True and result.details["members"] == 1


def test_verify_rejects_bad_files(tmp_path: Path) -> None:
    missing = verify_file(tmp_path / "missing.png")
    assert missing.exists is False and missing.passed is False

    empty = write(tmp_path / "empty.png", b"")
    result = verify_file(empty)
    assert result.passed is False and result.error == "file is empty"

    unknown = write(tmp_path / "blob.bin", bytes(range(256)) * 4)
    result = verify_file(unknown)
    assert result.passed is False and result.error == "format not detected"

    bad_json = write(tmp_path / "bad.json", "{not json")
    result = verify_file(bad_json)
    assert result.passed is False

    bad_pdf = write(tmp_path / "bad.pdf", b"not a pdf at all")
    result = verify_file(bad_pdf)
    assert result.passed is False

    fake_docx = write(tmp_path / "fake.docx", b"PK\x03\x04 broken")
    result = verify_file(fake_docx)
    assert result.passed is False


def test_verify_heic_magic_fallback_without_codec(tmp_path, monkeypatch) -> None:
    from omnifile.models import FormatId

    empty_bin = tmp_path / "emptybin"
    empty_bin.mkdir()
    monkeypatch.setenv("PATH", str(empty_bin))
    heic = write(tmp_path / "photo.heic", b"\x00\x00\x00\x18ftypheic" + b"\x00" * 32)
    result = verify_file(heic)
    assert result.format == FormatId.HEIC
    assert result.passed is True
    assert result.level == ValidationLevel.MAGIC
    assert "magic only" in result.details["note"]


def test_verify_media_and_7z_magic_only(tmp_path, monkeypatch) -> None:
    from omnifile.models import FormatId
    from tests.helpers import make_wav

    wav = make_wav(tmp_path / "tone.wav")
    result = verify_file(wav)
    assert result.passed is True
    assert result.level == ValidationLevel.MAGIC
    assert "ffprobe" in result.details["note"]

    empty_bin = tmp_path / "emptybin"
    empty_bin.mkdir()
    monkeypatch.setenv("PATH", str(empty_bin))
    seven = write(tmp_path / "a.7z", b"7z\xbc\xaf\x27\x1c" + b"\x00" * 32)
    result = verify_file(seven)
    assert result.format == FormatId.SEVEN_ZIP
    assert result.passed is True
    assert result.level == ValidationLevel.MAGIC
    assert "magic only" in result.details["note"]


def test_verify_xml_rtf_text_subtitle_and_office_errors(tmp_path: Path) -> None:
    xml = write(tmp_path / "a.xml", "<root><item>1</item></root>")
    result = verify_file(xml)
    assert result.passed is True and result.level == ValidationLevel.REOPEN
    bad_xml = write(tmp_path / "bad.xml", "<root><item></root>")
    assert verify_file(bad_xml).passed is False

    rtf = write(tmp_path / "a.rtf", "{\\rtf1\\ansi test}")
    result = verify_file(rtf)
    assert result.passed is True and result.level == ValidationLevel.MAGIC

    for name, content in (
        ("a.txt", "hello world"),
        ("a.md", "# Title\n\nBody\n"),
        ("a.html", "<html><body><p>Hi</p></body></html>"),
        ("a.vtt", "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nHi\n"),
    ):
        result = verify_file(write(tmp_path / name, content))
        assert result.passed is True, (name, result.error)
        assert result.level == ValidationLevel.REOPEN

    bad_docx = write(tmp_path / "missing-member.docx", "placeholder")
    assert verify_file(bad_docx).passed is False

    import zipfile

    corrupt = tmp_path / "corrupt.zip"
    with zipfile.ZipFile(corrupt, "w") as archive:
        archive.writestr("a.txt", "alpha")
    data = bytearray(corrupt.read_bytes())
    data[-10] ^= 0xFF
    corrupt.write_bytes(bytes(data))
    assert verify_file(corrupt).passed is False
