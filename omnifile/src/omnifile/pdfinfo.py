"""PDF inspection: text layer, scanned pages, text density and bad OCR clues.

This module reads only structure and text. It never removes or bypasses
encryption. An encrypted PDF is reported as ``encrypted`` and is not decoded.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

_MIN_TEXT_CHARS = 20
_OCR_MIN_CHARS = 40
_BAD_TOKEN_RE = re.compile(r"[\ufffd\ue000-\uf8ff]")


@dataclass
class PdfAnalysis:
    kind: str = "unknown"
    encrypted: bool = False
    pages: int = 0
    analyzed_pages: int = 0
    text_chars: int = 0
    text_density: float = 0.0
    text_pages: int = 0
    image_only_pages: int = 0
    empty_pages: int = 0
    image_only_ratio: float = 0.0
    ocr_quality: str = "none"
    bad_ocr_ratio: float = 0.0
    page_text_chars: list[int] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "encrypted": self.encrypted,
            "pages": self.pages,
            "analyzed_pages": self.analyzed_pages,
            "text_chars": self.text_chars,
            "text_density": round(self.text_density, 3),
            "text_pages": self.text_pages,
            "image_only_pages": self.image_only_pages,
            "empty_pages": self.empty_pages,
            "image_only_ratio": round(self.image_only_ratio, 3),
            "ocr_quality": self.ocr_quality,
            "bad_ocr_ratio": round(self.bad_ocr_ratio, 3),
            "page_text_chars": self.page_text_chars,
            "notes": self.notes,
        }


def _looks_like_bad_ocr(text: str) -> tuple[bool, float]:
    """Return (suspicious, score) for a text layer that may be poor OCR."""
    stripped = "".join(text.split())
    if len(stripped) < _OCR_MIN_CHARS:
        return False, 0.0
    alnum = sum(1 for ch in stripped if ch.isalnum())
    tokens = text.split()
    bad_tokens = sum(1 for token in tokens if _BAD_TOKEN_RE.search(token))
    replacement = stripped.count("\ufffd")
    avg_len = sum(len(token) for token in tokens) / max(len(tokens), 1)
    score = 0.0
    if alnum / len(stripped) < 0.65:
        score += 0.5
    if replacement / len(stripped) > 0.02:
        score += 0.5
    if tokens and bad_tokens / len(tokens) > 0.2:
        score += 0.5
    if avg_len > 22:
        score += 0.3
    return score >= 0.5, min(score, 1.0)


def analyze_pdf(path: str | Path, *, max_pages: int | None = None) -> PdfAnalysis:
    """Inspect a PDF file. Never raises for a corrupt or protected file."""
    p = Path(path)
    result = PdfAnalysis()
    try:
        head = p.read_bytes()[: 1024 * 1024]
    except OSError as exc:
        result.notes.append(f"cannot read file: {exc}")
        return result
    if b"/Encrypt" in head:
        result.encrypted = True
        result.kind = "encrypted"
        result.notes.append(
            "PDF is encrypted or has a password; encryption is not bypassed."
        )
    try:
        import pypdfium2 as pdfium
    except Exception as exc:  # pragma: no cover - depends on optional module
        result.notes.append(f"pypdfium2 is not available: {exc}")
        return result

    try:
        document = pdfium.PdfDocument(str(p))
    except Exception as exc:
        text = str(exc).lower()
        if "password" in text or "encrypt" in text:
            result.encrypted = True
            result.kind = "encrypted"
            result.notes.append("PDF needs a password; encryption is not bypassed.")
        else:
            result.notes.append(f"cannot open PDF: {exc}")
        return result

    try:
        total = len(document)
        result.pages = total
        limit = total if max_pages is None else min(total, max(max_pages, 0))
        bad_pages = 0
        for index in range(limit):
            page = document[index]
            try:
                textpage = page.get_textpage()
                try:
                    text = textpage.get_text_range()
                finally:
                    textpage.close()
            finally:
                page.close()
            char_count = len("".join(text.split()))
            result.page_text_chars.append(char_count)
            result.text_chars += char_count
            if char_count >= _MIN_TEXT_CHARS:
                result.text_pages += 1
                suspicious, _ = _looks_like_bad_ocr(text)
                if suspicious:
                    bad_pages += 1
            else:
                result.image_only_pages += 1
        result.analyzed_pages = limit
        if limit > 0:
            result.text_density = result.text_chars / limit
            result.image_only_ratio = result.image_only_pages / limit
            if bad_pages:
                result.bad_ocr_ratio = bad_pages / max(result.text_pages, 1)
        if result.encrypted:
            result.kind = "encrypted"
        elif result.analyzed_pages == 0 or result.text_chars == 0:
            result.kind = "scanned"
        elif result.image_only_pages == 0:
            result.kind = "text"
        else:
            result.kind = "mixed"
        if bad_pages:
            result.ocr_quality = "suspicious"
            result.notes.append(
                f"{bad_pages} page(s) have a text layer that looks like poor OCR."
            )
        elif result.text_pages:
            result.ocr_quality = "good"
        else:
            result.ocr_quality = "none"
        if result.kind == "scanned":
            result.notes.append(
                "PDF has no usable text layer; a scanned/OCR route is needed."
            )
    finally:
        document.close()
    return result
