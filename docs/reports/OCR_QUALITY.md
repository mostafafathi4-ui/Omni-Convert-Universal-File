# OCR quality report (2026-12-27)

## Current status (2026-12-31)

The measured synthetic-corpus results below stand. The newer expanded OCR lane
run (2026-12-29/30, `docs/reports/readiness/OCR_LANE.md`) adds English,
Persian and Arabic synthetic pages through the OCRmyPDF adapter and the Docling
standard pipeline: eng CER 0.034 and fas CER 0.020 with Docling +
`tesseract_cli`, OCRmyPDF `fas` CER 0.429, Arabic about 0.65 with
`tessdata_fast`. The corpus is synthetic clean printed text only; no
handwriting, low-quality scan, table or multi-column claim is made. The
2026-12-27 section below is kept as history.

## Method

Synthetic single-page documents were rendered at about 216 dpi, converted to
image-only PDFs, and processed by real tools. CER is character error rate after
removing spaces (Levenshtein distance / reference length). WER is word error
rate. All samples are clean, computer-generated text. They do not represent
noisy scans, photos or handwriting.

## English sample

Reference: `OmniFile OCR test. The quick brown fox jumps over the lazy dog. Invoice 12345.`

| Route | CER | WER | Notes |
|-------|-----|-----|-------|
| OCRmyPDF (Tesseract `eng`) | 0.0000 | 0.0000 | searchable PDF, text layer exact |
| Docling standard + Tesseract CLI (`en`, CPU) | 0.0000 | 0.0000 | exact |
| Docling standard + RapidOCR (`en`, CPU) | 0.0000 | 0.0000 | exact |
| Docling standard + Tesseract CLI, offline (`HF_HUB_OFFLINE=1`) | 0.0000 | 0.0000 | exact after model cache warm |

## Persian sample

Reference: `این یک آزمایش متن فارسی است شماره ۱۲۳۴۵`. The page was shaped by
LibreOffice 25.8 with Noto Naskh Arabic, then rasterized.

| Route | CER (no spaces) | WER | Extracted text |
|-------|-----------------|-----|----------------|
| Docling standard + Tesseract CLI (`fa` -> `fas`) | 0.0938 | 0.25 | `این یک آزمایش مثن فارسی است شماره ۱۳۳۳۵` |
| OCRmyPDF (`fas`) | 0.125 | 0.125 | `این یک آزمایش متن فارسی است شماره ۵۱۳۳۳` |

Findings: Persian words are mostly read, but letters (`متن` -> `مثن`) and
digits are wrong on this small sample. Persian OCR is **not** accurate enough
to trust numbers or legal text without review. The option wiring
(`ocr_language=fa` -> Tesseract `fas`, OCRmyPDF `language=fas`) works.

## Table / number sample

A bordered 3-column table (`Region | Units | Price`, rows `North 10 2.50` and
`South 25 3.75`) was rasterized and run through Docling standard + Tesseract
CLI. Output text:

```
## Region Units Price

North 10 2.50

South 25 3.75
```

All words and numbers are correct, but Docling did **not** output a Markdown
table for this image. Table structure is not proven by this test. Tables with
merged cells and large sheets are not evaluated.

## Formula sample

Reference: `Formula E = mc2 and x2 + y2 = z2`. The sample was rendered as an
image-only PDF (`make_text_scan_pdf`, plain digits, no superscript glyphs) and
run through OCRmyPDF 17.16.0 + Tesseract `eng` on 2026-12-28.

| Route | CER (no spaces) | WER | Extracted text |
|-------|-----------------|-----|----------------|
| OCRmyPDF (`eng`) | 0.0000 | 0.1 | `Formula E = mc2 and x2 + y2 =z2` |

All letters, operators and digits are correct. One space before `z2` is missing
(WER 1/10). The test uses plain text digits, so typeset math, superscripts,
fractions and multi-line equations are not proven.

## Engine selection

On the clean English sample RapidOCR and Tesseract CLI have the same score
(CER 0). Tesseract CLI and OCRmyPDF read the Persian sample with errors.
Because no engine wins on measured data, `docling.ocr_engine` keeps the default
`auto`; users can select `rapidocr`, `tesseract`, `tesseract_cli` or `easyocr`.
The default is not based on reputation; there is no measured reason to change
it. Larger and noisier test sets are required before a different default.
