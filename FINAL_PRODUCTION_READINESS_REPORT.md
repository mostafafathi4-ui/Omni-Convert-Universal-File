# OmniFile Engine — Final Production Readiness Report

Date: 2026-12-30 (UTC), fifth readiness pass
Plan: [MASTER_PRODUCTION_READINESS_PLAN.md](MASTER_PRODUCTION_READINESS_PLAN.md)
Candidate commit: `8a908bcd` on `freebuff/41ee5608e33fffa80a00ae96`
(baseline `2b758006`).
Repository: https://github.com/mostafafathi4-ui/Omni-Convert-Universal-File
CI run for `8a908bcd`: https://github.com/mostafafathi4-ui/Omni-Convert-Universal-File/actions/runs/52656738855
(see `.github/workflows/omnifile-ci.yml`; 6 CI jobs).

## 1. Verdict

**Overall: NOT_READY for general production release.** The Linux host full
suite with all optional tools installed user-local passes **282 tests, 0
failed, 3 skipped** (`8a908bcd`), and the OCR lane passes **9 real-tool tests,
0 skipped**. The optional tools (LibreOffice 26.2.7.3, Calibre 9.21.0,
ImageMagick 7.1.2-31 with HEIC/AVIF, OCRmyPDF 17.16.0, Tesseract 5.5.6) and
`pillow-heif 1.9.0` (OCR venv only) are verified on Linux. Windows 10 and
Windows 11 desktop gates (G3, G4) are **BLOCKED**. Coverage (88.77%/79.40%
Linux host, 84.16%/71.78% Ubuntu CI, 83.71%/71.25% Windows Server) is below
95%/90%; Pillow CVE-2026-137940 has no fixed release; Windows Job Objects,
7z runtime quotas, Windows real tools and the human photo review remain
open. See [RELEASE_GATE.json](docs/reports/readiness/RELEASE_GATE.json).

| System | Status | Basis |
| --- | --- | --- |
| Linux host + Ubuntu CI | READY_WITH_LIMITATIONS | Host all-tools lane (`8a908bcd`): 282 passed / 3 skipped / 88.77% line / 79.40% branch; pairwise 70 rows full coverage 0 problems; recovery drill PASSED; OCR real-tools 9 passed; route matrix 448 capabilities + 75 multi-step routes, 0 problems; Ubuntu CI base (`edf0c74e`) 238 passed / 0 failed / 21 skipped, 84.16%/71.78% |
| Windows Server 2025 CI (`windows-latest`) | READY_WITH_LIMITATIONS | Base (`edf0c74e`) 226 passed / 0 failed / 33 skipped (83.71%/71.25%); tools-windows (`30bf1e81`) 257 tests 0 failed / 19 skipped; wheel-windows clean venv with Persian+space path, convert/batch/verify/report, sdist install and uninstall/reinstall passed. **Not Windows 10/11 desktop.** |
| Windows 10 desktop (G3) | BLOCKED / UNVERIFIED | No native host; see section 8 |
| Windows 11 desktop (G4) | BLOCKED / UNVERIFIED | No native host; see section 8 |
| Wine lane | FAILED | `wineboot` hangs under gVisor; no Windows result claimed |

## 2. Changes in this pass (commit `8a908bcd`, on top of `edf0c74e`)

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
| Linux host, all tools (`8a908bcd`) | 285 | 282 | 0 | 3 | 88.77% line (4434/4995) / 79.40% branch (1380/1738) | `artifacts/test-reports/local-tools/20261229-alltools/` |
| Linux OCR real-tools lane (`8a908bcd`, OCR venv) | 9 | 9 | 0 | 0 | — | `artifacts/test-reports/local-tools/20261229-ocr/` |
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
- pip-audit 2.10.1: base venv (106 dists) and OCR venv (124 dists) each show
  only `pillow 13.0.0` CVE-2026-137940, no fixed release (13.1.0 scheduled
  2027-01-02). Lock unchanged.
- detect-secrets 1.5.0: 0 findings in product paths and workflow; only 3
  generated readiness files flagged (SHA/CI identifiers).
- SBOM: [docs/oss/SBOM.md](docs/oss/SBOM.md), `artifacts/sbom/packages.json`.
- Full report: [SECURITY_AUDIT.md](docs/reports/readiness/SECURITY_AUDIT.md).

## 6. Open quality, security and performance items

- Coverage below the 95% line / 90% branch target on every lane.
- Pillow CVE-2026-137940 has no fixed release; a waiver or a lock update after
  13.1.0 is required.
- Windows 10/11 desktop, CMD matrix, native long-path/UNC/junction/locked-file
  tests, Windows Job Objects, 7z runtime RAM/disk quotas: not verified or not
  implemented.
- LibreOffice, Calibre, OCRmyPDF, Tesseract, `pillow-heif` and OCR models are
  not installed on Windows CI lanes; Windows offline wheelhouse not tested.
- OCR quality is measured only on a synthetic single-page printed corpus;
  Arabic tessdata_fast is poor (CER about 0.65); the OCR lane is not in CI and
  is Linux-only.
- Mutation check limited to 20 selected critical mutants.
- Benchmark re-run from prior pass shows environmental slowdowns vs Dec 26
  baseline; no speedup is claimed.
- Human visual review (P07-T04-S02) outstanding.

## 7. CI and evidence

- CI run for `8a908bcd`:
  https://github.com/mostafafathi4-ui/Omni-Convert-Universal-File/actions/runs/52656738855
  (OmniFile CI, 6 jobs).
- Prior green run `52630202220` on `edf0c74e`: 6/6 jobs success; prior run
  `52616033069` on `30bf1e81`: 6/6 jobs success.
- Raw local evidence (not committed): `artifacts/test-reports/`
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
  [MUTATION.md](docs/reports/readiness/MUTATION.md),
  [PACKAGING.md](docs/reports/readiness/PACKAGING.md),
  [RELEASE_GATE.json](docs/reports/readiness/RELEASE_GATE.json),
  [TASK_LEDGER.jsonl](docs/reports/readiness/TASK_LEDGER.jsonl),
  `H00.md`..`H19.md`, `docs/security/THREAT_MODEL.md`, `artifacts/bench/*`,
  `docs/oss/SBOM.md`.

## 8. Newly passed tasks in this pass

H08-T01, H08-T02, H08-T05, H10-T01, H10-T02, H10-T03, H10-T04, H11-T01,
H11-T04, H11-T05, H11-T06, H12-T01, H12-T02, H12-T04, H13-T01, H13-T02,
H15-T01, H15-T04, H18-T04 (19 tasks). Ledger counts: **67 PASSED, 23
IN_PROGRESS, 0 PENDING, 3 BLOCKED, 1 FAILED, 1 N/A** in
[TASK_LEDGER.jsonl](docs/reports/readiness/TASK_LEDGER.jsonl). H13-T03 stays
IN_PROGRESS only because Pillow has no fixed release. H18-T01 stays
IN_PROGRESS because the optional OCR/model lane is not in CI. H19-T02/T03/T04
stay IN_PROGRESS until older `docs/reports/*` are fully refreshed.

## 9. Blocked items and alternatives tried

1. **Windows 10/11 desktop (G3/G4)** — no `/dev/kvm`, no nested
   virtualization, no qemu/libvirt/docker, no root, 8 GiB RAM / 17 GiB disk
   and no legal Windows ISO/license. Wine 12/8 hung in `wineboot`. GitHub
   Windows Server 2025 passes but is not a desktop substitute; no self-hosted
   runner or Windows PC.
2. **Windows optional tools** — LibreOffice, Calibre, OCRmyPDF, Tesseract,
   ImageMagick HEIC/AVIF and `pillow-heif` are absent on Windows CI.
3. **Pillow advisory** — no fixed release exists; lock unchanged.
4. **Coverage target** — below 95%/90%.
5. **Human visual review P07-T04-S02** — outstanding; the agent cannot sign it.

## 10. Reproduction

```bash
cd omnifile
uv sync --frozen
.venv/bin/ruff format --check src tests scripts
.venv/bin/ruff check src tests scripts
.venv/bin/ty check src
.venv/bin/python -m pytest -q --timeout=240 --cov=omnifile --cov-branch
.venv/bin/python scripts/generate_route_matrix.py --junit <junit.xml> --out-json <out.json> --out-md ../docs/reports/readiness/ROUTE_MATRIX.md
.venv/bin/python scripts/pairwise_matrix.py --out ../artifacts/test-reports/local-tools/20261229-pairwise
.venv/bin/python scripts/recovery_drill.py --wheel <wheel.whl> --out recovery.json
.venv/bin/python scripts/generate_dashboard.py --evidence ../artifacts --out-md ../docs/reports/readiness/DASHBOARD.md
cd ..
python docs/reports/readiness/generate_ledger.py
```
