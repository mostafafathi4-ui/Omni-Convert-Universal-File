"""Independent output verification: magic bytes and reopen checks per family."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from omnifile.detection import detect_format
from omnifile.formats import get_spec
from omnifile.models import FormatFamily, FormatId, ValidationLevel

_DOCX_REQUIRED = ("[Content_Types].xml", "word/document.xml")
_XLSX_REQUIRED = ("[Content_Types].xml", "xl/workbook.xml")
_PPTX_REQUIRED = ("[Content_Types].xml", "ppt/presentation.xml")
_ODF_MIMES = {
    FormatId.ODT: "application/vnd.oasis.opendocument.text",
    FormatId.ODS: "application/vnd.oasis.opendocument.spreadsheet",
    FormatId.ODP: "application/vnd.oasis.opendocument.presentation",
}


@dataclass
class VerifyResult:
    path: str
    exists: bool
    format: FormatId | None
    family: FormatFamily | None
    size: int = 0
    sha256: str | None = None
    level: ValidationLevel = ValidationLevel.NONE
    passed: bool = False
    error: str | None = None
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "exists": self.exists,
            "format": self.format.value if self.format else None,
            "family": self.family.value if self.family else None,
            "size": self.size,
            "sha256": self.sha256,
            "level": self.level.value,
            "passed": self.passed,
            "error": self.error,
            "details": self.details,
        }


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _zip_mime(path: Path) -> str | None:
    try:
        with zipfile.ZipFile(path) as archive:
            if "mimetype" in archive.namelist():
                return archive.read("mimetype").decode("ascii", "replace").strip()
    except (zipfile.BadZipFile, OSError):
        return None
    return None


def verify_file(path: str | Path) -> VerifyResult:
    p = Path(path)
    if not p.is_file():
        return VerifyResult(
            path=str(p),
            exists=False,
            format=None,
            family=None,
            error="file does not exist",
        )
    size = p.stat().st_size
    result = VerifyResult(
        path=str(p),
        exists=True,
        format=None,
        family=None,
        size=size,
        sha256=sha256_file(p),
    )
    if size == 0:
        result.error = "file is empty"
        return result
    detection = detect_format(p)
    fmt = detection.format
    result.format = fmt
    result.details["detection"] = detection.evidence
    if fmt is None:
        result.error = "format not detected"
        return result
    family = get_spec(fmt).family
    result.family = family
    seven_tool = None
    try:
        if family == FormatFamily.IMAGE:
            from PIL import Image

            pil_error: Exception | None = None
            try:
                import importlib.util

                if importlib.util.find_spec("pillow_heif") is not None:
                    from omnifile.adapters.image import _register_heif

                    _register_heif()
                with Image.open(p) as im:
                    im.verify()
                with Image.open(p) as im:
                    im.load()
                    result.details.update(
                        {
                            "format": im.format,
                            "size": list(im.size),
                            "mode": im.mode,
                            "frames": int(getattr(im, "n_frames", 1)),
                        }
                    )
                result.level = ValidationLevel.REOPEN
                result.passed = True
            except Exception as exc:
                pil_error = exc
            if pil_error is not None:
                if fmt not in (FormatId.HEIC, FormatId.AVIF):
                    raise pil_error
                # HEIC/AVIF need a codec. Use ImageMagick when available,
                # otherwise report an explicit MAGIC level check.
                from omnifile.adapters.base import resolve_executable, run_tool

                magick = resolve_executable(None, ("magick", "magick.exe"))
                if magick is not None:
                    run = run_tool(
                        [
                            str(magick),
                            "identify",
                            "-regard-warnings",
                            "--",
                            str(p.resolve()),
                        ],
                        timeout=60.0,
                    )
                    lines = [
                        line
                        for line in run.stdout.splitlines()
                        if line.strip() and not line.startswith("#")
                    ]
                    if not lines:
                        raise ValueError("ImageMagick identify returned no image")
                    result.details["imagemagick"] = lines[0][:200]
                    result.level = ValidationLevel.REOPEN
                    result.passed = True
                else:
                    result.level = ValidationLevel.MAGIC
                    result.passed = True
                    result.details["note"] = (
                        f"{fmt.value} magic only (Pillow codec and ImageMagick "
                        f"are not installed): {pil_error}"
                    )
        elif family == FormatFamily.SUBTITLE:
            import pysubs2

            subs = pysubs2.load(str(p), encoding="utf-8-sig")
            result.details["cues"] = len(subs.events)
            result.level = ValidationLevel.REOPEN
            result.passed = True
        elif family == FormatFamily.ARCHIVE:
            if fmt == FormatId.ZIP:
                with zipfile.ZipFile(p) as archive:
                    names = archive.namelist()
                    bad = archive.testzip()
                    result.details["members"] = len(names)
                    if bad is not None:
                        raise ValueError(f"corrupt ZIP member: {bad}")
            elif fmt == FormatId.SEVEN_ZIP:
                with p.open("rb") as handle:
                    head = handle.read(6)
                if not head.startswith(b"7z\xbc\xaf\x27\x1c"):
                    raise ValueError("missing 7z signature")
                from omnifile.adapters.base import resolve_executable, run_tool

                seven_tool = resolve_executable(None, ("7z", "7za", "7zz"))
                if seven_tool is None:
                    result.level = ValidationLevel.MAGIC
                    result.passed = True
                    result.details["note"] = (
                        "7z magic only (7z binary is not installed)"
                    )
                else:
                    run_tool(
                        [
                            str(seven_tool),
                            "t",
                            "-bd",
                            "-mmt=1",
                            "--",
                            str(p.resolve()),
                        ],
                        timeout=120.0,
                    )
                    result.level = ValidationLevel.REOPEN
                    result.passed = True
                    result.details["note"] = "7z test passed"
            else:
                import tarfile

                with tarfile.open(p, mode="r:*") as archive:
                    result.details["members"] = len(archive.getnames())
            if fmt != FormatId.SEVEN_ZIP or seven_tool is not None:
                result.level = ValidationLevel.REOPEN
                result.passed = True
        elif family in (FormatFamily.AUDIO, FormatFamily.VIDEO):
            result.level = ValidationLevel.MAGIC
            result.passed = True
            result.details["note"] = (
                "magic detection only; run ffprobe for stream checks"
            )
        elif fmt == FormatId.PDF:
            with p.open("rb") as handle:
                head = handle.read(5)
            if head != b"%PDF-":
                raise ValueError("missing %PDF- header")
            result.level = ValidationLevel.MAGIC
            result.passed = True
        elif fmt in (FormatId.DOCX, FormatId.XLSX, FormatId.PPTX):
            required = {
                FormatId.DOCX: _DOCX_REQUIRED,
                FormatId.XLSX: _XLSX_REQUIRED,
                FormatId.PPTX: _PPTX_REQUIRED,
            }[fmt]
            with zipfile.ZipFile(p) as archive:
                names = set(archive.namelist())
                missing = [name for name in required if name not in names]
                if missing:
                    raise ValueError(f"missing OOXML members: {missing}")
                bad = archive.testzip()
                if bad is not None:
                    raise ValueError(f"corrupt ZIP member: {bad}")
            result.level = ValidationLevel.REOPEN
            result.passed = True
        elif fmt in _ODF_MIMES or fmt == FormatId.EPUB:
            expected = (
                _ODF_MIMES.get(fmt) if fmt != FormatId.EPUB else "application/epub+zip"
            )
            mime = _zip_mime(p)
            if mime != expected:
                raise ValueError(f"mimetype is {mime!r}, expected {expected!r}")
            result.level = ValidationLevel.REOPEN
            result.passed = True
        elif fmt == FormatId.RTF:
            if not p.open("rb").read(5).startswith(b"{\\rtf"):
                raise ValueError("missing RTF header")
            result.level = ValidationLevel.MAGIC
            result.passed = True
        elif fmt in (FormatId.MOBI, FormatId.AZW3):
            if b"BOOKMOBI" not in p.open("rb").read(128):
                raise ValueError("missing BOOKMOBI marker")
            result.level = ValidationLevel.MAGIC
            result.passed = True
        elif fmt in (
            FormatId.JSON,
            FormatId.CSV,
            FormatId.TSV,
            FormatId.TXT,
            FormatId.MD,
        ):
            text = p.read_bytes().decode("utf-8-sig")
            if fmt == FormatId.JSON:
                parsed = json.loads(text)
                result.details["json_type"] = type(parsed).__name__
            elif fmt in (FormatId.CSV, FormatId.TSV):
                delimiter = "," if fmt == FormatId.CSV else "\t"
                rows = list(
                    csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
                )
                result.details["rows"] = len(rows)
            else:
                result.details["chars"] = len(text)
            result.level = ValidationLevel.REOPEN
            result.passed = True
        elif fmt == FormatId.XML:
            # ElementTree does not resolve external entities or load DTDs.
            ET.fromstring(p.read_bytes())  # noqa: S314
            result.level = ValidationLevel.REOPEN
            result.passed = True
        elif fmt in (
            FormatId.HTML,
            FormatId.MHTML,
            FormatId.EML,
            FormatId.DOCTAGS,
            FormatId.DOCLANG,
        ):
            text = p.read_bytes().decode("utf-8-sig")
            if not text.strip():
                raise ValueError("text output is empty")
            result.details["chars"] = len(text)
            result.level = ValidationLevel.REOPEN
            result.passed = True
        elif fmt == FormatId.VTT:
            text = p.read_bytes().decode("utf-8-sig")
            if not text.lstrip().startswith("WEBVTT"):
                raise ValueError("missing WEBVTT header")
            result.level = ValidationLevel.REOPEN
            result.passed = True
        else:
            result.level = ValidationLevel.EXISTENCE
            result.passed = size > 0
            result.details["note"] = "only existence and detection checked"
    except Exception as exc:
        result.passed = False
        result.error = str(exc)
    return result
