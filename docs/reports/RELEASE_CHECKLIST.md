# Release Checklist (OmniFile Engine 0.1.0)

Candidate: `omnifile-engine` 0.1.0 (unreleased, no tag, no commit made).

| Gate | Status | Evidence |
| --- | --- | --- |
| Source tree separated from Docling core | pass | `docs/decisions/D-001-product-package-layout.md`; root `docling/` and root `pyproject.toml` unchanged |
| Locked install works | pass | `omnifile/uv.lock`; `uv lock` + `uv sync` installed 91 packages (`.venv` ~394 MB) |
| Docling pinned to 2.159.2 via public API | pass | `pyproject.toml`; `omnifile doctor --json` shows 2.159.2; content tests |
| Tests | pass (Linux) | hermetic suite plus `tests/test_real_tools.py` (real LibreOffice/Pandoc/Calibre/OCRmyPDF/ImageMagick/7-Zip and Docling OCR); see `E2E_REPORT.md`, `REAL_TOOLS.md` |
| Lint / format / type | pass | ruff clean; ty clean |
| Capability matrix snapshot | pass | `docs/reports/ACCEPTANCE_MATRIX.md` (supported 242, optional 128, unavailable 54) |
| Threat model and error catalog | pass | `docs/security/THREAT_MODEL.md`, `docs/ERROR_CATALOG.md` |
| SBOM and notices | pass | `docs/oss/SBOM.md`, `docs/oss/PROVENANCE.md`, `THIRD_PARTY_NOTICES.md`, `artifacts/sbom/packages.json` |
| Dependency audit | open risk | `pip-audit`: Pillow 13.0.0 CVE-2026-137940 (`GHSA-rr9w-vmjp-9cg9`). OSV lists `last_affected: 13.0.0` and PyPI latest is 13.0.0, so no fixed release exists yet |
| Benchmark baseline | pass | `docs/reports/BENCHMARK.md`, `artifacts/bench/baseline.json` |
| Windows 10/11 + PowerShell 5.1 | blocked | `docs/reports/WINDOWS_COMPATIBILITY.md` |
| Real optional tools (LibreOffice, Pandoc, Calibre, OCRmyPDF, 7z) | pass (Linux) | `docs/reports/REAL_TOOLS.md`: real conversions with LibreOffice 25.8.6.2, Pandoc 3.15, Calibre 9.21.0, OCRmyPDF 17.16.0, Tesseract 5.5.6, ImageMagick 7.1.2, 7-Zip 26.06; 8 real tests passed |
| Scanned PDF / OCR quality | pass (Linux, limited) | `docs/reports/OCR_QUALITY.md`: exact English ground truth with Tesseract CLI and RapidOCR; real scans/handwriting not evaluated |
| Docling video pipeline (transcription + frames) | pass (Linux experiment) | `docs/reports/REAL_TOOLS.md`: `whisper_s2t` tiny on an 11 s clip; correct transcript, 4 frames. Product media routes stay on FFmpeg; diarization not tested |
| GitHub Actions workflow executed | blocked (account billing) | Run 52080998630 for commit `6468c989`: all 3 jobs failed in seconds with zero steps; GitHub says recent account payments failed or the spending limit needs to increase. Workflow and Actions permissions are correct |
| Clean install in a separate environment | pass | wheel installed into a new venv `/tmp/omni-wheel-venv2`; `omnifile formats list --json`, `omnifile doctor --json` and `convert PNG->BMP` run from outside the repo (0.1.0, Docling 2.159.2, 11 adapters, 242 supported) |
| Wheel/sdist build and entry point test | pass | `uv build` -> `dist/omnifile_engine-0.1.0-py3-none-any.whl` and `.tar.gz`; console script `omnifile` works |
| Version and changelog | pass | `omnifile/pyproject.toml` 0.1.0; `omnifile/CHANGELOG.md` |
| Git commit / tag / release | commit done, tag open | commit `6468c989` pushed on branch `freebuff/41ee5608e33fffa80a00ae96`; tag waits for the full gate (Windows, CI) |

## Release decision

**Not ready for a public release.** The Linux snapshot is usable for the
verified routes in the acceptance matrix; the wheel builds and installs in a
clean venv; real optional tools and OCR are verified on Linux. Windows
support, GitHub Actions execution (blocked by the account billing limit) and
the Pillow advisory must be closed or explicitly accepted before a release.
