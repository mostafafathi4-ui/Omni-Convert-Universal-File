# E2E Report (PHASE-16)

## Current status (2026-12-31)

- End-to-end coverage is now in `omnifile/tests/test_e2e.py` (real subprocess
  CLI, isolated config/XDG/cwd), `tests/test_simulation.py` and
  `tests/test_fault_injection.py` (crash, signal, DB lock, ENOSPC, resume).
- New in the 2026-12-31 pass: full `capabilities -> inspect -> convert ->
  verify -> report` flow and corrupted-output verify exit 5; nested batch
  `cancel -> resume -> report`; config-change refusal on resume (`CONFIG_CHANGED`,
  exit 4); recovery after a simulated crash between publish and store commit;
  CLI rebuild after output corruption. Details and evidence paths are in
  `docs/reports/TEST_EXECUTION.md` (2026-12-31 section) and the readiness
  ledger (`H12-T03`, `H06-T04`).
- Sections below are earlier passes kept as history.

- Date: 2026-12-26
- Machine: Linux container (gvisor), Python 3.12.3, FFmpeg 7.0.2-static.
- Branch: `freebuff/41ee5608e33fffa80a00ae96` (worktree on base `cc6981bf`, no
  commit made).
- Command: `cd omnifile && uv run --no-sync pytest -q --cov=omnifile`
  -> first pass: **128 passed, 0 failed, 0 skipped** in 57.75 s; line coverage **86%**. Second pass (2026-12-26): **163 passed, 0 failed, 0 skipped**; line coverage **87%**.

## Covered E2E flows (via `tests/test_cli.py`, in-process CLI with isolated config)

| Flow | Evidence |
| --- | --- |
| inspect -> convert -> verify for image | `test_convert_docx_to_markdown_json_and_text`, `test_verify_command` |
| PDF (text) -> Markdown | `test_content_adapter.py::test_pdf_native_pipeline_to_markdown` |
| DOCX/XLSX/PPTX/HTML/MD/CSV/TXT/VTT -> content outputs | `test_content_adapter.py` |
| Multi-step route SRT -> VTT -> MD | `test_multistep_srt_to_markdown` |
| Image matrix + alpha/EXIF/animated/corrupt | `test_image_adapter.py` |
| Audio matrix, video matrix, extraction, options (real FFmpeg) | `test_media_adapter.py` (16 tests run; no skip on this machine) |
| Subtitle SRT/VTT/ASS/SSA | `test_subtitle_adapter.py` |
| Archive ZIP/TAR safety, encrypted ZIP | `test_archive_adapter.py` |
| CSV/TSV/JSON encodings and nested values | `test_textdata_adapter.py` |
| Batch with mixed good/bad files, manifest, collision rename | `test_batch_isolates_failures_and_writes_manifest` |
| Output exists policy, overwrite, rename, input==output refusal | `test_convert_lossy_gating_and_exit_codes`, `test_runner.py` |
| Interruption recovery + resume (reuse valid, rerun missing, reject changed input) | `test_runner.py`, `test_jobs_show_list_resume_cancel_and_report`, `test_jobs_resume_changed_input_exit_code` |
| Cancel token path | `test_cancel_token_is_wired_to_store`, `test_run_tool_cancel_token`, `test_cancelled_token_blocks_runner_before_adapter` |
| JSON report and batch manifest | `test_single_job_persists_report_and_store`, `test_batch_isolates_failures_and_writes_manifest` |
| Error exit codes 2/3/4/5/6 | CLI tests, error catalog |

## Commands run for final checks

```text
cd omnifile
find src tests -name __pycache__ -type d -exec rm -rf {} +
uv run --no-sync pytest -q --cov=omnifile --cov-report=term-missing:skip-covered   -> 128 passed
uv run --no-sync ruff check src tests                                              -> All checks passed
uv run --no-sync ty check src                                                      -> All checks passed
uv run --no-sync python -m tests.generate_corpus ../artifacts/corpus               -> 18 files
uv run --no-sync python ../artifacts/bench/run_benchmark.py                        -> baseline written
uv run --no-sync pip-audit --progress-spinner off                                  -> 1 advisory (Pillow)
UV_NO_SYNC=1 make validate (repo root)                                             -> failed: root prek/dev env missing
```

## Not covered

- Windows 10/11, PowerShell 5.1 (blocked, no Windows machine).
- Real LibreOffice, Pandoc, Calibre, OCRmyPDF/Tesseract, 7z (absent). Their
  adapters pass fake-executable tests only.
- Scanned PDF/OCR, Docling standard PDF profile, Docling image input (models
  and Torch not installed).
- GitHub Actions run (workflow written, never executed on GitHub).

## Wheel and clean install check

```text
uv build
dist/omnifile_engine-0.1.0-py3-none-any.whl
dist/omnifile_engine-0.1.0.tar.gz
uv venv /tmp/omni-wheel-venv --python 3.12
uv pip install --python /tmp/omni-wheel-venv/bin/python dist/omnifile_engine-0.1.0-py3-none-any.whl
# run from /tmp outside the repository with isolated XDG folders:
/tmp/omni-wheel-venv/bin/omnifile formats list --json   -> schema_version 1, pdf first
/tmp/omni-wheel-venv2/bin/omnifile doctor --json        -> version 0.1.0, docling 2.159.2, adapters 11, supported 242
```

## Subprocess E2E and simulation pass (2026-12-28)

- Added `omnifile/tests/test_e2e.py` (4 tests, separate Python process and
  console script, isolated config/XDG/cwd) and
  `omnifile/tests/test_simulation.py` (9 fault-injection tests with fake
  external tools, signals and SIGKILL).
- Full suite: **177 passed, 8 skipped**, 87% line coverage, Ruff/format/ty
  clean. Real tools on `PATH` (Pandoc, 7-Zip, ImageMagick, OCRmyPDF, Calibre):
  5 passed, 3 skipped. Benchmark: 0 unexplained regressions. Wheel built and
  clean-venv install smoke passed from `/tmp`.
- Details, commands and limits: `docs/reports/TEST_EXECUTION.md`.

## Sixth pass - audit and full re-check (2026-12-28)

- Full suite: **180 passed, 8 skipped**, 87% coverage; added multi-column
  reading-order and table-structure test
  (`test_multicolumn_reading_order_and_table_structure`). Real tools on `PATH`:
  5 passed, 3 skipped. Wheel build,
  clean-venv install and `doctor`/`formats`/`convert` CLI smoke passed from
  `/tmp`; benchmark idle run: 0 unexplained regressions. Details:
  `docs/reports/TEST_EXECUTION.md`.

## Seventh pass - strict audit hardening (2026-12-28)

- Full suite: **199 passed, 8 skipped**, 87% coverage, including new property/
  fuzz tests and one more simulation test (a second process refuses to resume a
  live job). Real tools on `PATH`: 5 passed, 3 skipped. Clean-venv wheel smoke
  from `/tmp` passed (`doctor`, PNG -> BMP, `verify`). Benchmark RSS +2.3%; time
  comparisons were noisy on the shared VM (recorded truthfully in
  `TEST_EXECUTION.md`). Defects, fixes and remaining limits:
  `docs/reports/AUDIT_2026-12-28.md`.
