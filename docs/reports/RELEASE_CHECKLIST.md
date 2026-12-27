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
| Dependency audit | open risk | `pip-audit`: Pillow 13.0.0 CVE-2026-137940, no fixed version listed |
| Benchmark baseline | pass | `docs/reports/BENCHMARK.md`, `artifacts/bench/baseline.json` |
| Windows 10/11 + PowerShell 5.1 | blocked | `docs/reports/WINDOWS_COMPATIBILITY.md` |
| Real optional tools (LibreOffice, Pandoc, Calibre, OCRmyPDF, 7z) | blocked | binaries absent; fake-tool tests only |
| Scanned PDF / OCR quality | blocked | models/Torch not installed; no CER/WER measured |
| GitHub Actions workflow executed | not run | `.github/workflows/omnifile-ci.yml` added; never executed on GitHub |
| Clean install in a separate environment | pass | wheel installed into a new venv `/tmp/omni-wheel-venv2`; `omnifile formats list --json`, `omnifile doctor --json` and `convert PNG->BMP` run from outside the repo (0.1.0, Docling 2.159.2, 11 adapters, 242 supported) |
| Wheel/sdist build and entry point test | pass | `uv build` -> `dist/omnifile_engine-0.1.0-py3-none-any.whl` and `.tar.gz`; console script `omnifile` works |
| Version and changelog | pass | `omnifile/pyproject.toml` 0.1.0; `omnifile/CHANGELOG.md` |
| Git commit / tag / release | not done | no commit or tag was requested; worktree on base `cc6981bf` |

## Release decision

**Not ready for a public release.** The Linux snapshot is usable for the
verified routes in the acceptance matrix; the wheel builds and installs in a
clean venv. Windows support, real optional tools, OCR/scanned PDF, CI
execution and the Pillow advisory must be closed or explicitly accepted before
a release.
