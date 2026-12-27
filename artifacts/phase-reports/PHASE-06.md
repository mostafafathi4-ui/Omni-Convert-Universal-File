# PHASE-06 — Office, mark-up and ebook engines (optional tools)

Branch: `freebuff/41ee5608e33fffa80a00ae96` (base `cc6981bf`)
Date: 2026-12-26
Machine: Linux container (gvisor), Python 3.12.3, CPU only, single worker.

## 1. Tasks done / not done / blocked
- Done: adapters `office.py` (LibreOffice `soffice`, temporary user profile, `--convert-to`, `--outdir`), `pandoc.py` (version and reader/writer lists from probe), `calibre.py` (`ebook-convert`, PDF to ebook marked lossy).
- Done: missing tools give clear probe messages and `TOOL_MISSING`/unavailable capabilities; other routes keep working.
- Tests: `tests/test_optional_adapters.py` uses fake executable shell scripts: office docx->pdf, pandoc md->html, calibre epub->mobi and pdf->epub lossy gate, probe timeout. All pass.
- BLOCKED for real-tool verification: LibreOffice, Pandoc and Calibre are not installed here. No real conversion, no cross-validation with Docling, no real font/macro/link warnings, and no metadata/citation/footnote/TOC/cover checks were possible.
- Files: `adapters/office.py`, `adapters/pandoc.py`, `adapters/calibre.py`, `tests/test_optional_adapters.py`.
- Risk: fake scripts prove process, argument and validation wiring only, not real engine behaviour.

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
- P06-T01-S07: LibreOffice adapter warns `OFFICE_MACROS_PRESENT`, `OFFICE_EXTERNAL_LINKS`, `OFFICE_FORMULAS_PRESENT`, `OFFICE_FONTS_UNKNOWN` from package inspection; tested with a fake `soffice` and real OOXML packages.
- P06-T02-S05: Pandoc adapter emits `FORMATTING_LOSS_RISK`.
- P06-T03-S04: PDF to ebook is `LOSSY` (needs `--allow-lossy`) and warns `EBOOK_LAYOUT_RISK`.
- Real LibreOffice, Pandoc and Calibre binaries are still absent; those routes stay optional/unavailable and fake-tool tests only.

## Real tools pass (2026-12-27)
- LibreOffice 25.8.6.2 (AppImage extracted under `/tmp`): DOCX/XLSX/PPTX -> PDF, DOCX->ODT, XLSX->ODS, PPTX->ODP and reverse routes succeeded; outputs reopened with python-docx/openpyxl/python-pptx and PDF text read with pypdfium2. Each conversion uses its own `-env:UserInstallation` profile directory inside the job workspace; output publishes via atomic replace; `OFFICE_FONTS_UNKNOWN` warning is emitted. Windows path search (P06-T01-S01) stays `[!]` because no Windows machine exists.
- Pandoc 3.15: Markdown -> HTML/DOCX/EPUB, HTML -> Markdown, DOCX -> Markdown/HTML and EPUB -> Markdown succeeded. Metadata, footnote, code block, math and table survived the sample test. No LaTeX engine is installed, so the PDF output route stays disabled.
- Calibre 9.21.0: EPUB -> AZW3/MOBI, AZW3 -> EPUB and PDF -> EPUB (with `--allow-lossy`; without it the route is blocked) succeeded. `ebook-meta` shows title and author after EPUB -> AZW3; AZW3 -> EPUB keeps TOC, CSS, title/cover page, split chapters and table.
- Cross-validation (P06-T04-S01): Office outputs reopened with python-docx, openpyxl, python-pptx and PDF text layer; Pandoc/Calibre outputs reopened with real tools. Real-tool tests: `tests/test_real_tools.py`.
