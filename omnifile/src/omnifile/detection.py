"""Content based format detection.

Detection uses file content first (magic bytes, archive structure, text sniff),
and the file extension as secondary evidence. A mismatch between extension and
content produces a warning and the content wins.
"""

from __future__ import annotations

import json
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from omnifile.formats import format_from_name
from omnifile.models import FormatId, WarningInfo

_HEAD_BYTES = 8192
_ZIP_READ_LIMIT = 64 * 1024


@dataclass
class DetectionResult:
    format: FormatId | None
    evidence: list[str] = field(default_factory=list)
    warnings: list[WarningInfo] = field(default_factory=list)
    mime: str | None = None


def _zip_format(path: Path) -> tuple[FormatId | None, str]:
    try:
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            if "mimetype" in names:
                with archive.open("mimetype") as handle:
                    mime = (
                        handle.read(_ZIP_READ_LIMIT).decode("ascii", "replace").strip()
                    )
                mapping = {
                    "application/epub+zip": FormatId.EPUB,
                    "application/vnd.oasis.opendocument.text": FormatId.ODT,
                    "application/vnd.oasis.opendocument.spreadsheet": FormatId.ODS,
                    "application/vnd.oasis.opendocument.presentation": FormatId.ODP,
                }
                if mime in mapping:
                    return mapping[mime], f"zip mimetype={mime}"
            if "[Content_Types].xml" in names:
                if any(n.startswith("word/") for n in names):
                    return FormatId.DOCX, "OOXML word/"
                if any(n.startswith("xl/") for n in names):
                    return FormatId.XLSX, "OOXML xl/"
                if any(n.startswith("ppt/") for n in names):
                    return FormatId.PPTX, "OOXML ppt/"
            return FormatId.ZIP, "zip archive"
    except (zipfile.BadZipFile, OSError, RuntimeError) as exc:
        return None, f"zip container unreadable: {type(exc).__name__}"


def _tar_kind(head: bytes) -> FormatId | None:
    if len(head) > 262 and head[257:262] == b"ustar":
        return FormatId.TAR
    return None


def _is_bmp(head: bytes, size: int) -> bool:
    """Accept only a BMP header, not any text that starts with 'BM'."""
    if len(head) < 18 or not head.startswith(b"BM"):
        return False
    if head[6:10] != b"\x00\x00\x00\x00":
        return False
    pixel_offset = int.from_bytes(head[10:14], "little")
    return 26 <= pixel_offset <= size


def _is_mp3(head: bytes) -> bool:
    """Accept an ID3v2 tag header or an MPEG audio frame sync."""
    if head[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
        return True
    if len(head) < 10 or not head.startswith(b"ID3"):
        return False
    if head[3] not in (2, 3, 4) or head[4] != 0 or head[5] & 0x0F:
        return False
    return all(value < 0x80 for value in head[6:10])


def _is_bzip2(head: bytes) -> bool:
    return len(head) >= 4 and head[:3] == b"BZh" and head[3:4] in b"123456789"


def _sniff_text(head: bytes) -> tuple[FormatId | None, str]:
    if b"\x00" in head and not head.startswith((b"\xff\xfe", b"\xfe\xff")):
        return None, "binary content"
    try:
        if head.startswith((b"\xff\xfe", b"\xfe\xff")):
            text = head.decode("utf-16", "replace")
        else:
            text = head.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = head.decode("latin-1", "replace")
    stripped = text.lstrip()
    lower = stripped[:2048].lower()
    if lower.startswith("webvtt"):
        return FormatId.VTT, "text starts with WEBVTT"
    if re.match(r"^\ufeff?\[script info\]", stripped[:64], re.IGNORECASE):
        return FormatId.ASS, "text has [Script Info]"
    if re.match(r"^\s*\[(script info|events|v4\+? styles)\]", stripped[:64], re.I):
        return FormatId.SSA, "text has SSA section"
    if re.match(r"^\s*\d+\s*\n\s*\d{1,2}:\d{2}:\d{2}[,.]\d{1,3}\s*-->", text):
        return FormatId.SRT, "text matches SRT cue"
    if lower.startswith("<?xml"):
        if "<html" in lower:
            return FormatId.HTML, "xml root with html"
        return FormatId.XML, "text starts with <?xml"
    if lower.startswith(("<!doctype html", "<html")):
        return FormatId.HTML, "html doctype/root"
    if lower.startswith(("from:", "received:", "mime-version:")):
        return FormatId.EML, "email headers"
    if stripped.startswith(("{", "[")):
        try:
            json.loads(text if len(head) < _HEAD_BYTES else stripped)
            return FormatId.JSON, "valid JSON prefix"
        except (json.JSONDecodeError, ValueError):
            # A JSON document may be longer than the head. Try the path later.
            pass
    if stripped.startswith(("# ", "## ", "```", "|", "- ", "* ")) or re.search(
        r"\[[^\]]+\]\([^)]+\)", stripped
    ):
        return FormatId.MD, "markdown markers"
    return None, "plain text"


def detect_format(path: str | Path) -> DetectionResult:
    """Detect the real format of a file using content evidence."""
    p = Path(path)
    result = DetectionResult(format=None)
    ext_format = format_from_name(p.name)
    try:
        size = p.stat().st_size
        with p.open("rb") as handle:
            head = handle.read(_HEAD_BYTES)
    except OSError as exc:
        result.evidence.append(f"cannot read file: {exc}")
        return result
    if size == 0:
        result.evidence.append("empty file")
        return result

    content: FormatId | None = None
    note = ""
    if head.startswith(b"%PDF-"):
        content, note = FormatId.PDF, "magic %PDF-"
    elif head.startswith(b"\x89PNG\r\n\x1a\n"):
        content, note = FormatId.PNG, "magic PNG"
    elif head.startswith(b"\xff\xd8\xff"):
        content, note = FormatId.JPG, "magic JPEG"
    elif head.startswith((b"II*\x00", b"MM\x00*")):
        content, note = FormatId.TIFF, "magic TIFF"
    elif head.startswith((b"GIF87a", b"GIF89a")):
        content, note = FormatId.GIF, "magic GIF"
    elif _is_bmp(head, size):
        content, note = FormatId.BMP, "magic BMP"
    elif head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        content, note = FormatId.WEBP, "magic RIFF/WEBP"
    elif head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        content, note = FormatId.WAV, "magic RIFF/WAVE"
    elif head[:4] == b"RIFF" and head[8:12] == b"AVI ":
        content, note = FormatId.AVI, "magic RIFF/AVI"
    elif head[4:8] == b"ftyp":
        brand = head[8:12]
        if brand in (b"avif", b"avis"):
            content, note = FormatId.AVIF, f"ftyp brand {brand.decode()}"
        elif brand in (b"heic", b"heix", b"hevc", b"mif1", b"msf1"):
            content, note = FormatId.HEIC, f"ftyp brand {brand.decode()}"
        elif brand == b"M4A ":
            content, note = FormatId.M4A, "ftyp brand M4A"
        elif brand == b"qt  ":
            content, note = FormatId.MOV, "ftyp brand qt"
        else:
            content, note = FormatId.MP4, f"ftyp brand {brand.decode(errors='replace')}"
    elif head.startswith(b"\x1aE\xdf\xa3"):
        if b"webm" in head[:64]:
            content, note = FormatId.WEBM, "EBML header with webm"
        else:
            content, note = FormatId.MKV, "EBML/Matroska header"
    elif head.startswith(b"fLaC"):
        content, note = FormatId.FLAC, "magic fLaC"
    elif head.startswith(b"OggS"):
        content, note = FormatId.OGG, "magic OggS"
    elif _is_mp3(head):
        content, note = FormatId.MP3, "magic MP3 frame/ID3"
    elif head.startswith(b"7z\xbc\xaf\x27\x1c"):
        content, note = FormatId.SEVEN_ZIP, "magic 7z"
    elif head.startswith(b"\x1f\x8b"):
        content, note = _tar_kind(head) or FormatId.TAR_GZ, "magic gzip"
    elif _is_bzip2(head):
        content, note = FormatId.TAR_BZ2, "magic bzip2"
    elif head.startswith(b"\xfd7zXZ\x00"):
        content, note = FormatId.TAR_XZ, "magic xz"
    elif head.startswith((b"PK\x03\x04", b"PK\x05\x06")):
        content, note = _zip_format(p)
    elif head.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        content, note = None, "OLE2 compound document"
    elif _tar_kind(head) == FormatId.TAR:
        content, note = FormatId.TAR, "tar ustar header"
    elif head.startswith(b"{\\rtf"):
        content, note = FormatId.RTF, "magic {\\rtf"
    else:
        # No binary magic matched: sniff the content as text.
        has_bom = head.startswith((b"\xff\xfe", b"\xfe\xff"))
        note = "plain text" if (has_bom or b"\x00" not in head) else "binary content"

    if content is None and (
        note in ("plain text", "binary content") or note == "OLE2 compound document"
    ):
        if note == "OLE2 compound document":
            if ext_format in (FormatId.DOC, FormatId.XLS, FormatId.PPT, FormatId.MSG):
                content, note = ext_format, "OLE2 with matching extension"
            else:
                result.evidence.append(note)
        else:
            sniffed, sniff_note = _sniff_text(head)
            if sniffed is not None:
                content, note = sniffed, sniff_note
            elif ext_format in (
                FormatId.TXT,
                FormatId.MD,
                FormatId.CSV,
                FormatId.TSV,
                FormatId.SRT,
                FormatId.ASS,
                FormatId.SSA,
            ):
                content, note = ext_format, f"text with {ext_format.value} extension"
            else:
                result.evidence.append(sniff_note)
    if content is None and ext_format in (
        FormatId.TXT,
        FormatId.XML,
        FormatId.JSON,
        FormatId.SRT,
        FormatId.ASS,
        FormatId.SSA,
        FormatId.EML,
        FormatId.MHTML,
    ):
        content, note = ext_format, f"fallback to extension {ext_format.value}"
    if content is None:
        if ext_format is not None:
            result.evidence.append(
                f"extension suggests {ext_format.value} without content proof"
            )
            result.format = ext_format
            result.evidence.append("format from extension only")
        return result

    # Refine ambiguous text formats with the extension.
    if content == FormatId.TXT and ext_format in (
        FormatId.CSV,
        FormatId.TSV,
        FormatId.SRT,
        FormatId.ASS,
        FormatId.SSA,
        FormatId.MD,
    ):
        content, note = ext_format, f"text extension {ext_format.value}"
    if content == FormatId.JSON and ext_format == FormatId.TXT:
        content = FormatId.JSON
    result.format = content
    result.evidence.append(note)
    if ext_format is not None and ext_format != content:
        compatible = {
            frozenset({FormatId.MD, FormatId.TXT}),
            frozenset({FormatId.JPG, FormatId.JPG}),
            frozenset({FormatId.HEIC, FormatId.HEIC}),
        }
        if frozenset({ext_format, content}) not in compatible:
            result.warnings.append(
                WarningInfo(
                    code="FORMAT_MISMATCH",
                    message=(
                        f"File extension says {ext_format.value} but content is "
                        f"{content.value}."
                    ),
                    details={"extension": ext_format.value, "content": content.value},
                )
            )
            result.evidence.append(
                f"extension mismatch: extension={ext_format.value}, content={content.value}"
            )
    elif ext_format is not None:
        result.evidence.append(f"extension agrees: {ext_format.value}")
    return result
