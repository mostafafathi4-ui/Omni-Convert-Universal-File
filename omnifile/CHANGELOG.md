# Changelog

All notable changes for the OmniFile Engine product layer (`omnifile/`).

## [Unreleased] - 2026-12-31 readiness pass

### Added

- `scripts/media_quality.py`: 22-route FFmpeg audio/video/frame tolerance and
  full-decode matrix (codec, sample rate, duration delta, frame count, PCM
  equality for FLAC -> WAV); report in `docs/reports/MEDIA_QUALITY.md`.
- `scripts/generate_sbom.py` and generated CycloneDX 1.5 and SPDX 2.3 SBOM
  files under `artifacts/sbom/` (90 distributions each).
- Optional OCR lane job in `.github/workflows/omnifile-ci.yml` (Linux, Torch
  and Docling OCR models, OCRmyPDF + Tesseract) next to the base, tools,
  build and Windows wheel jobs.
- Tests: full CLI capabilities/inspect/convert/verify/report flow and failed
  verify exit 5; nested batch cancel -> resume -> report; `CONFIG_CHANGED`
  refusal on resume; recovery after a crash between publish and store commit;
  CLI rebuild after output corruption; SQLite v1 -> v3 migration; Unicode,
  Persian, emoji and combining filename roundtrip; overlong name
  `PATH_TOO_LONG`; FFmpeg codec/decode/duration tolerances; verify media, 7z
  magic-only, XML, RTF, text, subtitle and corrupt archive cases.

## [Unreleased] - 2026-12-29 readiness pass

### Added

- Transactional multi-file publish: primary and auxiliary outputs publish as
  one batch; existing files are backed up and restored on error.
- Cross-platform fake tools (Python script + POSIX sh or Windows `.cmd`
  launcher); optional-adapter and fake 7z contract tests run on Windows.
- Route matrix generator (`scripts/generate_route_matrix.py`) that joins every
  capability with its declared test and JUnit result; capability test IDs now
  point to real test nodes.
- Atheris fuzz targets (`scripts/fuzz_targets.py`) and bounded soak/resource
  checks (`scripts/soak.py`); rid evidence in `docs/reports/readiness/`.

### Changed

- CI tools lanes install FFmpeg, 7z, Pandoc and ImageMagick (Linux) or FFmpeg,
  7z, Pandoc (Windows), run the full suite and upload the route matrix.
- SBOM refreshed (90 distributions including host-only fuzz tool), provision
  manifest and inventory added.

### Fixed

- 7z extraction now fails closed on a strict `7z l -slt` preflight (member
  count/size/ratio, links, reparse points, encryption, duplicate and unsafe
  names, case-fold collisions); extraction is verified by a no-follow
  post-walk and member-set check. `verify` uses `7z t` when available and
  reports explicit MAGIC level otherwise.
- Job ownership uses an atomic transactional claim with PID start tokens,
  conservative foreign/unknown host handling, SQLite schema v3 migration, and
  cleanup of orphan workspaces that are owned by dead jobs only.
- Cross-volume publish falls back to copy+fsync+replace; the temp handle is
  opened writable so Windows `os.fsync` works. FFmpeg 9 two-column filter list
  parsing and FLAC `loudnorm` frame-size handling are fixed.
- Windows console is UTF-8 with `backslashreplace`; `taskkill` uses the trusted
  System32 path; process groups are killed on POSIX even after early parent
  exit; typed WinAPI prototypes for process queries.
- CI adds Windows/Linux CLI smoke, PowerShell 5.1 smoke, tool-test log
  artifacts, a Windows FFmpeg job and a clean wheel install job.

## [0.1.0] - 2026-12-26 (unreleased release candidate)

### Added

- Independent product package `omnifile-engine` 0.1.0 with CLI `omnifile`
  (`python -m omnifile`), pinned to Docling `2.159.2`.
- Pydantic models with `SCHEMA_VERSION=1`: formats, capabilities, routes,
  conversion request/result, job records, errors, warnings, validation evidence.
- Single TOML/JSON settings loader with `OMNIFILE__SECTION__FIELD` overrides
  and Windows/XDG data paths.
- Capability registry with short-lived probe cache, capability status
  (`supported`, `optional`, `unavailable`, `disabled`), dedupe and conflicts.
- Route planner: direct first, multi-step only with verified edges and
  `max_hops`, lossiness and metadata aggregation, lossy opt-in gate,
  Hypothesis property tests.
- Adapters: Docling content extraction (PDF native text, DOCX, XLSX, PPTX,
  HTML, MD, TXT, CSV, VTT to MD/HTML/TXT/JSON/DocTags/DocLang), Pillow images,
  FFmpeg/ffprobe audio and video, pysubs2 subtitles, ZIP/TAR archives with
  path/size limits, CSV/TSV/JSON text data, and optional LibreOffice, Pandoc,
  Calibre, OCRmyPDF adapters.
- Job manager: atomic outputs, overwrite policies, batch with manifest and
  failure isolation, cancel token, resume with SHA-256 checks, recovery scan,
  JSON reports, SQLite job store with migrations.
- Security guards: argument-list subprocesses only (`shell=False`), process
  tree termination, bounded tool output, allowed roots, input-input overwrite
  refusal, archive bomb/path traversal limits, XML entity test, network off by
  default.
- CLI: `doctor`, `formats list`, `capabilities`, `inspect`, `convert`, `batch`,
  `jobs list/show/cancel/resume`, `report`, `verify`; JSON output; exit codes
  0/2/3/4/5/6/7/8.
- Tests: 128 tests, 86% line coverage. Real FFmpeg tests for audio/video.
  Fake-executable tests for optional tools.
- Docs: README, threat model, error catalog, acceptance matrix snapshot, SBOM,
  provenance, benchmark baseline, decision records and phase reports.
- CI workflow `.github/workflows/omnifile-ci.yml` (Linux + Windows, Python 3.12).
- Capability model stores validation level; wheel and sdist build with `uv build`
  and install in a clean venv.

### Added (second pass, 2026-12-26)

- PDF inspection (`pdfinfo.py`, `inspect --json` field `pdf`): text layer kind
  (text/scanned/mixed/encrypted), page count, image-only ratio, text density,
  bad OCR hint; encrypted PDFs return `PROTECTED_FILE` without bypass.
- Docling adapter: thread-safe cached converter reuse, `convert_all` for
  multiple documents, partial-success and error-item warnings, OCR backend
  probe and CPU-only OCR options (`ocr_engine`, `ocr_language`), encrypted PDF
  refusal, PDF analysis in engine metadata.
- Asset extraction for Markdown/HTML (`--option extract_images=true`): images
  saved under `assets/`, deduplicated by SHA-256, relative links checked by
  validation; runner publishes auxiliary files with atomic overwrite policy.
- Media: probe records encoders/decoders/muxers/demuxers/filters; audio
  options codec, quality, normalize; video options codec, preset, audio_codec,
  audio_stream, subtitle_stream, subtitle_codec, map_all, metadata copy;
  multi-audio/subtitle track preservation; frame/thumbnail extraction to PNG
  and JPG (`frame_time`, `frame_index`, `scale`).
- Image: AVIF verified route, optional `pillow-heif` registration for HEIC,
  ImageMagick fallback adapter, PSNR/SSIM quality thresholds.
- OCRmyPDF options clean, clean_final, rotate_pages_threshold, output_type.
- Office/Pandoc/Calibre warnings for macros, external links, formulas, fonts
  and layout risk.
- Capability cost notes and route time/memory estimates; `last_verified_version`;
  supported capabilities must carry a test id and validation level.
- Resume refuses changed config or tool version (`CONFIG_CHANGED`); retry with
  bounded backoff for retryable errors.
- Resource profiles economy/balanced/quality for image, audio and video
  encoder defaults; lazy Docling probe (about 3.2 s import moved out of probe)
  and adapter release on manager close; shallow capability copies in registry.
- Regression guard `artifacts/bench/compare_benchmark.py` with 10% time/RAM
  threshold, recorded decisions in `artifacts/bench/known_regressions.json`,
  profiler script and `docs/reports/REGRESSION_GUARD.md`.
- Tests: 163 passed, 87% line coverage.

### Known limits

- Windows build was not run; Windows CI is not executed yet.
- LibreOffice, Pandoc, Calibre, OCRmyPDF/Tesseract, 7z were absent on the
  snapshot machine; their adapters are tested with fake tools only.
- Scanned PDF/OCR, Docling standard PDF profile and Docling image input need
  models that are not installed; no OCR quality is claimed. OCR CER/WER,
  offline model cache behaviour and Docling video pipeline are open items.
- ImageMagick, 7z and the real Office/Pandoc/Calibre/OCRmyPDF tools were absent;
  their adapters are covered by fake-executable tests only.
- Pillow 13.0.0 advisory CVE-2026-137940 has no fixed version listed.
- A public release tag is not created; wheel and sdist build locally (`uv build`).

## Third pass - real tools (2026-12-27)

- `ImageMagickAdapter.validate` falls back to `magick identify` when Pillow
  cannot decode the output (for example HEIC). Result details include
  `decoder` (`pillow` or `magick`).
- New `tests/test_real_tools.py`: real LibreOffice, Pandoc, Calibre, OCRmyPDF,
  ImageMagick, 7-Zip and Docling OCR/image tests; they skip when the tool is not
  installed. OCR tests need `OMNIFILE_REAL_OCR=1`.
- Test helpers: `make_text_scan_pdf`, `make_epub`.
- Hermetic test `test_markdown_to_binary_needs_a_markup_adapter` isolates tool
  settings so installed Pandoc does not change the expected result.
- Real checks and limits: `docs/reports/REAL_TOOLS.md`,
  `docs/reports/OCR_QUALITY.md`.

## Fourth pass - E2E and simulation tests (2026-12-28)

- New `tests/test_e2e.py` (4 subprocess tests): real CLI and console script,
  inspect -> convert -> verify, multi-step SRT -> MD, DOCX -> MD, ZIP -> TAR,
  mixed batch with manifest, jobs/report and real FFmpeg media flow.
- New `tests/test_simulation.py` (9 tests): fake tool crash with retry, tool
  timeout with child process-tree kill, tool removed after probe, cancel from a
  second process, SIGINT (exit 8) and resume, hard SIGKILL batch recovery and
  resume, corrupted output rebuild, read-only output folder, missing FFmpeg at
  runtime.
- Full suite: 177 passed, 8 skipped (optional real tools not on `PATH`), 87%
  line coverage. Real tools with Pandoc, 7-Zip, ImageMagick, OCRmyPDF and
  Calibre on `PATH`: 5 passed, 3 skipped (LibreOffice and OCR models not
  installed in this pass). Benchmark: 0 unexplained regressions. Wheel and
  clean-venv install smoke passed. Details: `docs/reports/TEST_EXECUTION.md`.

## Fifth pass - blocker research and Windows file errors (2026-12-28)

- New error codes `OUTPUT_LOCKED` (Windows file lock/access denied, winerror
  5/32/33) and `PATH_TOO_LONG` (winerror 206) mapped in the job runner with
  clear user messages; covered by two simulated-winerror tests in
  `tests/test_runner.py`. Still needs a real Windows run.
- Pillow CVE-2026-137940: no fixed PyPI release yet (13.1.0 scheduled for
  2027-01-02). Upstream fix commit built as 13.1.0.dev0, PoC blocked and 35
  tests passed; lock stays at 13.0.0. Report: `docs/reports/PILLOW_ADVISORY.md`.
- GitHub Actions re-check (workflow_dispatch) still blocked before step start
  by the account billing limit. Windows options for the owner are recorded in
  `docs/reports/WINDOWS_COMPATIBILITY.md`.

## Sixth pass - audit and full re-check (2026-12-28)

- Added `test_multicolumn_reading_order_and_table_structure` and
  `make_two_column_pdf`: checks Markdown table syntax and left-then-right
  reading order for a two-column PDF.
- Audited `MASTER_PLAN.md`; every `[!]` task states its cause inline. Four
  lines moved to `[!]` after review: `P07-T04`, `P07-T04-S02`, `P16-T03`,
  `P16-T03-S01`.
- Formula OCR sample added to `docs/reports/OCR_QUALITY.md`.
- Full suite: 180 passed, 8 skipped, 87% coverage; real tools 5 passed, 3
  skipped; wheel clean-install smoke and benchmark idle run passed.

## Seventh pass - strict audit hardening (2026-12-28)

- Failed single and batch items keep their planned output path; a resumed
  nested batch item writes to its subfolder again. Single and batch resume use
  the stored `pdf_profile`; batch resume keeps the stored quality profile.
- Job store schema v2 stores owner PID and host; startup recovery skips jobs
  with a live owner, and `jobs resume` refuses a job that is running in another
  process.
- Shared option parsers (`option_bool`, `option_int`, `option_float`) accept
  text booleans (`false`, `0`, `off`) and reject bad numbers with
  `CONVERSION_FAILED` and the option name; applied to image, media, OCR,
  ImageMagick and Docling options.
- Detection requires real headers for BMP, MP3/ID3 and bzip2, so text that
  starts with `BM`, `ID3` or `BZh` is no longer detected as binary.
- Pillow adapter converts CMYK, LA and 16-bit images to BMP and GIF.
- New error codes `OUTPUT_ACCESS_DENIED` and `DISK_FULL`; POSIX
  `ENAMETOOLONG` maps to `PATH_TOO_LONG`. Unknown `pdf_profile` is a usage
  error. Batch cancel marks all remaining items cancelled; an empty input
  folder is refused with `USAGE_ERROR`.
- CLI catches unexpected errors with clean output (`INTERNAL_ERROR`, exit 4)
  instead of a traceback. External tool adapters resolve input paths first.
- Tests: 199 passed, 8 skipped, 87% coverage, including Hypothesis property/
  fuzz tests (`tests/test_properties.py`) and 10 simulation tests. Reports:
  `docs/reports/AUDIT_2026-12-28.md`, `docs/reports/TEST_EXECUTION.md`.
