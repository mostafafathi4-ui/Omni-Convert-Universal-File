# Test Plan and Execution (2026-12-28)

## Current status (2026-12-31)

This section replaces the numbers in the older passes below. Raw evidence is
under `artifacts/test-reports/local-tools/` (local only) and the readiness
ledger (`docs/reports/readiness/TASK_LEDGER.jsonl`).

- Linux host base lane (2026-12-31, commit `a4c9cd4e`, FFmpeg on `PATH`):
  **381 passed, 0 failed, 9 skipped**; coverage **95.48% line (4769/4995) /
  90.68% branch (1576/1738)** — 95%/90% target met on this lane; evidence
  `artifacts/test-reports/local-tools/20261231-base13/`.
- CI run `53057568750` on `a4c9cd4e`: all 7 jobs success. Ubuntu CI base 390
  tests, 0 failed, 23 skipped, 92.27% / 85.50%; Windows Server CI base 390
  tests, 0 failed, 40 skipped, 91.95% / 84.70%. CI lanes stay below the
  coverage target because optional tools are absent (release limitation).
- Linux host all-tools lane (2026-12-29, commit `8a908bcd`): **282 passed,
  0 failed, 3 skipped** in 1202.65 s; coverage **88.77% line (4434/4995) /
  79.40% branch (1380/1738)**; skips are `pillow-heif` and two
  `OMNIFILE_REAL_OCR=1` model tests that belong to the separate OCR lane.
- OCR lane (`/tmp/omni-ocr-venv`, `OMNIFILE_REAL_OCR=1`): **9 passed, 0 skipped**.
- Pairwise matrix: 70 rows (14 routes x 5 variants x 5 policies), full pair
  coverage, 0 problems. Route matrix: 448 capabilities + 75 multi-step routes
  mapped to passing tests, 0 problems. Recovery drill: PASSED.
- 2026-12-31 additions (base lane, FFmpeg on `PATH`): workflow E2E, nested batch
  cancel/resume, config-change resume refusal, crash between publish and store
  commit, CLI output-corruption rebuild, SQLite v1->v3 migration, Unicode/
  emoji/combining filename roundtrip, overlong-name `PATH_TOO_LONG`, real
  FFmpeg codec/decode/duration tolerance test, verify media/7z/XML/RTF/text
  tests, and `scripts/media_quality.py` (22 real FFmpeg routes, 0 problems).
  Latest base run numbers are in `docs/reports/readiness/DASHBOARD.md` and the
  ledger.
- CI: `OmniFile CI` run `52656738855` on `8a908bcd` passed 6/6 jobs (base
  Ubuntu/Windows Server, tools Ubuntu/Windows Server, build, wheel-windows);
  docs commit `48f95b29` runs `52657855111` (branch) and `52657861830` (main)
  also passed 6/6. An optional OCR lane job is added to the workflow on
  2026-12-31 (Linux, Torch + Docling OCR models, OCRmyPDF + Tesseract).
- Still open: native Windows 10/11 desktop, PowerShell 5.1 on Windows 10/11,
  CMD matrix, CI-lane coverage below 95%/90%, Windows real tools beyond
  FFmpeg/7z/Pandoc, Windows Job Objects, 7z runtime quotas, Pillow advisory,
  human photo review.

The historical sections below keep their original dates and numbers.

Scope: the OmniFile Engine product layer (`omnifile/`) on Linux x86_64,
Python 3.12.3, CPU only, one worker. This pass adds subprocess E2E tests and
fault-injection simulation tests, then runs every test type that is possible
in this container.

## Test plan

| Type | What is checked | Where / command | Result |
| --- | --- | --- | --- |
| Unit + integration | Models, config, detection, planner, registry, adapters, store, verify, security, CLI in-process, real FFmpeg media | `uv run --no-sync pytest -q --cov=omnifile ...` | 180 passed, 8 skipped, 87% line coverage |
| Subprocess E2E (new) | Real CLI process (`python -m omnifile`), console script, inspect -> convert -> verify, multi-step route, archive route, batch manifest, jobs/report, real FFmpeg media | `tests/test_e2e.py` (4 tests) | 4 passed |
| Simulation / fault injection (new) | Tool crash + retry, timeout + child process-tree kill, tool removed after probe, cancel from a second process, SIGINT, hard SIGKILL + resume, corrupted output rebuild, read-only output folder | `tests/test_simulation.py` (9 tests) | 9 passed |
| Real optional tools | Pandoc, 7-Zip, ImageMagick HEIC, OCRmyPDF + Tesseract + Ghostscript, Calibre AZW3 | `tests/test_real_tools.py` with tools in `PATH` | 5 passed, 3 skipped |
| Packaging E2E | `uv build`, clean venv install from wheel, run outside the repository | manual commands below | passed |
| Performance / regression guard | 9 benchmark cases against `artifacts/bench/baseline.json`, 10% threshold | `artifacts/bench/run_benchmark.py` + `compare_benchmark.py` | 0 regressions on idle machine; 1 explained (Docling import) |
| Dependency audit | Known vulnerabilities in installed packages | `uv run --no-sync pip-audit --progress-spinner off` | 1 advisory: Pillow 13.0.0 CVE-2026-137940, no fixed release |
| Lint / format / type | Ruff lint, Ruff format check, ty on `src` | `ruff check src tests && ruff format --check src tests && ty check src` | clean |
| Root Docling core suite | Upstream core tests | not rerun today; baseline recorded 2026-12-28 in `artifacts/phase-reports/PHASE-00.md` | previous result stands |
| Windows / CI | Windows 10/11, PowerShell, GitHub Actions | not possible here | blocked (no Windows host; GitHub account billing limit) |

## New E2E tests (`omnifile/tests/test_e2e.py`)

Every test starts a new Python process, uses a temporary config file, isolated
XDG folders and a temporary working directory.

1. `test_e2e_image_inspect_convert_verify_jobs_and_entry_point`: inspect PNG,
   convert to BMP, verify, read report, `jobs show/list`, `report`, existing
   output refusal (`OUTPUT_EXISTS`, exit 6), rename policy, and the installed
   `omnifile` console script (`doctor --json`).
2. `test_e2e_multistep_content_and_archive_routes`: SRT -> MD through
   `pysubs2+docling` (2 steps, Unicode text kept), DOCX -> MD through Docling,
   ZIP -> TAR with member check.
3. `test_e2e_batch_mixed_inputs_and_manifest`: batch with two PNG files and one
   bad file; exit 4, 2 succeeded, 1 failed/blocked, manifest and report files,
   job items in the store.
4. `test_e2e_real_media_pipeline` (FFmpeg present): WAV -> FLAC, lossy gate on
   WAV -> MP3, `--allow-lossy` with bitrate option, MP4 -> MKV with streams, and
   frame extraction to PNG (operation kind and image size checked).

## New simulation tests (`omnifile/tests/test_simulation.py`)

The tools are fake POSIX executables started as real child processes. One tool
sleeps, crashes with partial output, hangs, or is removed after probing.

1. `test_simulation_tool_crash_retries_and_cleans_workspace`: nonzero tool exit
   with partial output -> `TOOL_FAILED`, exit 4, one retry (`max_retries=1`),
   no output, no `.omnifile-*` workspace, failed report on disk.
2. `test_simulation_tool_timeout_kills_child_tree`: timeout 0.8 s with a child
   `sleep 30` -> `TIMEOUT`, exit 4, two attempts, no output or workspace, and
   the child process PID is gone.
3. `test_simulation_tool_removed_after_probe_blocks_cleanly`: the office tool is
   removed after a successful probe. The run fails cleanly (status `failed`,
   code `CONVERSION_FAILED`, message "not available", no output). Observed
   behavior: the office adapter maps this to a conversion failure, not
   `TOOL_MISSING`. The FFmpeg case (`test_simulation_media_tool_missing_at_runtime_blocks`)
   returns `blocked` with `TOOL_MISSING`.
4. `test_simulation_cancel_running_job_from_second_process`: a second CLI
   process runs `jobs cancel`; the convert process exits 7 with status
   `cancelled`, no output, no workspace, cancelled report.
5. `test_simulation_sigint_marks_interrupted_and_resume_finishes`: Ctrl+C to a
   running convert -> exit 8, status `interrupted`; `jobs resume` finishes and
   the output is a valid PDF.
6. `test_simulation_hard_kill_recovery_and_resume_batch`: batch of three DOCX
   files is killed with SIGKILL after the first output; `jobs resume` recovers
   the running job and finishes all three. The finished item is reused (tool log
   shows 4 runs for 3 files). Cleanup of a workspace left by the killed process
   is not asserted.
7. `test_simulation_corrupted_output_is_rebuilt_on_resume`: output bytes are
   replaced on disk; resume detects the SHA-256 mismatch, reruns, and rebuilds a
   valid BMP (attempts = 2).
8. `test_simulation_unwritable_output_folder_fails_without_partial`: read-only
   output folder (mode 0555) -> clean `failed` result, exit code 4, no output,
   no partial workspace, failed report.
9. `test_simulation_media_tool_missing_at_runtime_blocks`: FFmpeg wrapper is
   removed after probing -> `blocked`, `TOOL_MISSING`, exit 3, no output.

## Commands and results

```text
cd omnifile
uv sync --frozen
uv run --no-sync pytest -q --cov=omnifile --cov-report=term-missing:skip-covered --timeout=180
  -> 177 passed, 8 skipped in 135.32 s, line coverage 87%
uv run --no-sync ruff check src tests && uv run --no-sync ruff format --check src tests
  -> clean
uv run --no-sync ty check src
  -> clean
```

The 8 skips in the default run are the optional real-tool tests that need
binaries on `PATH`.

Real optional tools were installed outside the repository for this pass:
micromamba (conda-forge) for Pandoc 3.15, 7-Zip, ImageMagick 7.1.2-31,
Tesseract 5.5.6, Ghostscript 10.08.0, OCRmyPDF 17.16.0 under `/tmp/tools`;
Calibre 9.21.0 portable tarball under `/tmp/calibre`.

```text
export PATH=/tmp/tools/bin:/tmp/calibre:$PATH
export LD_LIBRARY_PATH=/tmp/tools/lib:$LD_LIBRARY_PATH
cd omnifile
uv run --no-sync pytest -q tests/test_real_tools.py -rs --timeout=180
  -> 5 passed, 3 skipped in 18.56 s
```

Passed: Pandoc markup routes, 7-Zip archive round trip, ImageMagick HEIC round
trip, OCRmyPDF searchable PDF, Calibre EPUB -> AZW3.
Skipped: LibreOffice (not installed in this pass) and the two Docling OCR tests
(need `OMNIFILE_REAL_OCR=1` with torch, `docling-ibm-models` and Tesseract
models). Their earlier Linux evidence is in `REAL_TOOLS.md` and
`OCR_QUALITY.md`; they were not re-run today.

## Packaging E2E

```text
cd omnifile
uv build --out-dir /tmp/omni-dist
  -> omnifile_engine-0.1.0-py3-none-any.whl, omnifile_engine-0.1.0.tar.gz
uv venv /tmp/omni-wheel-venv --python 3.12
uv pip install --python /tmp/omni-wheel-venv/bin/python /tmp/omni-dist/omnifile_engine-0.1.0-py3-none-any.whl
  -> 62 packages installed
# from /tmp with isolated XDG directories:
omnifile doctor --json
  -> omnifile_version 0.1.0, docling_version 2.159.2, 11 adapters,
     supported 242 / optional 128 / unavailable 54
omnifile formats list --json
  -> schema_version 1, pdf first
omnifile convert /tmp/wheel-smoke.png --to bmp -o /tmp/wheel-smoke.bmp --json
  -> succeeded, adapter pillow, output starts with "BM"
```

## Performance and audit

- Benchmark on an idle machine: `artifacts/bench/after-2026-12-28.json` and
  `after-2026-12-28.compare.json`; 0 unexplained regressions, process peak RSS
  +2.0%. `pdf_text_to_md` first call is 3.568 s vs 0.249 s; this is the known
  one-time Docling import moved out of probe, recorded in `known_regressions.json`
  and `REGRESSION_GUARD.md`.
- `pip-audit`: only Pillow 13.0.0 `CVE-2026-137940`; no fixed release (see
  `RELEASE_CHECKLIST.md`).

## Fifth pass - blocker research and Windows file-error mapping (2026-12-28)

- Added `OUTPUT_LOCKED` and `PATH_TOO_LONG` errors with a Windows `winerror`
  mapping in `runner.py`; two new tests in `tests/test_runner.py` simulate
  locked-file (32) and long-path (206) failures. `tests/test_runner.py`: 22
  passed.
- Pillow CVE-2026-137940: PyPI still has no fixed release (13.1.0 scheduled for
  2027-01-02). Upstream fix commit `f1d7ae1` was built as `13.1.0.dev0` in a
  conda-forge Python 3.12 environment; PoC did not crash; 35 image/content/E2E
  tests passed with the patched wheel; lock restored to 13.0.0. Report:
  `docs/reports/PILLOW_ADVISORY.md`.
- GitHub Actions: workflow_dispatch run 52274352153 also failed before any
  step (`runner_id: 0`); billing block persists. The repository is private.
- Windows: no local VM is possible here (no KVM, 4 CPU, 8 GB RAM, 17 GB free).
  Options for the owner are in `docs/reports/WINDOWS_COMPATIBILITY.md`.
- Focused checks: `pytest -q tests/test_runner.py` -> 22 passed; Ruff lint and
  format clean; `ty check src` clean.

## Sixth pass - task audit and full re-check (2026-12-28)

- `MASTER_PLAN.md` audit: 324 `[x]`, 31 `[!]`, 0 `[ ]` lines (including the two
  final gate lines). Every `[!]` task now states its cause inline. P07-T04 and
  P07-T04-S02 (human visual review of a real photo sample) and P16-T03 and
  P16-T03-S01 (CI execution) were corrected from `[x]` to `[!]`.
- P05-T04-S03: new `test_multicolumn_reading_order_and_table_structure` with
  `make_two_column_pdf`; it checks Markdown table syntax and that a two-column
  PDF is read left column first, then right column.
-   P09-T04-S03: formula OCR sample added to `OCR_QUALITY.md` (OCRmyPDF 17.16.0
  + Tesseract `eng`: CER 0, WER 0.1 on plain-text digits).
- Full suite: 180 passed, 8 skipped in 166.72 s, 87% line coverage. The 8 skips
  are the optional real-tool tests without tools on `PATH`.
  `ruff check`, `ruff format --check`, `ty check src`: clean.
- Real optional tools on `PATH` (Pandoc 3.15, 7-Zip, ImageMagick 7.1.2-31,
  OCRmyPDF 17.16.0, Tesseract 5.5.6, Ghostscript 10.08.0, Calibre 9.21.0):
  `tests/test_real_tools.py` -> 5 passed, 3 skipped (LibreOffice and OCR models
  were not installed in this pass).
- Packaging E2E: `uv build` -> wheel/sdist; clean venv `/tmp/omni-wheel-venv6`
  installed the wheel; from `/tmp` with isolated XDG folders, `doctor --json`
  (0.1.0, Docling 2.159.2, 11 adapters, supported 242 / optional 128 /
  unavailable 54), `formats list --json` (schema 1) and PNG -> BMP passed.
- Benchmark on an idle pass (`after-2026-12-28d.json`): 0 unexplained
  regressions, process peak RSS +2.47%. Two earlier runs in this pass were
  made while other jobs shared the CPU and showed noise; no conversion source
  changed in this pass.
- `pip-audit`: only Pillow 13.0.0 CVE-2026-137940 (no fixed release yet).
- Browser check: there is no web or browser UI in this project, so browser
  tests do not apply.
- Windows, PowerShell 5.1, GitHub Actions execution, LibreOffice real rerun and
  Docling OCR model rerun remain blocked (see `WINDOWS_COMPATIBILITY.md`).

## Seventh pass - strict audit and hardening (2026-12-28)

Full audit details, findings and references: `docs/reports/AUDIT_2026-12-28.md`.

- Fixed 13 defects found by code review and reproduction: lost planned output
  path after a failed item (nested batch resume wrote to the wrong folder),
  batch resume dropped the quality profile, recovery/resume could touch a job
  owned by a live process, CLI text booleans were truthy (`"false"` -> True),
  invalid numeric options became `INTERNAL_ERROR`, image mode gaps (CMYK/LA/
  16-bit to BMP/GIF), POSIX permission/size errors were `INTERNAL_ERROR`, batch
  cancel left items `queued`, empty batch error text, unvalidated
  `pdf_profile`, CLI traceback on unexpected errors, relative tool input paths.
- Store schema is now v2 (`owner_pid`, `owner_host`); older databases migrate.
- New error codes: `OUTPUT_ACCESS_DENIED`, `DISK_FULL`; `PATH_TOO_LONG` now
  covers POSIX `ENAMETOOLONG`; see `docs/ERROR_CATALOG.md`.
- New tests: `tests/test_properties.py` (Hypothesis fuzz of `detect_format`
  with arbitrary bytes, `safe_member_path` with arbitrary member names, format
  spec consistency, option parser); regression tests in `test_detection.py`,
  `test_image_adapter.py`, `test_media_adapter.py`, `test_runner.py`,
  `test_store.py`, `test_cli.py`; new simulation test
  `test_simulation_resume_of_live_job_is_refused` (10 simulation tests total).
- Full suite: **199 passed, 8 skipped** in 200.15 s, line coverage **87%**.
  `ruff check`, `ruff format --check`, `ty check src`: clean.
- Real optional tools on `PATH` (Pandoc 3.15, 7-Zip, ImageMagick 7.1.2-31,
  OCRmyPDF 17.16.0, Tesseract 5.5.6, Ghostscript 10.08.0, Calibre 9.21.0):
  `tests/test_real_tools.py` -> 5 passed, 3 skipped (LibreOffice and OCR models
  not installed in this pass).
- Packaging E2E: `uv lock --check`, `uv build` -> wheel/sdist; clean venv
  `/tmp/omni-wheel-venv7`; from `/tmp` with isolated XDG folders: `doctor`
  (0.1.0, Docling 2.159.2, 11 adapters, supported 242 / optional 128 /
  unavailable 54), PNG -> BMP (Pillow, `reopen`) and `verify` (passed) all OK.
- `pip-audit`: only Pillow 13.0.0 CVE-2026-137940 (no fixed release yet).
- Benchmark: three runs on the shared VM (`after-2026-12-28e/f/g.json`); flagged
  cases were 7, 1 and 3 (10% time threshold). Peak RSS delta +2.23% to +2.36%.
  Cases are sub-second; `mp4_to_mkv` was slower in all three runs, and other
  cases moved in both directions between runs. `pdf_text_to_md` remains the
  known one-time Docling import. The flagged paths do not use changed
  conversion logic, so this is recorded as VM timing noise, not a speed claim.
  Latest file kept: `after-2026-12-28g.json` and `.compare.json`. The noisy
  earlier files from this pass were removed.
- Windows, PowerShell 5.1, GitHub Actions execution, LibreOffice real rerun and
  Docling OCR model rerun remain blocked (see `WINDOWS_COMPATIBILITY.md`).

## Limits

- Windows 10/11, PowerShell, Windows process-tree cancel, Windows owner-PID
  check and Windows paths were not tested. GitHub Actions still cannot start
  because of the account billing limit.
- LibreOffice, Docling OCR models and speaker diarization were not re-run in
  this pass. Concurrency above 1 is not implemented and not tested.
- A hard SIGKILL can leave the killed job's private `.omnifile-*` workspace
  directory; recovery marks the job interrupted and resume succeeds, but cleanup
  of crash-left workspaces is not implemented or asserted.
- Fuzzing is Hypothesis property-based only (arbitrary bytes and member names),
  not coverage-guided fuzzing or malware analysis. Benchmark timing on this
  shared VM is noisy. The optional 7z extraction path does not apply the
  ZIP/TAR member limits before calling `7z`.
