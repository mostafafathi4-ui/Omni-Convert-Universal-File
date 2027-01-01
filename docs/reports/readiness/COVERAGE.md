# Coverage report — H14-T04

- Generated: 2027-01-01 (UTC) for candidate `98d29777` (ninth pass)
- Raw data: `artifacts/test-reports/local-tools/20270101-base14/coverage.json` and `junit.xml`
- Command: `cd omnifile && PATH=/tmp/tools:$PATH .venv/bin/python -m pytest -q --cov --cov-branch --cov-report=json:/tmp/local-cov.json --cov-report=term-missing --junitxml:/tmp/local-junit.xml`
- Scope: product package `src/omnifile` (configured in `pyproject.toml [tool.coverage.run] source = ["omnifile"]`). Tests are not counted.
- Pragma audit: 16 `pragma: no cover` markers exist now (13 before this pass plus 3 new Windows-only markers in `adapters/base.py` for the workspace guard, `_WindowsJob` class and Windows job-handle branch; these paths run on the native Windows lanes). No test was skipped, weakened or mocked to raise coverage.

## Result (Linux local base lane, 7zz present)

| Metric | Covered | Total | Percent | Target | Status |
| --- | --- | --- | --- | --- | --- |
| Line | 4849 | 5087 | **95.32%** | >= 95% | MET |
| Branch | 1597 | 1772 | **90.12%** | >= 90% | MET |

- Test result: 389 passed, 10 skipped, 0 failed in 352.93 s (399 tests collected).
- New tests in this pass: memory limit kills child, workspace byte/file flood monitor kills tool, POSIX `RLIMIT_FSIZE` kills child, ImageMagick 6/7 parser, grandchild-after-parent-exit on native Windows, timeout tree kill, fake 7z `FLOOD`/`MANY`/`SIZELIE` runtime limits, native Windows Unicode/spaces/deep long path/300-char component -> `PATH_TOO_LONG`, junction rejection, exclusive lock -> `OUTPUT_LOCKED`, UNC path, real forced-termination orphan workspace cleanup, CMD/Windows tools CI changes.
- Missing lines: 238 of 5087. Missing branches: 175 of 1772. Misses include Linux-impossible Windows code, optional-tool lines absent in this lane, and defensive branches.

## Lane separation

| Lane | Line | Branch | Note |
| --- | --- | --- | --- |
| Linux local base lane (this report) | 95.32% | 90.12% | 7zz present; no Pandoc, LibreOffice, Calibre, ImageMagick, OCRmyPDF or pillow-heif |
| Ubuntu CI base (`98d29777`, run `53194042691`) | 92.08% (4684/5087) | 84.99% (1506/1772) | 399 tests, 0 failed, 25 skipped; optional tools absent |
| Windows Server CI base (`98d29777`, run `53194042691`) | 91.68% (4664/5087) | 84.31% (1494/1772) | 399 tests, 0 failed, 39 skipped; supplementary lane |
| Windows 11 ARM64 CI (`98d29777`, exploratory) | N/A | N/A | 399 tests, 0 failed, 40 skipped; no coverage collected; not G4 x64 |
| Tools Linux CI (`98d29777`) | N/A | N/A | 399 tests, 8 skipped, 0 failed; doctor has Docling/Pillow/Pandoc/FFmpeg/ImageMagick |
| Tools Windows CI (`98d29777`) | N/A | N/A | 399 tests, 21 skipped, 0 failed; all adapters available incl. LibreOffice, Calibre, OCRmyPDF, ImageMagick |
| Native Windows 10/11 desktop | N/A | N/A | BLOCKED (G3/G4); no coverage claim |
| Wine | N/A | N/A | FAILED (H03-T05); no coverage claim |

Ubuntu CI, Windows Server CI and Windows 11 ARM64 stay below (or without) the target because optional tools/coverage are absent; recorded as a release limitation and not a pass.

## Missing lines and branches by file, with reason

| File | Missing lines | Missing branches | Reason |
| --- | --- | --- | --- |
| `src/omnifile/__main__.py` | 3 | 2 | See coverage JSON. |
| `src/omnifile/adapters/archive.py` | 14 | 12 | Real 7z binary is absent in this lane; hostile-name and multi-member loop guards are defensive branches. |
| `src/omnifile/adapters/base.py` | 27 | 20 | POSIX process-group kill races and Windows-only branches (new Job Object code uses `pragma: no cover` and runs on native Windows lanes). |
| `src/omnifile/adapters/calibre.py` | 5 | 4 | Real `ebook-convert` is not installed in this lane. |
| `src/omnifile/adapters/content.py` | 23 | 18 | Docling converter metadata/asset/import-export exception paths need specific documents or injected failures. |
| `src/omnifile/adapters/image.py` | 9 | 3 | `pillow-heif` plugin registration and specific EXIF/ICC/dimension branches. |
| `src/omnifile/adapters/imagemagick.py` | 13 | 10 | Real `magick` HEIC/AVIF tool is absent; conversion error and fallback branches. |
| `src/omnifile/adapters/media.py` | 5 | 11 | Multi-stream/media-option inputs and failing FFmpeg no-output branch. |
| `src/omnifile/adapters/ocr.py` | 10 | 5 | `ocrmypdf` and `tesseract` are absent in this lane. |
| `src/omnifile/adapters/office.py` | 11 | 9 | LibreOffice is absent in this lane. |
| `src/omnifile/adapters/pandoc.py` | 7 | 5 | Pandoc is absent in this lane. |
| `src/omnifile/adapters/subtitle.py` | 3 | 2 | Unavailable-adapter list and convert exception mapping. |
| `src/omnifile/adapters/textdata.py` | 4 | 1 | Unavailable-adapter list and defensive validate exception. |
| `src/omnifile/cli.py` | 2 | 5 | Capability note printing, resume error line and alternate output branches. |
| `src/omnifile/config.py` | 9 | 3 | Profile option merge, non-Linux default paths and corrupt config errors. |
| `src/omnifile/detection.py` | 10 | 13 | SSA/XHTML/EML/OLE2 and generic text/JSON fixtures. |
| `src/omnifile/errors.py` | 2 | 2 | `ErrorInfo` constructor overrides not used by tests. |
| `src/omnifile/formats.py` | 1 | 0 | Extension lookup fallback with leading dot and mixed case. |
| `src/omnifile/logging.py` | 10 | 7 | Redaction non-string values, exception-name formatting, rotating handler and stage extra. |
| `src/omnifile/pdfinfo.py` | 8 | 6 | OCR scoring thresholds, unreadable-file note and encrypted/mixed PDF fixtures. |
| `src/omnifile/planner.py` | 1 | 1 | Metadata-preservation aggregation fallback. |
| `src/omnifile/registry.py` | 9 | 7 | Adapter lookup hit, probe cache edges, context filter, conflict and missing-probe branches. |
| `src/omnifile/runner.py` | 17 | 15 | Windows read-only cleanup, orphan cleanup marker branches, defensive None guards, KeyboardInterrupt single run and batch scan edges. |
| `src/omnifile/store.py` | 19 | 3 | Windows `ctypes` kernel32 wrapper runs only on Windows Server CI; one defensive unknown-job branch. |
| `src/omnifile/verify.py` | 16 | 11 | HEIC registration, corrupt ZIP/OOXML member errors, mimetype mismatch, empty text and VTT fallback. |
