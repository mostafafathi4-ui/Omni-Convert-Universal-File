# OmniFile Engine Inventory (H00-T03)

- Generated: 2026-12-29 (UTC)
- Scope: `omnifile/src/omnifile`, `omnifile/tests`, `omnifile/scripts`,
  `omnifile/uv.lock`, `.github/workflows/omnifile-ci.yml`,
  `artifacts/bench`, `artifacts/corpus`, `docs`.
- TODO/FIXME/XXX scan over `omnifile/src` and `omnifile/tests`: **0** matches.

## Source modules

| Module | Responsibility | Primary test files |
| --- | --- | --- |
| `cli.py`, `__main__.py`, `__init__.py` | argparse CLI: doctor, formats, capabilities, inspect, convert, batch, jobs, report, verify | `test_cli.py`, `test_e2e.py` |
| `config.py` | settings sections, env/config precedence, platform paths | `test_config.py`, `test_security.py` |
| `models.py` | pydantic contracts for requests, results, artifacts, capabilities | `test_models.py`, all adapter tests |
| `errors.py` | error codes mapped to CLI exit codes | `test_cli.py`, `test_e2e.py` |
| `formats.py` | format specs, aliases, families, MIME types | `test_detection.py`, `test_properties.py` |
| `detection.py` | content-first detection, extension mismatch warnings | `test_detection.py`, `test_properties.py` |
| `pdfinfo.py` | PDF text/scan/mixed analysis and page counts | `test_pdfinfo.py`, `test_real_tools.py` |
| `planner.py` | direct and multi-step route planning, lossiness aggregation | `test_planner.py`, `test_properties.py` |
| `registry.py` | adapter probes, probe cache, capability status, conflicts | `test_registry.py` |
| `runner.py` | `JobManager`: single/batch/resume, atomic publish, workspace recovery, rollback | `test_runner.py`, `test_e2e.py`, `test_windows_contracts.py` |
| `store.py` | SQLite WAL job store, migrations, owner claims, process identity | `test_store.py`, `test_windows_contracts.py` |
| `verify.py` | output verification levels and parsers | `test_verify.py`, `test_e2e.py` |
| `logging.py` | structured log events with path redaction | `test_config.py`, `test_e2e.py` |
| `adapters/base.py` | adapter contract, safe subprocess, process tree termination, option parsers | `test_windows_contracts.py`, `test_optional_adapters.py`, `test_security.py` |
| `adapters/archive.py` | ZIP/TAR stdlib and 7z optional adapter with strict preflight | `test_archive_adapter.py`, `test_windows_contracts.py`, `test_real_tools.py` |
| `adapters/content.py` | Docling document extraction and content routes | `test_content_adapter.py` |
| `adapters/image.py` | Pillow image conversions | `test_image_adapter.py` |
| `adapters/media.py` | FFmpeg/ffprobe audio/video conversions | `test_media_adapter.py`, `test_real_tools.py` |
| `adapters/subtitle.py` | pysubs2 subtitle conversions | `test_subtitle_adapter.py` |
| `adapters/textdata.py` | CSV/TSV/JSON/text/record conversions | `test_textdata_adapter.py` |
| `adapters/office.py` | LibreOffice headless adapter (optional tool) | `test_optional_adapters.py`, `test_real_tools.py` |
| `adapters/pandoc.py` | Pandoc markup adapter (optional tool) | `test_optional_adapters.py`, `test_real_tools.py` |
| `adapters/calibre.py` | Calibre `ebook-convert` adapter (optional tool) | `test_optional_adapters.py`, `test_real_tools.py` |
| `adapters/ocr.py` | OCRmyPDF adapter (optional tool + Tesseract) | `test_optional_adapters.py`, `test_real_tools.py` |
| `adapters/imagemagick.py` | ImageMagick delegate fallback for HEIC/AVIF and formats | `test_optional_adapters.py`, `test_real_tools.py` |

## Tests (29 files)

| Area | Files |
| --- | --- |
| Unit/contract | `test_config.py`, `test_models.py`, `test_detection.py`, `test_formats` via `test_detection.py`, `test_planner.py`, `test_registry.py`, `test_store.py`, `test_runner.py`, `test_verify.py`, `test_pdfinfo.py`, `test_properties.py`, `test_windows_contracts.py` |
| Adapters | `test_archive_adapter.py`, `test_content_adapter.py`, `test_image_adapter.py`, `test_media_adapter.py`, `test_subtitle_adapter.py`, `test_textdata_adapter.py`, `test_optional_adapters.py`, `test_real_tools.py` |
| End-to-end/security/simulation | `test_e2e.py`, `test_cli.py`, `test_security.py`, `test_simulation.py` |
| Helpers/fixtures | `conftest.py`, `helpers.py`, `generate_corpus.py`, `fake_tools.py` |

## Scripts and lanes

| Script | Purpose |
| --- | --- |
| `scripts/run_lanes.py`, `test-all.sh`, `test-linux.sh` | lane orchestrator, evidence metadata, blocked lanes |
| `scripts/generate_route_matrix.py` | capability → declared test → executed test matrix |
| `scripts/fuzz_targets.py` | coverage-guided fuzz targets (Atheris) |
| `scripts/soak.py` | bounded load, soak, RSS and resource-limit checks |
| `../artifacts/bench/run_benchmark.py`, `compare_benchmark.py`, `profile_hotspots.py` | benchmark, regression compare, profiling |

## Capability graph

The live capability registry (with host tools `ffmpeg`, `ffprobe`, `pandoc`,
`7zz`) reports 434 capabilities: 242 supported, 150 optional, 42 unavailable.
Every capability has a `capability_id`, `adapter_id`, `source_format`,
`target_format`, `operation_kind`, `options`, `validation_level`, `test_id` and
status. `docs/reports/readiness/ROUTE_MATRIX.md` and the per-run
`route-matrix.json` join every capability with its declared test and the
executed test result from JUnit evidence.

Without `7z` and `pandoc` on PATH the counts are 242 supported, 128 optional,
54 unavailable; the difference is the optional-tool capabilities that become
available when the binaries are found.

## Dependencies and artifacts

- Python: `>=3.12,<3.13`; locked via `omnifile/uv.lock` (91 packages).
- Dev tools: pytest, pytest-cov, pytest-timeout, hypothesis, ruff 0.17.2,
  ty 0.0.33, reportlab, pip-audit; host-only fuzz tool `atheris` (not in lock).
- CI: `.github/workflows/omnifile-ci.yml` — base (ubuntu/windows), tools-linux,
  tools-windows, build/clean-install.
- Benchmark/corpus: `artifacts/bench/`, `artifacts/corpus/` (synthetic CC0).
