# Real external tools and OCR verification (2026-12-27)

## Current status (2026-12-31)

The latest full real-tool evidence is the Linux host all-tools lane of
2026-12-29/30 (commit `8a908bcd`): 282 passed, 0 failed, 3 skipped with
LibreOffice 26.2.7.3, Calibre 9.21.0, ImageMagick 7.1.2-31 (HEIC + AVIF),
Pandoc 3.1.11.1, 7-Zip 25.01, FFmpeg 7.0.2-static, OCRmyPDF 17.16.0 and
Tesseract 5.5.6 installed under `/tmp` (not in lock or wheel). The separate OCR
lane passed 9/9 real-tool tests. New in this pass: HEIC/AVIF single-adapter
ImageMagick roundtrip and `pillow-heif` 1.9.0 roundtrip, and a 22-route FFmpeg
tolerance/decode matrix (`docs/reports/MEDIA_QUALITY.md`,
`scripts/media_quality.py`, 0 problems). Windows Server CI installs only
FFmpeg, 7z and Pandoc. The 2026-12-27 environment table and checks below are
kept as history.

## Environment

Linux x86_64, Ubuntu 24.04, Python 3.12. No root access was needed. Tools
were installed outside the repository under `/tmp`:

| Tool | Version | How installed |
|------|---------|---------------|
| LibreOffice | 25.8.6.2 | `LibreOffice-still.basic-x86_64.AppImage` extracted under `/tmp/lo`; wrapper adds conda X11/avahi/NSS libraries |
| Pandoc | 3.15 | conda-forge (micromamba) |
| Calibre (`ebook-convert`) | 9.21.0 | portable tarball from calibre-ebook.com under `/tmp/calibre` |
| Tesseract | 5.5.6 | conda-forge; 125 languages, including `eng` and `fas` |
| Ghostscript | 10.08.0 | conda-forge |
| OCRmyPDF | 17.16.0 | conda-forge |
| ImageMagick | 7.1.2-31 Q16-HDRI | conda-forge |
| 7-Zip | 26.06 | conda-forge |
| FFmpeg / ffprobe | 7.0.2 | preinstalled at `/opt/freebuff/ffmpeg/b6.1.1` |
| Docling OCR stack | torch 2.16.0+cpu, torchvision, docling-ibm-models, rapidocr 3.10.1, onnxruntime 1.32.0 | installed with `uv pip` into the test venv only (not added to `pyproject.toml` or `uv.lock`) |

`omnifile doctor --json` with these tools on `PATH` reports 11 available
adapters and capabilities: **supported 242, optional 206, unavailable 0**.
Without optional tools the same code reports 242 / 128 / 54.

## Real conversion checks

| Route | Result | Check |
|-------|--------|-------|
| DOCX, XLSX, PPTX -> PDF (LibreOffice) | succeeded; warning `OFFICE_FONTS_UNKNOWN`; validation `magic` | PDF has `%PDF-` header; text layer read with pypdfium2 (`Project Plan`, `Region Units`, `Synthetic Deck`) |
| DOCX <-> ODT, XLSX <-> ODS, PPTX <-> ODP | succeeded | reopened with python-docx, openpyxl, python-pptx; text and cells found |
| ODT/ODS/ODP -> PDF | succeeded | PDF text layer contains the source text |
| Markdown -> HTML/DOCX/EPUB, HTML -> Markdown, DOCX -> Markdown/HTML, EPUB -> Markdown (Pandoc) | succeeded; `FORMATTING_LOSS_RISK` for DOCX/EPUB output | Sample with metadata, footnote, code block, math and table kept all elements; DOCX -> Markdown round trip keeps text, code, table and math (math as LaTeX) |
| EPUB -> AZW3/MOBI, AZW3 -> EPUB, PDF -> EPUB with `--allow-lossy` (Calibre) | succeeded; PDF source gives `EBOOK_LAYOUT_RISK`; lossy gate blocks without `--allow-lossy` | AZW3 has `BOOKMOBI` header; `ebook-meta` shows title `Sample Document` and author `OmniFile`; AZW3 -> EPUB has TOC entries, CSS, title/cover page, split chapters and a table |
| Image PNG -> HEIC -> PNG (ImageMagick) | succeeded | `magick` HEIC delegate present; Pillow cannot decode HEIC, so validation falls back to `magick identify` (`decoder: magick`) |
| ZIP -> 7z -> ZIP (7-Zip) | succeeded | 7z magic bytes `7z\xbc\xaf\x27\x1c` |
| Scanned PDF -> searchable PDF (OCRmyPDF 17.16.0 + Tesseract 5.5.6 + Ghostscript 10.08.0) | succeeded | output is a new file; input SHA-256 unchanged; `analyze_pdf` reports a text layer; extracted text has the expected words |
| Scanned PDF -> Markdown (Docling standard PDF pipeline + Tesseract CLI OCR, CPU) | succeeded; warning `PDF_NO_TEXT_LAYER` | exact English ground-truth text; same with RapidOCR; same again with `HF_HUB_OFFLINE=1` after model cache |
| PNG image -> Markdown (Docling image input) | succeeded | extracted text `Image input test 2026` |
| PNG -> HEIC with Pillow only | blocked as before | ImageMagick fallback is optional (`priority=40`) |

## Model cache and offline behavior

Docling layout and table models come from Hugging Face and were cached with
`HF_HOME=/tmp/hf`. One run with `HF_HUB_OFFLINE=1` after the cache was warm
converted the scanned PDF again with the same text. No model files are stored in
the repository. The first download needs network access; a machine with no
cache and no network fails the standard/OCR route with a conversion error.

## Test automation

`tests/test_real_tools.py` adds real-tool tests. They skip when the tool is
absent, so the hermetic suite still works on a machine without tools. The two
OCR tests also need `OMNIFILE_REAL_OCR=1`. In this environment all 8 tests
passed, including the LibreOffice, Calibre, Pandoc, ImageMagick, 7-Zip,
OCRmyPDF, Docling OCR and Docling image tests.

One hermetic test was made independent of installed tools:
`test_markdown_to_binary_needs_a_markup_adapter` now uses isolated settings with
missing markup tools, because a machine with Pandoc installed can convert
Markdown to EPUB.

## Limits

- Windows 10/11, PowerShell, UNC paths, long paths and Windows process-tree
  cancel were **not** tested. There is no Windows machine in this environment.
- The optional tools were installed under `/tmp` for testing. They are not part
  of the wheel and do not change package dependencies.
- LibreOffice required extra X11/avahi/NSS libraries in the conda environment;
  this is an AppImage test setup, not a distribution package.
- Real-world scanned documents, handwriting, photos, tables with merged cells
  and formulas were not evaluated. See `docs/reports/OCR_QUALITY.md`.

## Re-check (2026-12-28)

After a container reset, optional tools were installed again outside the repo:
conda-forge (micromamba) Pandoc 3.15, 7-Zip, ImageMagick 7.1.2-31, Tesseract
5.5.6, Ghostscript 10.08.0 and OCRmyPDF 17.16.0 under `/tmp/tools`; Calibre
9.21.0 portable tarball under `/tmp/calibre`. With `/tmp/tools/bin:/tmp/calibre`
on `PATH` and `/tmp/tools/lib` on `LD_LIBRARY_PATH` (Calibre needs `libxcb`),
`tests/test_real_tools.py` gave **5 passed, 3 skipped**: Pandoc markup routes,
7-Zip archive round trip, ImageMagick HEIC round trip, OCRmyPDF searchable PDF
and Calibre EPUB -> AZW3 passed. LibreOffice and the two Docling OCR tests were
skipped (not installed in this pass); the 2026-12-27 results above stand for
them. See `docs/reports/TEST_EXECUTION.md` for the full test pass.

## Docling video pipeline check (2026-12-28)

This check covers `P08-T04-S03`: transcription and frame sampling with the
Docling video pipeline, not format conversion. OmniFile audio and video routes
stay on FFmpeg.

- Environment: Linux x86_64, Python 3.12.3, CPU only. Docling 2.159.2 from the
  root dev environment (`/tmp/root-venv`). `whisper-s2t-reborn` 1.8.0
  (CTranslate2 4.9.5) installed into that environment only; it is not in
  `omnifile/pyproject.toml` or `uv.lock`. FFmpeg 7.0.2 at `/opt/freebuff/ffmpeg/bin`.
- Input: `/tmp/asr/sample.mp4` (11.0 s, H.264 320x240 + AAC, made with FFmpeg).
  Audio: public-domain JFK sample (`samples/jfk.wav` from the whisper.cpp
  repository). A red box appears from t=4 s.
- Command:
  ```text
  docling --from video --to md --asr-model whisper_tiny_s2t \
    --video-frame-interval 3 /tmp/asr/sample.mp4 --output /tmp/asr/out
  ```
- Result: exit code 0, 5.78 s. Warning: WhisperS2T does not support
  `compute_type='float16'` on CPU, so it fell back to `float32`. The `tiny`
  model came from Hugging Face (4 files).
- Transcript text in `sample.md`:
  `And so my fellow Americans ask not what your country can do for you, ask what you can do for your country.`
- Output has 4 embedded PNG frames (t = 0, 3, 6, 9 s).
- Diarization was disabled. The root `format-video` extra did **not** install
  in this container: `resemblyzer` needs `webrtcvad`, which compiles C code and
  needs `Python.h` (the `python3.12-dev` headers are missing). The full extra
  and speaker diarization were not tested.
