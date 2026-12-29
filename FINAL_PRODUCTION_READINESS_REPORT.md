# OmniFile Engine — Final Production Readiness Report

Date: 2026-12-29 (UTC), third readiness pass
Plan: [MASTER_PRODUCTION_READINESS_PLAN.md](MASTER_PRODUCTION_READINESS_PLAN.md)
Candidate commit: `30bf1e81` on `freebuff/41ee5608e33fffa80a00ae96`
(baseline `2b758006`).
Repository: https://github.com/mostafafathi4-ui/Omni-Convert-Universal-File
Final CI run: https://github.com/mostafafathi4-ui/Omni-Convert-Universal-File/actions/runs/52616033069
(completed `success`, all 6 jobs).

## 1. Verdict

**Overall: NOT_READY for general production release.** Linux host, Ubuntu CI
and native Windows Server 2025 CI lanes pass 257 tests each (0 failed),
including real FFmpeg/7z/Pandoc tools and the 434/434 route matrix. Linux and
Windows wheel/sdist install lifecycles pass. Windows 10 and Windows 11
desktop gates (G3, G4) are **BLOCKED** and not verified. Coverage
(87.78%/77.22% Linux host, 84.16%/71.78% Ubuntu CI, 83.71%/71.25% Windows
Server) is below 95%/90%, and OCR/Persian quality, remaining real tools,
Windows Job Objects and a Pillow advisory fix remain open. See
[RELEASE_GATE.json](docs/reports/readiness/RELEASE_GATE.json).

| System | Status | Basis |
| --- | --- | --- |
| Linux host + Ubuntu CI | READY_WITH_LIMITATIONS | Host tools lane: 257 passed / 6 skipped / 87.78% line / 77.22% branch; SIMULATED_WINDOWS 67 passed; Ubuntu CI base 257/0/21 (84.16%/71.78%); tools-linux 257/0/6; route matrix 434/434 passed, 0 problems |
| Windows Server 2025 CI (`windows-latest`) | READY_WITH_LIMITATIONS | Base 257/0/33 (83.71%/71.25%); tools-windows (FFmpeg 9.1, 7zip 26.6.0, Pandoc 3.15) 257/0/19 and route matrix 434/434 passed; wheel-windows clean venv with Persian+space path, convert/batch/verify/report, sdist install and uninstall/reinstall passed. **Not Windows 10/11 desktop.** |
| Windows 10 desktop (G3) | BLOCKED / UNVERIFIED | No native host; see section 8 |
| Windows 11 desktop (G4) | BLOCKED / UNVERIFIED | No native host; see section 8 |
| Wine lane | FAILED | `wineboot` hangs under gVisor; no Windows result claimed |

## 2. Changes in this pass (commit `30bf1e81`)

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

Earlier-pass work (multi-file publish rollback, cross-platform fake tools,
route matrix, Atheris fuzz, soak/RLIMIT, benchmark/profile, SBOM) remains in
place.

## 3. Test and quality results (candidate `30bf1e81`)

| Platform / lane | Tests | Passed | Failed | Skipped | Coverage | Evidence |
| --- | --- | --- | --- | --- | --- | --- |
| Linux host tools (FFmpeg 7.0.2, 7z 25.01, Pandoc 3.1.11.1) | 257 | 257 | 0 | 6 | 87.78% line (4295/4893) / 77.22% branch (1319/1708) | `artifacts/test-reports/30bf1e81/linux-x86_64/linux-base/20261229T211856Z/` |
| SIMULATED_WINDOWS contracts | 67 | 67 | 0 | 0 | — | `artifacts/test-reports/30bf1e81/linux-x86_64/simulated-windows/20261229T211856Z/` |
| Ubuntu CI base | 257 | 257 | 0 | 21 | 84.16% line (4118/4893) / 71.78% branch (1226/1708) | `artifacts/test-reports/ci/30bf1e81/ubuntu-test/` |
| Ubuntu CI tools-linux | 257 | 257 | 0 | 6 | — | `artifacts/test-reports/ci/30bf1e81/linux-tools/`; route matrix 434/434 |
| Windows Server 2025 CI base | 257 | 257 | 0 | 33 | 83.71% line (4096/4893) / 71.25% branch (1217/1708) | `artifacts/test-reports/ci/30bf1e81/win-test/` |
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
- OCR/Persian/Arabic not provisioned; no CER/WER claim.
- Real LibreOffice, Calibre, OCRmyPDF, Tesseract and OCR models absent on all
  lanes; ImageMagick probe reports unavailable on CI; HEIC/AVIF delegates not
  verified.
- Offline wheelhouse install not tested (`uv --offline` from cache failed to
  resolve docling-slim).
- Windows Job Objects not implemented; runtime memory/disk quota for 7z not
  enforced; Windows 10/11 native long-path/UNC/junction/locked-file/CMD tests
  missing.
- Benchmark re-run (prior pass): `wav_to_mp3` 0.097→0.991 s, `mp4_to_mkv`
  0.189→1.08 s, `pdf_text_to_md` 0.249→3.54 s vs Dec 26 baseline; host FFmpeg
  startup 0.45 s and Docling first import 4.75 s explain most of it. No
  speedup is claimed.
- Human visual review (P07-T04-S02) outstanding.

## 7. CI and evidence

- Final CI run `52616033069` on `30bf1e81`: 6/6 jobs success — base ubuntu,
  base windows, tools-linux, tools-windows, build ubuntu, wheel-windows.
- Raw local evidence (not committed): `artifacts/test-reports/`
  - `30bf1e81/linux-x86_64/{linux-base,simulated-windows}/20261229T211856Z/`
  - `mutation/mutation-20261229c.json`, `mutation/mutation-20261229.json`
  - `security/20261229/{bandit,detect-secrets,pip-audit}.json`
  - `packaging/20261229/` (build.json, smoke JSON, lifecycle.log)
  - `ci/30bf1e81/{ubuntu-test,win-test,linux-tools,win-tools,dist-windows}/`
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

## 8. Newly passed tasks in this pass (on top of prior 36)

H05-T01, H14-T01, H14-T03, H17-T01, H17-T02, H19-T05. H13-T03 moved from
"not re-run" to a fresh documented audit and stays IN_PROGRESS only because
Pillow has no fixed release. H17-T03 stays IN_PROGRESS because offline
wheelhouse install is not tested. Ledger counts are in
[TASK_LEDGER.jsonl](docs/reports/readiness/TASK_LEDGER.jsonl).

## 9. Blocked items and alternatives tried

1. **Windows 10/11 desktop (G3/G4)** — no `/dev/kvm`, no nested
   virtualization, no qemu/libvirt/docker, no root, 8 GiB RAM / 17 GiB disk
   and no legal Windows ISO/license. Wine 12/8 hung in `wineboot`. GitHub
   Windows Server 2025 passes but is not a desktop substitute; no self-hosted
   runner or Windows PC.
2. **Remaining real tools and OCR models** — LibreOffice, Calibre, OCRmyPDF,
   Tesseract, ImageMagick delegates and Torch/model weights are absent on all
   lanes.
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
