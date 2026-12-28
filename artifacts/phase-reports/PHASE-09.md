# PHASE-09 — Scanned PDF, OCR and searchable output

Branch: `freebuff/41ee5608e33fffa80a00ae96` (base `cc6981bf`)
Date: 2026-12-26
Machine: Linux container (gvisor), Python 3.12.3, CPU only, single worker.

## 1. Tasks done / not done / blocked
- Status: BLOCKED / mostly not done.
- Done: optional `adapters/ocr.py` for OCRmyPDF + Tesseract. Probe checks both binaries and versions; `language` option maps to `-l`; original PDF is untouched; output validated for `%PDF-` header. Tested with fake executables only (`tests/test_optional_adapters.py`).
- Not done: PDF type detection (text layer, image-page ratio, density, bad OCR layer, encrypted PDF report); CER/WER measurement for English or Persian; Docling OCR backend test and model download/cache/offline test; OCRmyPDF real run (binaries and Ghostscript absent); rotation/deskew/clean options.
- No OCR quality claim is made. Text PDF conversion uses the native text-layer pipeline only.

## 2. Files created or changed
See the list in the section above and `git status` in the repository root.

## 3. Dependencies added or changed
Same as PHASE-02: `docling-slim[...]==2.159.2`, `pysubs2>=1.9,<2`, dev tools from D-001. External tools are optional and not Python dependencies.

## 4. Technical decisions
- Docling core is untouched; the product uses public API only (D-001).
- A route is `supported` only with an available probe and a passing automated test.
- Lossy and unknown-loss routes require `--allow-lossy`.
- External tools absent on the machine stay `unavailable`; fake-tool tests prove wiring only.

## 5. Commands run
```text
cd omnifile
uv run --no-sync pytest -q --cov=omnifile --cov-report=term-missing:skip-covered
uv run --no-sync ruff check src tests
uv run --no-sync ty check src
uv run --no-sync python -m tests.generate_corpus ../artifacts/corpus
uv run --no-sync python ../artifacts/bench/run_benchmark.py
uv run --no-sync pip-audit --progress-spinner off
```

Root `UV_NO_SYNC=1 make validate` failed with `Failed to spawn: prek` (root dev tools are not installed in this container).

## 6. Tests and build
- Full suite: 128 passed, 0 failed, 0 skipped (FFmpeg present); line coverage 86%.
- Lint (`ruff check src tests`): pass. Types (`ty check src`): pass.
- Build/package: not run (no `uv build`); no commit or tag made.

## 7. Benchmark
See `docs/reports/BENCHMARK.md` and `artifacts/bench/baseline.json` (baseline on small synthetic files; no optimisation was claimed).

## 8. Problems, root cause, fix
- Stale `__pycache__` served old bytecode during tests; fixed by deleting `src`/`tests` `__pycache__` before final runs.
- OOXML required-member constant had wrong letter case (`[Content_TYPES].xml`); fixed to `[Content_Types].xml`.
- FFmpeg `stream_copy` command was missing the output path; fixed and retested.
- Batch manifest builder used a non-existent result attribute; fixed to read the stored item result JSON.
- Input hash was missing for rejected inputs in the manifest; fixed by recording the fingerprint on inspect failure.
- Audio lossiness for lossless-to-lossy conversion returned `potentially_lossy`; fixed to `lossy` (needs opt-in).
- Opus output uses the Ogg container; accepted as alias in validation.

## Sixth pass (2026-12-28, audit)
- P09-T04-S03: formula sample added to `docs/reports/OCR_QUALITY.md`. OCRmyPDF 17.16.0 + Tesseract `eng` read `Formula E = mc2 and x2 + y2 =z2` with CER 0 and WER 0.1 (one missing space); plain-text digits only, typeset math/superscripts not proven. The task stays `[x]`; merged-cell tables and large sheets remain a documented limit.

## 9. Remaining limits and risk
See the phase section above, `docs/reports/WINDOWS_COMPATIBILITY.md`, `docs/security/THREAT_MODEL.md` and `docs/reports/RELEASE_CHECKLIST.md`.

## 10. Commit / resume point
BASE: branch `freebuff/41ee5608e33fffa80a00ae96`, base commit `cc6981bf`. No commit was made for this work; all changes are in the uncommitted worktree.
Next resume point: close the open release gates in `docs/reports/RELEASE_CHECKLIST.md` (Windows run, real optional tools, OCR validation, Pillow advisory, CI run, wheel build) and commit the worktree when approved.

## Second pass (2026-12-26)
- P09-T01 done: `pdfinfo.py` analyzes PDFs with pypdfium2: kind text/scanned/mixed/encrypted, pages, image-only pages and ratio, text density, per-page char counts, bad-OCR heuristic. `inspect --json` has a `pdf` field; Docling conversion adds `pdf_analysis` metadata and `PDF_NO_TEXT_LAYER` / `PDF_BAD_OCR` warnings. Encrypted PDFs are reported without bypass and refused with `PROTECTED_FILE` (exit 3). Tests: `tests/test_pdfinfo.py`.
- P09-T02-S01: probe lists OCR backend availability (`rapidocr`, `tesseract`, `easyocr`, `torch`) from module specs and PATH.
- P09-T02-S02: settings `ocr_engine` and `ocr_language` build CPU-only Docling OCR options (accelerator device CPU; tesseract language mapping en->eng, fa->fas); option objects tested without model download. Real OCR run is blocked (no engine, Torch or language data).
- P09-T02-S03: remote services stay disabled (`enable_remote_services=False`) and `artifacts_path` is passed through; real model download/cache/offline test is blocked.
- P09-T02-S04: partial success and page error items are preserved as warnings (see PHASE-04).
- P09-T03-S04: OCRmyPDF options `clean`, `clean_final`, `rotate_pages_threshold`, `output_type` (validated) added; verified with a fake `ocrmypdf` that records arguments. Real OCRmyPDF/Tesseract/Ghostscript tests remain blocked.
- P09-T04 blocked: no OCR engine output and no human-reviewed ground truth for CER/WER or table accuracy.

## Real tools pass (2026-12-27)
- OCRmyPDF 17.16.0 + Tesseract 5.5.6 + Ghostscript 10.08.0 installed under `/tmp`: scanned image PDF -> searchable PDF succeeded; output is a new file, input bytes unchanged, text layer extracted (English exact; Persian has errors). See `docs/reports/REAL_TOOLS.md`.
- Docling OCR: standard profile with Tesseract CLI (`en`, CPU) and RapidOCR both returned exact English text; language mapping `fa` -> `fas` tested with Persian sample (CER 0.0938, WER 0.25); offline run worked with warm HF cache.
- OCR quality report: `docs/reports/OCR_QUALITY.md`. English CER/WER = 0 for OCRmyPDF, Tesseract CLI and RapidOCR on the clean synthetic sample. Persian sample: OCRmyPDF CER 0.125 / WER 0.125. Table sample text/numbers correct but Docling did not produce a Markdown table (structure not proven). Engine default stays `auto` because no engine wins on measured data.
