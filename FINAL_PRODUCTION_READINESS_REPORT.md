# OmniFile Engine — Final Production Readiness Report

Date: 2026-12-29 (UTC), fourth readiness pass
Plan: [MASTER_PRODUCTION_READINESS_PLAN.md](MASTER_PRODUCTION_READINESS_PLAN.md)
Candidate commit: `edf0c74e` on `freebuff/41ee5608e33fffa80a00ae96`
(baseline `2b758006`).
Repository: https://github.com/mostafafathi4-ui/Omni-Convert-Universal-File
Final CI run: https://github.com/mostafafathi4-ui/Omni-Convert-Universal-File/actions/runs/52630202220
(completed `success`, all 6 jobs).

## 1. Verdict

**Overall: NOT_READY for general production release.** Ubuntu CI and native
Windows Server 2025 CI lanes pass 259 tests each (0 failed) on `edf0c74e`,
including the full route matrix and wheel lifecycle. Linux host full lane
passed 257 tests on `30bf1e81` plus 2 new category tests that pass locally and
in CI. Linux and Windows wheel/sdist install lifecycles pass, and the Linux
x86_64 offline wheelhouse install passed without network. The optional OCR
lane runs real Tesseract/OCRmyPDF/Docling/RapidOCR tests on Linux (5 passed)
with synthetic CER/WER. Windows 10 and Windows 11 desktop gates (G3, G4) are
**BLOCKED** and not verified. Coverage (87.78%/77.22% Linux host, 84.16%/71.78%
Ubuntu CI, 83.71%/71.25% Windows Server) is below 95%/90%, and remaining real
tools, Windows Job Objects and a Pillow advisory fix remain open. See
[RELEASE_GATE.json](docs/reports/readiness/RELEASE_GATE.json).

| System | Status | Basis |
| --- | --- | --- |
| Linux host + Ubuntu CI | READY_WITH_LIMITATIONS | Host tools lane (30bf1e81): 257 passed / 6 skipped / 87.78% line / 77.22% branch; SIMULATED_WINDOWS 67 passed; Ubuntu CI base (edf0c74e) 259/0/21 (84.16%/71.78%); tools-linux success; route matrix 434/434 passed, 0 problems; OCR real-tools lane on Linux 5 passed / 3 skipped |
| Windows Server 2025 CI (`windows-latest`) | READY_WITH_LIMITATIONS | Base (edf0c74e) 259/0/33 (83.71%/71.25%); tools-windows success; route matrix 434/434; wheel-windows clean venv with Persian+space path, convert/batch/verify/report, sdist install and uninstall/reinstall passed. **Not Windows 10/11 desktop.** |
| Windows 10 desktop (G3) | BLOCKED / UNVERIFIED | No native host; see section 8 |
| Windows 11 desktop (G4) | BLOCKED / UNVERIFIED | No native host; see section 8 |
| Wine lane | FAILED | `wineboot` hangs under gVisor; no Windows result claimed |

## 2. Changes in this pass (commit `edf0c74e`, on top of `30bf1e81`)

1. **Concurrency and owner tests (H05-T01)** — new `tests/test_concurrency.py`:
   two-process `spawn` barrier race for `claim_job` (exactly one winner, loser
   sees `owner_state=alive`), dead-owner recovery, idempotent second recovery,
   SQLite `integrity_check`, PID reuse via start-token mismatch, foreign-host
   owner left running and claim refused, missing/zero PID. No defect was
   reproduced; each hypothesis has a deterministic test.
2. **Probe cache invalidation (H10-T02)** — `registry.py` writes a SHA-256
   fingerprint of configured tool paths, `PATH`, platform and Docling settings
   into `probes.json`; a mismatch, TTL expiry or corrupt entry forces a fresh
   probe. Tests cover stale TTL, corrupt cache repair, changed tool path and
   conflicting adapters; a verified capability without `test_id` is downgraded
   to optional.
3. **Planner, detection and archive regressions** — tests for direct lossy
   opt-in, supported direct route with `allow_multistep=False`, cycle-free
   round trip returning None, truncated ID3 header, and `..` traversal rejected
   even inside destination. Property tests extended: arbitrary-text option
   parsers, detection mismatch invariant, parse-cause preservation and Job
   cancel/claim state contract.
4. **Mutation testing (H14-T03)** — `scripts/mutation_check.py` runs 20
   selected critical mutants in isolated pytest subprocesses and restores
   sources in `finally`. Baseline 13/20; all 7 survivors analyzed and given
   tests; final **20/20 killed** (100%, bounded selected set). Report:
   [MUTATION.md](docs/reports/readiness/MUTATION.md).
5. **Security audit (H13-T03)** — fresh Bandit (0 high, 5 medium reviewed false
   positives, 6 low), pip-audit (only Pillow CVE-2026-137940, no fixed
   release), detect-secrets (0 findings in product paths) and Ruff S. Report:
   [SECURITY_AUDIT.md](docs/reports/readiness/SECURITY_AUDIT.md).
   Threat model refreshed for owner claim, PID reuse, cache fingerprint,
   publish rollback and traversal boundaries.
6. **Packaging (H17-T01..T03)** — wheel and sdist built, SHA-256 recorded,
   `twine check` passed; clean venv outside repo at a space+Persian path ran
   doctor/inspect/convert/verify/batch/jobs/report, sdist install and
   uninstall/reinstall; pip rejects Python 3.13 by `Requires-Python`. New CI
   job `wheel-windows` repeats the lifecycle on Windows. Report:
   [PACKAGING.md](docs/reports/readiness/PACKAGING.md). Offline wheelhouse
   install was not tested.

7. **OCR lane (H09-T01..T05)** — added `requirements-ocr.txt` and
   `scripts/provision_ocr.sh` (conda-forge tesseract 5.5.6 + OCRmyPDF 17.16.0,
   separate venv with torch 2.16.0+cpu, docling-ibm-models 4.0.6, rapidocr
   3.10.1, onnxruntime 1.32.0). Real-tool tests: 5 passed, 3 skipped on Linux.
   Synthetic multilingual corpus with ground truth: eng Docling 0.034 CER /
   0.042 WER, eng OCRmyPDF 0.000 WER, eng RapidOCR 0.014 CER, fas Docling 0.020
   CER, fas OCRmyPDF 0.429 CER, ara about 0.65 CER on both backends. Model IDs,
   revisions, SHA-256, licenses, cache, opt-in download and offline cached run
   are recorded in [OCR_LANE.md](docs/reports/readiness/OCR_LANE.md). Limits:
   synthetic printed single-page text only; no handwriting/low-quality/table
   claims; no CI OCR lane (large model download).
8. **Category coverage map (H14-T05)** — [TEST_CATEGORY_MAP.md](docs/reports/readiness/TEST_CATEGORY_MAP.md)
   maps property, differential, metamorphic, round-trip, schema, stateful,
   pairwise and random-order tests; added metamorphic extension-detection and
   all-24-permutations planner-order tests (21 passed in 1.20 s).
9. **Offline wheelhouse (H17-T03)** — `pip download` from the frozen export
   built 61 wheels (100 MB); `pip install --no-index --find-links` in a clean
   venv with space+Persian path passed doctor/inspect/convert/verify/batch/
   report from site-packages. Linux x86_64 only.

Earlier-pass work (multi-file publish rollback, cross-platform fake tools,
route matrix, Atheris fuzz, soak/RLIMIT, benchmark/profile, SBOM) remains in
place.

## 3. Test and quality results (candidate `edf0c74e`; full lane baseline `30bf1e81`)

| Platform / lane | Tests | Passed | Failed | Skipped | Coverage | Evidence |
| --- | --- | --- | --- | --- | --- | --- |
| Linux host tools (FFmpeg 7.0.2, 7z 25.01, Pandoc 3.1.11.1) | 257 | 257 | 0 | 6 | 87.78% line (4295/4893) / 77.22% branch (1319/1708) | `artifacts/test-reports/30bf1e81/linux-x86_64/linux-base/20261229T211856Z/` |
| SIMULATED_WINDOWS contracts | 67 | 67 | 0 | 0 | — | `artifacts/test-reports/30bf1e81/linux-x86_64/simulated-windows/20261229T211856Z/` |
| Ubuntu CI base | 259 | 259 | 0 | 21 | 84.16% line (4118/4893) / 71.78% branch (1226/1708) | `artifacts/test-reports/ci/edf0c74e/ubuntu-test/` |
| Ubuntu CI tools-linux | 259 | 259 | 0 | 6 | — | CI run 52630202220 tools-linux job success; route matrix 434/434 on 30bf1e81 |
| Windows Server 2025 CI base | 259 | 259 | 0 | 33 | 83.71% line (4096/4893) / 71.25% branch (1217/1708) | `artifacts/test-reports/ci/edf0c74e/win-test/` |
| Linux OCR real-tools lane (venv `/tmp/omni-ocr-venv`) | 8 | 5 | 0 | 3 | — | `artifacts/test-reports/ocr/20261229/real-tools.log`; `real-tools-junit.xml` |
| Linux content/OCR contract selection | 32 | 32 | 0 | 0 | — | `artifacts/test-reports/ocr/20261229/content-ocr.log` |
| Windows Server 2025 CI tools | 257 | 257 | 0 | 19 | — | `artifacts/test-reports/ci/30bf1e81/win-tools/`; route matrix 434/434 |

Capabilities (`doctor --json` with FFmpeg, 7z, Pandoc): 434 — 242 supported,
150 optional, 42 unavailable. Route matrix: 434/434 valid test IDs and passed
tests, 0 problems on both tools lanes. Skip reasons are listed in
[COMPATIBILITY_MATRIX.md](docs/reports/readiness/COMPATIBILITY_MATRIX.md).

## 4. Mutation check

20 selected critical mutants (detection, archive path policy, typed option
parsers, planner, store claim/recovery, publish rollback, PDF verify, probe
cache). Baseline 13/20; after survivor analysis and 8 new tests, final run
20/20 killed. Evidence: `artifacts/test-reports/mutation/mutation-20261229c.json`,
[MUTATION.md](docs/reports/readiness/MUTATION.md). Scope is bounded; it is not
a whole-codebase mutation score.

## 5. Security audit

- Bandit 1.9.4 over `omnifile/src` (9,422 LOC): 0 high, 5 medium (4 B608
  placeholders-only SQL in `store.py`, 1 B314 stdlib ElementTree in
  `verify.py` with XXE regression test), 6 low (subprocess boundary, best-effort
  cleanup/cache ignore). All reviewed false positives.
- pip-audit 2.10.1 over 93 installed distributions: only `pillow 13.0.0`
  CVE-2026-137940, no fixed release (13.1.0 scheduled 2027-01-02); lock
  unchanged.
- detect-secrets 1.5.0 over tracked files: 0 findings in `omnifile/**` and
  workflow; 53 other flags are upstream Docling/test data and generated
  readiness hashes.
- SBOM: [docs/oss/SBOM.md](docs/oss/SBOM.md), `artifacts/sbom/packages.json`.
- Full report: [SECURITY_AUDIT.md](docs/reports/readiness/SECURITY_AUDIT.md).

## 6. Open quality, security and performance items

- Coverage below the 95% line / 90% branch target on every lane.
- Mutation check limited to 20 selected critical mutants.
- OCR quality measured only on a synthetic printed corpus (eng/fas/ara);
  Arabic tessdata_fast is poor (CER about 0.65); handwriting, low-quality,
  rotation, multi-column, tables and reading order were not benchmarked. The
  OCR lane is Linux-only and not in CI.
- Real LibreOffice, Calibre, ImageMagick and HEIC/AVIF delegates remain absent
  on tested lanes; Windows offline wheelhouse not tested.
- Offline wheelhouse install passed on Linux x86_64 only.
- Windows Job Objects not implemented; runtime memory/disk quota for 7z not
  enforced; Windows 10/11 native long-path/UNC/junction/locked-file/CMD tests
  missing.
- Benchmark re-run (prior pass): `wav_to_mp3` 0.097→0.991 s, `mp4_to_mkv`
  0.189→1.08 s, `pdf_text_to_md` 0.249→3.54 s vs Dec 26 baseline; host FFmpeg
  startup 0.45 s and Docling first import 4.75 s explain most of it. No
  speedup is claimed.
- Human visual review (P07-T04-S02) outstanding.

## 7. CI and evidence

- Final CI run `52630202220` on `edf0c74e`: 6/6 jobs success — base ubuntu
  (259 tests, 0 failed, 21 skipped), base windows (259, 0 failed, 33 skipped),
  tools-linux, tools-windows, build ubuntu, wheel-windows.
- Prior CI run `52616033069` on `30bf1e81`: 6/6 jobs success (full local lane
  257 passed / 6 skipped and route matrix artifacts).
- Raw local evidence (not committed): `artifacts/test-reports/`
  - `30bf1e81/linux-x86_64/{linux-base,simulated-windows}/20261229T211856Z/`
  - `mutation/mutation-20261229c.json`, `mutation/mutation-20261229.json`
  - `security/20261229/{bandit,detect-secrets,pip-audit}.json`
  - `packaging/20261229/` (build.json, smoke JSON, lifecycle.log)
  - `ci/30bf1e81/{ubuntu-test,win-test,linux-tools,win-tools,dist-windows}/`
  - `ci/edf0c74e/{ubuntu-test,win-test,dist,dist-windows}/`
  - `ocr/20261229/` (real-tools JUnit/log, corpus-run results, models.sha256,
    offline-model-check.log, category.log, content-ocr.log)
  - `packaging/offline-wheelhouse-20261229/` (wheelhouse hashes, offline smoke)
- Committed reports: [ROUTE_MATRIX.md](docs/reports/readiness/ROUTE_MATRIX.md),
  [COMPATIBILITY_MATRIX.md](docs/reports/readiness/COMPATIBILITY_MATRIX.md),
  [INVENTORY.md](docs/reports/readiness/INVENTORY.md),
  [PROVISION_MANIFEST.md](docs/reports/readiness/PROVISION_MANIFEST.md),
  [SECURITY_AUDIT.md](docs/reports/readiness/SECURITY_AUDIT.md),
  [MUTATION.md](docs/reports/readiness/MUTATION.md),
  [PACKAGING.md](docs/reports/readiness/PACKAGING.md),
  [RELEASE_GATE.json](docs/reports/readiness/RELEASE_GATE.json),
  [TASK_LEDGER.jsonl](docs/reports/readiness/TASK_LEDGER.jsonl),
  `H00.md`..`H19.md`, `artifacts/bench/*`, `docs/oss/SBOM.md`.

## 8. Newly passed tasks

Third pass: H05-T01, H14-T01, H14-T03, H17-T01, H17-T02, H19-T05. Fourth
pass: H09-T01, H09-T02, H09-T03, H09-T04, H09-T05, H14-T05, H17-T03. Ledger
counts: **49 PASSED, 41 IN_PROGRESS, 0 PENDING, 3 BLOCKED, 1 FAILED, 1 N/A**
in [TASK_LEDGER.jsonl](docs/reports/readiness/TASK_LEDGER.jsonl). H13-T03
stays IN_PROGRESS only because Pillow has no fixed release. H18-T01 stays
IN_PROGRESS because the optional OCR/model lane is not in CI.

## 9. Blocked items and alternatives tried

1. **Windows 10/11 desktop (G3/G4)** — no `/dev/kvm`, no nested
   virtualization, no qemu/libvirt/docker, no root, 8 GiB RAM / 17 GiB disk
   and no legal Windows ISO/license. Wine 12/8 hung in `wineboot`. GitHub
   Windows Server 2025 passes but is not a desktop substitute; no self-hosted
   runner or Windows PC.
2. **Remaining real tools** — LibreOffice, Calibre and ImageMagick are absent
   on tested lanes; HEIC/AVIF delegates are not verified. OCR tools and models
   were provisioned in a separate Linux-only lane (not in CI).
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
.venv/bin/python scripts/run_lanes.py --lane linux-base --lane simulated-windows
.venv/bin/python scripts/mutation_check.py --out /tmp/mutation.json
.venv/bin/python scripts/soak.py --iterations 30 --out /tmp/soak.json
cd ..
python docs/reports/readiness/generate_ledger.py
```
