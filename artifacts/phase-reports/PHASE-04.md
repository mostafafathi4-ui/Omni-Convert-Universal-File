# PHASE-04 — Docling integration and content normalisation

Branch: `freebuff/41ee5608e33fffa80a00ae96` (base `cc6981bf`)
Date: 2026-12-26
Machine: Linux container (gvisor), Python 3.12.3, CPU only, single worker.

## 1. Tasks done / not done / blocked
- Done: `adapters/content.py` uses public `DocumentConverter`, `allowed_formats`, `NativePdfFormatOption`/`NativePdfPipelineOptions` with `document_timeout`, `max_num_pages`, `max_file_size`, `raises_on_error=False`. No private Docling API and no fork.
- Done: content-first detection runs before Docling; unknown content gives `UNSUPPORTED_FORMAT`.
- Done: real conversions verified: PDF text (2-page reportlab PDF; 2 pages in metadata), DOCX, XLSX, PPTX, HTML, MD, TXT, CSV, VTT; input metadata and SHA-256 stored; `max_pages=1` on a 2-page PDF fails cleanly.
- Files: `adapters/content.py`; test `tests/test_content_adapter.py`.
- Benchmark (small synthetic files): PDF native 0.249 s; DOCX 0.092 s; XLSX 0.065 s; PPTX 0.097 s; HTML 0.052 s.
- Issues: Docling 2.x has no `export_to_latex`; only available exporters are enabled.
- Limits (not done / blocked): standard PDF pipeline and scanned PDF need Torch + models (not installed); Docling image input is optional and unverified; `convert_all()` multi-document path is not tested; partial-success/error items are kept only as `docling_status`; the converter is rebuilt per call (no lifecycle/thread optimisation).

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

## 9. Remaining limits and risk
See the phase section above, `docs/reports/WINDOWS_COMPATIBILITY.md`, `docs/security/THREAT_MODEL.md` and `docs/reports/RELEASE_CHECKLIST.md`.

## 10. Commit / resume point
BASE: branch `freebuff/41ee5608e33fffa80a00ae96`, base commit `cc6981bf`. No commit was made for this work; all changes are in the uncommitted worktree.
Next resume point: close the open release gates in `docs/reports/RELEASE_CHECKLIST.md` (Windows run, real optional tools, OCR validation, Pillow advisory, CI run, wheel build) and commit the worktree when approved.

## Second pass (2026-12-26)
- P04-T01-S03: `DoclingAdapter` caches one converter per `(input_format, profile)`; a lock serializes conversions; `release()` clears the cache on `JobManager.close()`. Tests: `test_converter_is_reused_and_thread_safe`, `test_job_manager_releases_adapter_resources`.
- P04-T03-S02: partial success and error items are kept as `PARTIAL_SUCCESS` / `DOCLING_ERROR_ITEM` warnings with metadata `docling_status`; failure/skipped raise a conversion error. Tests: `test_partial_success_keeps_error_items_and_warnings`, `test_failure_status_raises_conversion_error`.
- P04-T03-S04: `convert_all_documents()` calls Docling `convert_all()` with the cached converter; test with two DOCX files.
- Still blocked: image input and standard PDF pipeline need Torch/model weights (P04-T03-S01, P04-T04-S02/S03). PDF text, DOCX, XLSX, PPTX, HTML, MD, TXT, CSV, VTT verified with real files.

## Real tools pass (2026-12-27)
- Standard PDF pipeline tested with real CPU models (torch 2.16.0+cpu, docling-ibm-models) and OCR (Tesseract CLI and RapidOCR). Scanned PDF produced exact English text; offline run with warm cache (`HF_HUB_OFFLINE=1`) produced the same text. See `docs/reports/REAL_TOOLS.md`, `docs/reports/OCR_QUALITY.md`.
- Docling image input tested: PNG with text -> Markdown returned the expected text.
- PDF text, DOCX, XLSX, PPTX, HTML, Markdown and image input now have real evidence (P04-T03-S01, P04-T04-S02, P04-T04-S03).
