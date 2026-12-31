# Software Bill of Materials (OmniFile Engine)

- Snapshot date: 2026-12-29 (refreshed; previous snapshot 2026-12-26)
- SBOM formats generated: 2026-12-31 by `omnifile/scripts/generate_sbom.py`
- Method: `importlib.metadata` over `omnifile/.venv` after `uv sync --frozen`
  plus one host-only fuzz tool (`atheris`, H14-T02) that is not in the lock.
- Machine-readable files:
  - `artifacts/sbom/packages.json` (native schema `omnifile-sbom/2`, 90
    distributions: 89 locked packages + host-only `atheris`; names, versions,
    license fields)
  - `artifacts/sbom/omnifile-engine-0.1.0.cdx.json` (CycloneDX 1.5, 90
    components with purl and declared license)
  - `artifacts/sbom/omnifile-engine-0.1.0.spdx.json` (SPDX 2.3, 90 packages
    with purl and declared license; download location NOASSERTION)
- Not included: system tools that are not Python packages (FFmpeg static build
  `/opt/freebuff/ffmpeg/b6.1.1`, version 7.0.2-static; optional LibreOffice,
  Pandoc, Calibre, OCRmyPDF, Tesseract, 7z are absent here).

## Direct dependencies

| Package | Version | License (as declared) | Role |
| --- | --- | --- | --- |
| `docling-slim` | 2.159.2 (pinned) | MIT | Core content extraction, public API |
| `pysubs2` | 1.9.1 | MIT | Subtitle parsing and writing |
| `pydantic` | via docling-slim | MIT | Data models |
| `pillow` | 13.0.0 | MIT-CMU (HPND) | Image adapter |

Extras of `docling-slim`: `convert-core`, `format-pdf`, `format-office`,
`format-opendocument`, `format-web`, `format-email`. Heavy model extras and
OCR/ASR models are not installed.

## Development dependencies

pytest, pytest-cov, pytest-timeout, hypothesis, ruff 0.17.2, ty 0.0.33,
reportlab, pip-audit, plus their transitive dependencies (see JSON file).

## Third-party services and binary tools

No third-party service is called at runtime. Optional binaries are installed by
the user and are not redistributed by this repository. FFmpeg license depends
on the build; the static build used for tests reports `7.0.2-static` and is not
copied into the repository.

## Audit

`pip-audit` and `OSV-Scanner` on 2026-12-31 (`uv.lock`, 91 packages):

```text
Found 1 known vulnerability in 1 package
pillow 13.0.0  CVE-2026-137940 / GHSA-rr9w-vmjp-9cg9  (no fix version listed)
omnifile-engine 0.1.0  skipped (not on PyPI)
```

PyPI still served Pillow 13.0.0 on 2026-12-31; 13.1.0 is scheduled for
2027-01-02. The Pillow advisory has no fixed release in the audit database at
snapshot time. Track it and re-audit before release or after an upgrade.
Evidence: `docs/reports/readiness/SECURITY_AUDIT.md`,
`artifacts/test-reports/security/20261231/osv-scanner.json`,
`artifacts/test-reports/security/20261231/pip-audit.json`.

## Licenses and notices

- `THIRD_PARTY_NOTICES.md` (repository root)
- `docs/oss/PROVENANCE.md`
- `docs/research/OSS_ADOPTION_MATRIX.md`
- Adopted code: no third-party source code was copied. Xberg was evaluated as
  reference only; Marker was rejected (model weights license); UNICONVERT ideas
  were used without copying code.
