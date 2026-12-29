# OmniFile Engine — Compatibility Matrix (readiness pass 2026-12-29)

Commit in evidence: `30bf1e81` (CI run 52616033069, all 6 jobs success) and local lanes on the same code
(`ffbbb817` differs only in the CI workflow file). Overall gate: see
[RELEASE_GATE.json](RELEASE_GATE.json).

## 1. Operating systems and lanes

| Cell | Required? | Method | Version / build | Result | Evidence |
| --- | --- | --- | --- | --- | --- |
| Linux container host (gVisor) | required for local work | local venv, Python 3.12.3, FFmpeg 7.0.2-static + 7zz 25.01 + Pandoc 3.1.11.1 | Ubuntu 24.04 container, gVisor, 4 vCPU / 8 GiB | PASSED: 257 passed, 6 skipped, 87.78% line (4295/4893), 77.22% branch (1319/1708); SIMULATED_WINDOWS 67 passed | `artifacts/test-reports/30bf1e81/linux-x86_64/linux-base/20261229T211856Z/`; `.../simulated-windows/20261229T211856Z/` |
| Ubuntu CI (`ubuntu-latest`) base | required | GitHub Actions, uv 0.14.0 | Ubuntu 26.04, Python 3.12.16 | PASSED: 257 tests, 0 failed, 21 skipped, 84.16% line / 71.78% branch | run `52616033069`; `artifacts/test-reports/ci/30bf1e81/ubuntu-test/` |
| Ubuntu CI `tools-linux` | required | apt FFmpeg, Pandoc, 7z, ImageMagick | FFmpeg 8.0.1, Pandoc 3.7, 7zip 26.0 | PASSED: 257 tests, 0 failed, 6 skipped; route matrix 434/434 passed | `artifacts/test-reports/ci/30bf1e81/linux-tools/` |
| Windows Server 2025 CI (`windows-latest`) base | supplementary native Windows lane | PowerShell 7 + 5.1, uv 0.14.0 | Windows Server 2025 10.0.26100, Python 3.12.10 | PASSED: 257 tests, 0 failed, 33 skipped, 83.71% line / 71.25% branch; pwsh and PS 5.1 smoke pass | `artifacts/test-reports/ci/30bf1e81/win-test/` |
| Windows Server 2025 CI `tools-windows` | supplementary native Windows lane | Chocolatey FFmpeg 9.1, 7zip 26.6.0, Pandoc 3.15 | Python 3.12.10 | PASSED: 257 tests, 0 failed, 19 skipped; route matrix 434/434 passed; clean wheel/sdist/Persian-path lifecycle job passed | `artifacts/test-reports/ci/30bf1e81/win-tools/`; `.../dist-windows/` |
| Windows 10 x64 desktop | required (G3) | native VM/PC, PowerShell 5.1/7 + CMD | not available | BLOCKED / UNVERIFIED | no KVM/QEMU/ISO/license/PC; Wine hung in `wineboot` under gVisor |
| Windows 11 x64 desktop | required (G4) | native VM/PC with UEFI/TPM | not available | BLOCKED / UNVERIFIED | same blocker as Windows 10 |
| Wine on Linux | optional fallback | isolated prefix with Windows Python 3.12 | Wine 12/8 under gVisor | FAILED | `wineboot` hung in `rundll32 setupapi InstallHinfSection Wow64Install`; cleaned up; no Windows evidence |
| Debian/Fedora/RHEL containers or VMs | optional | not available (no docker/qemu/root) | — | NOT_RUN | — |
| ARM64, Python 3.13 | exploratory | not run | — | NOT_RUN | package pins `>=3.12,<3.13` |

## 2. Test counts and quality

| Lane | Tests | Passed | Failed | Skipped | Coverage / notes |
| --- | --- | --- | --- | --- | --- |
| Linux host baseline `2b758006` | 207 | 199 | 0 | 8 | 85% line, before readiness fixes |
| Linux host full `30bf1e81` tools | 257 | 257 | 0 | 6 | 87.78% line (4295/4893), 77.22% branch (1319/1708); SIMULATED_WINDOWS 67 passed |
| Ubuntu CI base `30bf1e81` | 257 | 257 | 0 | 21 | 84.16% line (4118/4893), 71.78% branch (1226/1708) |
| Ubuntu CI tools `30bf1e81` | 257 | 257 | 0 | 6 | route matrix 434 capabilities, 434 passed, 0 problems |
| Windows Server CI base `30bf1e81` | 257 | 257 | 0 | 33 | 83.71% line (4096/4893), 71.25% branch (1217/1708); 33 skips are FFmpeg/Pandoc absent + POSIX-simulation tests |
| Windows Server CI tools `30bf1e81` | 257 | 257 | 0 | 19 | route matrix 434/434 passed; 19 skips = 13 POSIX-simulation + 4 missing real tools + 2 OCR models |
| Quality tools (local) | — | pass | 0 | — | Atheris fuzz 4 targets, ~2.12M runs, 0 crashes; soak 32 conversions + 3 batches, RSS +5.2 MB, RLIMIT_NOFILE=64 and RLIMIT_AS=1GiB children pass |

Prior-pass runs remain recorded in `artifacts/test-reports/` (`faf04012`,
`5edb76d1`) and in the H01..H19 history.

## 3. Skip inventory

Linux host tools lane (6 skips, all justified by absent optional tools/models):

1. `tests/test_real_tools.py` — ImageMagick missing
2. `tests/test_real_tools.py` — OCRmyPDF missing
3. `tests/test_real_tools.py` — Calibre missing
4. `tests/test_real_tools.py` — LibreOffice missing
5-6. `tests/test_real_tools.py:218/244` — `OMNIFILE_REAL_OCR=1` + torch/docling-ibm-models/tesseract absent

Windows Server tools lane (19 skips): 13 POSIX signal/process-group tests
(`test_simulation.py`, 2 in `test_security.py`, 1 in `test_windows_contracts.py`),
4 missing real tools (LibreOffice, Calibre, OCRmyPDF, ImageMagick HEIC) and 2
OCR model tests. Optional-adapter contract tests and fake 7z tests no longer
skip on Windows. No test was deleted or weakened.

## 4. Tool matrix (this pass)

| Tool | Linux host | Ubuntu CI tools | Windows Server CI tools |
| --- | --- | --- | --- |
| FFmpeg / ffprobe | 7.0.2-static | 8.0.1 apt | 9.1 Chocolatey |
| Pandoc | 3.1.11.1 (official binary) | 3.7.0.2 apt | 3.15 Chocolatey |
| 7z | 7zz 25.01 (official binary) | 7zip 26.0 apt | 7zip 26.6.0 Chocolatey |
| ImageMagick | absent | installed (probe available False on CI) | installed (probe available False on CI) |
| LibreOffice, Calibre, Tesseract, OCRmyPDF, Ghostscript, pillow-heif | absent | absent | absent |
| OCR models (Torch, docling-ibm-models, rapidocr) | absent | absent | absent |

## 5. Filesystem and process contracts

| Contract | Linux | Windows Server CI | Windows 10/11 desktop |
| --- | --- | --- | --- |
| APPDATA/LOCALAPPDATA paths | tested via explicit platform helper | doctor report shows AppData paths | UNVERIFIED |
| ASCII + Unicode/Persian filenames | tested | existing suite passed | UNVERIFIED |
| Long paths >260 chars | n/a | test uses `\\?\` prefix; product does not add it | limited by OS policy |
| Reserved names/ADS/trailing dot/space | tested in path policy | same tests pass | UNVERIFIED |
| UNC shares, junctions, locked/antivirus files | simulated error codes only | not tested natively | UNVERIFIED |
| Console encoding UTF-8 | tested | pwsh and PS 5.1 smoke use UTF-8 | CMD not tested |
| Process tree kill | POSIX process group incl. early parent exit | `taskkill /T /F` while parent lives; Job Objects not used | UNVERIFIED |
| Cross-volume publish | simulated EXDEV | real Windows path; fsync bug found and fixed | UNVERIFIED |
| Multi-file publish rollback | tested with forced failure | same contract tests pass | UNVERIFIED |

## 6. Security, quality and supply chain

| Item | Result |
| --- | --- |
| 7z preflight/verify | Strict preflight + post-walk + `7z t`/MAGIC; fake and real 7z tests pass on Linux and Windows tools lanes |
| Runtime quotas for 7z | Not enforced (no cgroups/root); fail-closed metadata checks only |
| Dependency audit | `pip-audit`: 89 packages, 1 advisory: pillow 13.0.0 CVE-2026-137940, no fixed release |
| Coverage | Linux 85% / 77.02%; Ubuntu CI 81% / 71.45%; Windows Server 80% / 70.93% — below 95%/90% target |
| Fuzz | Atheris 4 targets, 20 s each, ~2.12M runs, 0 crashes (bounded) |
| Mutation testing | Not run |
| Human photo review (P07-T04-S02) | Outstanding (cannot be signed by an agent) |
