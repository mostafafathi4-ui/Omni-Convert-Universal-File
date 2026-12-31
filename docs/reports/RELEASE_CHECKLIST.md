# Release Checklist (OmniFile Engine 0.1.0)

Candidate: `omnifile-engine` 0.1.0 (unreleased, no tag; commits are pushed to
GitHub `main`). Updated: 2026-12-31 (UTC).

| Gate | Status | Evidence |
| --- | --- | --- |
| Source tree separated from Docling core | pass | `docs/decisions/D-001-product-package-layout.md`; root `docling/`, `pyproject.toml` and root `tests/` unchanged |
| Locked install works | pass | `omnifile/uv.lock` unchanged (91 packages); `uv sync --frozen` installs 394 MB `.venv`; `uv lock --check` in CI build job |
| Docling pinned to 2.159.2 via public API | pass | `pyproject.toml`; `omnifile doctor --json` shows 2.159.2; content tests |
| Tests | pass on Linux base and FFmpeg lanes; Windows Server CI pass | `docs/reports/TEST_EXECUTION.md`, `DASHBOARD.md`: Linux host all-tools lane 282 passed / 0 failed / 3 skipped (88.77% line / 79.40% branch), OCR lane 9/9, pairwise 70 rows, recovery drill PASSED; base lane re-run on 2026-12-31 includes new workflow, crash-recovery, media tolerance, store migration and verify tests |
| Lint / format / type | pass | `ruff format --check`, `ruff check src tests scripts`, `ty check src` clean on 2026-12-31 |
| Capability matrix snapshot | pass | `docs/reports/ACCEPTANCE_MATRIX.md` (base snapshot 242 supported / 128 optional / 54 unavailable with FFmpeg only); all-tools 448 capabilities (242 / 206 / 0) in `docs/reports/readiness/ROUTE_MATRIX.md` |
| Threat model and error catalog | pass | `docs/security/THREAT_MODEL.md`, `docs/ERROR_CATALOG.md`; error catalog conformance test passes (`tests/test_error_catalog.py`) |
| SBOM and notices | pass | `THIRD_PARTY_NOTICES.md`, `docs/oss/SBOM.md`, `docs/oss/PROVENANCE.md`, `artifacts/sbom/packages.json`, `artifacts/sbom/omnifile-engine-0.1.0.cdx.json` (CycloneDX 1.5), `artifacts/sbom/omnifile-engine-0.1.0.spdx.json` (SPDX 2.3) |
| Dependency audit | open risk (owner waiver or wait) | 2026-12-31: `pip-audit` and `OSV-Scanner` 2.8.1 report only Pillow 13.0.0 `CVE-2026-137940` / `GHSA-rr9w-vmjp-9cg9`. PyPI latest is still 13.0.0; 13.1.0 scheduled for 2027-01-02. Pre-release check of upstream fix: PoC blocked, 35 tests passed (`docs/reports/PILLOW_ADVISORY.md`). OmniFile and Docling do not call `ImageMath` |
| Benchmark baseline | pass with noise note | `docs/reports/BENCHMARK.md`, `docs/reports/REGRESSION_GUARD.md`; latest guarded run `after-2026-12-29b.json` flags two sub-second FFmpeg startup cases above the 10% threshold on this shared VM plus the known first-call Docling import; no code speedup claim |
| Windows 10/11 + PowerShell 5.1 | blocked (owner action) | `docs/reports/WINDOWS_COMPATIBILITY.md`: no Windows 10/11 host or VM here; GitHub `windows-latest` is Windows Server 2025. Windows Server CI runs base, tools and wheel jobs with pwsh and PowerShell 5.1 smoke |
| Real optional tools (LibreOffice, Pandoc, Calibre, OCRmyPDF, 7z, ImageMagick) | pass (Linux host only) | `docs/reports/REAL_TOOLS.md`, `docs/reports/MEDIA_QUALITY.md`, `docs/reports/readiness/PROVISION_MANIFEST.md`; Windows CI has FFmpeg, 7z and Pandoc only |
| Scanned PDF / OCR quality | pass (Linux, synthetic corpus) | `docs/reports/OCR_QUALITY.md`, `docs/reports/readiness/OCR_LANE.md`; multi-language synthetic single-page corpus only; no handwriting or real-scan claims |
| GitHub Actions workflow executed | pass | `OmniFile CI` runs on branch and `main`; run `52656738855` (`8a908bcd`) passed 6/6 jobs; latest docs/ledger run `52657855111`/`52657861830` passed 6/6. An optional OCR lane job was added on 2026-12-31; its first run is listed in `docs/reports/readiness/RESUME.md`. Pre-existing repo workflows `Run CI Main` and `Run Docs CD` still fail for Docling core reasons and are unrelated to OmniFile |
| Clean install in separate environment | pass | 2026-12-29/30: `uv lock --check`, wheel/sdist build, clean venv install, offline wheelhouse install on Linux x86_64 (`docs/reports/readiness/PACKAGING.md`); CI `build` and `wheel-windows` jobs pass |
| Wheel/sdist build and entry point test | pass | `uv build` -> `dist/omnifile_engine-0.1.0-py3-none-any.whl` and `.tar.gz`; console script `omnifile` works on Linux and Windows CI |
| Human visual review of real photos | open (task) | `P07-T04-S02` stays `[!]`: PSNR/SSIM thresholds pass on synthetic images, but no person reviewed a real photo sample (`IMAGE_QUALITY.md`) |
| Version and changelog | pass | `omnifile/pyproject.toml` 0.1.0; `omnifile/CHANGELOG.md` |
| Git commit / tag / release | commit and push done, tag open | commits pushed to GitHub `main`; tag and release wait for the full gate (Windows 10/11, coverage target, Pillow advisory) |

## Release decision

**Not ready for a public release.** The Linux snapshot is usable for the
verified routes in the acceptance matrix; the wheel builds and installs in a
clean venv; real optional tools, media tolerance matrix and OCR are verified
on Linux. Windows 10/11 desktop evidence, the 95%/90% coverage target, the
Pillow advisory (fixed upstream, release scheduled for 2027-01-02) and a
human review of a real photo sample must be closed or explicitly accepted by
the owner before a release.
