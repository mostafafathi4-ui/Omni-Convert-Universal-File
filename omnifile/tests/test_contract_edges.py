"""Edge-case contract tests for verification, archive safety and helpers.

These tests exercise error paths and platform boundaries that the main
integration tests do not reach: 7z listing parser checks, extracted-tree
checks, verification for less common formats, text encoding errors and the
process-info fallbacks.
"""

from __future__ import annotations

import io
import json
import logging
import os
import sys
import tarfile
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from omnifile.adapters import archive as archive_module
from omnifile.adapters.archive import (
    ArchiveAdapter,
    _copy_limited,
    _list_7z_members,
    _parse_7z_listing,
    _verify_extracted_7z,
)
from omnifile.adapters.base import (
    Adapter,
    AdapterContext,
    _read_bounded,
    _taskkill_command,
    _windows_creationflags,
    build_capability,
    format_family,
    make_probe,
    resolve_executable,
)
from omnifile.adapters.textdata import (
    _json_to_rows,
    _rows_to_json,
    decode_text,
    encode_text,
)
from omnifile.config import Settings
from omnifile.errors import (
    ConversionFailedError,
    InvalidInputError,
    OmniFileError,
    SecurityError,
    ToolFailedError,
    ToolMissingError,
    UnsupportedFormatError,
)
from omnifile.models import (
    FormatFamily,
    FormatId,
    JobStatus,
    Lossiness,
    MetadataPreservation,
    OperationKind,
    OverwritePolicy,
)
from omnifile.verify import verify_file
from tests.helpers import make_epub, make_png, make_wav, make_zip, request, write

# ---------------------------------------------------------------- verify


def _zip_with_mimetype(path: Path, mime: str) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("mimetype", mime, compress_type=zipfile.ZIP_STORED)
        archive.writestr("content.xml", "<office/>")
    return path


def test_verify_odf_and_epub_mimetype_checks(tmp_path: Path) -> None:
    from omnifile.models import ValidationLevel

    expected = {
        "a.odt": "application/vnd.oasis.opendocument.text",
        "a.ods": "application/vnd.oasis.opendocument.spreadsheet",
        "a.odp": "application/vnd.oasis.opendocument.presentation",
    }
    for name, mime in expected.items():
        result = verify_file(_zip_with_mimetype(tmp_path / name, mime))
        assert result.passed is True, (name, result.error)
        assert result.level == ValidationLevel.REOPEN

    epub = make_epub(tmp_path / "book.epub")
    result = verify_file(epub)
    assert result.passed is True and result.level == ValidationLevel.REOPEN


def test_verify_kindle_books_and_invalid_markers(tmp_path: Path) -> None:
    from omnifile.models import ValidationLevel

    for name in ("book.mobi", "book.azw3"):
        data = b"\x00" * 60 + b"BOOKMOBI" + b"\x00" * 32
        result = verify_file(write(tmp_path / name, data))
        assert result.passed is True, (name, result.error)
        assert result.level == ValidationLevel.MAGIC
    bad = write(tmp_path / "bad.mobi", b"\x00" * 60 + b"NOTABOOK" + b"\x00" * 32)
    result = verify_file(bad)
    assert result.passed is False
    assert "BOOKMOBI" in (result.error or "")


def test_verify_rejects_bad_rtf_and_vtt_headers(tmp_path: Path) -> None:
    # Extension fallback gives RTF; the header check must still fail.
    bad_rtf = write(tmp_path / "bad.rtf", "this is not rtf")
    result = verify_file(bad_rtf)
    assert result.passed is False
    assert "RTF" in (result.error or "")

    # Valid RTF magic in a binary-looking file passes the MAGIC level.
    good_rtf = write(
        tmp_path / "good.rtf",
        b"{\\rtf1\\ansi " + b"\x00" * 16,
    )
    assert verify_file(good_rtf).passed is True

    # A file whose content starts with WEBVTT passes REOPEN.
    vtt = write(tmp_path / "ok.vtt", "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nHi\n")
    assert verify_file(vtt).passed is True


def test_verify_7z_signature_and_tool_branches(tmp_path: Path, monkeypatch) -> None:
    from omnifile.models import ValidationLevel

    bad = write(tmp_path / "bad.7z", b"not-a-7z" + b"\x00" * 32)
    result = verify_file(bad)
    assert result.passed is False
    assert "7z signature" in (result.error or "")

    from tests.fake_tools import python_tool

    python_tool(tmp_path, "7z", "print('Everything is Ok')\n")
    good = write(tmp_path / "good.7z", b"7z\xbc\xaf\x27\x1c" + b"\x00" * 32)
    monkeypatch.setenv("PATH", str(tmp_path))
    result = verify_file(good)
    assert result.format == FormatId.SEVEN_ZIP
    assert result.passed is True
    assert result.level == ValidationLevel.REOPEN
    assert result.details["note"] == "7z test passed"

    failing = python_tool(tmp_path, "7z", "import sys; print('corrupt'); sys.exit(1)\n")
    result = verify_file(good)
    assert result.passed is False
    assert failing.exists()


def test_verify_zip_and_tar_error_paths(tmp_path: Path) -> None:
    from omnifile.models import ValidationLevel

    corrupt_zip = tmp_path / "corrupt.zip"
    with zipfile.ZipFile(corrupt_zip, "w") as archive:
        archive.writestr("a.txt", "alpha")
    data = bytearray(corrupt_zip.read_bytes())
    data[-10] ^= 0xFF
    corrupt_zip.write_bytes(bytes(data))
    result = verify_file(corrupt_zip)
    assert result.passed is False

    bad_tar = write(tmp_path / "bad.tar.gz", b"\x1f\x8bbroken")
    result = verify_file(bad_tar)
    assert result.passed is False

    good_tar = tmp_path / "good.tar"
    inner = write(tmp_path / "inner.txt", "data")
    with tarfile.open(good_tar, "w") as archive:
        archive.add(inner, arcname="inner.txt")
    result = verify_file(good_tar)
    assert result.passed is True and result.level == ValidationLevel.REOPEN

    bad_pdf = write(tmp_path / "bad.pdf", b"not pdf")
    assert verify_file(bad_pdf).passed is False

    good_md = write(tmp_path / "notes.md", "# Title\n")
    assert verify_file(good_md).passed is True
    wav = make_wav(tmp_path / "tone.wav")
    assert verify_file(wav).passed is True


# ---------------------------------------------------------------- archive


def _security(**overrides):
    return Settings(security=overrides).security


def _listing(*blocks: dict[str, str]) -> SimpleNamespace:
    text = "\n\n".join(
        "\n".join(f"{key} = {value}" for key, value in block.items())
        for block in blocks
    )
    return SimpleNamespace(stdout=text + "\n")


@pytest.mark.parametrize(
    ("output", "message"),
    [
        ("not a field line\n", "malformed line"),
        ("Path = a.txt\nPath = b.txt\n", "duplicate field"),
        ("\n\n", "no members"),
        ("Size = 1\n", "no path"),
        ("Path = \nSize = 1\n", "no path"),
    ],
)
def test_7z_listing_parser_rejects_bad_output(output: str, message: str) -> None:
    with pytest.raises(ConversionFailedError) as info:
        _parse_7z_listing(output)
    assert message in info.value.message


def test_7z_listing_parser_accepts_directory_and_blank_lines() -> None:
    blocks = _parse_7z_listing(
        "Path = dir/\nSize = 0\n\n\nPath = dir/a.txt\nSize = 3\n"
    )
    assert [block["Path"] for block in blocks] == ["dir/", "dir/a.txt"]
    assert _parse_7z_listing("Path = a\nSize = 1")[0]["Size"] == "1"


def _list_members(monkeypatch, output: str, **security):
    mobile = _security(**security)
    monkeypatch.setattr(archive_module, "run_tool", lambda *a, **k: output)
    return _list_7z_members(
        Path("7z"), Path("in.7z"), timeout=5.0, cancel=None, security=mobile
    )


def test_list_7z_members_success_and_optional_packed_size(
    tmp_path: Path, monkeypatch
) -> None:
    members, keys = _list_members(
        monkeypatch,
        _listing(
            {"Path": "dir/", "Attributes": "D...."},
            {"Path": "dir/a.txt", "Size": "3", "Packed Size": "2"},
        ),
    )
    assert members == [("dir", 0, True), ("dir/a.txt", 3, False)]
    assert keys == {"dir/a.txt"}

    # Missing packed size disables the ratio check but not extraction.
    members, keys = _list_members(monkeypatch, _listing({"Path": "a.txt", "Size": "3"}))
    assert members == [("a.txt", 3, False)]
    # Invalid packed size is treated as unknown, not a hard failure.
    members, keys = _list_members(
        monkeypatch,
        _listing({"Path": "a.txt", "Size": "3", "Packed Size": "many"}),
    )
    assert members[0][0] == "a.txt"


@pytest.mark.parametrize(
    ("block", "error_type", "message"),
    [
        ({"Path": "a", "Size": "1", "Symbolic Link": "b"}, SecurityError, "link"),
        ({"Path": "a", "Size": "1", "Hard Link": "b"}, SecurityError, "link"),
        ({"Path": "a", "Size": "1", "Reparse": "x"}, SecurityError, "link"),
        (
            {"Path": "a", "Size": "1", "Attributes": "lrwxrwx"},
            SecurityError,
            "symbolic link",
        ),
        (
            {"Path": "a", "Size": "1", "Encrypted": "+"},
            UnsupportedFormatError,
            "Encrypted",
        ),
        ({"Path": "a", "Size": "abc"}, ConversionFailedError, "invalid member size"),
        ({"Path": "a", "Size": "-5"}, ConversionFailedError, "negative member size"),
        ({"Path": "a"}, ConversionFailedError, "has no size"),
        ({"Path": ".", "Size": "0"}, SecurityError, "empty path"),
        ({"Path": "../a", "Size": "0"}, SecurityError, "traversal"),
    ],
)
def test_list_7z_members_rejects_unsafe_members(
    monkeypatch, block, error_type, message
) -> None:
    with pytest.raises(error_type) as info:
        _list_members(monkeypatch, _listing(block))
    assert message.lower() in info.value.message.lower()


def test_list_7z_members_enforces_limits_and_collisions(monkeypatch) -> None:
    many = _listing({"Path": "a.txt", "Size": "1"}, {"Path": "b.txt", "Size": "1"})
    with pytest.raises(SecurityError) as info:
        _list_members(monkeypatch, many, max_archive_members=1)
    assert "too many members" in info.value.message

    with pytest.raises(SecurityError) as info:
        _list_members(
            monkeypatch,
            _listing({"Path": "a.txt", "Size": "10"}),
            max_archive_member_bytes=5,
        )
    assert "too large" in info.value.message

    total = _listing(
        {"Path": "a.txt", "Size": "8"},
        {"Path": "b.txt", "Size": "8"},
    )
    with pytest.raises(SecurityError) as info:
        _list_members(monkeypatch, total, max_archive_total_bytes=10)
    assert "total size limit" in info.value.message

    ratio = _listing({"Path": "a.bin", "Size": "1000", "Packed Size": "1"})
    with pytest.raises(SecurityError) as info:
        _list_members(monkeypatch, ratio, max_archive_ratio=10.0)
    assert "compression ratio" in info.value.message

    # A large ratio is accepted when the packed size is unknown.
    unknown = _listing({"Path": "a.bin", "Size": "1000", "Packed Size": "?"})
    members, _keys = _list_members(monkeypatch, unknown, max_archive_ratio=10.0)
    assert members[0][0] == "a.bin"

    collision = _listing({"Path": "A.txt", "Size": "1"}, {"Path": "a.txt", "Size": "1"})
    with pytest.raises(SecurityError) as info:
        _list_members(monkeypatch, collision)
    assert "collide" in info.value.message


def test_verify_extracted_7z_accepts_exact_tree_and_ignores_workspace_marker(
    tmp_path: Path,
) -> None:
    dest = tmp_path / "dest"
    (dest / "dir").mkdir(parents=True)
    (dest / "dir" / "a.txt").write_text("abc", encoding="utf-8")
    (dest / ".omnifile-workspace.json").write_text("{}", encoding="utf-8")
    members = [("dir/a.txt", 3, False)]
    _verify_extracted_7z(dest, members, {"dir/a.txt"}, _security())


def test_verify_extracted_7z_detects_size_count_and_mismatch(
    tmp_path: Path,
) -> None:
    dest = tmp_path / "sizes"
    dest.mkdir()
    (dest / "a.txt").write_bytes(b"123456")
    members = [("a.txt", 6, False)]
    with pytest.raises(SecurityError) as info:
        _verify_extracted_7z(
            dest, members, {"a.txt"}, _security(max_archive_member_bytes=3)
        )
    assert "too large" in info.value.message

    with pytest.raises(SecurityError) as info:
        _verify_extracted_7z(
            dest,
            members,
            {"a.txt"},
            _security(max_archive_member_bytes=100, max_archive_total_bytes=3),
        )
    assert "total size limit" in info.value.message

    dest2 = tmp_path / "count"
    dest2.mkdir()
    (dest2 / "a.txt").write_text("a", encoding="utf-8")
    (dest2 / "b.txt").write_text("b", encoding="utf-8")
    with pytest.raises(SecurityError) as info:
        _verify_extracted_7z(
            dest2,
            [("a.txt", 1, False), ("b.txt", 1, False)],
            {"a.txt", "b.txt"},
            _security(max_archive_members=1),
        )
    assert "too many files" in info.value.message

    dest3 = tmp_path / "mismatch"
    dest3.mkdir()
    (dest3 / "extra.txt").write_text("x", encoding="utf-8")
    with pytest.raises(ConversionFailedError) as info:
        _verify_extracted_7z(
            dest3, [("missing.txt", 1, False)], {"missing.txt"}, _security()
        )
    assert "does not match" in info.value.message
    assert info.value.details["extra"] == ["extra.txt"]


@pytest.mark.skipif(os.name == "nt", reason="symlinks and FIFOs are POSIX-only")
def test_verify_extracted_7z_rejects_links_and_special_files(
    tmp_path: Path,
) -> None:
    link_dir = tmp_path / "linkdir"
    link_dir.mkdir()
    (link_dir / "real.txt").write_text("x", encoding="utf-8")
    try:
        (link_dir / "sub").symlink_to(tmp_path, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks are not available on this filesystem")
    with pytest.raises(SecurityError) as info:
        _verify_extracted_7z(
            link_dir, [("real.txt", 1, False)], {"real.txt"}, _security()
        )
    assert "link or junction" in info.value.message

    file_link = tmp_path / "filelink"
    file_link.mkdir()
    target = tmp_path / "target.txt"
    target.write_text("x", encoding="utf-8")
    (file_link / "link.txt").symlink_to(target)
    with pytest.raises(SecurityError) as info:
        _verify_extracted_7z(
            file_link, [("link.txt", 1, False)], {"link.txt"}, _security()
        )
    assert "symbolic link" in info.value.message

    fifo_dir = tmp_path / "fifo"
    fifo_dir.mkdir()
    os.mkfifo(fifo_dir / "pipe")
    with pytest.raises(SecurityError) as info:
        _verify_extracted_7z(fifo_dir, [("pipe", 0, False)], {"pipe"}, _security())
    assert "special file" in info.value.message


def test_copy_limited_writes_and_rolls_back_on_limits(tmp_path: Path) -> None:
    target = tmp_path / "out" / "a.bin"
    total = [0]
    _copy_limited(io.BytesIO(b"12345"), target, limit=5, total=total, max_total=10)
    assert target.read_bytes() == b"12345"
    assert total == [5]

    empty = tmp_path / "out" / "empty.bin"
    _copy_limited(io.BytesIO(b""), empty, limit=5, total=[0], max_total=10)
    assert empty.exists() and empty.read_bytes() == b""

    too_big = tmp_path / "out" / "big.bin"
    with pytest.raises(SecurityError) as info:
        _copy_limited(io.BytesIO(b"123456"), too_big, limit=3, total=[0], max_total=10)
    assert "size limit" in info.value.message
    assert not too_big.exists()

    too_much = tmp_path / "out" / "total.bin"
    with pytest.raises(SecurityError) as info:
        _copy_limited(io.BytesIO(b"1234"), too_much, limit=10, total=[8], max_total=10)
    assert "total size limit" in info.value.message
    assert not too_much.exists()


def test_archive_adapter_7z_and_pack_error_paths(tmp_path: Path, monkeypatch) -> None:
    settings = Settings(
        tools={"seven_zip": str(tmp_path / "missing-7z")},
        resources={"timeout_seconds": 5.0},
    )
    adapter = ArchiveAdapter(settings)
    ctx = AdapterContext(
        job_id="job",
        workspace=tmp_path / "ws",
        settings=settings,
        logger=logging.getLogger("test"),
    )
    ctx.workspace.mkdir()

    with pytest.raises(ConversionFailedError) as info:
        adapter._extract_7z(tmp_path / "in.7z", tmp_path / "extract", ctx)
    assert "7z is not available for 7z archive input" in info.value.message

    with pytest.raises(ConversionFailedError) as info:
        adapter._extract_7z(tmp_path / "in.7z", tmp_path / "extract", ctx)
    assert info.value.details["tool"] == "7z"

    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(ConversionFailedError) as info:
        adapter._pack(empty, FormatId.ZIP, tmp_path / "out.zip")
    assert "no files to pack" in info.value.message

    with pytest.raises(ConversionFailedError) as info:
        adapter._pack(empty, FormatId.TAR, tmp_path / "out.tar")
    assert "no files to pack" in info.value.message


def test_archive_adapter_convert_7z_output_without_tool(
    tmp_path: Path, monkeypatch
) -> None:
    from omnifile.models import RouteStep

    source = make_zip(tmp_path / "in.zip", {"a.txt": "alpha"})
    settings = Settings(
        tools={"seven_zip": str(tmp_path / "missing-7z")},
        resources={"timeout_seconds": 5.0},
    )
    adapter = ArchiveAdapter(settings)
    step = RouteStep(
        adapter_id="archive",
        capability_id="archive:zip:7z:archive_operation",
        source_format=FormatId.ZIP,
        target_format=FormatId.SEVEN_ZIP,
        operation_kind=OperationKind.ARCHIVE_OPERATION,
        lossiness=Lossiness.LOSSLESS,
        metadata_preservation=MetadataPreservation.PARTIAL,
    )
    ctx = AdapterContext(
        job_id="job",
        workspace=tmp_path / "ws",
        settings=settings,
        logger=logging.getLogger("test"),
    )
    ctx.workspace.mkdir()
    with pytest.raises(ConversionFailedError) as info:
        adapter.convert(request(source, "7z"), step, ctx)
    assert "7z is not available for 7z archive output" in info.value.message


def test_archive_adapter_validate_7z_missing_and_corrupt_outputs(
    tmp_path: Path,
) -> None:
    settings = Settings(
        tools={"seven_zip": str(tmp_path / "missing-7z")},
        resources={"timeout_seconds": 5.0},
    )
    adapter = ArchiveAdapter(settings)
    target_7z = write(tmp_path / "out.7z", b"7z\xbc\xaf\x27\x1c" + b"\x00" * 32)
    evidence = adapter.validate(target_7z, FormatId.SEVEN_ZIP, request(target_7z, "7z"))
    assert evidence.passed is False
    assert "7z is not installed" in evidence.details["error"]

    bad_zip = write(tmp_path / "bad.zip", b"PK\x03\x04broken")
    evidence = adapter.validate(bad_zip, FormatId.ZIP, request(bad_zip, "zip"))
    assert evidence.passed is False

    bad_tar = write(tmp_path / "bad.tar", b"not a tar archive")
    evidence = adapter.validate(bad_tar, FormatId.TAR, request(bad_tar, "tar"))
    assert evidence.passed is False

    good_tar = tmp_path / "good.tar"
    inner = write(tmp_path / "inner.txt", "data")
    with tarfile.open(good_tar, "w") as archive:
        archive.add(inner, arcname="inner.txt")
    evidence = adapter.validate(good_tar, FormatId.TAR, request(good_tar, "tar"))
    assert evidence.passed is True
    assert evidence.details["members"] == 1

    missing = adapter.validate(
        tmp_path / "absent.zip", FormatId.ZIP, request(tmp_path / "absent.zip", "zip")
    )
    assert missing.passed is False


def test_extract_tar_skips_special_members_and_enforces_size(
    tmp_path: Path,
) -> None:
    settings = Settings(security={"max_archive_member_bytes": 5})
    adapter = ArchiveAdapter(settings)
    source = tmp_path / "special.tar"
    with tarfile.open(source, "w") as archive:
        info = tarfile.TarInfo("link.txt")
        info.type = tarfile.SYMTYPE
        info.linkname = "target.txt"
        archive.addfile(info)
        data = b"ok"
        file_info = tarfile.TarInfo("real.txt")
        file_info.size = len(data)
        archive.addfile(file_info, io.BytesIO(data))
        dir_info = tarfile.TarInfo("folder/")
        dir_info.type = tarfile.DIRTYPE
        archive.addfile(dir_info)
    dest = tmp_path / "dest"
    dest.mkdir()
    warnings = adapter._extract_tar(source, dest)
    assert any(w.code == "SPECIAL_MEMBER_SKIPPED" for w in warnings)
    assert (dest / "real.txt").read_bytes() == b"ok"
    assert (dest / "folder").is_dir()

    big = tmp_path / "big.tar"
    with tarfile.open(big, "w") as archive:
        payload = b"123456"
        info = tarfile.TarInfo("big.txt")
        info.size = len(payload)
        archive.addfile(info, io.BytesIO(payload))
    with pytest.raises(SecurityError) as exc:
        adapter._extract_tar(big, tmp_path / "dest2")
    assert "too large" in exc.value.message

    corrupt = write(tmp_path / "corrupt.tar", b"not a tar")
    with pytest.raises(ConversionFailedError) as exc:
        adapter._extract_tar(corrupt, tmp_path / "dest3")
    assert "Cannot open TAR archive" in exc.value.message


def test_extract_zip_creates_directory_entries(tmp_path: Path) -> None:
    settings = Settings()
    adapter = ArchiveAdapter(settings)
    source = tmp_path / "dirs.zip"
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("folder/", "")
        archive.writestr("folder/a.txt", "alpha")
    dest = tmp_path / "dest"
    dest.mkdir()
    warnings = adapter._extract_zip(source, dest)
    assert warnings == []
    assert (dest / "folder" / "a.txt").read_text(encoding="utf-8") == "alpha"


# ---------------------------------------------------------------- textdata


def test_decode_text_bom_encodings_and_errors() -> None:
    assert decode_text(b"\xef\xbb\xbfhello", None) == ("hello", "utf-8-sig")
    text, encoding = decode_text("سلام".encode("utf-16"), None)
    assert text == "سلام" and encoding == "utf-16"
    assert decode_text(b"plain", "utf-8") == ("plain", "utf-8")

    with pytest.raises(InvalidInputError):
        decode_text(b"\xff\xff\xff", None)
    with pytest.raises(InvalidInputError) as info:
        decode_text(b"ok", "no-such-codec")
    assert info.value.details["encoding"] == "no-such-codec"


def test_encode_text_newlines_and_errors() -> None:
    assert encode_text("a\r\nb\r", "utf-8", "lf") == b"a\nb\n"
    assert encode_text("a\nb", "utf-8", "crlf") == b"a\r\nb"
    native_newline = b"\r\n" if sys.platform == "win32" else b"\n"
    assert encode_text("a\nb", "utf-8", "native") == b"a" + native_newline + b"b"
    with pytest.raises(ConversionFailedError) as info:
        encode_text("a", "utf-8", "weird")
    assert "Invalid newline option" in info.value.message
    with pytest.raises(ConversionFailedError):
        encode_text("a", "no-such-codec", "lf")


def test_rows_and_json_conversion_errors_and_variants() -> None:
    with pytest.raises(InvalidInputError):
        _rows_to_json([])
    records, warnings = _rows_to_json([["name", "name", ""], ["Ali", "Sara", "x"]])
    assert records == [{"name": "Ali", "name_1": "Sara", "column_3": "x"}]
    assert warnings and "name_1" in warnings[0]

    with pytest.raises(InvalidInputError):
        _json_to_rows([])
    with pytest.raises(InvalidInputError):
        _json_to_rows([1, 2])
    with pytest.raises(InvalidInputError):
        _json_to_rows([{}])
    with pytest.raises(InvalidInputError):
        _json_to_rows({"a": 1})

    rows, warnings = _json_to_rows(
        [{"a": True, "b": None, "c": [1, 2], "d": {"x": 1}, "e": False}]
    )
    assert warnings == ["NESTED_VALUES_STRINGIFIED"]
    assert rows == [
        ["a", "b", "c", "d", "e"],
        ["true", "", "[1, 2]", '{"x": 1}', "false"],
    ]

    rows, warnings = _json_to_rows([[1], [2, 3]])
    assert warnings == []
    assert rows == [["1", ""], ["2", "3"]]


def test_textdata_empty_and_invalid_inputs_via_manager(manager, tmp_path: Path) -> None:
    empty_csv = write(tmp_path / "empty.csv", "\n\n")
    out = tmp_path / "out.tsv"
    result = manager.run_file(request(empty_csv, "tsv", out))
    assert result.status == JobStatus.FAILED
    assert result.errors[0].code in ("INVALID_INPUT", "CONVERSION_FAILED")
    assert not out.exists()

    not_array = write(tmp_path / "object.json", '{"a": 1}')
    result = manager.run_file(request(not_array, "csv", tmp_path / "out.csv"))
    assert result.status == JobStatus.FAILED
    assert not (tmp_path / "out.csv").exists()

    mixed = write(tmp_path / "mixed.json", '[{"a": 1}, [2]]')
    result = manager.run_file(request(mixed, "csv", tmp_path / "mixed.csv"))
    assert result.status == JobStatus.FAILED
    assert not (tmp_path / "mixed.csv").exists()

    duplicate = write(tmp_path / "dup.csv", "name,name,\nAli,Sara,x\n")
    out = tmp_path / "dup.json"
    result = manager.run_file(request(duplicate, "json", out))
    assert result.status == JobStatus.SUCCEEDED
    assert any(w.code == "HEADER_RENAMED" for w in result.warnings)
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data[0]["name"] == "Ali" and data[0]["name_1"] == "Sara"


def test_textdata_validate_contract(tmp_path: Path) -> None:
    from omnifile.adapters.textdata import TextDataAdapter

    adapter = TextDataAdapter(Settings())
    record = tmp_path / "record.json"
    record.write_text('{"not": "array"}', encoding="utf-8")
    evidence = adapter.validate(record, FormatId.JSON, request(record, "json"))
    assert evidence.passed is False
    assert evidence.details["error"] == "JSON output is not an array"

    array = tmp_path / "array.json"
    array.write_text('[{"a": 1}]', encoding="utf-8")
    evidence = adapter.validate(array, FormatId.JSON, request(array, "json"))
    assert evidence.passed is True and evidence.details["records"] == 1

    text = write(tmp_path / "out.txt", "one\ntwo\n")
    evidence = adapter.validate(text, FormatId.TXT, request(text, "txt"))
    assert evidence.passed is True and evidence.details["lines"] == 3

    csv_file = write(tmp_path / "out.csv", "a,b\n1,2\n")
    evidence = adapter.validate(csv_file, FormatId.CSV, request(csv_file, "csv"))
    assert evidence.passed is True and evidence.details["rows"] == 2

    missing = adapter.validate(
        tmp_path / "absent.txt", FormatId.TXT, request(tmp_path / "absent.txt", "txt")
    )
    assert missing.passed is False


# ---------------------------------------------------------------- base helpers


def test_resolve_executable_configured_and_path(tmp_path: Path, monkeypatch) -> None:
    assert resolve_executable("no-such-tool-xyz", ("no-such-tool-xyz",)) is None
    script = tmp_path / "tool"
    script.write_text("#!/bin/sh\n", encoding="utf-8")
    assert resolve_executable(str(script), ()) == script
    assert resolve_executable(str(tmp_path / "missing"), ("no-such-tool-xyz",)) is None
    assert resolve_executable(None, ("no-such-tool-xyz",)) is None

    from tests.fake_tools import python_tool

    if os.name == "nt":
        python_tool(tmp_path, "probe-tool", "print('ok')\n")
        monkeypatch.setenv("PATH", str(tmp_path))
    else:
        launcher = tmp_path / "probe-tool"
        launcher.write_text("#!/bin/sh\n", encoding="utf-8")
        launcher.chmod(0o755)
        monkeypatch.setenv("PATH", str(tmp_path))
    found = resolve_executable(None, ("probe-tool",))
    assert found is not None


def test_taskkill_command_uses_trusted_system_path(tmp_path: Path) -> None:
    assert _taskkill_command(7, system_root=str(tmp_path))[0] == "taskkill"
    system32 = tmp_path / "System32"
    system32.mkdir()
    tool = system32 / "taskkill.exe"
    tool.write_bytes(b"MZ")
    command = _taskkill_command(7, system_root=str(tmp_path))
    assert command == [str(tool), "/PID", "7", "/T", "/F"]
    assert _windows_creationflags() != 0


def test_read_bounded_truncates_and_ignores_stream_errors() -> None:
    holder: list[bytes] = []
    _read_bounded(io.BytesIO(b"abcdef"), holder, 4)
    assert holder[0] == b"abcd...[truncated]"

    class Broken:
        def read(self, _size: int) -> bytes:
            raise OSError("closed")

    holder = []
    _read_bounded(Broken(), holder, 4)
    assert holder[0] == b""


def test_adapter_estimate_release_and_basic_validation(tmp_path: Path) -> None:
    from omnifile.adapters.textdata import TextDataAdapter

    adapter = TextDataAdapter(Settings())
    assert adapter.estimate(request(tmp_path / "a.txt", "txt")) == {
        "seconds": None,
        "memory_mb": None,
    }
    assert adapter.release() is None


def test_basic_validation_missing_and_empty(tmp_path: Path) -> None:
    from omnifile.models import ValidationLevel

    missing = Adapter._basic_validation(
        tmp_path / "missing.txt", level=ValidationLevel.REOPEN, validator="test"
    )
    assert missing.passed is False
    assert missing.details["error"] == "file does not exist"

    empty = write(tmp_path / "empty.txt", b"")
    evidence = Adapter._basic_validation(
        empty, level=ValidationLevel.REOPEN, validator="test"
    )
    assert evidence.passed is False
    assert evidence.details["error"] == "file is empty"


def test_require_tool_and_fail_helpers() -> None:
    from omnifile.adapters.textdata import TextDataAdapter

    adapter = TextDataAdapter(Settings())
    with pytest.raises(ToolMissingError) as info:
        adapter._require_tool(None, "7z")
    assert "7z" in info.value.message

    original = OmniFileError("original")
    assert Adapter._fail("context", original) is original
    failed = Adapter._fail("context", ValueError("boom"))
    assert isinstance(failed, ToolFailedError)
    assert "boom" in failed.message


def test_capability_and_probe_helpers() -> None:
    capability = build_capability(
        adapter_id="textdata",
        engine="stdlib",
        engine_version="3.12",
        source=FormatId.TXT,
        target=FormatId.TXT,
        operation_kind=OperationKind.BINARY_CONVERSION,
        lossiness=Lossiness.LOSSLESS,
        metadata_preservation=MetadataPreservation.PARTIAL,
        verified=True,
        priority=1,
    )
    assert capability.capability_id == "textdata:txt:txt:binary_conversion"
    probe = make_probe("textdata", available=True, version="3.12", details=None)
    assert probe.details == {}
    assert format_family(FormatId.TXT) == FormatFamily.DATA


def test_image_parse_background_and_invalid_options(manager, tmp_path: Path) -> None:
    from omnifile.adapters.image import _parse_background

    assert _parse_background("#fff") == (255, 255, 255)
    assert _parse_background("102030") == (16, 32, 48)
    for bad in ("nope", "#1234", "#GGGGGG"):
        with pytest.raises(ConversionFailedError):
            _parse_background(bad)

    source = make_png(tmp_path / "a.png")
    result = manager.run_file(
        request(
            source,
            "jpg",
            tmp_path / "a.jpg",
            options={"background": "nope"},
            allow_lossy=True,
        )
    )
    assert result.status == JobStatus.FAILED
    assert result.errors[0].code == "CONVERSION_FAILED"
    result = manager.run_file(
        request(
            source,
            "jpg",
            tmp_path / "b.jpg",
            options={"quality": 101},
            allow_lossy=True,
        )
    )
    assert result.status == JobStatus.FAILED
    assert result.errors[0].code == "CONVERSION_FAILED"


# ---------------------------------------------------------------- store


def test_posix_process_info_fallbacks_and_stat_parsing(
    tmp_path: Path, monkeypatch
) -> None:
    from omnifile import store as store_module

    def fail_read(self, *args, **kwargs):
        raise OSError("no procfs")

    monkeypatch.setattr(store_module.Path, "read_text", fail_read)

    def raise_lookup(pid, sig):
        raise ProcessLookupError

    monkeypatch.setattr(store_module.os, "kill", raise_lookup)
    assert store_module._posix_process_info(123) == (False, None)

    def raise_permission(pid, sig):
        raise PermissionError

    monkeypatch.setattr(store_module.os, "kill", raise_permission)
    assert store_module._posix_process_info(123) == (True, None)

    def raise_other(pid, sig):
        raise OSError("denied")

    monkeypatch.setattr(store_module.os, "kill", raise_other)
    assert store_module._posix_process_info(123) == (False, None)

    monkeypatch.setattr(store_module.os, "kill", lambda pid, sig: None)
    assert store_module._posix_process_info(123) == (True, None)

    def zombie_read(self, *args, **kwargs):
        return "123 (python) Z 1 2 3"

    monkeypatch.setattr(store_module.Path, "read_text", zombie_read)
    assert store_module._posix_process_info(123) == (False, None)

    def malformed_read(self, *args, **kwargs):
        return "no closing parenthesis"

    monkeypatch.setattr(store_module.Path, "read_text", malformed_read)
    assert store_module._posix_process_info(123) == (True, None)

    def token_read(self, *args, **kwargs):
        fields = ["R", *["0"] * 18, "98765"]
        return "123 (python) " + " ".join(fields)

    monkeypatch.setattr(store_module.Path, "read_text", token_read)
    assert store_module._posix_process_info(123) == (True, "98765")

    assert store_module.process_info(0) == (False, None)


def test_store_update_noops_unknown_fields(tmp_path: Path) -> None:
    from tests.test_store import _store

    store = _store(tmp_path)
    try:
        store.create_job(
            job_id="job2",
            kind="single",
            target=FormatId.PNG,
            request_json="{}",
            allow_lossy=False,
            overwrite=OverwritePolicy.ERROR,
            output_dir=None,
            config_hash=None,
        )
        store.add_item("job2", 0, "/in/a.txt")
        store.update_job("job2", unknown="ignored")
        store.update_item("job2", 0, unknown="ignored")
        job = store.get_job("job2")
        assert job is not None and job.status == JobStatus.QUEUED
    finally:
        store.close()
