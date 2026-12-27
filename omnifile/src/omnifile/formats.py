"""Canonical format registry for OmniFile Engine.

One place defines every format id, its extensions, MIME types and family.
The detector, CLI and adapters read this table. No other module hardcodes
format lists.
"""

from __future__ import annotations

from dataclasses import dataclass

from omnifile.models import FormatFamily, FormatId


@dataclass(frozen=True)
class FormatSpec:
    id: FormatId
    family: FormatFamily
    extensions: tuple[str, ...]
    mimes: tuple[str, ...] = ()
    description: str = ""


FORMAT_SPECS: dict[FormatId, FormatSpec] = {
    # Documents
    FormatId.PDF: FormatSpec(
        FormatId.PDF,
        FormatFamily.DOCUMENT,
        ("pdf",),
        ("application/pdf",),
        "Portable Document Format",
    ),
    FormatId.DOCX: FormatSpec(
        FormatId.DOCX,
        FormatFamily.DOCUMENT,
        ("docx", "docm", "dotx"),
        ("application/vnd.openxmlformats-officedocument.wordprocessingml.document",),
        "Word document (Office Open XML)",
    ),
    FormatId.DOC: FormatSpec(
        FormatId.DOC,
        FormatFamily.DOCUMENT,
        ("doc", "dot"),
        ("application/msword",),
        "Legacy Word document",
    ),
    FormatId.RTF: FormatSpec(
        FormatId.RTF,
        FormatFamily.DOCUMENT,
        ("rtf",),
        ("application/rtf", "text/rtf"),
        "Rich Text Format",
    ),
    FormatId.ODT: FormatSpec(
        FormatId.ODT,
        FormatFamily.DOCUMENT,
        ("odt",),
        ("application/vnd.oasis.opendocument.text",),
        "OpenDocument text",
    ),
    FormatId.PPTX: FormatSpec(
        FormatId.PPTX,
        FormatFamily.DOCUMENT,
        ("pptx", "pptm", "potx", "ppsx"),
        ("application/vnd.openxmlformats-officedocument.presentationml.presentation",),
        "PowerPoint presentation (Office Open XML)",
    ),
    FormatId.PPT: FormatSpec(
        FormatId.PPT,
        FormatFamily.DOCUMENT,
        ("ppt",),
        ("application/vnd.ms-powerpoint",),
        "Legacy PowerPoint presentation",
    ),
    FormatId.ODP: FormatSpec(
        FormatId.ODP,
        FormatFamily.DOCUMENT,
        ("odp",),
        ("application/vnd.oasis.opendocument.presentation",),
        "OpenDocument presentation",
    ),
    FormatId.XLSX: FormatSpec(
        FormatId.XLSX,
        FormatFamily.DOCUMENT,
        ("xlsx", "xlsm"),
        ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",),
        "Excel workbook (Office Open XML)",
    ),
    FormatId.XLS: FormatSpec(
        FormatId.XLS,
        FormatFamily.DOCUMENT,
        ("xls",),
        ("application/vnd.ms-excel",),
        "Legacy Excel workbook",
    ),
    FormatId.ODS: FormatSpec(
        FormatId.ODS,
        FormatFamily.DOCUMENT,
        ("ods",),
        ("application/vnd.oasis.opendocument.spreadsheet",),
        "OpenDocument spreadsheet",
    ),
    FormatId.HTML: FormatSpec(
        FormatId.HTML,
        FormatFamily.DOCUMENT,
        ("html", "htm", "xhtml"),
        ("text/html", "application/xhtml+xml"),
        "HTML document",
    ),
    FormatId.MHTML: FormatSpec(
        FormatId.MHTML,
        FormatFamily.DOCUMENT,
        ("mhtml", "mht"),
        ("multipart/related",),
        "MIME HTML archive",
    ),
    FormatId.MD: FormatSpec(
        FormatId.MD,
        FormatFamily.DOCUMENT,
        ("md", "markdown"),
        ("text/markdown",),
        "Markdown document",
    ),
    FormatId.TXT: FormatSpec(
        FormatId.TXT,
        FormatFamily.DATA,
        ("txt", "text", "log"),
        ("text/plain",),
        "Plain text",
    ),
    FormatId.CSV: FormatSpec(
        FormatId.CSV,
        FormatFamily.DATA,
        ("csv",),
        ("text/csv",),
        "Comma separated values",
    ),
    FormatId.TSV: FormatSpec(
        FormatId.TSV,
        FormatFamily.DATA,
        ("tsv", "tab"),
        ("text/tab-separated-values",),
        "Tab separated values",
    ),
    FormatId.XML: FormatSpec(
        FormatId.XML,
        FormatFamily.DATA,
        ("xml",),
        ("application/xml", "text/xml"),
        "XML document",
    ),
    FormatId.JSON: FormatSpec(
        FormatId.JSON,
        FormatFamily.DATA,
        ("json",),
        ("application/json",),
        "JSON data or Docling JSON",
    ),
    FormatId.EPUB: FormatSpec(
        FormatId.EPUB,
        FormatFamily.EBOOK,
        ("epub",),
        ("application/epub+zip",),
        "EPUB book",
    ),
    FormatId.MOBI: FormatSpec(
        FormatId.MOBI,
        FormatFamily.EBOOK,
        ("mobi", "prc"),
        ("application/x-mobipocket-ebook",),
        "Mobipocket book",
    ),
    FormatId.AZW3: FormatSpec(
        FormatId.AZW3,
        FormatFamily.EBOOK,
        ("azw3", "azw"),
        ("application/vnd.amazon.ebook",),
        "Kindle book (AZW3)",
    ),
    FormatId.EML: FormatSpec(
        FormatId.EML,
        FormatFamily.DOCUMENT,
        ("eml",),
        ("message/rfc822",),
        "Email message",
    ),
    FormatId.MSG: FormatSpec(
        FormatId.MSG,
        FormatFamily.DOCUMENT,
        ("msg",),
        ("application/vnd.ms-outlook",),
        "Outlook message",
    ),
    # Images
    FormatId.PNG: FormatSpec(
        FormatId.PNG, FormatFamily.IMAGE, ("png",), ("image/png",)
    ),
    FormatId.JPG: FormatSpec(
        FormatId.JPG,
        FormatFamily.IMAGE,
        ("jpg", "jpeg", "jpe"),
        ("image/jpeg",),
    ),
    FormatId.TIFF: FormatSpec(
        FormatId.TIFF, FormatFamily.IMAGE, ("tif", "tiff"), ("image/tiff",)
    ),
    FormatId.BMP: FormatSpec(
        FormatId.BMP, FormatFamily.IMAGE, ("bmp",), ("image/bmp",)
    ),
    FormatId.GIF: FormatSpec(
        FormatId.GIF, FormatFamily.IMAGE, ("gif",), ("image/gif",)
    ),
    FormatId.WEBP: FormatSpec(
        FormatId.WEBP, FormatFamily.IMAGE, ("webp",), ("image/webp",)
    ),
    FormatId.HEIC: FormatSpec(
        FormatId.HEIC,
        FormatFamily.IMAGE,
        ("heic", "heif"),
        ("image/heic", "image/heif"),
    ),
    FormatId.AVIF: FormatSpec(
        FormatId.AVIF, FormatFamily.IMAGE, ("avif",), ("image/avif",)
    ),
    # Audio
    FormatId.WAV: FormatSpec(
        FormatId.WAV, FormatFamily.AUDIO, ("wav",), ("audio/wav",)
    ),
    FormatId.MP3: FormatSpec(
        FormatId.MP3, FormatFamily.AUDIO, ("mp3",), ("audio/mpeg",)
    ),
    FormatId.FLAC: FormatSpec(
        FormatId.FLAC,
        FormatFamily.AUDIO,
        ("flac",),
        ("audio/flac",),
    ),
    FormatId.AAC: FormatSpec(
        FormatId.AAC, FormatFamily.AUDIO, ("aac",), ("audio/aac",)
    ),
    FormatId.M4A: FormatSpec(
        FormatId.M4A, FormatFamily.AUDIO, ("m4a",), ("audio/mp4",)
    ),
    FormatId.OGG: FormatSpec(
        FormatId.OGG,
        FormatFamily.AUDIO,
        ("ogg",),
        ("audio/ogg",),
    ),
    FormatId.OPUS: FormatSpec(
        FormatId.OPUS, FormatFamily.AUDIO, ("opus",), ("audio/opus",)
    ),
    # Video
    FormatId.MP4: FormatSpec(
        FormatId.MP4, FormatFamily.VIDEO, ("mp4", "m4v"), ("video/mp4",)
    ),
    FormatId.MKV: FormatSpec(
        FormatId.MKV, FormatFamily.VIDEO, ("mkv",), ("video/x-matroska",)
    ),
    FormatId.MOV: FormatSpec(
        FormatId.MOV, FormatFamily.VIDEO, ("mov",), ("video/quicktime",)
    ),
    FormatId.AVI: FormatSpec(
        FormatId.AVI, FormatFamily.VIDEO, ("avi",), ("video/x-msvideo",)
    ),
    FormatId.WEBM: FormatSpec(
        FormatId.WEBM,
        FormatFamily.VIDEO,
        ("webm",),
        ("video/webm",),
    ),
    # Subtitles
    FormatId.SRT: FormatSpec(
        FormatId.SRT,
        FormatFamily.SUBTITLE,
        ("srt",),
        ("application/x-subrip",),
    ),
    FormatId.ASS: FormatSpec(
        FormatId.ASS,
        FormatFamily.SUBTITLE,
        ("ass",),
        ("text/x-ssa",),
    ),
    FormatId.SSA: FormatSpec(
        FormatId.SSA, FormatFamily.SUBTITLE, ("ssa",), ("text/x-ssa",)
    ),
    FormatId.VTT: FormatSpec(
        FormatId.VTT, FormatFamily.SUBTITLE, ("vtt",), ("text/vtt",)
    ),
    # Docling content export formats
    FormatId.DOCTAGS: FormatSpec(
        FormatId.DOCTAGS,
        FormatFamily.DOCUMENT,
        ("doctags",),
        ("text/plain",),
        "Docling DocTags markup",
    ),
    FormatId.DOCLANG: FormatSpec(
        FormatId.DOCLANG,
        FormatFamily.DOCUMENT,
        ("doclang",),
        ("application/xml",),
        "DocLang XML",
    ),
    # Archives
    FormatId.ZIP: FormatSpec(
        FormatId.ZIP,
        FormatFamily.ARCHIVE,
        ("zip",),
        ("application/zip",),
    ),
    FormatId.TAR: FormatSpec(
        FormatId.TAR,
        FormatFamily.ARCHIVE,
        ("tar",),
        ("application/x-tar",),
    ),
    FormatId.TAR_GZ: FormatSpec(
        FormatId.TAR_GZ,
        FormatFamily.ARCHIVE,
        ("tar.gz", "tgz"),
        ("application/gzip",),
    ),
    FormatId.TAR_BZ2: FormatSpec(
        FormatId.TAR_BZ2,
        FormatFamily.ARCHIVE,
        ("tar.bz2", "tbz2"),
        ("application/x-bzip2",),
    ),
    FormatId.TAR_XZ: FormatSpec(
        FormatId.TAR_XZ,
        FormatFamily.ARCHIVE,
        ("tar.xz", "txz"),
        ("application/x-xz",),
    ),
    FormatId.SEVEN_ZIP: FormatSpec(
        FormatId.SEVEN_ZIP,
        FormatFamily.ARCHIVE,
        ("7z",),
        ("application/x-7z-compressed",),
    ),
}

EXTENSION_TO_FORMAT: dict[str, FormatId] = {}
for _spec in FORMAT_SPECS.values():
    for _ext in _spec.extensions:
        EXTENSION_TO_FORMAT[_ext] = _spec.id


def get_spec(fmt: FormatId | str) -> FormatSpec:
    """Return the format spec for a format id. Raise KeyError for an unknown id."""
    return FORMAT_SPECS[FormatId(fmt)]


def extension_for(fmt: FormatId | str) -> str:
    """Return the primary extension (without dot) for a format id."""
    return get_spec(fmt).extensions[0]


def format_from_extension(ext: str) -> FormatId | None:
    """Map a file extension (with or without dot) to a format id."""
    return EXTENSION_TO_FORMAT.get(ext.lower().lstrip("."))


def format_from_name(name: str) -> FormatId | None:
    """Map a filename to a format id by its compound or simple extension."""
    lower = name.lower()
    for spec in FORMAT_SPECS.values():
        for ext in sorted(spec.extensions, key=len, reverse=True):
            if lower.endswith(f".{ext}"):
                return spec.id
    return None
