# PHASE-05 — Content outputs and metadata

Branch: `freebuff/41ee5608e33fffa80a00ae96` (base `cc6981bf`)
Date: 2026-12-26
Machine: Linux container (gvisor), Python 3.12.3, CPU only, single worker.

## 1. Tasks done / not done / blocked
- Done: verified exports from `DoclingDocument`: Markdown, HTML, TXT, JSON (`schema_name=DoclingDocument`, `texts`, `pages`), DocTags, DocLang. Each output uses the right extension and MIME in `OutputArtifact`.
- Done: metadata includes filename, size, SHA-256, mtime, detected format, MIME, detection evidence, engine name/version, page count and Docling status. Extra engine data stays in engine metadata dictionaries.
- Done: tests check key content for DOCX/PDF/XLSX/PPTX/HTML/MD/CSV/VTT, tables in Markdown/HTML, and Persian/Unicode text through SRT -> VTT -> MD.
- Files: `adapters/content.py`, `verify.py`; tests `test_content_adapter.py`, `test_subtitle_adapter.py`, `test_verify.py`.
- Limits (not done): extracted image assets are not written to an asset folder and links are not rewritten; duplicate image hashing is not implemented; provenance is kept only inside the DoclingDocument JSON; page render images were not tested.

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
- P05-T02 done: option `extract_images=true` exports Markdown/HTML images with Docling `ImageRefMode.REFERENCED` into `assets/`; files are renamed to a 16-char SHA-256 name and duplicates collapse to one file; text links are rewritten; relative links are verified in the adapter validation (`ASSET_LINK_MISSING` on failure); the runner publishes auxiliary files with the overwrite policy and writes them to the report. Tests: `test_extract_images_deduplicates_assets_and_keeps_links`, `test_html_export_with_images_has_relative_links`. External links are never fetched.

## Sixth pass (2026-12-28, audit)
- P05-T04-S03: added `make_two_column_pdf` in `tests/helpers.py` and `test_multicolumn_reading_order_and_table_structure` in `tests/test_content_adapter.py`. The test checks DOCX Markdown table syntax (`Item`/`Value`, `Widgets`/`42`) and confirms that a two-column PDF is read left column first, then right column.
