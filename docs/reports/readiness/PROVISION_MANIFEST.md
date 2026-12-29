# Optional Tool Provision Manifest (H08-T01)

- Generated: 2026-12-29 (UTC)
- Source: `omnifile doctor --json` (evidence:
  `artifacts/test-reports/local-tools/20261229T082731Z/doctor.json`) and CI
  workflow commands.
- Method: user-local binaries under `/tmp/omni-tools/bin` on the Linux host,
  OS packages in Ubuntu CI, Chocolatey packages in Windows CI. No system
  service, root upgrade or repository binary was changed.

## Linux host (present)

| Tool | Version | Source | SHA256 | License |
| --- | --- | --- | --- | --- |
| `ffmpeg` | 7.0.2-static (FFmpeg 7.x build) | `/opt/freebuff/ffmpeg/bin/ffmpeg` (preinstalled) | `fe8f9b125ab9a0c354a9d38209c9494ed830f0348ceb7ecf6094a75f8bc8beae` | LGPL/GPL depending on build |
| `ffprobe` | 7.0.2-static | `/opt/freebuff/ffmpeg/bin/ffprobe` | `fe8f9b125ab9a0c354a9d38209c9494ed830f0348ceb7ecf6094a75f8bc8beae` | LGPL/GPL depending on build |
| `7zz` | 7-Zip (z) 25.01 (x64) | https://www.7-zip.org/a/7z2501-linux-x64.tar.xz | `a1860fdf0d6ec395e0e277e5222e9aa488747db4aa5c87d1ec879a0916ba0b2f` | LGPL-2.1+ / BSD |
| `pandoc` | 3.1.11.1 | https://github.com/jgm/pandoc/releases/download/3.1.11.1/pandoc-3.1.11.1-linux-amd64.tar.gz | `3768fba7eaffb658d6485cd968e9e83c4d4642f95c84fd0f334796f53d19d069` | GPL-2.0-or-later |

Configuration used for the local tools lane:

```bash
export PATH=/tmp/omni-tools/bin:/opt/freebuff/ffmpeg/bin:$PATH
export OMNIFILE__TOOLS__SEVEN_ZIP=/tmp/omni-tools/bin/7zz
export OMNIFILE__TOOLS__PANDOC=/tmp/omni-tools/bin/pandoc
```

## CI provision

| Lane | Install command | Tools provided |
| --- | --- | --- |
| `tools-linux` (ubuntu-latest) | `sudo apt-get install -y ffmpeg pandoc p7zip-full imagemagick` | FFmpeg, Pandoc, 7z (`7z`), ImageMagick |
| `tools-windows` (windows-latest) | `choco install -y ffmpeg 7zip pandoc --no-progress` | FFmpeg, 7z, Pandoc |

Version numbers of CI packages depend on the runner image package index at run
time and are recorded in the CI doctor artifact.

## Not provisioned (feature stays optional/unavailable)

| Tool / model | Probe result on host | Effect |
| --- | --- | --- |
| LibreOffice `soffice` | not found | Office PDF/ODF routes unavailable until installed |
| Calibre `ebook-convert` | not found | ebook routes unavailable |
| OCRmyPDF + Tesseract | not found | searchable PDF routes unavailable |
| ImageMagick `magick` | not found on host (Ubuntu CI installs it) | HEIC/AVIF delegate routes unavailable on host |
| Pillow HEIF plugin (`pillow-heif`) | not installed | HEIC via Pillow unavailable |
| Torch, `docling-ibm-models`, `rapidocr`, Tesseract OCR models | not installed | standard/OCR Docling routes unavailable; native PDF profile is not affected |

No tool binary or model is committed to Git. All paths are detected at run
time or can be set in config or `OMNIFILE__TOOLS__<NAME>` environment variables.
