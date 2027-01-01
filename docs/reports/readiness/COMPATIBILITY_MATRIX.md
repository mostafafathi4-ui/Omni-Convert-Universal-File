# OmniFile Engine — Compatibility Matrix (readiness pass 2027-01-01)

- Local evidence: Linux local base14
  (`artifacts/test-reports/local-tools/20270101-base14/`), media matrix
  (`.../20261231-media/media-matrix.json`), all-tools suite
  (`.../20261229-alltools/`), pairwise matrix (`.../20261229-pairwise/`),
  recovery drill (`.../recovery-drill/`), OCR real-tools
  (`.../20261229-ocr/`).
- CI evidence: run `53194042691` on `98d29777` (branch), **all 8 jobs
  success**: Ubuntu base, Windows Server base (incl. CMD smoke), tools
  Ubuntu, tools Windows Server, optional OCR lane, build Ubuntu,
  wheel-windows, Windows 11 ARM64 exploratory
  (`artifacts/test-reports/ci/98d29777/`).
- Overall gate: see [RELEASE_GATE.json](RELEASE_GATE.json).

## 1. Operating systems and lanes

| Cell | Required? | Method | Version / build | Result | Evidence |
| --- | --- | --- | --- | --- | --- |
| Linux container host (gVisor) | required for local work | local venv, Python 3.12.3; 7zz 25.01 on PATH | Ubuntu 24.04 container, gVisor, 4 vCPU / 8 GiB | PASSED: base14 389 passed, 10 skipped, 0 failed, 95.32% line (4849/5087) / 90.12% branch (1597/1772) — coverage target met | `artifacts/test-reports/local-tools/20270101-base14/` |
| Linux media tolerance matrix | required for media claims | FFmpeg static via `scripts/media_quality.py` | Linux host | PASSED: 22 real routes, 0 problems | `artifacts/test-reports/local-tools/20261231-media/media-matrix.json` |
| Linux OCR real-tools lane | optional OCR lane | pillow-heif + torch + OCR tools | Python 3.12.3 | PASSED: 9 passed, 0 skipped | `artifacts/test-reports/local-tools/20261229-ocr/` |
| Ubuntu CI base | required | GitHub Actions, uv | Ubuntu, Python 3.12 | PASSED: 399 tests, 0 failed, 25 skipped, 92.08% line (4684/5087) / 84.99% branch (1506/1772); below target due to absent optional tools | run `53194042691`; `artifacts/test-reports/ci/98d29777/ubuntu-test/` |
| Ubuntu CI tools | required | apt FFmpeg, Pandoc, 7z, ImageMagick | FFmpeg 8.0.1, Pandoc 3.7, ImageMagick 7.1.2-18, Docling/Pillow | PASSED: 399 tests, 8 skipped, 0 failed; doctor has Docling 2.159.2, Pillow 13.0.0, pysubs2 1.9.1, Pandoc, FFmpeg, ImageMagick; LibreOffice/Calibre/OCRmyPDF not installed in this lane | run `53194042691`; `artifacts/test-reports/ci/98d29777/tools-linux/` |
| Ubuntu CI OCR lane | optional | tesseract/ocrmypdf/ghostscript + Torch models | Ubuntu, Python 3.12 | PASSED: 3 real OCR tests, 0 skipped | run `53194042691`, job `ocr-linux` |
| Windows Server 2025 CI base | supplementary native Windows lane | PowerShell 7 + 5.1 + CMD, uv | Windows Server 2025 10.0.26100, Python 3.12.10 | PASSED: 399 tests, 0 failed, 39 skipped, 91.68% line (4664/5087) / 84.31% branch (1494/1772); CMD, pwsh and PS 5.1 smokes pass; includes native filesystem, Job Object, forced-termination, UNC/junction/lock tests | run `53194042691`; `artifacts/test-reports/ci/98d29777/win-test/` |
| Windows Server 2025 CI tools | supplementary native Windows lane | Chocolatey FFmpeg 9.1, 7zip, Pandoc 3.15, ImageMagick, LibreOffice, Calibre, Ghostscript, Tesseract + OCRmyPDF | Python 3.12.10 | PASSED: 399 tests, 0 failed, 21 skipped; all adapters available: LibreOffice 26.8.3.1, Calibre 9.22.0, OCRmyPDF 17.16.1, ImageMagick 7.1.2-25 Q16-HDRI, Pandoc 3.15, FFmpeg 9.1, 7z | run `53194042691`; `artifacts/test-reports/ci/98d29777/tools-windows/` |
| Windows 11 ARM64 CI (`windows-11-arm`, exploratory) | exploratory only | GitHub Actions | Windows 11 ARM64, Python 3.12.10 | PASSED: 399 tests, 0 failed, 40 skipped; no optional tools; not G4 x64 | run `53194042691`; `artifacts/test-reports/ci/98d29777/win11-arm/` |
| Windows 10 x64 desktop | required (G3) | native VM/PC, PowerShell 5.1/7 + CMD | not available | BLOCKED / UNVERIFIED | no KVM/QEMU/ISO/license/PC; Wine hung in `wineboot` |
| Windows 11 x64 desktop | required (G4) | native VM/PC with UEFI/TPM | not available | BLOCKED / UNVERIFIED | same blocker as Windows 10 |
| Wine on Linux | optional fallback | isolated prefix with Windows Python 3.12 | Wine under gVisor | FAILED | `wineboot` hung; no Windows evidence claimed |
| Debian/Fedora/RHEL containers or VMs | optional | not available (no docker/qemu/root) | — | NOT_RUN | — |
| ARM64, Python 3.13 | exploratory | not run | — | NOT_RUN | package pins `>=3.12,<3.13` |

## 2. Test counts and quality

| Lane | Tests | Passed | Failed | Skipped | Coverage / notes |
| --- | --- | --- | --- | --- | --- |
| Linux local base14 (`98d29777`, ninth pass) | 399 | 389 | 0 | 10 | 95.32% line (4849/5087), 90.12% branch (1597/1772) — target met; 10 skips: 5 absent real tools, pillow-heif, 2 OCR-model tests and 2 Windows-only native tests |
| Linux local base13 (`a4c9cd4e`, eighth pass) | 390 | 381 | 0 | 9 | 95.48% line (4769/4995), 90.68% branch (1576/1738) |
| Ubuntu CI base (`98d29777`) | 399 | 399 | 0 | 25 | 92.08% line (4684/5087), 84.99% branch (1506/1772); below target (optional tools absent) |
| Windows Server CI base (`98d29777`) | 399 | 399 | 0 | 39 | 91.68% line (4664/5087), 84.31% branch (1494/1772); below target |
| Windows 11 ARM64 CI base (`98d29777`, exploratory) | 399 | 399 | 0 | 40 | no coverage collected in this job |
| Ubuntu CI tools (`98d29777`) | 399 | 399 | 0 | 8 | real Pandoc/FFmpeg/ImageMagick/Docling/Pillow |
| Windows Server CI tools (`98d29777`) | 399 | 399 | 0 | 21 | real LibreOffice/Calibre/OCRmyPDF/ImageMagick/Pandoc/FFmpeg/7z |
| Pairwise matrix (Linux host) | 70 rows | 26 succeeded | 43 expected failures + 1 blocked | — | 0 problems |
| Recovery drill (Linux host) | 4 steps | 4 | 0 | 0 | SIGKILL/SIGTERM resume + SQLite integrity ok |
| Quality tools (local, prior) | — | pass | 0 | — | Atheris fuzz 4 targets 0 crashes; mutation 20/20; soak 32 conversions + 3 batches |

## 3. Skip inventory (latest local base14, 10 skips)

1. `test_real_pandoc_markup_routes`, `test_real_imagemagick_heic_roundtrip`,
   `test_real_ocrmypdf_makes_searchable_pdf`, `test_real_calibre_epub_to_azw3`,
   `test_real_libreoffice_office_routes` — tools not installed in the local
   base venv; these pass in CI tools lanes.
2. `test_real_pillow_heif_roundtrip` — pillow-heif not installed (OCR lane
   passes it).
3. `test_real_docling_standard_ocr_scanned_pdf`, `test_real_docling_image_input`
   — need `OMNIFILE_REAL_OCR=1` with torch/models (OCR lane passes both).
4. `test_native_windows_unicode_spaces_drive_and_long_paths`,
   `test_native_windows_junction_and_readonly_output` — native Windows only;
   both pass on Windows Server 2025 and Windows 11 ARM64.
5. `test_run_tool_posix_file_size_limit`, `test_verify_heic_uses_imagemagick_identify`,
   POSIX fake-tool tests — skipped on Windows only.

Windows tools lane (21 skips): 13 POSIX-only process/signal tests, 2 Windows
fake-tool `.cmd` Unicode-folder tests, pillow-heif and 2 Docling OCR model
tests, and Windows-only skips of POSIX fake tests. All real tool tests
(LibreOffice, Calibre, OCRmyPDF, ImageMagick, Pandoc, FFmpeg, 7z) ran and
passed.

## 4. Tool matrix (this pass)

| Tool | Linux local base14 | Ubuntu CI tools | Windows Server CI tools |
| --- | --- | --- | --- |
| FFmpeg / ffprobe | not in base14 venv | 8.0.1 apt | 9.1 Chocolatey |
| Pandoc | absent | 3.7.0.2 apt | 3.15 Chocolatey |
| 7z | 7zz 25.01 | apt 7zip | Chocolatey 7zip |
| ImageMagick | absent | 7.1.2-18 Q16 | 7.1.2-25 Q16-HDRI |
| LibreOffice | absent | absent | 26.8.3.1, separate headless profile |
| Calibre | absent | absent | 9.22.0 |
| OCRmyPDF + Tesseract | absent | absent | 17.16.1 + Tesseract + Ghostscript |
| `pillow-heif` | absent (OCR lane 1.9.0) | absent | absent |
| OCR models (Torch, docling-ibm-models) | OCR lane | OCR CI job | absent |

## 5. Filesystem and process contracts

| Contract | Linux | Windows Server 2025 CI | Windows 11 ARM64 CI | Windows 10/11 desktop |
| --- | --- | --- | --- | --- |
| AppData default paths | tested via platform helper | doctor report shows AppData paths | doctor ok | UNVERIFIED |
| ASCII + Unicode/Persian filenames | tested | native tests pass | native tests pass | UNVERIFIED |
| Spaces, combining, emoji | tested | native tests pass | native tests pass | UNVERIFIED |
| Drive letters | N/A | native tests pass | native tests pass | UNVERIFIED |
| Deep path >260 / extended prefix | tested | native tests pass | native tests pass | UNVERIFIED |
| 300-char component | POSIX test -> PATH_TOO_LONG | native test -> PATH_TOO_LONG (winerror 123/206) | native test pass | UNVERIFIED |
| UNC path | N/A | localhost C$ admin share test pass | if accessible | UNVERIFIED |
| Reserved names / ADS / trailing dot-space / case collision | archive/CLI tests pass | archive/CLI tests pass | archive/CLI tests pass | UNVERIFIED |
| Junction / symlink rejection | symlink tests pass | native junction test pass | native junction test pass | UNVERIFIED |
| Locked/read-only output | permission tests pass | exclusive lock -> OUTPUT_LOCKED | exclusive lock -> OUTPUT_LOCKED | UNVERIFIED |
| Process tree (grandchild, timeout, cancel, early exit) | process groups tests pass | Job Objects native tests pass | Job Objects native tests pass | UNVERIFIED |
| Forced termination orphan workspace | SIGKILL test pass | TerminateProcess test pass | pass | UNVERIFIED |
| CMD / PowerShell / bash console | bash smoke pass | CMD + pwsh 7 + PS 5.1 smokes pass | pwsh smoke | UNVERIFIED |

## 6. Required gaps

G3 (Windows 10 x64 desktop) and G4 (Windows 11 x64 desktop) remain BLOCKED.
Windows Server 2025 and Windows 11 ARM64 are not substitutes.
