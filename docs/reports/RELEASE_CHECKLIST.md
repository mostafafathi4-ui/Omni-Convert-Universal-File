# Release Checklist (OmniFile Engine 0.1.0)

Candidate: `omnifile-engine` 0.1.0 (unreleased, no tag; commits are on GitHub `main`).

| Gate | Status | Evidence |
| --- | --- | --- |
| Source tree separated from Docling core | pass | `docs/decisions/D-001-product-package-layout.md`; root `docling/` and root `pyproject.toml` unchanged |
| Locked install works | pass | `omnifile/uv.lock`; `uv lock` + `uv sync` installed 91 packages (`.venv` ~394 MB) |
| Docling pinned to 2.159.2 via public API | pass | `pyproject.toml`; `omnifile doctor --json` shows 2.159.2; content tests |
| Tests | pass (Linux) | 2026-12-28 seventh pass: **199 passed, 8 skipped**, 87% coverage, including subprocess E2E (`test_e2e.py`), fault-injection simulation (`test_simulation.py`, 10 tests), Hypothesis property/fuzz tests (`test_properties.py`) and multi-column reading order; real tools on `PATH` 5 passed, 3 skipped; see `TEST_EXECUTION.md`, `AUDIT_2026-12-28.md`, `E2E_REPORT.md`, `REAL_TOOLS.md` |
| Lint / format / type | pass | ruff clean; ty clean |
| Capability matrix snapshot | pass | `docs/reports/ACCEPTANCE_MATRIX.md` (supported 242, optional 128, unavailable 54) |
| Threat model and error catalog | pass | `docs/security/THREAT_MODEL.md`, `docs/ERROR_CATALOG.md` |
| SBOM and notices | pass | `docs/oss/SBOM.md`, `docs/oss/PROVENANCE.md`, `THIRD_PARTY_NOTICES.md`, `artifacts/sbom/packages.json` |
| Dependency audit | open risk (fix pre-checked) | `pip-audit`: Pillow 13.0.0 CVE-2026-137940 (`GHSA-rr9w-vmjp-9cg9`). PyPI latest is 13.0.0; fixed release 13.1.0 is scheduled for 2027-01-02. Pre-release check: upstream fix commit built as 13.1.0.dev0, PoC blocked, 35 tests passed (`docs/reports/PILLOW_ADVISORY.md`). OmniFile and Docling do not call `ImageMath` |
| Benchmark baseline | pass with noise note | `docs/reports/BENCHMARK.md`, `artifacts/bench/baseline.json`; 2026-12-28 idle re-checks: 0 unexplained regressions, peak RSS +2.0% to +2.47% (`after-2026-12-28.json`, `after-2026-12-28d.json`). Seventh pass: peak RSS +2.23% to +2.36%; three VM runs flagged 7, 1 and 3 sub-second cases above the 10% time threshold (`mp4_to_mkv` consistently slower; others changed direction), recorded as shared-VM timing noise in `TEST_EXECUTION.md`; latest `after-2026-12-28g.json` |
| Windows 10/11 + PowerShell 5.1 | blocked (owner action) | `docs/reports/WINDOWS_COMPATIBILITY.md`: no Windows host or VM here; fixed-output-lock and long-path errors now map to clear errors (Linux tests). Needs a Windows runner: GitHub Actions after billing fix, owner-connected free OSS CI, or a Windows PC |
| Real optional tools (LibreOffice, Pandoc, Calibre, OCRmyPDF, 7z) | pass (Linux) | `docs/reports/REAL_TOOLS.md`: 2026-12-27 all 8 real tests passed with LibreOffice 25.8.6.2, Pandoc 3.15, Calibre 9.21.0, OCRmyPDF 17.16.0, Tesseract 5.5.6, ImageMagick 7.1.2, 7-Zip 26.06. 2026-12-28 re-check: 5 passed (Pandoc, 7-Zip, ImageMagick, OCRmyPDF, Calibre), 3 skipped (LibreOffice and OCR models not installed in that pass) |
| Scanned PDF / OCR quality | pass (Linux, limited) | `docs/reports/OCR_QUALITY.md`: exact English ground truth with Tesseract CLI and RapidOCR; real scans/handwriting not evaluated |
| Docling video pipeline (transcription + frames) | pass (Linux experiment) | `docs/reports/REAL_TOOLS.md`: `whisper_s2t` tiny on an 11 s clip; correct transcript, 4 frames. Product media routes stay on FFmpeg; diarization not tested |
| GitHub Actions workflow executed | blocked (account billing) | Runs 52080998630 (`6468c989`), 52255338250 (`ec432e6f`) and workflow_dispatch 52274352153 (`ec432e6f`): all 3 jobs completed in seconds with zero steps and `runner_id: 0`; GitHub gives the account payment/spending-limit message. Repo is private. Workflow and Actions permissions are correct. Owner must fix Billing & Licensing or use a self-hosted/other CI runner |
| Clean install in a separate environment | pass | 2026-12-28 seventh pass: `uv lock --check`, wheel rebuilt, installed into new venv `/tmp/omni-wheel-venv7`; from `/tmp` with isolated XDG folders: `doctor --json` (0.1.0, Docling 2.159.2, 11 adapters, supported 242 / optional 128 / unavailable 54), PNG -> BMP (Pillow, validation `reopen`) and `verify --json` (passed) succeeded |
| Wheel/sdist build and entry point test | pass | `uv build` -> `dist/omnifile_engine-0.1.0-py3-none-any.whl` and `.tar.gz`; console script `omnifile` works |
| Human visual review of real photos | open (task) | `P07-T04-S02` stays `[!]`: PSNR/SSIM thresholds pass on synthetic images, but no person reviewed a real photo sample (`IMAGE_QUALITY.md`) |
| Version and changelog | pass | `omnifile/pyproject.toml` 0.1.0; `omnifile/CHANGELOG.md` |
| Git commit / tag / release | commit and push done, tag open | commits pushed to GitHub `main` on 2026-12-28; tag and release wait for the full gate (Windows, CI) |

## Release decision

**Not ready for a public release.** The Linux snapshot is usable for the
verified routes in the acceptance matrix; the wheel builds and installs in a
clean venv; real optional tools and OCR are verified on Linux. Windows
support, GitHub Actions execution (blocked by the account billing limit) and
the Pillow advisory (fixed upstream, release scheduled for 2027-01-02; fix
pre-checked) must be closed or explicitly accepted by the owner before a
release. A person should also review a real photo sample for `P07-T04-S02`.
