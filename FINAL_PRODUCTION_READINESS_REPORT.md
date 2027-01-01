# OmniFile Engine — Final Production Readiness Report

Date: 2027-01-01 (UTC), ninth readiness pass
Plan: [MASTER_PRODUCTION_READINESS_PLAN.md](MASTER_PRODUCTION_READINESS_PLAN.md)
Candidate commit: `98d29777` on `freebuff/41ee5608e33fffa80a00ae96`
(synced to `main`; baseline `2b758006`; ninth-pass code commits `fb291832`,
`a9294135`, `11931790`, `98d29777`).
Repository: https://github.com/mostafafathi4-ui/Omni-Convert-Universal-File
CI run for `98d29777`: https://github.com/mostafafathi4-ui/Omni-Convert-Universal-File/actions/runs/53194042691
(branch; 8/8 jobs success).

## 1. Verdict

**Overall: NOT_READY for general production release.** The Linux local base
lane on `98d29777` passes **389 tests, 0 failed, 10 skipped** (399 collected)
with **95.32% line (4849/5087) / 90.12% branch (1597/1772)** coverage, so the
H14-T04 target (line >= 95%, branch >= 90%) is met on this lane. CI run
`53194042691` passes all 8 jobs: Ubuntu base (399 tests, 0 failed, 25 skipped,
92.08% / 84.99%), Windows Server 2025 base (399 tests, 0 failed, 39 skipped,
incl. CMD smoke; 91.68% / 84.31%), tools Ubuntu (399 tests, 8 skipped, 0
failed), tools Windows Server (399 tests, 21 skipped, 0 failed; real
LibreOffice, Calibre, OCRmyPDF, ImageMagick, Pandoc, FFmpeg, 7z),
optional OCR lane, build Ubuntu, wheel-windows, and Windows 11 ARM64
(exploratory: 399 tests, 0 failed, 40 skipped). Windows 10 and Windows 11 x64
desktop gates (G3, G4) are **BLOCKED**. Wine is FAILED. Pillow 13.0.0
CVE-2026-137940 has no fixed release yet.

| System | Status | Basis |
| --- | --- | --- |
| Linux host + Ubuntu CI | READY_WITH_LIMITATIONS | Local base14 389 passed / 10 skipped / 0 failed, 95.32% line / 90.12% branch; Ubuntu CI base success (399 tests, 25 skipped, 92.08%/84.99%); tools Linux lane 399 tests, 8 skipped, 0 failed; media matrix 22 routes 0 problems; pairwise 70 rows; recovery drill PASSED; OCR lane 9/9 local and CI job success; route matrix 448 capabilities + 75 routes 0 problems |
| Windows Server 2025 CI | READY_WITH_LIMITATIONS | Base success (399 tests, 0 failed, 39 skipped, incl. CMD smoke); tools-windows success (399 tests, 0 failed, 21 skipped; LibreOffice 26.8.3.1, Calibre 9.22.0, OCRmyPDF 17.16.1, ImageMagick 7.1.2-25, Pandoc 3.15, FFmpeg 9.1, 7z); wheel-windows success. **Not Windows 10/11 desktop.** |
| Windows 11 ARM64 exploratory | READY_WITH_LIMITATIONS | windows-11-arm job passes 399 tests, 0 failed, 40 skipped; no optional tools; not G4 x64 |
| Windows 10 x64 desktop (G3) | BLOCKED / UNVERIFIED | No KVM/QEMU/ISO/license/PC; Wine hung in wineboot |
| Windows 11 x64 desktop (G4) | BLOCKED / UNVERIFIED | Same blocker as G3 |
| Wine lane | FAILED | `wineboot` hangs under gVisor; no Windows result claimed |

## 2. Changes in the ninth pass (commits `fb291832`, `a9294135`, `11931790`, `98d29777`)

1. **7z runtime limits (H04-T03)** — `RunLimits` in `adapters/base.py` with
   POSIX preexec rlimits (`RLIMIT_AS`, `RLIMIT_CPU`, `RLIMIT_FSIZE`,
   `RLIMIT_NOFILE`), Windows Job Object memory/CPU limits, and a polling
   workspace monitor for bytes and file count. Archive workspace cap is
   `min(max_archive_total_bytes, compressed_size * max_archive_ratio + 1)`;
   extracted member sizes and expected member set are verified against the
   7z listing; private workspace and postwalk without link following; atomic
   publish. New tests reject fake 7z `FLOOD`, `MANY` and `SIZELIE` listings
   fail-closed with `SECURITY_VIOLATION` and leave an outside sentinel
   unchanged; memory, workspace bytes/files and POSIX file-size limits kill
   the child; no partial output is published. Real 7zz 25.01 roundtrip
   passes locally and real 7z tests pass on Linux and Windows CI tools lanes.
2. **Windows Job Objects and process lifecycle (H05-T04)** — every Windows
   `run_tool` call wraps the child in a Job Object (`KILL_ON_JOB_CLOSE`,
   memory/CPU limits, `CREATE_SUSPENDED` + `AssignProcessToJobObject` +
   `NtResumeProcess` to remove the assignment race, `TerminateJobObject` on
   early exit/timeout/cancel). POSIX uses process groups/sessions. Native
   Windows Server 2025 and Windows 11 ARM64 lanes pass grandchild-after-exit,
   timeout tree kill, cancel, pipe flooding, memory limit and early-exit
   cleanup tests.
3. **Native forced-termination crash test (H06-T01)** — `SIGKILL` on POSIX
   and `TerminateProcess` on Windows with a real fake tool; orphan
   `.omnifile-*` workspace is observed and cleaned by the next manager while
   SQLite `integrity_check` stays ok. Existing tests cover rollback after
   auxiliary failure and crash between publish and store commit.
4. **Native Windows filesystem contracts (H07-T02)** — Windows Server 2025
   and Windows 11 ARM64 runs cover Unicode/Persian/spaces, drive letters,
   deep long path with extended prefix, 300-char component ->
   `PATH_TOO_LONG` (winerror 123 and 206 translated), junction rejection,
   exclusive lock -> `OUTPUT_LOCKED`, UNC via localhost admin share, and
   archive/CLI cases for reserved names, ADS, trailing dot/space and case
   collisions. Two Unicode tool-folder tests still skip on Windows because
   the `.cmd` fake-tool launcher cannot resolve a non-ASCII folder.
5. **CMD smoke and console matrix (H07-T04)** — Windows base CI runs a real
   CMD smoke (`doctor --json`, invalid config exit 2, convert, verify, JSON
   parsed and asserted); PowerShell 7 and Windows PowerShell 5.1 smokes pass;
   Ubuntu bash smoke passes; subprocess exit codes 0/2/3/4/5/6/7/8 verified.
   Windows 10/11 desktop consoles and zsh were not tested.
6. **Windows real tools lane (H08-T03)** — CI installs FFmpeg, 7zip, Pandoc,
   ImageMagick, LibreOffice, Calibre, Ghostscript, Tesseract and OCRmyPDF;
   doctor shows all adapters available with versions; real conversions and
   validation pass (LibreOffice office routes, Calibre EPUB->AZW3, OCRmyPDF,
   ImageMagick HEIC/AVIF, Pandoc, FFmpeg, 7z). `_FORMAT_LINE` now accepts the
   ImageMagick 7 module column. pillow-heif and Docling OCR models stay
   Linux-only (2 tests skip).
7. **Repeatable provisioning (H03-T07)** — CI run from a Linux push
   provisions Ubuntu, native Windows Server 2025 and native Windows 11 ARM64
   ephemeral runners; safe logs/artifacts are stored under
   `artifacts/test-reports/ci/98d29777/`, no snapshots or secrets are
   committed, and Windows 10/11 desktop status stays independently BLOCKED
   under G3/G4.
8. **Coverage (H14-T04)** — local base14 meets 95.32% line / 90.12% branch;
   three Windows-only pragmas were added in `base.py` for Job Object paths
   exercised on native Windows lanes (16 total). No test was weakened;
   Ubuntu/Windows CI coverage stays below target due to absent optional
   tools and is recorded as a limitation.

## 3. Completed ledger summary (ninth pass)

- **PASSED:** 88 tasks, including new `H03-T07`, `H04-T03`, `H05-T04`,
  `H06-T01`, `H07-T02`, `H07-T04`, `H08-T03`.
- **BLOCKED (5):** `H03-T01`, `H03-T02`, `H04-T05`, `H07-T05`, `H19-T01`.
- **FAILED (1):** `H03-T05` (Wine under gVisor).
- **N/A (1):** `H17-T04` (no native installer/exe in scope).
- Full ledger: [TASK_LEDGER.jsonl](docs/reports/readiness/TASK_LEDGER.jsonl);
  gates: [RELEASE_GATE.json](docs/reports/readiness/RELEASE_GATE.json);
  coverage: [COVERAGE.md](docs/reports/readiness/COVERAGE.md).

## 4. Open blockers and limitations

1. **Windows 10/11 x64 desktop (G3/G4):** BLOCKED. No `/dev/kvm`, no
   QEMU/Docker/Podman, no legal Windows 10/11 ISO/license, no Windows PC;
   Wine hangs in `wineboot`. GitHub hosted runners are Windows Server
   2022/2025 and Windows 11 ARM64 only. Re-check evidence:
   `artifacts/test-reports/readiness/recheck-20270101/blockers.txt`.
2. **Pillow advisory:** 13.0.0 is latest on PyPI and OSV lists it as last
   affected (GHSA-rr9w-vmjp-9cg9 / CVE-2026-137940); fixed 13.1.0 scheduled
   2027-01-02. Needs owner waiver or wait, then compatibility test and lock
   update.
3. **H03-T05 Wine:** FAILED; not Windows evidence.
4. **H07-T05 distro/desktop matrix:** Linux distro cells (Debian/Fedora/RHEL)
   not run; Windows 10/11 desktop not available.
5. **Coverage:** met on local Linux base14 (95.32%/90.12%); Ubuntu CI
   92.08%/84.99%, Windows Server CI 91.68%/84.31%, Windows 11 ARM64 no
   coverage; recorded limitation.
6. **Linux-only optional paths:** pillow-heif and Docling OCR model tests are
   run only in the Linux OCR lane; OCR corpus is synthetic. Windows offline
   wheelhouse not tested.
7. **Human visual review P07-T04-S02** of the real photo is outstanding.
8. **Benchmark:** environmental slowdowns vs Dec 26 baseline; no speedup
   claimed.

## 5. History

Earlier passes on 2026-12-28..2026-12-31 closed the remaining areas and are
kept in git history and in `docs/reports/readiness/H00..H19.md`,
`DASHBOARD.md`, `COVERAGE.md` and `RESUME.md`. No tag and no release were
created. `main` was updated with the candidate and documentation commits. The
repository visibility and Actions settings were not changed.
