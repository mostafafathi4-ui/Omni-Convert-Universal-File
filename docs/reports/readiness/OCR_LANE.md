# Optional OCR Lane — Evidence 2026-12-29

The base install (`docling-slim==2.159.2`) does not include Torch, OCR
models or OCR command line tools. The OCR lane is a separate, opt-in
environment. Nothing below is in `uv.lock` or the product wheel.

## Provisioning (Linux x86_64, Python 3.12)

Reproduce with `omnifile/scripts/provision_ocr.sh /tmp/omni-ocr`, or manually:

1. `micromamba create -p /tmp/omni-ocr-env -c conda-forge tesseract ocrmypdf`
   installed tesseract 5.5.6 (leptonica 1.87.0), OCRmyPDF 17.16.0,
   ghostscript 10.08.0 and tessdata_fast for 125 languages (incl. eng, fas,
   ara).
2. New venv, then install the product wheel, then
   `omnifile/requirements-ocr.txt`:
   torch 2.16.0+cpu, torchvision 0.29.2+cpu, docling-ibm-models 4.0.6,
   rapidocr 3.10.1, onnxruntime 1.32.0, transformers 5.27.1,
   opencv-python-headless 5.1.0.95, pillow 13.0.0.
3. Point OmniFile at the tools with `OMNIFILE__TOOLS__TESSERACT`,
   `OMNIFILE__TOOLS__OCRMYPDF` and `PATH`; set `OMNIFILE_REAL_OCR=1` for the
   real-tool pytest tests.
4. Optional HEIF/AVIF plugin for the OCR lane only (not in `uv.lock`):
   `uv pip install --python /tmp/omni-ocr-venv/bin/python pillow-heif`
   installed pillow-heif 1.9.0. The base venv has no `pillow-heif` and uses
   the ImageMagick delegate (or the explicit MAGIC fallback) instead.

## Models (ID, revision, size, SHA-256, license, cache)

| Model | Source / revision | Bytes | SHA-256 | License |
| --- | --- | --- | --- | --- |
| `docling-layout-heron` layout | HF `docling-project/docling-layout-heron` @ `8f39ad3c0b4c58e9c2d2c84a38465abf757272d8` | 171658996 | `00333a43…c7929e0c` | Apache-2.0 |
| TableFormer fast | HF `docling-project/docling-models` @ `fc0f2d45e2218ea24bce5045f58a389aed16dc23` | 145453276 | `3119563a…6422f718` | CDLA-Permissive-2.0 |
| TableFormer accurate | same repo / revision | 212758388 | `2a7d6c92…a40374d9` | CDLA-Permissive-2.0 |
| RapidOCR det `PP-OCRv6_det_small.onnx` | bundled in rapidocr 3.10.1 wheel | 9929594 | `090f04ab…4e1ff94f` | Apache-2.0 (PaddleOCR/RapidOCR) |
| RapidOCR rec `PP-OCRv6_rec_small.onnx` | bundled in rapidocr 3.10.1 wheel | 21234383 | `6f327246…3c14884` | Apache-2.0 |
| RapidOCR cls `ch_ppocr_mobile_v2.0_cls_mobile.onnx` | bundled in rapidocr 3.10.1 wheel | 585532 | `e47acedf…9d6215c` | Apache-2.0 |
| tessdata_fast eng / fas / ara | conda-forge tesseract package | 4113088 / 431500 / 1432056 | `7d4322bd…170b2` / `db1c0a91…4a505` / `e3206d3d…3e729` | Apache-2.0 |

Full hashes and sizes: `artifacts/test-reports/ocr/20261229/models.sha256`.

- **Cache location:** Hugging Face cache
  `~/.cache/huggingface/hub/models--docling-project--docling-layout-heron`
  and `models--docling-project--docling-models` (about 506 MB total). RapidOCR
  models live in the rapidocr wheel directory.
- **Download is opt-in:** `doctor`, `inspect`, `convert` for non-OCR routes and
  the base test suite never load or download these models. They download on
  the first real `pdf_profile=standard`/`do_ocr=true` conversion.
- **Offline behavior:** after the cache exists, a Docling OCR conversion with
  `HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1` succeeded (same text output);
  log in `artifacts/test-reports/ocr/20261229/offline-model-check.log`.
  Without the cache and without network, the conversion fails with a Docling
  model-load error; no silent fallback to a weaker engine is claimed.
- **RapidOCR without onnxruntime:** before onnxruntime was installed, the
  conversion failed with a clear `CONVERSION_FAILED` error
  `onnxruntime is not installed.` (no crash).

## Real-tool tests

First run (base tools only, `artifacts/test-reports/ocr/20261229/`):
**5 passed, 3 skipped** in 77.6 s.

Second run with all Linux host tools installed (LibreOffice 26.2.7.3, Calibre
9.21.0, ImageMagick 7.1.2-31 with HEIC/AVIF, ImageMagick from `/tmp/omni-office/im`,
pillow-heif 1.9.0 in the OCR venv) and `OMNIFILE_REAL_OCR=1`:
**9 passed, 0 skipped** in 193.71 s
(`artifacts/test-reports/local-tools/20261229-ocr/real-tools.log`,
`real-tools-junit.xml`). Passed: pandoc markup routes, real 7z roundtrip,
real OCRmyPDF searchable PDF, Docling standard OCR on scanned PDF, Docling
image OCR, ImageMagick HEIC + AVIF roundtrip, Calibre EPUB to AZW3, LibreOffice
DOCX/XLSX/PPTX to PDF/ODF, and pillow-heif HEIC roundtrip. These tools are
host-local only and not installed in CI.

- `tests/test_real_tools.py::test_real_ocrmypdf_makes_searchable_pdf`
  passed: separate output PDF, input bytes unchanged, text layer extracted
  with pypdfium2 contains the expected sentence.
- `tests/test_real_tools.py::test_real_docling_standard_ocr_scanned_pdf` and
  `test_real_docling_image_input` passed with `ocr_engine=tesseract_cli`,
  `ocr_language=en`.
- RapidOCR backend (`ocr_engine=rapidocr`, `ocr_language=en`) also succeeded
  on the English scan and produced matching text
  (`artifacts/test-reports/ocr/20261229/rapidocr-eng.md`, CER 0.014, WER 0.0).
  The default RapidOCR model supports English/Latin and Chinese; no Persian
  or Arabic recognition model was supplied or tested, and none is claimed.

## Synthetic multilingual quality corpus

Command (OCR venv, inside `omnifile/`):

```bash
PYTHONPATH=src python scripts/ocr_quality.py \
  --out ../artifacts/test-reports/ocr/20261229/corpus-run \
  --fonts ../artifacts/test-reports/ocr/20261229/fonts
```

The script renders three raster-only (no text layer) single-page PDFs with
Vazirmatn (Persian/Arabic) and Noto Sans (English), 46 px text. Persian and
Arabic text is shaped and reordered for display before rendering. Fonts:
Vazirmatn-Regular.ttf (OFL-1.1, SHA-256 `b69fd4c6…9f3a56`),
NotoSans-Regular.ttf (OFL-1.1, SHA-256 `478c558e…f3823`); hashes in
`artifacts/test-reports/ocr/20261229/fonts.sha256`.

CER/WER use Unicode NFKC normalization, remove Arabic diacritics, keep
whitespace, and compare against the exact UTF-8 ground-truth text stored in
`corpus-run/corpus/{eng,fas,ara}.txt`.

| Language | Backend | CER | WER | Seconds | Input unchanged |
| --- | --- | --- | --- | --- | --- |
| eng | Docling + tesseract_cli | 0.034 | 0.042 | 27.62 | true |
| eng | OCRmyPDF | 0.034 | 0.000 | 5.85 | true |
| eng | Docling + rapidocr | 0.014 | 0.000 | - | - |
| fas | Docling + tesseract_cli | 0.020 | 0.038 | 10.14 | true |
| fas | OCRmyPDF | 0.429 | 0.538 | 7.11 | true |
| ara | Docling + tesseract_cli | 0.654 | 0.696 | 8.24 | true |
| ara | OCRmyPDF | 0.646 | 0.696 | 6.47 | true |

Raw per-run text, page image and metrics are in
`artifacts/test-reports/ocr/20261229/corpus-run/results.json`,
`results.md`, `ara-page.png` and `ocr-quality.log`.

### What the numbers show

- English is accurate on both backends and RapidOCR.
- Persian works well with Docling + tesseract_cli; OCRmyPDF changes word
  order and loses ZWNJ, so its Persian CER is 0.429.
- Arabic with the tessdata_fast `ara` model is poor on both backends: only
  the first line is recognized completely (CER about 0.65). The rendered page
  image shows all three lines, so this is a model/recognition limit, not a
  render bug. No better Arabic model was tested and no good Arabic quality is
  claimed.
- **Scope limits:** synthetic, printed, single-page text only. Handwriting,
  real scans, low quality/noisy scans, rotation, multi-column layout, tables
  and reading order were not benchmarked and are not claimed. This is not a
  general OCR quality guarantee.
- No CI job runs the OCR lane: it needs about 500 MB of model downloads.
  The lane is reproduced by the script above with network access once.
