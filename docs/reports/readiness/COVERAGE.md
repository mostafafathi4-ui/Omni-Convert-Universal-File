# Coverage report — H14-T04

- Generated: 2026-12-31 (UTC) for candidate `af737dbb`
- Raw data: `artifacts/test-reports/local-tools/20261231-base13/coverage.json` and `junit.xml`
- Command: `cd omnifile && PATH=/opt/freebuff/ffmpeg/bin:$PATH .venv/bin/python -m pytest -q --cov --cov-branch --cov-report=json:... --cov-report=term-missing --junitxml=...`
- Scope: product package `src/omnifile` (configured in `pyproject.toml [tool.coverage.run] source = ["omnifile"]`). Tests are not counted.
- No `pragma: no cover`, exclusion, or mock was added or removed for these numbers. The existing 13 `pragma: no cover` markers are unchanged.

## Result (Linux base lane, FFmpeg only)

| Metric | Covered | Total | Percent | Target | Status |
| --- | --- | --- | --- | --- | --- |
| Line | 4769 | 4995 | **95.48%** | >= 95% | MET |
| Branch | 1576 | 1738 | **90.68%** | >= 90% | MET |

- Test result: 381 passed, 9 skipped, 0 failed in 957.56 s.
- The previous lane (`20261231-base12`) measured 93.31% line / 86.31% branch. The new tests `omnifile/tests/test_runner_edges.py` (12 tests) and one new CLI test in `omnifile/tests/test_cli.py` cover fake-route runner paths (publish races, auxiliary outputs, workspace errors, batch scanning, resume outcomes, process mapping) and CLI fallback/error-detail paths. 13 new tests in total.
- Critical security and error branches: `runner.py` 96.7%, `cli.py` 98.8%, `store.py` 93.4% (all missing lines are Windows-only `ctypes` code), `adapters/base.py` 95.7%, `verify.py` 90.7%.
- Missing lines: 226 of 4995. Missing branches: 162 of 1738. Both counts include lines and branches that cannot run on Linux, lines that need an optional external tool, and defensive error branches.

## Lane separation

Linux and Windows coverage are measured separately. No lane result is replaced by another lane.

| Lane | Line | Branch | Note |
| --- | --- | --- | --- |
| Linux base lane (this report) | 95.48% | 90.68% | FFmpeg present; no LibreOffice, Pandoc, Calibre, 7z, ImageMagick or OCR models |
| Linux host all-tools lane (earlier pass `8a908bcd`) | 88.77% | 79.40% | Extra tools add tool-path lines; measured before the new edge tests |
| Ubuntu CI base lane (`a4c9cd4e`, run `53057568750`) | 92.27% (4609/4995) | 85.50% (1486/1738) | CI `--cov=omnifile --cov-branch`; 390 tests, 0 failed, 23 skipped; no FFmpeg or other optional tools |
| Windows Server CI lane (`windows-latest`, `a4c9cd4e`, run `53057568750`) | 91.95% (4593/4995) | 84.70% (1472/1738) | Supplementary lane; 390 tests, 0 failed, 40 skipped; Windows-only `store.py` lines run here, optional Linux tools do not |
| Wine | N/A | N/A | Wine is not Windows (H03-T05 FAILED); no coverage claim |
| Native Windows 10/11 | N/A | N/A | BLOCKED (G3/G4); no coverage claim |

Windows Server CI coverage stays below the Linux lane because this environment has no LibreOffice, Calibre, ImageMagick/HEIF, OCR models, or the same FFmpeg build, and because some tool-path branches exist only on Linux. This is a recorded release limitation and not a pass.

## Missing lines and branches by file, with reason

The table lists every file with missing items in the Linux base lane. Sources with no missing items are omitted.

| File | Missing lines | Missing branches | Reason |
| --- | --- | --- | --- |
| `src/omnifile/__main__.py` | 3 | 2 | Module entry point (`python -m omnifile`) is not started as a subprocess by this suite; the CLI tests call `cli.main()` in process. |
| `src/omnifile/adapters/archive.py` | 19 | 13 | 7z extraction and verification lines 689-743 need the real 7z binary, which is absent in the base lane; hostile-name and multi-member loop guards (127, 137, 164, 490-491, 525, 539, 564, 593, 601, 676) are defensive branches under tests that return earlier. |
| `src/omnifile/adapters/base.py` | 10 | 6 | POSIX process-group kill lines 249-256 and 263-264 are races where the process exits between `kill` and `getpgid`/`wait`; existing tests do not create that exact race. Windows branches use `pragma: no cover`. |
| `src/omnifile/adapters/calibre.py` | 5 | 4 | Real `ebook-convert` is not installed in the base lane. Probe error and no-output lines run only with the tool present. |
| `src/omnifile/adapters/content.py` | 23 | 18 | Docling converter construction for standard PDF and image options (357-363), document metadata `origin` (581-585), asset dedupe rename/unlink branches (409-419), and Docling import/export exception paths (274, 429-436, 483-484, 510-539, 553) need specific Docling documents or injected converter failures. |
| `src/omnifile/adapters/image.py` | 9 | 3 | `pillow-heif` plugin registration (70-71) needs the optional pillow-heif package (covered in the OCR lane); EXIF/ICC and invalid-dimension branches (248, 309, 334, 348-349, 389-390) need specific image inputs. |
| `src/omnifile/adapters/imagemagick.py` | 13 | 10 | Real `magick` HEIC/AVIF conversions are not in the base lane; conversion error, no-output, validate-exception and estimate fallbacks (120-240) need the tool or injected failures. |
| `src/omnifile/adapters/media.py` | 5 | 11 | Optional stream mapping and bitrate branches (316, 379-391, 479-484) need multi-stream/media-option inputs; FFmpeg no-output branch 583 needs a failing tool run. |
| `src/omnifile/adapters/ocr.py` | 10 | 5 | `ocrmypdf` and `tesseract` are absent in the base lane. Missing-tool, force-OCR, no-output and validation branches are not reached. |
| `src/omnifile/adapters/office.py` | 11 | 9 | LibreOffice is absent in the base lane. Legacy Office conversion, warning and PDF validation branches (64, 87-88, 215-240, 268-280) need `soffice`. |
| `src/omnifile/adapters/pandoc.py` | 7 | 5 | Pandoc is absent in the base lane. Tool failure, no-output and validate branches (86-87, 135-192) need the tool or injected failures. |
| `src/omnifile/adapters/subtitle.py` | 3 | 2 | Unavailable-adapter capability list (79) and convert exception mapping (138-139) need a failing pysubs2 call. |
| `src/omnifile/adapters/textdata.py` | 4 | 1 | Unavailable-adapter capability list (188) and validate exception branch (314-316) are defensive. |
| `src/omnifile/cli.py` | 2 | 5 | Capability note printing in `inspect` (314) and the resume error line (540) need a job whose errors were printed through that exact branch; the other branches are alternate output paths. |
| `src/omnifile/config.py` | 9 | 3 | Profile option default merge (99-102), non-Linux platform default paths (158-160) and corrupt or non-table config file errors (232-237) are not exercised on this Linux host. |
| `src/omnifile/detection.py` | 10 | 13 | SSA section (108), XHTML/EML signatures (113-118), OLE2 compound-document extension mismatch (203-220) and generic text-extension/JSON branches (266-268) need specific fixtures. |
| `src/omnifile/errors.py` | 2 | 2 | `ErrorInfo` constructor overrides for `retryable` and `code` are not used by existing tests. |
| `src/omnifile/formats.py` | 1 | 0 | Extension lookup fallback with a leading dot and mixed case (363). |
| `src/omnifile/logging.py` | 10 | 7 | Redaction branches for non-string values (25-33), exception-name formatting (59), rotating file handler setup (81-87) and stage extra (110) are not covered. |
| `src/omnifile/pdfinfo.py` | 8 | 6 | OCR quality scoring thresholds (68-72), unreadable-file note (82-84) and encrypted/mixed PDF classification (141, 147) need specific PDF fixtures. |
| `src/omnifile/planner.py` | 1 | 1 | Metadata-preservation aggregation fallback (90). |
| `src/omnifile/registry.py` | 9 | 7 | Adapter lookup hit (97), empty probe cache (125), unreadable probe cache file (145-146), cache timestamp update (165), missing adapter (212), context field filter (230), conflict report (301) and missing probe (336). |
| `src/omnifile/runner.py` | 17 | 15 | Windows read-only cleanup callback (161-165) needs a read-only file on Windows; orphan cleanup error and marker branches (277-349); artifacts dir default (377); defensive source-format None (521) and last-adapter None (743); KeyboardInterrupt in single run (1042); batch scan symlink/OSError edges (1059, 1286). |
| `src/omnifile/store.py` | 19 | 3 | Lines 129-166 and 230 are the Windows `ctypes` kernel32 wrapper and run only on the Windows Server CI lane. Line 396 is a defensive unknown-job branch in `claim_job`. |
| `src/omnifile/verify.py` | 16 | 11 | HEIC registration call path (119-121), corrupt ZIP/OOXML member errors (188-252), mimetype mismatch (261), empty text (309), VTT reopen path and existence-only fallback for other formats (313-322). |

## `pragma: no cover` audit

The repository has 13 `pragma: no cover` markers in `omnifile/src`; this pass did not add or remove any. They cover Windows-only process paths in `adapters/base.py` (2), defensive `None` guards in `store.py` (2) and `registry.py` (1), optional-module import guards in `pdfinfo.py` (1) and `adapters/image.py` (1), Pillow/pysubs2 import guards (2), metadata guards in `adapters/content.py` (1), a platform-dependent signal setup guard in `cli.py` (1), a defensive probe guard in `adapters/base.py` (1) and the `__main__` guard in `cli.py` (1). Two Windows-only branches in `store.py` (`_windows_process_info`) are **not** excluded and remain visible as missing lines on Linux.
