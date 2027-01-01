# OmniFile Engine

OmniFile Engine is a local file conversion product around pinned Docling `2.159.2`.
It uses Docling for content extraction and separate adapters for images, audio,
video, subtitles, archives and optional external tools. The product layer is a
separate Python package (`omnifile/`). The upstream Docling source tree and its
root `pyproject.toml` are not changed.

All processing is local. The default configuration does not fetch the network
and does not run external tools unless they are installed.

## Requirements

- Python 3.12 (`>=3.12,<3.13`, pinned in `pyproject.toml`).
- `uv` (recommended package manager; the lockfile is `omnifile/uv.lock`).
- Optional external tools, only when you need their routes:
  LibreOffice (`soffice`), Pandoc, Calibre (`ebook-convert`), OCRmyPDF +
  Tesseract, FFmpeg + ffprobe, 7z, ImageMagick (`magick`). Missing tools do
  not break other routes. HEIC input also needs the optional `pillow-heif`
  Python package; AVIF works when Pillow has AVIF support.

## Install (Linux, macOS, Windows PowerShell)

```powershell
cd omnifile
uv sync --frozen
uv run omnifile doctor
```

The virtual environment is `omnifile/.venv`; the CLI entry point is
`omnifile` (also `python -m omnifile`).

Optional tools are not Python dependencies. Install them with your system
package manager or their official installer, then run `omnifile doctor` again.
You can also point to a tool with a setting such as
`OMNIFILE__TOOLS__SOFFICE=C:\Program Files\LibreOffice\program\soffice.exe`.

Offline install (Linux x86_64, tested; no network during install):

```bash
uv export --frozen --no-dev --no-hashes | grep -v '^-e ' > /tmp/req-prod.txt
python3.12 -m pip download -r /tmp/req-prod.txt --dest /tmp/omni-wheelhouse
python3.12 -m venv /tmp/omnifile-venv
/tmp/omnifile-venv/bin/python -m pip install --no-index \
  --find-links /tmp/omni-wheelhouse omnifile_engine-0.1.0-py3-none-any.whl
```

The OCR lane is optional and separate: `pip install -r requirements-ocr.txt`
with a conda-forge `tesseract` + `ocrmypdf` binary environment, or run
`scripts/provision_ocr.sh`. Details and limits: `docs/reports/readiness/OCR_LANE.md`.
A Windows offline wheelhouse was not tested.

## Commands

```text
omnifile doctor [--json]                 environment, tools, paths, capability counts
omnifile formats list [--json]           canonical format ids
omnifile capabilities [PATH] [--source F] [--target F] [--json]
omnifile inspect PATH [--json]           content-first format detection with evidence
omnifile convert INPUT --to FMT [-o OUT] [--overwrite-policy error|overwrite|rename]
                 [--allow-lossy] [--option KEY=VALUE]...
                 [--profile economy|balanced|quality] [--pdf-profile native|standard] [--json]
omnifile batch INPUT_DIR --to FMT --output-dir DIR [--no-recursive]
               [--overwrite-policy ...] [--allow-lossy] [--option ...]
               [--profile economy|balanced|quality] [--json]
omnifile jobs list|show|cancel|resume [JOB_ID] [--json]
omnifile report JOB_ID [--json]
omnifile verify PATH [--json]
```

Examples:

```powershell
omnifile inspect "C:\Input Files\sample.pdf"
omnifile convert "C:\Input Files\sample.pdf" --to md --output "C:\Output\sample.md"
omnifile convert "C:\Input Files\report.docx" --to md --option extract_images=true
omnifile convert "C:\Input Files\clip.mp4" --to mkv --output "C:\Output\clip.mkv"
omnifile convert "C:\Input Files\clip.mp4" --to png --option frame_time=1.0
omnifile convert "C:\Input Files\clip.mkv" --to mkv --option map_all=true
omnifile convert "C:\Input Files\song.wav" --to mp3 --allow-lossy --option normalize=true
omnifile convert "C:\Input Files\photo.png" --to jpg --allow-lossy --profile economy
omnifile batch "C:\Input Files" --to webp --output-dir "C:\Output"
omnifile jobs resume <job_id>
omnifile verify "C:\Output\clip.mkv"
```

## What is supported

Run `omnifile capabilities --json` or `omnifile doctor` for the live matrix.
A route is **supported** only when the adapter probe is available on this
machine and its automated test exists and passes. A snapshot is in
`docs/reports/ACCEPTANCE_MATRIX.md`.

| Family | Engine | Verified routes on the snapshot machine |
| --- | --- | --- |
| Content extraction | Docling 2.159.2 | PDF (text, native pipeline), DOCX, XLSX, PPTX, HTML, MD, TXT, CSV, VTT to MD, HTML, TXT, JSON, DocTags, DocLang; optional `extract_images=true` writes `assets/` with hash-deduplicated images and relative links |
| Image | Pillow 13.0.0 | PNG, JPG, WEBP, BMP, TIFF, GIF, AVIF to each other; HEIC only with `pillow-heif` |
| Audio | FFmpeg 7.0.2 | WAV, MP3, FLAC, AAC, M4A, OGG, OPUS to each other; options: bitrate, sample_rate, channels, codec, quality, normalize, audio_stream |
| Video | FFmpeg 7.0.2 | MP4, MKV, MOV, AVI, WEBM to each other; audio extraction to the audio formats; frame/thumbnail extraction to PNG and JPG; options include scale, fps, crf, video_bitrate, codec, preset, audio_codec, subtitle_stream, subtitle_codec, map_all, stream_copy |
| Subtitle | pysubs2 1.9.1 | SRT, VTT, ASS, SSA to each other |
| Archive | Python stdlib | ZIP, TAR, TAR.GZ, TAR.BZ2, TAR.XZ to each other |
| Text data | Python stdlib | CSV, TSV, JSON records; TXT/CSV/TSV to text |
| Office / Markup / Ebook | LibreOffice, Pandoc, Calibre | Optional. Needs the binaries on the machine. Real LibreOffice 26.2.7.3, Pandoc 3.1.11.1 and Calibre 9.21.0 conversions pass on the Linux host evidence; Windows CI covers Pandoc only. Office warns about macros, external links, formulas and fonts; Pandoc and Calibre emit loss-risk warnings |
| OCR | OCRmyPDF + Tesseract; Docling standard/OCR (optional lane) | Optional. OCRmyPDF adapter: options language, force_ocr, deskew, rotate_pages, rotate_pages_threshold, clean, clean_final, output_type. The separate OCR lane (`requirements-ocr.txt`, `scripts/provision_ocr.sh`) adds tesseract, OCRmyPDF, Torch, docling-ibm-models and rapidocr; see `docs/reports/readiness/OCR_LANE.md` for measured synthetic CER/WER and its limits |
| Image fallback | ImageMagick | Optional fallback for pairs listed by the installed `magick` binary. Real ImageMagick 7.1.2-31 HEIC/AVIF roundtrip passes on the Linux host evidence; Windows CI has no ImageMagick |

Multi-step route: `SRT -> VTT -> MD` is verified (pysubs2 then Docling).

The Linux host used for this snapshot has FFmpeg 7.0.2, 7z 25.01, Pandoc
3.1.11.1, LibreOffice 26.2.7.3, Calibre 9.21.0, ImageMagick 7.1.2-31 (HEIC +
AVIF) and OCRmyPDF 17.16.0 + Tesseract 5.5.6 installed as user-local binaries
(outside the lock and the wheel). Snapshot counts (2026-12-30): 11 adapters,
448 capabilities: supported 242, optional 206, unavailable 0. Without the
extra tools (base install only): supported 242, optional 128, unavailable 54.
Route matrix: 448 capabilities and 75 multi-step planner routes all join a
passing test (0 problems).

## Important limits

- **Windows 10/11 desktop is not verified.** GitHub `windows-latest`
  (Windows Server 2025) runs the base suite, the tools lane (FFmpeg/7z/Pandoc
  real tool tests and route matrix), the wheel lifecycle job and PowerShell
  5.1/pwsh smoke in `omnifile-ci.yml` (CI run `52656738855` on `8a908bcd`,
  6/6 jobs success); that is Windows Server CI, not Windows 10/11 desktop
  evidence. The POSIX-only simulation tests and the OCR model tests skip on
  Windows. Long paths above 260 characters still need Windows policy or a
  `\\?\` prefix. Optional-adapter contract tests and fake 7z tests now run
  on Windows.
- **Scanned PDF / OCR** needs the optional OCR lane. The native PDF profile
  reads the text layer only. Docling standard PDF pipeline and OCR models need
  Torch and about 500 MB of model files; they are not installed in the base
  environment. The separate OCR lane is verified on Linux only
  (`docs/reports/readiness/OCR_LANE.md`).
- **Docling image input** needs the OCR lane models; the base environment uses
  Pillow for images.
- **Lossy routes need `--allow-lossy`.** Without it, lossy or unknown-loss
  routes return exit code 3 and explain the risk. `--allow-lossy` never applies
  automatically.
- **DRM and password-protected files are not supported** and are not bypassed.
- **Pillow 13.0.0** has one advisory (CVE-2026-137940). No fixed PyPI release
  exists on 2026-12-28; 13.1.0 is scheduled for 2027-01-02. The upstream fix
  was built and pre-checked (PoC blocked, 35 tests passed); OmniFile and
  Docling do not call `ImageMath`. See `docs/reports/PILLOW_ADVISORY.md`.
- **PDF inspection**: `omnifile inspect` reports text layer kind (text /
  scanned / mixed / encrypted), image-only page ratio, text density and a bad
  OCR hint. Encrypted PDFs are reported as `PROTECTED_FILE` and are not
  bypassed. Conversion by Docling raises the same error for protected PDFs.
- **OCR quality** is measured only on a synthetic printed corpus (one page,
  three lines, eng/fas/ara): English and Persian are good with Docling +
  tesseract_cli (CER 0.034 / 0.020); OCRmyPDF Persian CER is 0.429; Arabic with
  tessdata_fast is poor (CER about 0.65). Handwriting, low-quality scans,
  rotation, multi-column, tables and reading order were not benchmarked. No
  general OCR quality is claimed.
- **HEIC/AVIF** work when `pillow-heif` is installed or when ImageMagick has
  the HEIC/AVIF delegates. `pillow-heif` stays out of `uv.lock` and the wheel;
  it is installed only in the OCR lane venv. Base install on this host has no
  plugin and uses the real ImageMagick 7.1.2-31 delegate. Without either, the
  image check reports MAGIC only and says `magic only` in the result; it does
  not claim a decoded reopen. Windows CI has no HEIC/AVIF evidence.
- **Not implemented**: concurrency above 1, Docling video pipeline for
  transcription/frames, public release/tag.

## Configuration

One TOML or JSON file; default path is shown by `omnifile doctor`.
Override per run with `--config FILE` or `OMNIFILE_CONFIG=FILE`.
Environment variables use the form `OMNIFILE__SECTION__FIELD`
(for example `OMNIFILE__RESOURCES__TIMEOUT_SECONDS=300`).
Defaults: `APPDATA`/`LOCALAPPDATA` on Windows, XDG paths elsewhere.

Main sections: `tools` (`soffice`, `pandoc`, `ebook_convert`, `ocrmypdf`,
`tesseract`, `ffmpeg`, `ffprobe`, `seven_zip`, `magick`), `docling` (`max_pages`,
`max_file_size`, `pdf_profile`, `do_ocr`, `ocr_engine`, `ocr_language`),
`conversion` (`default_image_quality`, `default_background`, `overwrite`,
`keep_temp`, `profile=balanced`), `routing` (`allow_multistep`, `max_hops=2`,
`allow_lossy=false`, `allow_unverified_direct`), `resources`
(`timeout_seconds`, `probe_timeout_seconds`, `max_file_size`, `max_workers=1`,
`max_retries=2`, `retry_backoff_seconds=0.5`), `security` (`allowed_roots`,
`allow_symlinks=false`, `network_fetch=false`, `max_archive_*`), `storage`
(`db_path`, `artifacts_dir`), `logging`.

## Quality profiles and retries

- `--profile economy|balanced|quality` selects real encoder defaults: image
  quality 70/90/96, audio bitrate 96k/192k/256k, video CRF 30/23/18 and preset
  faster/medium/slow. Explicit `--option` values win over the profile.
- `resources.max_retries` retries only errors marked retryable (tool failure,
  timeout) with bounded exponential backoff; the job record keeps the retry
  count. Non-retryable errors fail at once.
- `omnifile jobs resume` refuses to continue when the config hash or a tool
  version changed (`CONFIG_CHANGED`, exit code 4). Reuse of an existing output
  still requires a matching SHA-256 and a valid stored result.

## Output safety

- Output is written in a private temporary workspace, validated. Then it is
  moved into place. A failed conversion leaves no output file.
- Output equal to input is refused. Existing output is kept unless the policy
  is `overwrite`; `rename` and batch runs pick `name (1).ext`.
- Jobs are stored in SQLite (`jobs`, `job_items`, `outputs`, `stages`,
  `adapter_runs`). Reports are in `artifacts/reports/<job>.json`; batch
  manifests are in `artifacts/manifests/<job>.json`.
- `interrupted` jobs after a crash or kill can resume with `omnifile jobs resume`.
  Valid outputs are reused only when their SHA-256 still matches. A changed
  input refuses resume with exit code 4 (`INPUT_CHANGED`).

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | success |
| 2 | usage or config error |
| 3 | unsupported format/route or missing tool |
| 4 | conversion failed, invalid input, timeout, tool failure, input changed, batch with failures |
| 5 | output verification failed |
| 6 | security violation or output exists |
| 7 | cancelled |
| 8 | interrupted |

## Troubleshooting

- `omnifile doctor --json` shows adapter probes, versions, messages and paths.
- A route is blocked with "Run omnifile capabilities" when no adapter covers it.
- `--allow-lossy` is needed for JPG, lossy audio, and PDF to EPUB.
- On Windows, long paths can fail if the target folder depth is large; keep
  output folders short. A too-long path returns `PATH_TOO_LONG`; on POSIX a
  permission or read-only error returns `OUTPUT_ACCESS_DENIED` and a full disk
  returns `DISK_FULL`. A locked output file on Windows (antivirus, open viewer)
  returns `OUTPUT_LOCKED`; close the file
  and run `omnifile jobs resume <id>`. These mappings are tested with simulated
  Windows error codes on Linux and with native Windows tests on Windows Server
  2025 and Windows 11 ARM64 CI.
- `omnifile jobs resume <id>` works after a crash. A running job is marked
  `interrupted` on the next start.
- `omnifile verify FILE` reopens the file with the family library or checks
  magic bytes. `omnifile convert` already validates each output.

## Development

```bash
cd omnifile
uv sync --frozen
uv run --no-sync pytest -q --cov=omnifile --cov-report=term-missing:skip-covered
uv run --no-sync ruff check src tests && uv run --no-sync ruff format --check src tests
uv run --no-sync ty check src
uv run --no-sync python -m tests.generate_corpus ../artifacts/corpus
uv run --no-sync pip-audit
# benchmark (writes artifacts/bench/baseline.json)
uv run --no-sync python ../artifacts/bench/run_benchmark.py
```

Snapshot result (2027-01-01, commit `98d29777`, ninth pass): local Linux base
lane with 7zz on `PATH`: **389 passed, 10 skipped, 0 failed**, **95.32% line
(4849/5087) / 90.12% branch (1597/1772)** of 399 tests — the 95% line / 90%
branch target is met on this lane; skips are absent real tools, pillow-heif,
OCR models and Windows-only native tests. Ubuntu CI base (`98d29777`): 399
tests, 0 failed, 25 skipped, 92.08% line / 84.99% branch; Windows Server CI
base (`98d29777`): 399 tests, 0 failed, 39 skipped, 91.68% / 84.31% (incl.
CMD smoke and native Job Object/filesystem/crash tests); tools Linux: 399
tests, 8 skipped, 0 failed; tools Windows Server: 399 tests, 21 skipped, 0
failed with real LibreOffice 26.8.3.1, Calibre 9.22.0, OCRmyPDF 17.16.1,
ImageMagick 7.1.2-25, Pandoc 3.15, FFmpeg 9.1 and 7z; Windows 11 ARM64
(exploratory): 399 tests, 0 failed, 40 skipped. CI lanes stay below target
because optional tools are absent there (recorded limitation). OCR lane
real-tool tests **9 passed, 0 skipped**; media tolerance matrix 22 routes, 0
problems (`../docs/reports/MEDIA_QUALITY.md`); pairwise matrix 70 rows, full
pair coverage, 0 problems; route matrix 448 capabilities + 75 multi-step
routes, 0 problems. OmniFile CI run `53194042691` (`98d29777`) passed all 8
jobs. Runtime CPU/RAM/disk/file-count limits are enforced for 7z and every
Windows tool call uses a race-free Job Object. Ruff format/lint and ty are
clean. Windows 10/11 x64 desktop, Pillow advisory, Linux distro matrix, Windows
offline wheelhouse and human photo review remain open. The readiness ledger
and limits are in
`../FINAL_PRODUCTION_READINESS_REPORT.md` and
`../docs/reports/readiness/` (see `DASHBOARD.md` and `PAIRWISE_MATRIX.md`).
Benchmark and regression guard: see `docs/reports/BENCHMARK.md` and
`docs/reports/REGRESSION_GUARD.md`.
Run `python ../artifacts/bench/compare_benchmark.py ../artifacts/bench/baseline.json
../artifacts/bench/after.json` from `omnifile/` after a benchmark run.
Tests marked `requires_tool` are skipped when FFmpeg is missing.

## License and provenance

OmniFile Engine is an independent product layer. Docling stays under its own
license; dependencies are listed in `THIRD_PARTY_NOTICES.md`, `docs/oss/SBOM.md`
and `artifacts/sbom/packages.json`. OSS reviews and provenance are in
`docs/research/OSS_ADOPTION_MATRIX.md` and `docs/oss/PROVENANCE.md`.
