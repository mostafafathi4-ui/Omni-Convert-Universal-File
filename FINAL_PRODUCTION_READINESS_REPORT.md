# OmniFile Engine — Final Production Readiness Report

Date: 2026-12-29 (UTC)
Plan: [MASTER_PRODUCTION_READINESS_PLAN.md](MASTER_PRODUCTION_READINESS_PLAN.md)
Candidate commit: `5edb76d1` on `freebuff/41ee5608e33fffa80a00ae96` (pushed to
`main`); baseline commit: `2b758006`.
Repository: https://github.com/mostafafathi4-ui/Omni-Convert-Universal-File
Final CI run: https://github.com/mostafafathi4-ui/Omni-Convert-Universal-File/actions/runs/52423649582
(completed `success`, all 5 jobs).

## 1. Verdict

**Overall: NOT_READY for general production release.** The Linux host lane and
the native Windows Server 2025 CI lane pass their automated tests and quality
checks. Windows 10 and Windows 11 desktop gates (G3, G4) are **BLOCKED** and
not verified. Coverage, fuzz/mutation, real 7z/OCR/tool lanes, Windows desktop
filesystem checks, benchmark work and a Pillow advisory fix remain open. See
[RELEASE_GATE.json](docs/reports/readiness/RELEASE_GATE.json).

| System | Status | Basis |
| --- | --- | --- |
| Linux host + Ubuntu 24.04 CI | READY_WITH_LIMITATIONS | 224 passed / 8 skipped on host (FFmpeg present); Ubuntu CI 234 tests / 0 failed / 21 skipped; 80.35% line / 70.89% branch on CI |
| Windows Server 2025 CI (`windows-latest`) | READY_WITH_LIMITATIONS | 234 tests, 0 failed, 47 skipped; FFmpeg tool job 24 tests, 0 failed, 12 skipped; pwsh and PowerShell 5.1 smoke pass; wheel build job passes. **Not Windows 10/11 desktop.** |
| Windows 10 desktop (G3) | BLOCKED / UNVERIFIED | No native host; see section 8 |
| Windows 11 desktop (G4) | BLOCKED / UNVERIFIED | No native host; see section 8 |
| Wine lane | FAILED | `wineboot` hangs under gVisor; no Windows result claimed |

## 2. Defects and gaps fixed in this pass

1. **7z extraction lacked preflight policy** — `7z x` ran before member checks.
   Added strict `7z l -slt` preflight, stricter `safe_member_path` for all
   formats (absolute/UNC/drive, `..`, reserved names, ADS, control chars,
   trailing dot/space, case-fold collisions), post-walk without following
   links, member-set/size checks, and `7z t` verification with explicit
   MAGIC fallback in `verify.py`.
2. **Job resume check-then-act race and unsafe PID check** — `claim_job` is
   now one `BEGIN IMMEDIATE` transaction with `owner_started` start tokens
   (POSIX `/proc`, Windows `GetProcessTimes` via typed 64-bit WinAPI
   prototypes). Foreign or unknown hosts are not treated as dead. Schema v3
   migration preserves old rows.
3. **Orphan workspaces after hard kill** — workspace marker (schema 1) plus
   SQLite record; startup cleanup only removes managed dead-owner workspaces
   and respects `keep_temp`, links/junctions and active owners.
4. **Cross-volume publish failed on Windows** — `fsync` on a read-only temp
   handle raised `Bad file descriptor` on Windows Server CI; the temp file is
   now opened `r+b`. Fallback covers EXDEV and winerror 17.
5. **FFmpeg 9 filter list broke capability detection** — FFmpeg 9 prints two
   flag columns; the old parser matched only the legend, disabling frame and
   normalize capabilities on Windows. Parser now accepts 2 or 3 flags and
   requires a pad signature.
6. **FFmpeg 9 `loudnorm` + FLAC failed** — loudnorm emits 76800-sample frames
   and FLAC rejects them (`invalid block size`). Added
   `asetnsamples=n=4096:p=0`, verified with a real FFmpeg master build on
   Linux and on Windows FFmpeg 9.1.
7. **POSIX process tree leak after early parent exit** — `run_tool` now kills
   the captured process group when the parent exits with live children; test
   added. Windows still uses `taskkill /T /F` only while the parent lives.
8. **Windows test/contract bugs** — APPDATA test now selects platform
   explicitly; console-script test finds `omnifile.exe`; long-path test uses
   the `\\?\` prefix; console reconfigures UTF-8 with `backslashreplace`;
   taskkill uses trusted `%SYSTEMROOT%\System32\taskkill.exe`; winerror 19/112
   map to `OUTPUT_ACCESS_DENIED` / `DISK_FULL`.
9. **CI had no failure diagnostics and no Windows tool/PowerShell/install
   lanes** — added CLI smoke (pwsh), PowerShell 5.1 smoke, tools-linux log
   artifact, tools-windows FFmpeg job, wheel build + clean-venv install job.
   Two CI smoke failures were themselves diagnosed and fixed (unsupported
   `--version`; PNG→PNG has no route).

Confirmed defects fixed: 11 (including 3 Windows CI/code defects found by
running native Windows Server CI). Open confirmed issues: Pillow
CVE-2026-137940 (no fixed release), coverage below target, Windows Job
Objects missing, auxiliary multi-file publish lacks rollback, runtime
resource quotas for 7z not enforced.

## 3. Test results per platform and lane

| Platform / lane | Commit | Tests | Passed | Failed | Skipped | Coverage | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Linux host baseline (no optional tools) | `2b758006` | 207 | 199 | 0 | 8 | 85% line | `artifacts/test-reports/2b758006/linux/base/20261228T235032Z/` |
| Linux host full, FFmpeg on PATH | `faf04012` | 232 | 224 | 0 | 8 | 84.28% line / 76.19% branch | `artifacts/test-reports/faf04012/linux-x86_64/linux-base/20261229T004030Z/` |
| SIMULATED_WINDOWS contracts | `faf04012` | 60 | 60 | 0 | 0 | — | `artifacts/test-reports/faf04012/linux-x86_64/simulated-windows/20261229T004030Z/` |
| Ubuntu CI base | `5edb76d1` | 234 | 234 | 0 | 21 | 80.35% line / 70.89% branch | `artifacts/test-reports/ci/5edb76d1/ubuntu-junit.xml`, `ubuntu-coverage.json` |
| Ubuntu CI tools + build | `5edb76d1` | — | pass | 0 | — | — | run `52423649582` |
| Windows Server 2025 CI base | `5edb76d1` | 234 | 234 | 0 | 47 | 74.88% line / 64.67% branch | `artifacts/test-reports/ci/5edb76d1/win-junit.xml`, `win-coverage.json` |
| Windows Server CI FFmpeg tools | `5edb76d1` | 24 | 24 | 0 | 12 | — | `artifacts/test-reports/ci/5edb76d1/win-tools-junit.xml` |
| Windows Server CI smoke | `5edb76d1` | — | pwsh + PS 5.1 pass | 0 | — | — | `artifacts/test-reports/ci/5edb76d1/win-smoke/` |

Test history: Windows Server base went 207 tests / 3 failures / 44 skipped
(`2b758006`) → 232 / 1 / 47 (`faf04012`) → 233 / 0 / 47 (`f2ccffe9` tests, PS
5.1 smoke failed) → 234 / 0 / 47 (`5edb76d1`). Rust/ty/ruff format/lint pass
on both OS in final CI.

Capabilities (`omnifile capabilities --json`): 424 entries — 242 supported,
128 optional, 54 unavailable. Evidence:
`artifacts/test-reports/f2ccffe9/linux-x86_64/host/capabilities.json`.

## 4. Quality, OCR, security and supply chain

- **Coverage**: Linux host 84.28% line / 76.19% branch; Ubuntu CI 80.35% /
  70.89%; Windows Server 74.88% / 64.67%. Targets (line ≥95%, branch ≥90%)
  are **not met**; no exclusions or pragmas were added to inflate numbers.
- **Fuzz / mutation**: not run in this pass (property tests exist and pass;
  they are not counted as coverage-guided fuzzing).
- **OCR / Persian / Arabic**: not provisioned. `torch`,
  `docling-ibm-models`, `rapidocr`, Tesseract, OCRmyPDF and a Persian corpus
  are absent; no CER/WER or OCR quality claim.
- **Real optional tools**: Linux host has FFmpeg 8.x only; Ubuntu CI has
  FFmpeg + Pandoc; Windows CI has FFmpeg 9.1. 7z, LibreOffice, Calibre,
  ImageMagick, Tesseract, OCRmyPDF, Ghostscript, pillow-heif and HEIC/AVIF
  delegates were not installed; corresponding tests skip or use fakes.
- **Dependency audit**: `pip-audit` over 89 packages reports one advisory:
  pillow 13.0.0, **CVE-2026-137940**, no fix version published (upstream
  13.1.0 scheduled 2027-01-02). Lock and Docling pin were not changed. Release
  requires an owner waiver or waiting for a fixed release. Evidence:
  `artifacts/test-reports/f2ccffe9/linux-x86_64/host/pip-audit.json`.
- **SBOM / provenance**: prior-pass files (`docs/oss/SBOM.md`,
  `docs/oss/PROVENANCE.md`, `artifacts/sbom/packages.json`,
  `THIRD_PARTY_NOTICES.md`) exist but were not regenerated in this pass.
- **Security review**: new boundaries have tests (fake WinAPI 64-bit handles
  and access denied, owner reuse/foreign host/unknown, unsafe names, zip case
  collision, winerror mapping, cross-volume publish, atomic claim, orphan
  cleanup, fake 7z hostile archives, UTF-8 CLI error). Full Bandit/Semgrep/
  OSV/Gitleaks sweep and threat-model refresh were not re-run.

## 5. Packaging and performance

- `uv lock --check` passes (91 packages); `uv build` produces wheel and sdist
  in Ubuntu CI (`omnifile-dist`, 309244 bytes); wheel installs in a clean venv
  outside the repo and runs doctor/convert/verify smoke. Windows wheel
  install, batch/jobs/resume from wheel, install/uninstall/upgrade tests and
  `twine check` were not run.
- Benchmark and profiling were **not run** in this pass; no performance or
  speedup claims are made. The prior benchmark artifacts/reports remain
  unchanged.

## 6. CI and billing

- Earlier runs had a GitHub billing block. The repository is now public (set
  by the owner before this pass); GitHub-hosted runners execute normally.
  No visibility, secret or billing setting was changed by the agent.
- Final workflow has 5 jobs: base (ubuntu + windows), tools-linux,
  tools-windows (FFmpeg), build. All green in run `52423649582`.
  Windows `windows-latest` is Windows Server 2025, separate from G3/G4.
- Local orchestration: `omnifile/scripts/run_lanes.py` (`--lane`, `--all`,
  `--list`, `--dry-run`, `--resume`, timeout) records per-lane `meta.json`,
  logs and SHA256; `windows-native` and `wine` lanes report BLOCKED on Linux
  and never count as pass. Wrappers: `test-all.sh`, `test-linux.sh`.

## 7. Task ledger summary

95 tasks tracked in [TASK_LEDGER.jsonl](docs/reports/readiness/TASK_LEDGER.jsonl):
**23 PASSED, 54 IN_PROGRESS, 3 BLOCKED, 1 FAILED, 13 PENDING, 1 NOT_APPLICABLE**.
Plan checkboxes are updated to match. Phase reports H00..H19 are in
`docs/reports/readiness/`. Status was only set PASSED where evidence exists.

## 8. Blocked items and alternatives tried

1. **Windows 10/11 desktop (G3/G4)** — no `/dev/kvm`, no nested
   virtualization, no qemu/libvirt/docker, no root, 8 GiB RAM / 17 GiB disk
   and no legal Windows ISO/license in this gVisor container.
   - KVM: unavailable.
   - QEMU TCG: not installed, cannot install without root; capacity and
     missing installer make it unsafe/impossible.
   - Wine 12/8: prefix initialization hung in `wineboot`
     (`rundll32 setupapi InstallHinfSection Wow64Install`); prefixes cleaned.
   - GitHub Actions: available and used for Windows Server 2025; not a
     Windows 10/11 desktop substitute.
   - Self-hosted runner / Windows PC: no authorized machine or credentials.
2. **Real 7z/OCR/Office tool lanes** — no binaries/models on this host; no
   root to install system packages; OCR models also need Torch and large
   downloads not provisioned here.
3. **Pillow advisory** — no fixed release exists; lock cannot be upgraded
   safely.
4. **Human visual review P07-T04-S02** — outstanding; the agent cannot sign
   it.

## 9. Evidence index and reproduction

- Raw local evidence (not committed, large): `artifacts/test-reports/`
  - `2b758006/linux/base/20261228T235032Z/` — baseline logs + coverage.
  - `faf04012/linux-x86_64/{linux-base,simulated-windows}/20261229T004030Z/` —
    full suite, JUnit, coverage, `meta.json`.
  - `f2ccffe9/linux-x86_64/host/` — doctor, capabilities, pip-audit, uv lock.
  - `ci/5edb76d1/` — Windows JUnit/coverage/smoke, Windows tools JUnit,
    Ubuntu JUnit/coverage, doctor reports copied from CI artifacts.
- Reproducible docs: [RESUME.md](docs/reports/readiness/RESUME.md),
  [COMPATIBILITY_MATRIX.md](docs/reports/readiness/COMPATIBILITY_MATRIX.md),
  [RELEASE_GATE.json](docs/reports/readiness/RELEASE_GATE.json),
  [OPEN_TASK_CROSSWALK.md](docs/reports/readiness/OPEN_TASK_CROSSWALK.md),
  [TASK_LEDGER.jsonl](docs/reports/readiness/TASK_LEDGER.jsonl).

```bash
cd omnifile
uv sync --frozen
.venv/bin/python scripts/run_lanes.py --lane linux-base --lane simulated-windows
.venv/bin/python scripts/run_lanes.py --all --dry-run
cd ..
python docs/reports/readiness/generate_ledger.py
```

## 10. Next actions to reach PRODUCTION_READY

1. Provide a real Windows 10 and Windows 11 x64 machine or KVM-capable runner
   (PowerShell 5.1/7 + CMD) and run the full suite, CLI smoke and tools lane
   with native evidence; keep windows-latest as a separate Server lane.
2. Provision real 7z, LibreOffice, Pandoc, Calibre, OCRmyPDF, Tesseract,
   ImageMagick and HEIC/AVIF delegates on target OS lanes; close remaining
   skips and add the native Windows fake-executable fixture for optional
   adapters.
3. Add Windows Job Objects, transactional auxiliary publish rollback, runtime
   resource limits for archive extraction, and long-path handling policy.
4. Raise coverage to line ≥95% / branch ≥90%; run Atheris fuzzing, mutation
   testing, fault-injection/soak and the benchmark regression guard.
5. Obtain an owner waiver for pillow CVE-2026-137940 or wait for the fixed
   release; refresh SBOM/notices and threat model.
6. Complete human visual review (P07-T04-S02) and OCR/Persian CER/WER corpus
   evaluation before claiming those qualities.
7. Only then create a release tag; none was created in this pass.
