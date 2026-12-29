#!/usr/bin/env python3
"""Run a small multilingual OCR quality check.

This script makes synthetic scanned PDFs (raster only, no text layer) for
English, Persian and Arabic, OCRs them with the real Docling pipeline and
OCRmyPDF, and reports CER/WER against the known ground truth.

It is an opt-in developer tool. It needs the OCR lane: tesseract, ocrmypdf,
torch, docling-ibm-models and rapidocr. It does not run in the base test suite.
"""

from __future__ import annotations

import argparse
import json
import os
import time
import unicodedata
from pathlib import Path

os.environ.setdefault("OMNIFILE_REAL_OCR", "1")

# Persian and Arabic sample strings are intentional.
# ruff: noqa: RUF001


CASES = {
    "eng": {
        "lang": "eng",
        "font": "NotoSans-Regular.ttf",
        "lines": [
            "OmniFile OCR quality check 2026 invoice 12345",
            "Local file conversion keeps the original file unchanged.",
            "The quick brown fox jumps over the lazy dog.",
        ],
    },
    "fas": {
        "lang": "fas",
        "font": "Vazirmatn-Regular.ttf",
        "lines": [
            "برنامه تبدیل فایل محلی سال ۲۰۲۶ شماره ۱۲۳۴۵",
            "فایل اصلی بدون تغییر باقی می‌ماند و خروجی تازه ساخته می‌شود.",
            "همه فایل‌ها روی رایانه شما پردازش می‌شوند.",
        ],
    },
    "ara": {
        "lang": "ara",
        "font": "Vazirmatn-Regular.ttf",
        "lines": [
            "برنامج تحويل الملفات المحلي عام 2026 رقم 12345",
            "يبقى الملف الأصلي دون تغيير ويتم إنشاء ملف جديد.",
            "تتم معالجة جميع الملفات على جهازك.",
        ],
    },
}

ARABIC_DIACRITICS = "".join(chr(c) for c in range(0x064B, 0x0660)) + "\u0670"


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = "".join(ch for ch in text if ch not in ARABIC_DIACRITICS)
    return text


def _edit_distance(a: str, b: str) -> int:
    if len(a) < len(b):
        a, b = b, a
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            current.append(
                min(
                    previous[j] + 1,
                    current[j - 1] + 1,
                    previous[j - 1] + (ca != cb),
                )
            )
        previous = current
    return previous[-1]


def cer(reference: str, hypothesis: str) -> float:
    ref = _normalize(reference)
    hyp = _normalize(hypothesis)
    if not ref:
        return 0.0 if not hyp else 1.0
    return _edit_distance(ref, hyp) / len(ref)


def wer(reference: str, hypothesis: str) -> float:
    ref = _normalize(reference).split()
    hyp = _normalize(hypothesis).split()
    if not ref:
        return 0.0 if not hyp else 1.0
    return _edit_distance(ref, hyp) / len(ref)


def _shape(text: str, lang: str) -> str:
    if lang == "eng":
        return text
    try:
        import arabic_reshaper
        from bidi.algorithm import get_display
    except ImportError:
        return text
    return get_display(arabic_reshaper.reshape(text))


def _render_pdf(
    path: Path, lines: list[str], font_path: Path, lang: str, size: tuple[int, int]
) -> None:
    from PIL import Image, ImageDraw, ImageFont

    image = Image.new("RGB", size, "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(str(font_path), 46)
    step = 90
    y = 80
    for line in lines:
        draw.text((80, y), _shape(line, lang), fill="black", font=font)
        y += step
    image.save(path, "PDF", resolution=150.0)


def _docling_ocr(pdf: Path, out: Path, lang: str, tmp: Path) -> tuple[str, float]:
    from omnifile.config import Settings
    from omnifile.models import ConversionRequest, FormatId, JobStatus
    from omnifile.registry import CapabilityRegistry
    from omnifile.runner import JobManager

    settings = Settings(
        storage={
            "db_path": str(tmp / "state.sqlite"),
            "artifacts_dir": str(tmp / "artifacts"),
            "probe_cache_ttl_seconds": 0,
        },
        resources={"timeout_seconds": 180.0, "probe_timeout_seconds": 15.0},
        docling={
            "pdf_profile": "standard",
            "do_ocr": True,
            "ocr_engine": "tesseract_cli",
            "ocr_language": lang,
        },
    )
    registry = CapabilityRegistry(settings)
    registry.probe_all()
    started = time.monotonic()
    request = ConversionRequest(
        input=str(pdf),
        target=FormatId.MD,
        output=str(out),
    )
    with JobManager(settings, registry=registry) as manager:
        result = manager.run_file(request)
        status = result.status
        errors = result.errors
    elapsed = time.monotonic() - started
    if status != JobStatus.SUCCEEDED:
        raise RuntimeError(f"Docling OCR failed: {status} {errors}")
    return out.read_text(encoding="utf-8"), elapsed


def _ocrmypdf_ocr(pdf: Path, out: Path, lang: str, tmp: Path) -> tuple[str, float]:
    from omnifile.config import Settings
    from omnifile.models import ConversionRequest, FormatId, JobStatus
    from omnifile.registry import CapabilityRegistry
    from omnifile.runner import JobManager

    settings = Settings(
        storage={
            "db_path": str(tmp / "state.sqlite"),
            "artifacts_dir": str(tmp / "artifacts"),
            "probe_cache_ttl_seconds": 0,
        },
        resources={"timeout_seconds": 180.0, "probe_timeout_seconds": 15.0},
    )
    registry = CapabilityRegistry(settings)
    registry.probe_all()
    started = time.monotonic()
    request = ConversionRequest(
        input=str(pdf),
        target=FormatId.PDF,
        output=str(out),
        allow_lossy=True,
        options={"language": lang},
    )
    with JobManager(settings, registry=registry) as manager:
        result = manager.run_file(request)
        status = result.status
        errors = result.errors
    elapsed = time.monotonic() - started
    if status != JobStatus.SUCCEEDED:
        raise RuntimeError(f"OCRmyPDF failed: {status} {errors}")
    import pypdfium2 as pdfium

    document = pdfium.PdfDocument(str(out))
    text = "\n".join(page.get_textpage().get_text_range() for page in document)
    return text, elapsed


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--fonts", type=Path, required=True)
    parser.add_argument("--langs", default="eng,fas,ara")
    args = parser.parse_args()

    out = args.out
    corpus = out / "corpus"
    work = out / "work"
    corpus.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=False)

    results = []
    for lang in args.langs.split(","):
        case = CASES[lang]
        font_path = args.fonts / case["font"]
        if not font_path.exists():
            raise SystemExit(f"missing font: {font_path}")
        reference = "\n".join(case["lines"])
        pdf = corpus / f"{lang}.pdf"
        (corpus / f"{lang}.txt").write_text(reference + "\n", encoding="utf-8")
        _render_pdf(pdf, case["lines"], font_path, lang, (1800, 460))
        after = pdf.stat()
        for backend in ("docling", "ocrmypdf"):
            tmp = work / f"{lang}-{backend}"
            tmp.mkdir(parents=True)
            try:
                if backend == "docling":
                    text, elapsed = _docling_ocr(pdf, tmp / "out.md", lang, tmp)
                else:
                    text, elapsed = _ocrmypdf_ocr(pdf, tmp / "out.pdf", lang, tmp)
            except Exception as exc:  # report the real error, do not hide it
                results.append(
                    {
                        "language": lang,
                        "backend": backend,
                        "status": "error",
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                )
                continue
            now = pdf.stat()
            results.append(
                {
                    "language": lang,
                    "backend": backend,
                    "status": "ok",
                    "cer": round(cer(reference, text), 4),
                    "wer": round(wer(reference, text), 4),
                    "seconds": round(elapsed, 2),
                    "input_unchanged": (
                        after.st_size == now.st_size
                        and after.st_mtime_ns == now.st_mtime_ns
                    ),
                    "hypothesis": text,
                }
            )
            print(
                f"{lang} {backend}: CER={results[-1]['cer']} "
                f"WER={results[-1]['wer']} {elapsed:.1f}s"
            )

    (out / "results.json").write_text(
        json.dumps({"cases": results}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    lines = [
        "# OCR quality (synthetic corpus)",
        "",
        "Synthetic raster-only PDFs, 1 page, 3 printed lines per language.",
        "CER and WER are computed after Unicode NFKC normalization and removal",
        "of Arabic diacritics; whitespace is kept. Not a handwriting or",
        "real-scan benchmark.",
        "",
        "| Language | Backend | Status | CER | WER | Seconds | Input unchanged |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in results:
        if row["status"] == "ok":
            lines.append(
                f"| {row['language']} | {row['backend']} | ok | {row['cer']:.3f} | "
                f"{row['wer']:.3f} | {row['seconds']} | {row['input_unchanged']} |"
            )
        else:
            lines.append(
                f"| {row['language']} | {row['backend']} | error | - | - | - | - |"
            )
    (out / "results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
