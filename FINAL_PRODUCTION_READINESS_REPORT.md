# OmniFile Engine — Final Production Readiness Report

Date: 2026-12-31 (UTC), eighth readiness pass
Plan: [MASTER_PRODUCTION_READINESS_PLAN.md](MASTER_PRODUCTION_READINESS_PLAN.md)
Candidate commit: `a4c9cd4e` on `freebuff/41ee5608e33fffa80a00ae96`
(synced to `main`; baseline `2b758006`; earlier code commits `63abd198`,
`a8f15313`, `80149b0d`, `c6b159a3`, `2f5b0433`, `82ca7294`;
eighth-pass code commits `af737dbb`, `a4c9cd4e`).
Repository: https://github.com/mostafafathi4-ui/Omni-Convert-Universal-File
CI run for `a4c9cd4e`: https://github.com/mostafafathi4-ui/Omni-Convert-Universal-File/actions/runs/53057568750
(branch); earlier run `52947868526` on `82ca7294` (branch; main run
`52947916843`); earlier run `52911156734` on `c6b159a3`,
`52907977078` / `52907997169` on `a8f15313`; see
`.github/workflows/omnifile-ci.yml`; 7 CI jobs including the optional OCR
lane.

## 1. Verdict

**Overall: NOT_READY for general production release.** The Linux host base
suite with FFmpeg on candidate `a4c9cd4e` passes **381 tests, 0 failed,
9 skipped**, with **95.48% line (4769/4995) / 90.68% branch (1576/1738)**
coverage, so the H14-T04 coverage target (line >= 95%, branch >= 90%) is met
on this lane. Ubuntu CI base passes 390 tests (0 failed, 23 skipped,
92.27% / 85.50%) and Windows Server CI base passes 390 tests (0 failed,
40 skipped, 91.95% / 84.70%); both CI lanes stay below the coverage target
because optional tools are absent there, and this is recorded as a release
limitation. The Linux host all-tools lane on `8a908bcd` passes 282 tests,
0 failed, 3 skipped, and the optional OCR job passes its 3 real OCR tests.
Windows 10 and Windows 11 desktop gates (G3, G4) are **BLOCKED**. Pillow
CVE-2026-137940 has no fixed release; Windows Job Objects, 7z runtime quotas,
Windows real tools and the human photo review remain open. See
[RELEASE_GATE.json](docs/reports/readiness/RELEASE_GATE.json) and
[COVERAGE.md](docs/reports/readiness/COVERAGE.md).

| System | Status | Basis |
| --- | --- | --- |
| Linux host + Ubuntu CI | READY_WITH_LIMITATIONS | Host base lane (`a4c9cd4e`): 381 passed / 9 skipped / 0 failed, 95.48% line / 90.68% branch; host all-tools lane (`8a908bcd`): 282 passed / 3 skipped, 88.77%/79.40%; media matrix 22 routes 0 problems; pairwise 70 rows full coverage 0 problems; recovery drill PASSED; OCR lane 9/9 local and CI job success on `a4c9cd4e`; route matrix 448 capabilities + 75 multi-step routes, 0 problems; Ubuntu CI base (`a4c9cd4e`) success (390 tests, 23 skipped, 92.27%/85.50%) |
| Windows Server 2025 CI (`windows-latest`) | READY_WITH_LIMITATIONS | Base on `a4c9cd4e` success (390 tests, 0 failed, 40 skipped, 91.95%/84.70%); tools-windows on `a4c9cd4e` success; wheel-windows clean venv with Persian+space path, convert/batch/verify/report, sdist install and uninstall/reinstall passed. **Not Windows 10/11 desktop.** |
| Windows 10 desktop (G3) | BLOCKED / UNVERIFIED | No native host; see section 8 |
| Windows 11 desktop (G4) | BLOCKED / UNVERIFIED | No native host; see section 8 |
| Wine lane | FAILED | `wineboot` hangs under gVisor; no Windows result claimed |

## 2a. Changes in the eighth pass (commits `af737dbb`, `a4c9cd4e`)

1. **Runner and CLI edge tests (H14-T04)** — new
   `omnifile/tests/test_runner_edges.py` (12 tests) and one new test in
   `omnifile/tests/test_cli.py` use a fake route plan and fake adapter to
   cover runner error paths: unregistered adapter, empty/missing adapter
   output, validation failure, content/target mismatch, lossy gate, publish
   race in single and batch jobs, auxiliary outputs outside the workspace and
   existing auxiliary destinations, keep_temp workspaces, workspace creation
   OSError mapping, input validation (folder, empty, oversize, unknown
   content, directory output), batch scan filters/symlink/`scandir` failure,
   duplicate stems, all-blocked status, batch KeyboardInterrupt, resume
   errors (unknown job, no items, missing input, changed config hash),
   resume single/batch outcomes (rerun, missing input, changed input, cancel,
   KeyboardInterrupt, unexpected error, missing output path), `_error_result`
   status mapping, publish/unique-path helpers, store owner helpers and a
   corrupt request row. CLI branches cover default artifacts dir, doctor
   fallbacks, undetected capabilities path, no-match filter, inspect text and
   deduped targets, convert warning print, batch exit codes and printer,
   empty jobs list, jobs show/cancel text, report without file, batch resume
   print, verify error print, usage error details, console fallback and
   SIGTERM handler. Base lane coverage rose from 93.31% / 86.31% to
   **95.48% line (4769/4995) / 90.68% branch (1576/1738)**; no pragma,
   exclusion or mock was added or removed. Missing branches with reasons:
   [COVERAGE.md](docs/reports/readiness/COVERAGE.md).
2. **Lint/format follow-up (`a4c9cd4e`)** — the first CI run on `af737dbb`
   failed only the Ruff format check of the new tests; `a4c9cd4e` applies
   the format and lint fixes. Run `53057568750` passes all 7 jobs.
3. **Coverage gate recorded (H14-T04 PASSED, G7 PARTIAL)** — the Linux base
   lane meets the 95%/90% target. Ubuntu CI (92.27% / 85.50%) and Windows
   Server CI (91.95% / 84.70%) stay below it because optional tools are absent
   there; this is recorded as a release limitation. Overall verdict stays
   NOT_READY.

## 2b. Changes in the seventh pass (commits `2f5b0433`, `82ca7294`)

1. **Edge contract tests (H14-T04)** — new `omnifile/tests/test_contract_edges.py`
   (47 tests) and `omnifile/tests/test_adapter_edges.py` (10 tests) cover
   verification verdicts (ODF/EPUB/Kindle/RTF/7z/ImageMagick identify/archive
   errors), 7z listing parser and extracted-tree security checks, ZIP/TAR
   extraction warnings and limits, text encoding and JSON/CSV edge inputs,
   content adapter validation verdicts and OCR backend options, subtitle/image/
   media validation failures, base helper error paths and runner exit-code
   mapping. Base lane coverage rose from 88.67% / 79.06% to **93.31% line
   (4661/4995) / 86.31% branch (1500/1738)**; no exclusions added.
2. **Simulation hang timing fix** — the fake LibreOffice `mode=hang` tool now
   sleeps 60 s instead of 10 s. On a loaded host the 10 s sleep finished before
   the second cancellation step, so `test_simulation_resume_of_live_job_is_refused`
   and the cancel-from-second-process test could race. The new duration
   removes the race; no assertion was weakened (10/10 simulation tests passed
   in repeated runs).
3. **Windows fake-tool launcher fix (`82ca7294`)** — the base helper test uses
   `python_tool` for the PATH lookup, so the `probe-tool.cmd` launcher resolves
   on Windows Server. First CI run on `2f5b0433` failed only the Windows base
   and tools jobs on this test; `82ca7294` passes all 7 jobs.

## 2c. Changes in the sixth pass (commits `63abd198`, `a8f15313`)

1. **Media tolerance matrix (H11-T03)** — new `omnifile/scripts/media_quality.py`:
   22 real FFmpeg routes (WAV/MP3/FLAC/AAC/M4A/OGG/Opus, FLAC->WAV PCM byte
   equality, MP4 audio extraction, MP4/MKV/MOV/AVI/WebM video transpose,
   stream copy, PNG/JPG frame extraction) check codec, sample rate, channels,
   frame count, duration within 0.25 s and full decode. Result: 22 rows,
   0 problems; report [MEDIA_QUALITY.md](docs/reports/MEDIA_QUALITY.md).
2. **Crash, migration, E2E and filesystem tests (H06-T04, H12-T03, H07-T02)**
   — new tests: crash between publish and store commit recovered and resumed,
   nested batch cancel -> resume -> nested outputs/manifest/report,
   `CONFIG_CHANGED` resume refusal over CLI, CLI corrupted-output rebuild on
   resume, SQLite v1->v3 migration, Unicode/space/emoji/combining filename
   round-trip, overlong component -> `PATH_TOO_LONG` (POSIX; Windows
   `winerror 206` mapping is tested by simulation), end-to-end
   `capabilities -> inspect -> convert -> verify -> report` with
   verify exit 5 on corrupt output, plus media/7z magic-only, XML/RTF/text/
   subtitle/corrupt-archive verify tests and audio/video tolerance tests.
   The overlong-name test is skipped on Windows (`a8f15313`) because Windows
   Server CI enables long paths and returned a different error; the first CI
   run on `63abd198` failed only on that test and is superseded.
3. **Optional OCR lane in CI (H18-T01)** — `.github/workflows/omnifile-ci.yml`
   adds the `ocr-linux` job (tesseract, ghostscript, ocrmypdf,
   `requirements-ocr.txt` Torch/docling-ibm-models/rapidocr with model cache,
   `OMNIFILE_REAL_OCR=1`, 3 real OCR tests, artifact upload). The lane passed
   on its first run and on `a8f15313`; 7 jobs now in the workflow.
4. **SBOM formats (H13-T03/T04)** — new `omnifile/scripts/generate_sbom.py` and
   committed CycloneDX 1.5
   (`artifacts/sbom/omnifile-engine-0.1.0.cdx.json`) and SPDX 2.3
   (`artifacts/sbom/omnifile-engine-0.1.0.spdx.json`), 90 components/packages
   from `artifacts/sbom/packages.json`; lock unchanged.
5. **Re-audit on 2026-12-31 (H13-T03)** — OSV-Scanner 2.8.1 on `uv.lock`
   (91 packages) and pip-audit on the base venv each report only
   `pillow 13.0.0` GHSA-rr9w-vmjp-9cg9 / CVE-2026-137940; PyPI latest is still
   13.0.0 (13.1.0 scheduled 2027-01-02), so the lock stays unchanged.
6. **Adapter failure matrix (H08-T04)** — new `omnifile/tests/test_adapter_failures.py`
   (24 tests on Linux; commits `80149b0d`, `c6b159a3`): for Office, Pandoc,
   Calibre, OCR and ImageMagick, missing configured executable and invalid
   binary mark the adapter unavailable, nonzero version exit reports `did not
   run`, empty version output is tolerated with `version=None`, nonstandard
   version text is recorded without inventing a version, tool folders with
   leading dash and spaces work on every OS, PATH lookup finds a tool in a
   space folder, Unicode tool folders pass on Linux (2 tests skip on Windows
   because the `.cmd` fake-tool launcher cannot resolve a non-ASCII folder;
   Unicode input paths stay covered by `test_security.py` and the runner
   tests), and a failing Pandoc route returns `FAILED` (not `INTERNAL_ERROR`)
   with no output while the Pillow PNG->BMP route still succeeds. Image route coverage (H11-T02) was reviewed and closed: modes,
   alpha, EXIF orientation, multiframe, quality options, PSNR/SSIM guards,
   real HEIC/AVIF and magic-only fallback are already tested; the human
   photo review stays a separate open task P07-T04-S02.
7. **Docs refresh (H19-T02/T03/T04)** — README numbers, RELEASE_CHECKLIST,
   TEST_EXECUTION, E2E_REPORT, REAL_TOOLS, WINDOWS_COMPATIBILITY,
   OCR_QUALITY, IMAGE_QUALITY, BENCHMARK, REGRESSION_GUARD, PILLOW_ADVISORY,
   ACCEPTANCE_MATRIX (regenerated live: 424 base capabilities computed from
   the registry snapshot; 448 with all tools), THREAT_MODEL, CHANGELOG and new
   MEDIA_QUALITY report updated.

## 2b. Earlier pass changes (commit `8a908bcd`, on top of `edf0c74e`)

1. **Capability evidence schema (H10-T02)** — `models.py` adds
   `CapabilityEvidence` (schema_version 1, test_id, origin `declared|recorded`,
   test_commit, test_os, python_version, tool_version, recorded_at),
   `Capability.last_probed_at` and `AdapterProbe.probed_at`. `registry.py`
   builds evidence from the environment (`OMNIFILE_TEST_COMMIT`/`GITHUB_SHA`)
   and sets `last_verified_at` only from `recorded` evidence, never from probe
   time. Tests in `tests/test_registry.py` and `tests/test_models.py`.
2. **Route matrix with evidence and multi-step routes (H10-T01/T03)** —
   `scripts/generate_route_matrix.py` emits evidence fields and 75 multi-step
   planner routes. `tests/test_planner.py` adds an independent reference
   best-path graph (differential test), cycle-free None, all 24 edge-order
   permutations and a live-registry SRT->VTT->MD conversion. New matrix: 448
   capabilities and 75 multi-step routes, all mapped to passing tests, 0
   problems.
3. **Detection text sniffing fix (H10-T04)** — found and fixed a real defect
   in `detection.py`: the plain-text note branch was unreachable, so `note`
   stayed empty and text content was never sniffsed when no magic matched.
   Tests add container ambiguity, polyglot determinism, UTF-16 BOM/Unicode and
   text/binary notes.
4. **Error catalog conformance (H12-T04)** — new `tests/test_error_catalog.py`
   cross-checks `ERROR_CATALOG` classes, exit codes and retryable flags and
   runs the CLI subprocess for exit codes 0/2/3/4/5/6/7/8. Fixed two real
   defects: `InterruptedError.retryable` is now `True`; `ProtectedFileError`
   exit code is now 3. Also checks JSON error shape and absence of tracebacks
   and secret sentinels.
5. **CLI/API contracts (H12-T01/T02)** — new `tests/test_contracts.py`:
   CLI parser command and option inventory, model JSON round-trip, and
   byte-identical CLI vs `JobManager.run_file`/`run_batch` outputs, summaries,
   manifests and reports.
6. **Fault injection and SIGTERM (H15-T01)** — `cli.py` maps SIGTERM to the
   clean interrupt path (exit 8) and restores handlers; `runner.py` handles
   report/manifest write `OSError` with `REPORT_WRITE_FAILED` /
   `MANIFEST_WRITE_FAILED` warnings and keeps the result. New
   `tests/test_fault_injection.py` (7 tests): report ENOSPC, batch manifest +
   report ENOSPC, DB lock wait, corrupt DB clean error and CLI
   `INTERNAL_ERROR` exit 4, SIGTERM + resume, batch resume after input
   changed/deleted.
7. **HEIC/AVIF verification fallback (H11-T06)** — `verify.py` registers
   `pillow-heif` when present; without a Pillow plugin it uses ImageMagick
   `identify -regard-warnings` or returns MAGIC with an explicit `magic only`
   note. New verify test without codec.
8. **Pairwise matrix (H11-T01)** — new `scripts/pairwise_matrix.py`: greedy
   covering array of 14 routes x 5 variants (normal, empty, truncated,
   misextension, missing) x 5 policies = 70 real job runs on the Linux host.
   Pair coverage 70/70, 70/70, 25/25; 26 succeeded, 43 expected failures, 1
   blocked, 0 problems. Report: [PAIRWISE_MATRIX.md](docs/reports/readiness/PAIRWISE_MATRIX.md).
9. **Recovery drill (H15-T04)** — new `scripts/recovery_drill.py`: clean venv
   at a path with space + Persian characters, wheel install, module import
   from site-packages, installed CLI doctor/inspect/convert/verify, SIGKILL
   batch + resume, SIGTERM single job + resume, JSON and SQLite integrity
   checks. Result PASSED, problems [].
10. **Dashboard (H18-T04)** — new `scripts/generate_dashboard.py` builds
    [DASHBOARD.md](docs/reports/readiness/DASHBOARD.md) from raw JUnit,
    coverage, doctor and special-lane evidence (30 JUnit files, 11 coverage
    files, 19 doctor files at generation time).
11. **Real tools on Linux host (H08-T01/T02/H11-T04/H11-T05/H08-T05)** —
    LibreOffice 26.2.7.3, Calibre 9.21.0, ImageMagick 7.1.2-31 (HEIC + AVIF),
    OCRmyPDF 17.16.0, Tesseract 5.5.6 and `pillow-heif 1.9.0` (OCR venv only)
    installed user-local under `/tmp`; manifest refreshed with versions,
    sources, licenses, runtime libraries and env variables. OCR lane
    real-tool tests: **9 passed, 0 skipped**.
12. **Security and threat model refresh (H13-T01/T02/T03)** —
    [SECURITY_AUDIT.md](docs/reports/readiness/SECURITY_AUDIT.md) and
    [THREAT_MODEL.md](docs/security/THREAT_MODEL.md) updated; Bandit 0 high,
    5 medium reviewed false positives, 6 low; pip-audit: only Pillow
    CVE-2026-137940 in base and OCR venvs (OCR venv setuptools advisories
    cleared by upgrade); detect-secrets: 0 findings in product paths.
13. **Test-suite timing fix** — two simulation tests that keep a job running
    while several CLI processes list/show/resume/cancel now use a 600 s tool
    timeout instead of 60 s. On a heavily loaded machine the 60 s timeout
    expired during the test and made it fail. No assertion was removed.

Earlier-pass work (OCR lane, category map, offline wheelhouse, mutation
20/20, Atheris fuzz, soak/RLIMIT, benchmark/profile, SBOM) remains in place.

## 3. Test and quality results

| Platform / lane | Tests | Passed | Failed | Skipped | Coverage | Evidence |
| --- | --- | --- | --- | --- | --- | --- |
| Linux host, base + FFmpeg (`a4c9cd4e`, eighth pass) | 390 | 381 | 0 | 9 | 95.48% line (4769/4995) / 90.68% branch (1576/1738) | `artifacts/test-reports/local-tools/20261231-base13/` |
| Linux host, base + FFmpeg (`82ca7294`, seventh pass) | 377 | 368 | 0 | 9 | 93.31% line (4661/4995) / 86.31% branch (1500/1738) | `artifacts/test-reports/local-tools/20261231-base12/` |
| Linux host, base + FFmpeg (`63abd198` + `a8f15313`) | 296 | 287 | 0 | 9 | 88.67% line (4429/4995) / 79.06% branch (1374/1738) | `artifacts/test-reports/local-tools/20261231-base6/` |
| Linux host, adapter failure matrix (`c6b159a3`) | 24 | 24 | 0 | 0 | — | `artifacts/test-reports/local-tools/20261231-adapter-failures/junit.xml` |
| Linux host, FFmpeg media matrix (`63abd198`) | 22 routes | 22 | 0 | 0 | 0 problems | `artifacts/test-reports/local-tools/20261231-media/media-matrix.json` |
| Linux host, all tools (`8a908bcd`) | 285 | 282 | 0 | 3 | 88.77% line (4434/4995) / 79.40% branch (1380/1738) | `artifacts/test-reports/local-tools/20261229-alltools/` |
| Linux OCR real-tools lane (`8a908bcd`, OCR venv) | 9 | 9 | 0 | 0 | — | `artifacts/test-reports/local-tools/20261229-ocr/` |
| Ubuntu CI optional OCR lane (`a8f15313`) | 3 | 3 | 0 | 0 | — | CI run 52907977078 / 52907997169, job `ocr-linux` |
| Ubuntu CI base (`a4c9cd4e`) | 390 | 390 | 0 | 23 | 92.27% line (4609/4995) / 85.50% branch (1486/1738) | CI run 53057568750; `artifacts/test-reports/ci/a4c9cd4e/ubuntu-test/` |
| Windows Server CI base (`a4c9cd4e`) | 390 | 390 | 0 | 40 | 91.95% line (4593/4995) / 84.70% branch (1472/1738) | CI run 53057568750; `artifacts/test-reports/ci/a4c9cd4e/win-test/` |
| Ubuntu CI base (`a8f15313`) | — | pass | 0 | — | see CI artifact | CI run 52907977078 / 52907997169 |
| Windows Server CI base (`82ca7294`) | — | pass | 0 | — | see CI artifact; all 7 jobs pass | CI run 52947868526 / 52947916843 |
| Windows Server CI base (`a8f15313` and `c6b159a3`) | — | pass | 0 | — | see CI artifact; adapter file 22 passed + 2 skipped on `c6b159a3` | CI runs 52907977078 / 52907997169 / 52911156734 |
| Linux pairwise matrix (`8a908bcd`) | 70 rows | 26 succeeded | 43 expected + 1 blocked | — | pair coverage 100% | `artifacts/test-reports/local-tools/20261229-pairwise/pairwise.json` |
| Ubuntu CI base (`edf0c74e`) | 259 | 238 | 0 | 21 | 84.16% line (4118/4893) / 71.78% branch (1226/1708) | `artifacts/test-reports/ci/edf0c74e/ubuntu-test/` |
| Windows Server 2025 CI base (`edf0c74e`) | 259 | 226 | 0 | 33 | 83.71% line (4096/4893) / 71.25% branch (1217/1708) | `artifacts/test-reports/ci/edf0c74e/win-test/` |
| Ubuntu CI `tools-linux` (`30bf1e81`) | 257 | 251 | 0 | 6 | — | CI run 52616033069; route matrix 434/434 |
| Windows Server CI `tools-windows` (`30bf1e81`) | 257 | 238 | 0 | 19 | — | CI run 52616033069; route matrix 434/434 |
| SIMULATED_WINDOWS contracts (`30bf1e81`) | 67 | 67 | 0 | 0 | — | `artifacts/test-reports/30bf1e81/linux-x86_64/simulated-windows/20261229T211856Z/` |

Capabilities with all host tools (`doctor --json`): 448 — 242 supported, 206
optional, 0 unavailable; all 10 adapters available. Route matrix: 448
capabilities and 75 multi-step routes all mapped to passing tests, 0
problems. The 3 local skips are `pillow-heif` (OCR venv only) and 2
`OMNIFILE_REAL_OCR=1` model tests (OCR lane passes them). See
[COMPATIBILITY_MATRIX.md](docs/reports/readiness/COMPATIBILITY_MATRIX.md).

## 4. Mutation check (prior pass, unchanged)

20 selected critical mutants; baseline 13/20; after survivor analysis and new
tests, final **20/20 killed**. Evidence:
`artifacts/test-reports/mutation/mutation-20261229c.json`,
[MUTATION.md](docs/reports/readiness/MUTATION.md). Bounded, not whole-codebase.

## 5. Security audit

- Bandit 1.9.4 over `omnifile/src` (9,590 LOC, 0 nosec): 0 high, 5 medium
  (4 B608 placeholders-only SQL in `store.py`, 1 B314 stdlib ElementTree in
  `verify.py` with XXE regression test), 6 low. Reviewed false positives.
- 2026-12-31 re-check: pip-audit 2.10.1 on the base venv and OSV-Scanner
  2.8.1 on `uv.lock` (91 packages) each show only `pillow 13.0.0`
  CVE-2026-137940 / GHSA-rr9w-vmjp-9cg9; PyPI latest is still 13.0.0
  (13.1.0 scheduled 2027-01-02). Lock unchanged. Raw data:
  `artifacts/test-reports/security/20261231/`.
- detect-secrets 1.5.0: 0 findings in product paths and workflow; only 3
  generated readiness files flagged (SHA/CI identifiers).
- SBOM: [docs/oss/SBOM.md](docs/oss/SBOM.md), `artifacts/sbom/packages.json`,
  CycloneDX 1.5 and SPDX 2.3 files (90 packages) under `artifacts/sbom/`.
- Full report: [SECURITY_AUDIT.md](docs/reports/readiness/SECURITY_AUDIT.md).

## 6. Open quality, security and performance items

- Coverage target met on the Linux base lane (95.48% / 90.68% on `a4c9cd4e`). Ubuntu CI (92.27% / 85.50%) and Windows Server CI (91.95% / 84.70%) are still below 95%/90% because optional tools are absent there; recorded as a release limitation.
- Pillow CVE-2026-137940 has no fixed release; a waiver or a lock update after
  13.1.0 is required.
- Windows 10/11 desktop, CMD matrix, native long-path/UNC/junction/locked-file
  tests, Windows Job Objects, 7z runtime RAM/disk quotas: not verified or not
  implemented.
- LibreOffice, Calibre, ImageMagick/HEIF, `pillow-heif` and OCR models are
  not installed on Windows CI lanes; Windows offline wheelhouse not tested.
  The optional OCR lane is in CI as a Linux job only and its corpus is
  synthetic; Arabic tessdata_fast is poor (CER about 0.65).
- Mutation check limited to 20 selected critical mutants.
- Benchmark re-run from prior pass shows environmental slowdowns vs Dec 26
  baseline; no speedup is claimed.
- Human visual review (P07-T04-S02) outstanding.

## 7. CI and evidence

- CI runs: `53057568750` for candidate `a4c9cd4e` (branch), OmniFile CI, all
  7 jobs success including the optional OCR lane. Earlier run `53056845422` on
  `af737dbb` failed only the Ruff format check of the new tests, fixed in
  `a4c9cd4e`; run `52947868526` on `82ca7294` (branch; main run `52947916843`)
  passed all 7 jobs. Earlier: `52911156734` on `c6b159a3`; `52907977078` /
  `52907997169` on `a8f15313`; run `52946230125` on `2f5b0433` passed 5 of 7
  jobs and failed only the Windows base and tools jobs on the new base helper
  test, fixed in `82ca7294`. Docs/ledger follow-up commit re-runs the same
  workflow.
- Prior green run `52630202220` on `edf0c74e`: 6/6 jobs success; prior run
  `52616033069` on `30bf1e81`: 6/6 jobs success.
- Raw local evidence (not committed): `artifacts/test-reports/`
  - `local-tools/20261231-base13/` (eighth-pass full base suite + FFmpeg, coverage)
  - `ci/a4c9cd4e/` (Ubuntu and Windows Server base CI coverage/JUnit)
  - `local-tools/20261231-base12/` (seventh-pass full base suite + FFmpeg, coverage)
  - `local-tools/20261231-base6/` (sixth-pass full base suite + FFmpeg, coverage)
  - `local-tools/20261231-adapter-failures/junit.xml` (24 adapter tests)
  - `local-tools/20261231-media/media-matrix.json` (22-route media matrix)
  - `security/20261231/` (osv-scanner, pip-audit)
  - `local-tools/20261229-alltools/` (full suite, coverage, route-matrix)
  - `local-tools/20261229-ocr/` (9 real-tool tests)
  - `local-tools/20261229-pairwise/` (70-row matrix)
  - `local-tools/recovery-drill/` (recovery drill)
  - `local-tools/20261229-office/doctor.json` (all tools)
  - `security/20261229/` (bandit, detect-secrets, pip-audit, pip-audit-ocr)
  - `ci/edf0c74e/`, `ci/30bf1e81/`, `ocr/20261229/`,
    `packaging/20261229/`, `packaging/offline-wheelhouse-20261229/`
- Committed reports: [ROUTE_MATRIX.md](docs/reports/readiness/ROUTE_MATRIX.md),
  [PAIRWISE_MATRIX.md](docs/reports/readiness/PAIRWISE_MATRIX.md),
  [DASHBOARD.md](docs/reports/readiness/DASHBOARD.md),
  [COMPATIBILITY_MATRIX.md](docs/reports/readiness/COMPATIBILITY_MATRIX.md),
  [INVENTORY.md](docs/reports/readiness/INVENTORY.md),
  [PROVISION_MANIFEST.md](docs/reports/readiness/PROVISION_MANIFEST.md),
  [SECURITY_AUDIT.md](docs/reports/readiness/SECURITY_AUDIT.md),
  [OCR_LANE.md](docs/reports/readiness/OCR_LANE.md),
  [COVERAGE.md](docs/reports/readiness/COVERAGE.md),
  [MUTATION.md](docs/reports/readiness/MUTATION.md),
  [PACKAGING.md](docs/reports/readiness/PACKAGING.md),
  [RELEASE_GATE.json](docs/reports/readiness/RELEASE_GATE.json),
  [TASK_LEDGER.jsonl](docs/reports/readiness/TASK_LEDGER.jsonl),
  `H00.md`..`H19.md`, `docs/security/THREAT_MODEL.md`, `artifacts/bench/*`,
  `docs/oss/SBOM.md`.

## 8. Task status

The sixth pass closed 13 tasks: H05-T05, H06-T04, H08-T04, H11-T02, H11-T03,
H12-T03, H13-T03, H13-T04, H18-T01, H19-T02, H19-T03, H19-T04, H19-T05.
The seventh pass added edge tests and fixed the simulation hang race. The
eighth pass closes H14-T04: the Linux base lane meets the 95% line / 90%
branch coverage target (95.48% / 90.68%) with no exclusions; the CI lanes
stay below target because optional tools are absent and this is recorded as a
release limitation. Remaining open tasks are BLOCKED (12) with evidence:
H03-T01, H03-T02, H03-T07 (Windows 10/11 desktop), H04-T03 (runtime quotas),
H04-T05 (Pillow advisory), H05-T04 (Windows Job Objects), H06-T01 (native
Windows crash points), H07-T02 (native Windows filesystem cases), H07-T04
(CMD matrix), H07-T05 (OS matrix native evidence), H08-T03 (Windows real
tools), H19-T01 (native Windows 10/11 lanes and Windows real tools);
FAILED (1): H03-T05 (Wine); NOT_APPLICABLE (1): H17-T04.
Ledger counts: **81 PASSED, 12 BLOCKED, 0 IN_PROGRESS, 0 PENDING, 1 FAILED,
1 N/A** in [TASK_LEDGER.jsonl](docs/reports/readiness/TASK_LEDGER.jsonl)
and [DASHBOARD.md](docs/reports/readiness/DASHBOARD.md). The overall verdict
stays NOT_READY because G3/G4 are blocked, G7 is partial (CI lane coverage
below target, bounded mutation/fuzz), Pillow has no fixed release, Windows
optional tools/quotas/Job Objects and human review remain open.

## 9. Blocked items and alternatives tried

1. **Windows 10/11 desktop (G3/G4)** — no `/dev/kvm`, no nested
   virtualization, no qemu/libvirt/docker, no root, 8 GiB RAM / 17 GiB disk
   and no legal Windows ISO/license. Wine 12/8 hung in `wineboot`. GitHub
   Windows Server 2025 passes but is not a desktop substitute; no self-hosted
   runner or Windows PC.
2. **Windows optional tools** — LibreOffice, Calibre, OCRmyPDF, Tesseract,
   ImageMagick HEIC/AVIF and `pillow-heif` are absent on Windows CI.
3. **Pillow advisory** — no fixed release exists; lock unchanged.
4. **Coverage target** — met on the Linux base lane (95.48%/90.68% on
   `a4c9cd4e`). Ubuntu CI 92.27%/85.50% and Windows Server CI 91.95%/84.70%
   stay below 95%/90% because optional tools are absent there; recorded as a
   release limitation. Linux host all-tools lane 88.77%/79.40% on `8a908bcd`
   predates the new edge tests.
5. **Human visual review P07-T04-S02** — outstanding; the agent cannot sign it.
6. **Windows Server CI base test failures from this pass** — on `63abd198`
   one base test failed because Windows Server enables long paths; fixed in
   `a8f15313` by skipping the POSIX-only real overlong-name test while the
   simulated `winerror 206` test still runs on all OSes. On `80149b0d` the
   two Unicode tool-folder tests failed because the Windows `.cmd` fake-tool
   launcher cannot resolve a non-ASCII folder; `c6b159a3` keeps ASCII
   spaces/leading-dash and PATH tests on all OSes and makes only the Unicode
   tool-folder tests POSIX-only. No assertion was weakened for Linux.

## 10. Reproduction

```bash
cd omnifile
uv sync --frozen
.venv/bin/ruff format --check src tests scripts
.venv/bin/ruff check src tests scripts
.venv/bin/ty check src
PATH=/opt/freebuff/ffmpeg/bin:$PATH .venv/bin/python -m pytest -q --timeout=240 --cov=omnifile --cov-branch
.venv/bin/python scripts/media_quality.py --out ../artifacts/test-reports/local-tools/20261231-media/media-matrix.json
.venv/bin/python scripts/generate_sbom.py --packages ../artifacts/sbom/packages.json --out-dir ../artifacts/sbom
.venv/bin/python scripts/generate_route_matrix.py --junit <junit.xml> --out-json <out.json> --out-md ../docs/reports/readiness/ROUTE_MATRIX.md
.venv/bin/python scripts/pairwise_matrix.py --out ../artifacts/test-reports/local-tools/20261229-pairwise
.venv/bin/python scripts/recovery_drill.py --wheel <wheel.whl> --out recovery.json
.venv/bin/python scripts/generate_dashboard.py --evidence ../artifacts --out-md ../docs/reports/readiness/DASHBOARD.md
cd ..
python docs/reports/readiness/generate_ledger.py
```
## 7b. Blocker re-check 2027-01-01

A fresh check on 2027-01-01 confirms that the open tasks stay blocked:

- Host: Linux 4.19 gVisor, 4 vCPU, 8 GiB, no `/dev/kvm` or `/dev/vhost*`.
  `sudo` fails because the `no new privileges` flag is set.
- No `qemu-system-x86_64`, `docker`, `podman`, `wine`, `7z` or `7zz` binary
  on the host.
- PyPI latest Pillow is still 13.0.0. OSV advisory GHSA-rr9w-vmjp-9cg9 lists
  13.0.0 as the last affected version. No fixed release exists.
- GitHub-hosted Windows images are Server 2022/2025 and Windows 11 ARM64 only.
  No hosted Windows 10 or Windows 11 x64 desktop image exists.
- A non-blocking exploratory CI job `base-windows-11-arm` on
  `windows-11-arm` is added to collect supplementary Windows 11 ARM64
  evidence. It is labelled exploratory and does not satisfy G4 (x64).
  Result on `0b29cf29` (run `53159700467`): **success** on native Windows 11
  10.0.26200 ARM64 with Python 3.12.10 — 390 tests, 0 failed, 40 skipped,
  doctor ok, no optional tools.
- Raw check output: `artifacts/test-reports/readiness/recheck-20270101/blockers.txt`.
