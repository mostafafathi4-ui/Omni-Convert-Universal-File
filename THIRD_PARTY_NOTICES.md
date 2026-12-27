# Third-Party Notices — OmniFile Engine

This file lists third-party components that OmniFile Engine uses or can use.
It is an initial inventory from PHASE-01 and is completed with the generated SBOM
at release (PHASE-16). OmniFile Engine itself is MIT licensed (see `LICENSE`).

## Python dependencies (installed with the product)

| Component | Version constraint | License | Project URL |
|---|---|---|---|
| docling-slim (Docling) | `==2.159.2` | MIT | https://github.com/docling-project/docling |
| docling-core | `>=2.109.0,<3.0.0` (transitive) | MIT | https://github.com/docling-project/docling-core |
| pysubs2 | `>=1.9.0,<2.0.0` | MIT | https://github.com/tkarabela/pysubs2 |
| Pillow (transitive, via Docling `convert-core`) | `>=10,<14` | MIT-CMU | https://github.com/python-pillow/Pillow |

The full transitive list with exact versions and licenses is recorded in the
generated SBOM under `artifacts/sbom/`.

## Optional external tools (not bundled, installed by the user)

OmniFile Engine does not redistribute these tools. It calls them only when they
are present on the machine. The user must obey each tool's license.

| Tool | License | Project URL |
|---|---|---|
| FFmpeg / ffprobe | LGPL-2.1+ or GPL-2+ depending on the build | https://ffmpeg.org/legal.html |
| LibreOffice | MPL-2.0 (with components under other licenses) | https://www.libreoffice.org/download/license |
| Pandoc | GPL-2.0-or-later | https://github.com/jgm/pandoc/blob/main/COPYRIGHT |
| Calibre (`ebook-convert`) | GPL-3.0 | https://manual.calibre-ebook.com/faq.html |
| OCRmyPDF | MPL-2.0 | https://github.com/ocrmypdf/OCRmyPDF/blob/main/LICENSE |
| Tesseract OCR | Apache-2.0 | https://github.com/tesseract-ocr/tesseract/blob/main/LICENSE |
| 7-Zip | LGPL-2.1+ (with BSD parts and unRAR restriction) | https://7-zip.org/license.txt |
| ImageMagick (optional fallback, disabled) | ImageMagick License | https://imagemagick.org/license |

## Optional Docling extras (not installed by default)

| Extra | Component | License | Project URL |
|---|---|---|---|
| `feat-ocr-rapidocr*` | RapidOCR | Apache-2.0 | https://github.com/RapidAI/RapidOCR |
| `format-audio` / `format-video` | Whisper-based ASR, librosa, resemblyzer | Various | see Docling package metadata |

## Evaluated, not included

| Project | License | Note |
|---|---|---|
| Xberg | MIT; native parts list: Tesseract Apache-2.0, Leptonica BSD-2-Clause, ONNX Runtime MIT | Not a dependency in 1.0 |
| Marker | Code Apache-2.0; model weights modified OpenRAIL-M | Not included in 1.0 |
| UNICONVERT | MIT | Ideas only; no code copied |
