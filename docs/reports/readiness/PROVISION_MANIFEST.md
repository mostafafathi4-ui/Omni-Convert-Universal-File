# Optional Tool Provision Manifest (H08-T01)

- Generated: 2026-12-30 (UTC)
- Source: `omnifile doctor --json` (evidence:
  `artifacts/test-reports/local-tools/20261229-office/doctor.json`,
  `artifacts/test-reports/local-tools/20261229T082731Z/doctor.json`) and CI
  workflow commands.
- Method: user-local binaries under `/tmp/omni-office`, `/tmp/omni-tools/bin`
  and `/tmp/omni-ocr-env` on the Linux host; OS packages in Ubuntu CI;
  Chocolatey packages in Windows CI. No system service, root upgrade or
  repository binary was changed.
- The latest host probe reports 242 supported / 206 optional / 0 unavailable
  capabilities and all 10 adapters available.

## Linux host (present)

| Tool | Version | Source | SHA256 | License |
| --- | --- | --- | --- | --- |
| `ffmpeg` | 7.0.2-static | `/opt/freebuff/ffmpeg/bin/ffmpeg` (preinstalled) | `fe8f9b125ab9a0c354a9d38209c9494ed830f0348ceb7ecf6094a75f8bc8beae` | LGPL/GPL depending on build |
| `ffprobe` | 7.0.2-static | `/opt/freebuff/ffmpeg/bin/ffprobe` | `fe8f9b125ab9a0c354a9d38209c9494ed830f0348ceb7ecf6094a75f8bc8beae` | LGPL/GPL depending on build |
| `7zz` | 7-Zip (z) 25.01 (x64) | https://www.7-zip.org/a/7z2501-linux-x64.tar.xz | `a1860fdf0d6ec395e0e277e5222e9aa488747db4aa5c87d1ec879a0916ba0b2f` | LGPL-2.1+ / BSD |
| `pandoc` | 3.1.11.1 | https://github.com/jgm/pandoc/releases/download/3.1.11.1/pandoc-3.1.11.1-linux-amd64.tar.gz | `3768fba7eaffb658d6485cd968e9e83c4d4642f95c84fd0f334796f53d19d069` | GPL-2.0-or-later |
| `soffice` | LibreOffice 26.2.7.3 (build 08dfbf04) | LibreOffice 26.2.7 stable DEB bundle x86_64 (documentfoundation.org), extracted with `dpkg-deb -x` into `/tmp/omni-office/lo/opt`; archive removed after extraction | n/a (archive not kept) | MPL-2.0 / LGPL-3.0+ |
| `ebook-convert` | calibre 9.21.0 | Official calibre 9.21.0 x86_64 Linux installer (calibre-ebook.com), extracted into `/tmp/omni-office/calibre`; archive removed after extraction | n/a (archive not kept) | GPL-3.0 |
| `magick` | ImageMagick 7.1.2-31 Q16-HDRI | conda-forge package installed with micromamba into `/tmp/omni-office/im` | n/a (package cache removed) | ImageMagick License (Apache-2.0-like) |
| `ocrmypdf` | 17.16.0 | conda-forge environment `/tmp/omni-ocr-env` | n/a (package cache removed) | MPL-2.0 |
| `tesseract` | 5.5.6 (leptonica 1.87.0, tessdata_fast eng/fas/ara + 122 more) | conda-forge environment `/tmp/omni-ocr-env` | n/a (package cache removed) | Apache-2.0 |
| `pillow-heif` | 1.9.0 | PyPI, installed with `uv pip install` only into the OCR venv `/tmp/omni-ocr-venv` (not in `uv.lock`) | n/a | BSD-3-Clause |

Runtime libraries for LibreOffice and Calibre were installed as user-local
conda-forge packages in `/tmp/omni-office/lo-libs/lib`: xorg-libx11,
xorg-libxext, xorg-libxrender, xorg-libxinerama, xorg-libsm, xorg-libice,
xorg-libxrandr, xorg-libxcursor, xorg-libxi, xorg-libxfixes, xorg-libxtst,
libxkbcommon, alsa-lib, krb5, fontconfig, nss, nspr, dbus, avahi (common and
client), cairo, glib, gdk-pixbuf, freetype, libpng, libjpeg-turbo, libtiff,
zlib, expat, libcups, libglvnd, libegl, libopengl, libglx.

Configuration used for the local tools lane (environment variables, no
committed file):

```bash
export HOME=/tmp/omni-office/home
export LD_LIBRARY_PATH=/tmp/omni-office/lo-libs/lib
export QT_QPA_PLATFORM=offscreen
export PATH=/opt/freebuff/ffmpeg/bin:/tmp/omni-tools/bin:/tmp/omni-ocr-env/bin:/tmp/omni-office/im/bin:/tmp/omni-office/calibre:/tmp/omni-office/lo/opt/opt/libreoffice26.2/program:$PATH
export OMNIFILE__TOOLS__SEVEN_ZIP=/tmp/omni-tools/bin/7zz
export OMNIFILE__TOOLS__PANDOC=/tmp/omni-tools/bin/pandoc
export OMNIFILE__TOOLS__SOFFICE=/tmp/omni-office/lo/opt/opt/libreoffice26.2/program/soffice
export OMNIFILE__TOOLS__EBOOK_CONVERT=/tmp/omni-office/calibre/ebook-convert
export OMNIFILE__TOOLS__MAGICK=/tmp/omni-office/im/bin/magick
export OMNIFILE__TOOLS__OCRMYPDF=/tmp/omni-ocr-env/bin/ocrmypdf
export OMNIFILE__TOOLS__TESSERACT=/tmp/omni-ocr-env/bin/tesseract
```

`QT_QPA_PLATFORM=offscreen` is required for Calibre because no display server
exists on this host. These tools were installed on the host only; the
workspace filesystem and checkpoints do not keep `/tmp`. A new session must
provision them again from the sources above.

## CI provision

| Lane | Install command | Tools provided |
| --- | --- | --- |
| `tools-linux` (ubuntu-latest) | `sudo apt-get install -y ffmpeg pandoc p7zip-full imagemagick` | FFmpeg, Pandoc, 7z (`7z`), ImageMagick |
| `tools-windows` (windows-latest) | `choco install -y ffmpeg 7zip pandoc --no-progress` | FFmpeg, 7z, Pandoc |

Version numbers of CI packages depend on the runner image package index at run
time and are recorded in the CI doctor artifact. Ubuntu and Windows CI do not
install LibreOffice, Calibre, OCRmyPDF, Tesseract, OCR models or `pillow-heif`.

## Not provisioned (feature stays optional/unavailable)

| Tool / model | Probe result on host | Effect |
| --- | --- | --- |
| Torch, `docling-ibm-models`, `rapidocr`, Tesseract OCR models | installed only in the separate OCR lane `/tmp/omni-ocr-venv` + `/tmp/omni-office/home` cache | OCR routes stay optional and are not in the product lock or wheel; CI does not run them |
| LibreOffice / Calibre / OCRmyPDF / Tesseract | not installed on Windows CI | Windows routes that need these tools stay available only when a user installs the tool |
| `pillow-heif` | installed only in the OCR lane venv | base install uses Pillow without HEIF/AVIF plugin; ImageMagick delegate covers HEIC/AVIF on this Linux host |

No tool binary or model is committed to Git. All paths are detected at run
time or can be set in config or `OMNIFILE__TOOLS__<NAME>` environment variables.
