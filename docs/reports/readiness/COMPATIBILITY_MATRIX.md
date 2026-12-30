# OmniFile Engine — Compatibility Matrix (readiness pass 2026-12-30)

- Local evidence: Linux host full suite with all host tools
  (`artifacts/test-reports/local-tools/20261229-alltools/`), pairwise matrix
  (`.../20261229-pairwise/`), recovery drill (`.../recovery-drill/`), OCR
  real-tools (`.../20261229-ocr/`), doctor (`.../20261229-office/doctor.json`).
- CI evidence: run `52630202220` (commit `edf0c74e`, all 6 jobs success);
  `artifacts/test-reports/ci/edf0c74e/` and `artifacts/test-reports/ci/30bf1e81/`.
- Overall gate: see [RELEASE_GATE.json](RELEASE_GATE.json).

## 1. Operating systems and lanes

| Cell | Required? | Method | Version / build | Result | Evidence |
| --- | --- | --- | --- | --- | --- |
| Linux container host (gVisor) | required for local work | local venv, Python 3.12.3; FFmpeg 7.0.2, 7zz 25.01, Pandoc 3.1.11.1, LibreOffice 26.2.7.3, Calibre 9.21.0, ImageMagick 7.1.2-31, OCRmyPDF 17.16.0, Tesseract 5.5.6 | Ubuntu 24.04 container, gVisor, 4 vCPU / 8 GiB | PASSED: 282 passed, 3 skipped, 0 failed; 88.77% line (4434/4995) / 79.40% branch (1380/1738) | `artifacts/test-reports/local-tools/20261229-alltools/` |
| Linux OCR real-tools lane (venv `/tmp/omni-ocr-venv`) | optional OCR lane | pillow-heif 1.9.0 + torch 2.16.0+cpu + OCR tools | Python 3.12.3 | PASSED: 9 passed, 0 skipped (pandoc, 7z, ImageMagick HEIC+AVIF, OCRmyPDF, Calibre EPUB->AZW3, LibreOffice, pillow-heif HEIC, 2 Docling OCR) | `artifacts/test-reports/local-tools/20261229-ocr/real-tools.log`; `real-tools-junit.xml` |
| Ubuntu CI (`ubuntu-latest`) base | required | GitHub Actions, uv 0.14.0 | Ubuntu 26.04, Python 3.12.16 | PASSED: 238 passed, 0 failed, 21 skipped, 84.16% line / 71.78% branch | run `52630202220`; `artifacts/test-reports/ci/edf0c74e/ubuntu-test/` |
| Ubuntu CI `tools-linux` | required | apt FFmpeg, Pandoc, 7z, ImageMagick | FFmpeg 8.0.1, Pandoc 3.7, 7zip 26.0 | PASSED on `30bf1e81`: 257 tests, 0 failed, 6 skipped; route matrix 434/434 passed | `artifacts/test-reports/ci/30bf1e81/linux-tools/` |
| Windows Server 2025 CI (`windows-latest`) base | supplementary native Windows lane | PowerShell 7 + 5.1, uv 0.14.0 | Windows Server 2025 10.0.26100, Python 3.12.10 | PASSED: 226 passed, 0 failed, 33 skipped, 83.71% line / 71.25% branch; pwsh and PS 5.1 smoke pass | `artifacts/test-reports/ci/edf0c74e/win-test/` |
| Windows Server 2025 CI `tools-windows` | supplementary native Windows lane | Chocolatey FFmpeg 9.1, 7zip 26.6.0, Pandoc 3.15 | Python 3.12.10 | PASSED on `30bf1e81`: 257 tests, 0 failed, 19 skipped; route matrix 434/434; clean wheel/sdist/Persian-path lifecycle on `edf0c74e` | `artifacts/test-reports/ci/30bf1e81/win-tools/`; `artifacts/test-reports/ci/edf0c74e/dist-windows/` |
| Windows 10 x64 desktop | required (G3) | native VM/PC, PowerShell 5.1/7 + CMD | not available | BLOCKED / UNVERIFIED | no KVM/QEMU/ISO/license/PC; Wine hung in `wineboot` under gVisor |
| Windows 11 x64 desktop | required (G4) | native VM/PC with UEFI/TPM | not available | BLOCKED / UNVERIFIED | same blocker as Windows 10 |
| Wine on Linux | optional fallback | isolated prefix with Windows Python 3.12 | Wine 12/8 under gVisor | FAILED | `wineboot` hung; no Windows evidence claimed |
| Debian/Fedora/RHEL containers or VMs | optional | not available (no docker/qemu/root) | — | NOT_RUN | — |
| ARM64, Python 3.13 | exploratory | not run | — | NOT_RUN | package pins `>=3.12,<3.13` |

## 2. Test counts and quality

| Lane | Tests | Passed | Failed | Skipped | Coverage / notes |
| --- | --- | --- | --- | --- | --- |
| Linux host baseline `2b758006` | 207 | 199 | 0 | 8 | 85% line, before readiness fixes |
| Linux host all tools (2026-12-30) | 285 | 282 | 0 | 3 | 88.77% line (4434/4995), 79.40% branch (1380/1738); skips: pillow-heif absent, 2 OCR-model tests |
| Linux host prior lane `30bf1e81` | 257 | 251 | 0 | 6 | 87.78% line / 77.22% branch (FFmpeg + 7z + Pandoc only) |
| SIMULATED_WINDOWS contracts `30bf1e81` | 67 | 67 | 0 | 0 | — |
| Ubuntu CI base `edf0c74e` | 259 | 238 | 0 | 21 | 84.16% line (4118/4893), 71.78% branch (1226/1708) |
| Ubuntu CI tools `30bf1e81` | 257 | 251 | 0 | 6 | route matrix 434 capabilities, 434 passed, 0 problems |
| Windows Server CI base `edf0c74e` | 259 | 226 | 0 | 33 | 83.71% line (4096/4893), 71.25% branch (1217/1708) |
| Windows Server CI tools `30bf1e81` | 257 | 238 | 0 | 19 | route matrix 434/434 passed |
| Pairwise matrix (Linux host) | 70 rows | 26 succeeded | 43 expected failures + 1 blocked | — | 14 routes x 5 variants x 5 policies; pair coverage 70/70, 70/70, 25/25; problems 0 |
| Recovery drill (Linux host) | 4 steps | 4 | 0 | 0 | clean venv at Persian+space path, wheel from site-packages, SIGKILL batch resume, SIGTERM interrupt exit 8 + resume, SQLite integrity ok |
| Quality tools (local, prior) | — | pass | 0 | — | Atheris fuzz 4 targets, ~2.12M runs, 0 crashes; mutation 20/20 killed; soak 32 conversions + 3 batches, RSS +5.2 MB, RLIMIT checks pass |

Expected failures in the pairwise matrix are empty, truncated, missing and
misextension inputs under policies that must reject them (for example
`INVALID_INPUT`, `OUTPUT_EXISTS`, `CONVERSION_FAILED`). Every normal-variant
row either succeeded or produced the expected policy error
(`png_to_jpg` + `overwrite_error` -> `OUTPUT_EXISTS`). Raw data:
`artifacts/test-reports/local-tools/20261229-pairwise/pairwise.json`,
[PAIRWISE_MATRIX.md](PAIRWISE_MATRIX.md).

## 3. Skip inventory (latest local all-tools lane, 3 skips)

1. `tests/test_real_tools.py:139` — `pillow-heif` is not installed in the base
   venv (it is installed only in the OCR lane venv; the OCR lane run passes it).
2-3. `tests/test_real_tools.py:255/281` — `OMNIFILE_REAL_OCR=1` with torch,
   docling-ibm-models and tesseract is not set for the base venv (the OCR lane
   run passes both).

Windows Server CI tools lane (19 skips on `30bf1e81`): 13 POSIX signal/process
tests, 4 missing real tools (LibreOffice, Calibre, OCRmyPDF, ImageMagick HEIC)
and 2 OCR model tests. No test was deleted or weakened.

## 4. Tool matrix (this pass)

| Tool | Linux host | Ubuntu CI tools | Windows Server CI tools |
| --- | --- | --- | --- |
| FFmpeg / ffprobe | 7.0.2-static | 8.0.1 apt | 9.1 Chocolatey |
| Pandoc | 3.1.11.1 | 3.7.0.2 apt | 3.15 Chocolatey |
| 7z | 7zz 25.01 | 7zip 26.0 apt | 7zip 26.6.0 Chocolatey |
| ImageMagick | 7.1.2-31 Q16-HDRI (HEIC + AVIF delegates verified) | installed (probe available False on CI) | absent |
| LibreOffice | 26.2.7.3 (real convert tests pass) | absent | absent |
| Calibre | 9.21.0 (real EPUB->AZW3 passes, `QT_QPA_PLATFORM=offscreen`) | absent | absent |
| OCRmyPDF + Tesseract | 17.16.0 + 5.5.6 in `/tmp/omni-ocr-env` (OCR lane) | absent | absent |
| `pillow-heif` | 1.9.0 in OCR lane venv only | absent | absent |
| OCR models (Torch, docling-ibm-models, rapidocr) | in OCR lane venv + HF cache | absent | absent |

## 5. Filesystem and process contracts

| Contract | Linux | Windows Server CI | Windows 10/11 desktop |
| --- | --- | --- | --- |
| APPDATA/LOCALAPPDATA paths | tested via explicit platform helper | doctor report shows AppData paths | UNVERIFIED |
| ASCII + Unicode/Persian filenames | tested (including recovery drill path with space + Persian) | existing suite passed | UNVERIFIED |
| Long paths >260 chars | n/a | test uses `\\?\` prefix; product does not add it | limited by OS policy |
| Reserved names/ADS/trailing dot/space | tested in path policy | same tests pass | UNVERIFIED |
| UNC shares, junctions, locked/antivirus files | simulated error codes only | not tested natively | UNVERIFIED |
| Console encoding UTF-8 | tested | pwsh and PS 5.1 smoke use UTF-8 | CMD not tested |
| Process tree kill | POSIX process group incl. early parent exit; SIGTERM CLI exit 8 tested in fault-injection suite | `taskkill /T /F` while parent lives; Job Objects not used | UNVERIFIED |
| Cross-volume publish | simulated EXDEV | real Windows path; fsync bug found and fixed | UNVERIFIED |
| Multi-file publish rollback | tested with forced failure | same contract tests pass | UNVERIFIED |

## 6. Security, quality and supply chain

| Item | Result |
| --- | --- |
| 7z preflight/verify | Strict preflight + post-walk + `7z t`/MAGIC; fake and real 7z tests pass on Linux and Windows tools lanes |
| Runtime quotas for 7z | Not enforced (no cgroups/root); fail-closed metadata checks only |
| Dependency audit | `pip-audit`: base venv 106 dists, OCR venv 124 dists; only pillow 13.0.0 CVE-2026-137940 (no fixed release). OCR venv setuptools upgraded to clear 3 advisories |
| Static analysis | Bandit 1.9.4: 0 high, 5 medium (reviewed false positives), 6 low; Ruff S clean |
| Secret scan | 0 findings in product paths and workflow; generated ledger/gate files only |
| Coverage | Linux 88.77% line / 79.40% branch; Ubuntu CI 84.16% / 71.78%; Windows Server 83.71% / 71.25% — below 95%/90% target |
| Fuzz | Atheris 4 targets, 20 s each, ~2.12M runs, 0 crashes (bounded) |
| Mutation testing | 20/20 selected mutants killed (bounded set) |
| Human photo review (P07-T04-S02) | Outstanding (cannot be signed by an agent) |
