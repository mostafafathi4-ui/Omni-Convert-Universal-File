# OmniFile Engine — Compatibility Matrix (readiness pass 2026-12-29)

Commit in evidence: `5edb76d1` (Linux host) and native Windows Server CI run
on the same commit. Overall gate: see [RELEASE_GATE.json](RELEASE_GATE.json).

## 1. Operating systems and lanes

| Cell | Required? | Method | Version / build | Result | Evidence |
| --- | --- | --- | --- | --- | --- |
| Linux container host (gVisor) | required for local work | local venv, Python 3.12.3 | Ubuntu 24.04 container, kernel 4.4 gVisor, 4 vCPU / 8 GiB | PASSED: 224 passed, 8 skipped, 84.28% line, 76.19% branch | `artifacts/test-reports/faf04012/linux-x86_64/linux-base/20261229T004030Z/` |
| Ubuntu 24.04 CI (GitHub `ubuntu-latest`) | required | GitHub Actions, uv 0.14.0 | Python 3.12, FFmpeg + Pandoc apt | PASSED: base, tools-linux, build jobs | run `52422008493` |
| Windows Server 2025 CI (`windows-latest`) | supplementary native Windows lane | GitHub Actions, PowerShell 7 + 5.1, uv 0.14.0 | Windows Server 2025 10.0.26100, Python 3.12 | PASSED tests: 234 passed, 0 failed, 47 skipped; FFmpeg 9.1 tool job and clean build job pass | Windows Server is NOT Windows 10/11 desktop |
| Windows 10 x64 desktop | required (G3) | native VM/PC, PowerShell 5.1/7 + CMD | not available | BLOCKED / UNVERIFIED | no KVM/QEMU/ISO/license/PC; Wine hung in `wineboot` under gVisor |
| Windows 11 x64 desktop | required (G4) | native VM/PC with UEFI/TPM | not available | BLOCKED / UNVERIFIED | same blocker as Windows 10 |
| Wine on Linux | optional fallback | isolated prefix with Windows Python 3.12 | Wine 12/8 under gVisor | FAILED | `wineboot` hung in `rundll32 setupapi InstallHinfSection Wow64Install`; cleaned up; no Windows evidence |
| SIMULATED_WINDOWS | required contract lane | Linux tests with `nt`/WinAPI boundary fakes | Python 3.12.3 | PASSED | `artifacts/test-reports/faf04012/linux-x86_64/simulated-windows/20261229T004030Z/` |
| Debian/Fedora/RHEL containers or VMs | optional | not available (no docker/qemu/root) | — | NOT_RUN | — |
| ARM64, Python 3.13 | exploratory | not run | — | NOT_RUN | package pins `>=3.12,<3.13` |

## 2. Test counts per lane

| Lane | Tests | Passed | Failed | Skipped | Notes |
| --- | --- | --- | --- | --- | --- |
| Linux host baseline `2b758006` | 207 | 199 | 0 | 8 | 85% line, before readiness fixes |
| Linux host full `faf04012` (FFmpeg on PATH) | 232 | 224 | 0 | 8 | 84.28% line, 76.19% branch |
| SIMULATED_WINDOWS `faf04012` | 60 | 60 | 0 | 0 | includes 24 `test_windows_contracts.py` tests |
| Ubuntu CI base (`52422008493`) | 232 | 224 | 0 | 8 | ruff, format, ty, pytest, pwsh smoke, wheel smoke pass |
| Windows Server CI (`faf04012`) | 233 | 232 | 1 | 47 | failure was Windows `os.fsync` on read-only handle, fixed |
| Windows Server CI (`f2ccffe9` tests) | 233 | 233 | 0 | 47 | PS 5.1 smoke failed because it called unsupported `--version` |
| Windows Server CI (`624c102b` / `52422008493` tests) | 234 | 234 | 0 | 47 | PS 5.1 smoke failed because PNG→PNG has no route; workflow fixed in `5edb76d1` |
| Windows tools CI (`624c102b`) | 24 | 24 | 0 | 12 | FFmpeg 9.1 via Chocolatey; 2 product bugs fixed (filter parsing, loudnorm FLAC frames) |
| Linux tools CI (`624c102b`) | collected requires_tool subset | pass | 0 | 0 | FFmpeg + Pandoc installed; log uploaded as artifact |

## 3. Skip inventory

Linux base lane (8 skips, all justified by absent optional tools/models):

1. `tests/test_real_tools.py` — 7z missing
2. `tests/test_real_tools.py` — pandoc missing
3. `tests/test_real_tools.py` — soffice missing
4. `tests/test_real_tools.py` — calibre missing
5. `tests/test_real_tools.py` — ocrmypdf missing
6. `tests/test_real_tools.py` — tesseract missing
7. `tests/test_real_tools.py:218` — `OMNIFILE_REAL_OCR=1` + torch/docling-ibm-models/tesseract absent
8. `tests/test_real_tools.py:244` — same OCR model environment

Windows Server lane (47 skips): 12 POSIX-shell fake-tool tests in
`test_optional_adapters.py`, the POSIX process-group test, 6 real optional
tools, 2 OCR model tests and environment/feature-dependent media/archive
cases (HEIC/AVIF, 7z, and tests whose Unix-only fixtures are guarded). No test
was deleted or weakened to obtain these results.

## 4. Tool matrix (this pass)

| Tool | Linux host | Ubuntu CI | Windows Server CI |
| --- | --- | --- | --- |
| FFmpeg / ffprobe | 8.x from `/opt/freebuff/ffmpeg/bin` | apt FFmpeg | Chocolatey FFmpeg 9.1 |
| Pandoc | absent | installed via apt | absent |
| 7z | absent (fake contract tests only) | absent | absent |
| LibreOffice, Calibre, ImageMagick, Tesseract, OCRmyPDF, Ghostscript | absent | absent | absent |
| pillow-heif | absent | absent | absent |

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

## 6. Security and quality gates

| Item | Result |
| --- | --- |
| 7z preflight/verify | Strict preflight + post-walk + `7z t`/MAGIC; fake-tool tests pass; real 7z binary lane missing |
| Runtime quotas for 7z | Not enforced (no cgroups/root); fail-closed metadata checks only |
| Dependency audit | `pip-audit`: 89 packages, 1 advisory: pillow 13.0.0 CVE-2026-137940, no fixed release |
| Coverage | Linux 84.28% line / 76.19% branch; Windows 76% line — below 95%/90% target |
| Fuzz / mutation | Not run in this pass |
| Human photo review (P07-T04-S02) | Outstanding (cannot be signed by an agent) |
