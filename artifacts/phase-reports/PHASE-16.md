# PHASE-16 — E2E, acceptance matrix and release

Branch: `freebuff/41ee5608e33fffa80a00ae96` (base `cc6981bf`)
Date: 2026-12-26
Machine: Linux container (gvisor), Python 3.12.3, CPU only, single worker.

## 1. Tasks done / not done / blocked
- Done: acceptance matrix snapshot from the live registry: `docs/reports/ACCEPTANCE_MATRIX.md` (414 rows; adapter, version, lossiness, metadata, validation level, status, verified, test ID). `Capability.validation_level` is now set by each adapter via `build_capability`.
- Done: E2E flows in `tests/test_cli.py`, `tests/test_runner.py`, `tests/test_content_adapter.py`, `tests/test_media_adapter.py`; report `docs/reports/E2E_REPORT.md`.
- Done: README (install, commands, limits, troubleshooting, resume, Windows notes), CHANGELOG, SBOM, notices, provenance, error catalog, threat model, release checklist `docs/reports/RELEASE_CHECKLIST.md`.
- Final checks (Linux): 128 passed, 0 failed, 86% coverage; Ruff clean; ty clean; 18-file synthetic corpus generated (ignored by Git).
- Done: `uv build` -> wheel and sdist; wheel installed in a new venv and the `omnifile` entry point ran from outside the repo (`formats list --json`, `doctor --json`: 0.1.0, Docling 2.159.2, 10 adapters, 220 supported). `Capability` now stores `validation_level`.
- Not done: GitHub Actions run, release tag/push. Release decision: not ready for public release.
- Blocked before release: Windows run, real optional tools, OCR/scanned PDF with models, Pillow advisory CVE-2026-137940.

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
- P16-T01-S02: enforced and tested (supported => adapter, version, test id, validation level, lossiness present; `last_verified_version` equals probe version).
- P16-T05-S03: wheel and sdist rebuilt with `uv build`; installed into a new venv `/tmp/omni-wheel-venv2`; from `/tmp`, `omnifile formats list --json`, `omnifile doctor --json` (11 adapters, supported 242 / optional 128 / unavailable 54) and `omnifile convert PNG->BMP` succeeded with validation `reopen`.
- Test suite: 163 passed, 87% line coverage, Ruff and ty clean. Sanitized docs updated: README, CHANGELOG, ERROR_CATALOG, ACCEPTANCE_MATRIX, BENCHMARK, REGRESSION_GUARD, IMAGE_QUALITY.
- Still open: Windows runs, CI execution on GitHub, real optional tools, OCR/model-based routes, Pillow advisory CVE-2026-137940, release tag (P16-T05-S04).

## Real tools pass (2026-12-27)
- Optional tools installed under `/tmp` and tested with real files: LibreOffice 25.8.6.2, Pandoc 3.15, Calibre 9.21.0, OCRmyPDF 17.16.0, Tesseract 5.5.6, Ghostscript 10.08.0, ImageMagick 7.1.2-31, 7-Zip 26.06, Docling standard/OCR (torch CPU, docling-ibm-models, rapidocr, tesseract_cli).
- `omnifile doctor --json` with all tools: 11 adapters available, supported 242 / optional 206 / unavailable 0. Without tools: 242 / 128 / 54.
- New tests: `tests/test_real_tools.py` (8 tests: 7 auto-detect, 2 need `OMNIFILE_REAL_OCR=1`), all passed in this environment; hermetic suite still passes without tools.
- New reports: `docs/reports/REAL_TOOLS.md`, `docs/reports/OCR_QUALITY.md`. MASTER_PLAN counts: 324 `[x]`, 31 `[!]`, 0 `[ ]`.
- Still blocked: Windows 10/11 runs, PowerShell, UNC/long paths, Windows process-tree cancel, Xberg Windows/Rust build test, GitHub Actions execution, Docling video pipeline, Pillow CVE-2026-137940, release tag (P16-T05-S04), root Docling dev test baseline.

## Third pass (2026-12-28)
- P08-T04-S03 closed: Docling video pipeline tested for transcription and frame sampling (`docs/reports/REAL_TOOLS.md`). `P08-T04` parent is now `[x]`.
- CI run 52080998630 (commit `6468c989`) did not start any job: GitHub reports the account billing/spending limit. `.github/workflows/omnifile-ci.yml` stays correct and unchanged; `P02-T04-S01/S02` stay `[!]`.
- Pillow advisory `GHSA-rr9w-vmjp-9cg9` (`CVE-2026-137940`): latest PyPI release 13.0.0 is the last affected version; no fixed release exists. `P13-T04-S02` stays `[!]`.
- Root core test baseline (P00-T04-S01) recorded in `artifacts/phase-reports/PHASE-00.md`; `P00-T04` is now `[x]`. MASTER_PLAN counts: 328 `[x]`, 27 `[!]`, 0 `[ ]`.
- Still blocked: Windows 10/11 runs, PowerShell, UNC/long paths, Windows process-tree cancel, GitHub Actions execution, Pillow CVE-2026-137940, release tag (`P16-T05-S04`).

## Fourth pass - E2E and simulation tests (2026-12-28)
- Added `omnifile/tests/test_e2e.py` (4 subprocess E2E tests) and `omnifile/tests/test_simulation.py` (9 fault-injection tests: tool crash/timeout/missing, cancel from another process, SIGINT, SIGKILL recovery and resume, corrupted output, read-only output folder).
- Full suite: 177 passed, 8 skipped, 87% line coverage; Ruff/format/ty clean.
- Real tools re-checked on Linux with Pandoc 3.15, 7-Zip, ImageMagick 7.1.2-31, Tesseract 5.5.6, Ghostscript 10.08.0, OCRmyPDF 17.16.0 and Calibre 9.21.0: 5 passed, 3 skipped (LibreOffice and Docling OCR models not installed in this pass).
- Packaging E2E: wheel/sdist built; wheel installed into a clean venv (62 packages); `doctor --json`, `formats list --json` and PNG -> BMP from `/tmp` passed. Benchmark on idle machine: 0 unexplained regressions (peak RSS +2.0%). `pip-audit`: only Pillow CVE-2026-137940 (no fixed release).
- Report: `docs/reports/TEST_EXECUTION.md`. MASTER_PLAN counts unchanged: 328 `[x]`, 27 `[!]`, 0 `[ ]`. Limits: Windows, GitHub Actions (billing), LibreOffice/OCR rerun, cleanup of crash-left temp workspace.

## Fifth pass - blocker research and solutions (2026-12-28)
- GitHub Actions: workflow_dispatch run 52274352153 (commit `ec432e6f`) failed before any step, `runner_id: 0`, same billing/spending-limit block; repository is private. `P02-T04-S01/S02` stay `[!]`.
- Windows: no local option (no `/dev/kvm`, 4 CPUs, 8 GB RAM, 17 GB free, no Windows image). Free OSS Windows CI (AppVeyor, Cirrus CI) needs owner sign-in; GitHub Actions works again after the owner fixes Billing & Licensing; a Windows PC or self-hosted runner is the other option. Details in `docs/reports/WINDOWS_COMPATIBILITY.md`. Windows file errors now map to clear errors: `OUTPUT_LOCKED` (winerror 5/32/33) and `PATH_TOO_LONG` (winerror 206), unit-tested on Linux with simulated winerror values (`tests/test_runner.py`, 22 passed). Windows tasks stay `[!]` until a real Windows run exists.
- Pillow CVE-2026-137940: PyPI latest is still 13.0.0; fixed 13.1.0 is scheduled for 2027-01-02. Upstream fix commit `f1d7ae1` was built as `13.1.0.dev0`, the PoC did not crash, and 35 image/content/E2E tests passed; lock restored to 13.0.0. `P13-T04-S02` stays `[!]`; report `docs/reports/PILLOW_ADVISORY.md`.
- Release tag `P16-T05-S04` still waits for the full gate.
- MASTER_PLAN counts unchanged: 328 `[x]`, 27 `[!]`, 0 `[ ]`.

## Sixth pass - audit, full re-check and push to main (2026-12-28)
- Audited every task line in `MASTER_PLAN.md` and added an inline cause (`علت: ...`) to all `[!]` tasks.
- Corrected four task lines from `[x]` to `[!]`: `P07-T04` and `P07-T04-S02` (human visual review of a real photo sample not done), `P16-T03` and `P16-T03-S01` (GitHub CI never started because of the account billing block). Counts: 324 `[x]`, 31 `[!]`, 0 `[ ]` (including two gate lines).
- Closed the evidence gap for `P05-T04-S03` with `test_multicolumn_reading_order_and_table_structure`; added formula OCR measurement for `P09-T04-S03` in `OCR_QUALITY.md`.
- Full suite: 180 passed, 8 skipped, 87% coverage; Ruff/format/ty clean; real tools on `PATH` 5 passed, 3 skipped; wheel build and clean-venv CLI smoke passed; benchmark idle run 0 unexplained regressions (peak RSS +2.47%). `pip-audit`: Pillow CVE-2026-137940 only.
- No web UI exists, so browser testing does not apply.
- Pushed the branch work to the GitHub `main` branch as requested. Tag and Release are not created; the Windows, CI and Pillow gates stay open (`RELEASE_CHECKLIST.md`).

## Seventh pass - strict audit and hardening (2026-12-28)
- Audited the full product layer against CLI contract, untrusted-document, path-traversal and fuzzing guidance; reproduced and fixed 13 defects (lost output path on failure, batch resume profile, live-owner recovery race, text booleans, option errors, image modes, POSIX error codes, batch cancel, empty batch, `pdf_profile`, CLI traceback, tool path resolution).
- Added store schema v2 (`owner_pid`, `owner_host`), `OUTPUT_ACCESS_DENIED`, `DISK_FULL`, property/fuzz tests and one simulation test for live-job resume refusal.
- Full suite: 199 passed, 8 skipped, 87% coverage; Ruff/format/ty clean. Real tools: 5 passed, 3 skipped. Packaging E2E with `/tmp/omni-wheel-venv7`: doctor, PNG -> BMP and verify passed. `pip-audit`: only Pillow CVE-2026-137940.
- Benchmark: peak RSS +2.23% to +2.36%; shared-VM timing was noisy (three runs flagged 7, 1 and 3 sub-second cases; `pdf_text_to_md` is the known Docling import). Recorded as noise, not a speed claim.
- Reports: `docs/reports/AUDIT_2026-12-28.md`, `docs/reports/TEST_EXECUTION.md`. Windows, CI and Pillow gates remain open; no tag or release.
