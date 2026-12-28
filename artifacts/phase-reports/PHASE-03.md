# PHASE-03 — Product core and shared contracts

Branch: `freebuff/41ee5608e33fffa80a00ae96` (base `cc6981bf`)
Date: 2026-12-26
Machine: Linux container (gvisor), Python 3.12.3, CPU only, single worker.

## 1. Tasks done / not done / blocked
- Done: Pydantic models with `SCHEMA_VERSION=1` (`FormatId`, `FormatFamily`, `OperationKind`, `Lossiness`, `MetadataPreservation`, `ValidationLevel`, `JobStatus`, `Capability`, `ConversionRequest`, `ConversionResult`, `RoutePlan`, `OutputArtifact`, `SourceMetadata`, `Timings`, job records); JSON round-trip tests.
- Done: one settings loader for TOML/JSON with `OMNIFILE__SECTION__FIELD` overrides and `--config`; `APPDATA`/`LOCALAPPDATA` and XDG paths (Windows paths not run on Windows); `CONFIG_ERROR` on bad input.
- Done: structured JSON logging with job/stage ids; error classes with code, exit code, retryable and details.
- Done: CLI commands doctor, formats list, capabilities, inspect, convert, batch, jobs, report, verify. CLI calls `JobManager`/`CapabilityRegistry` only, never an adapter directly.
- Files: `models.py`, `config.py`, `logging.py`, `errors.py`, `cli.py`, `formats.py`, `detection.py`; tests `test_models.py`, `test_config.py`, `test_detection.py`, `test_cli.py`.
- Tests: models/config/detection/CLI tests pass; exit codes 2/3/4/5/6 tested through the CLI.
- Issues: stale `__pycache__` was observed after fast edits; caches are removed before final runs.
- Limits: Windows console encoding and log redaction are not tested.

## 2. Files created or changed
See the list in the section above and `git status` in the repository root.

## 3. Dependencies added or changed
Same as PHASE-02: `docling-slim[...]==2.159.2`, `pysubs2>=1.9,<2`, dev tools from D-001. External tools are optional and not Python dependencies.

## 4. Technical decisions
- Docling core is untouched; the product uses public API only (D-001).
- A route is `supported` only with an available probe and a passing automated test.
- Lossy and unknown-loss routes require `--allow-lossy`.
- External tools absent on the machine stay `unavailable`; fake-tool tests prove wiring only.

## 5. Commands run
```text
cd omnifile
uv run --no-sync pytest -q --cov=omnifile --cov-report=term-missing:skip-covered
uv run --no-sync ruff check src tests
uv run --no-sync ty check src
uv run --no-sync python -m tests.generate_corpus ../artifacts/corpus
uv run --no-sync python ../artifacts/bench/run_benchmark.py
uv run --no-sync pip-audit --progress-spinner off
```

Root `UV_NO_SYNC=1 make validate` failed with `Failed to spawn: prek` (root dev tools are not installed in this container).

## 6. Tests and build
- Full suite: 128 passed, 0 failed, 0 skipped (FFmpeg present); line coverage 86%.
- Lint (`ruff check src tests`): pass. Types (`ty check src`): pass.
- Build/package: not run (no `uv build`); no commit or tag made.

## 7. Benchmark
See `docs/reports/BENCHMARK.md` and `artifacts/bench/baseline.json` (baseline on small synthetic files; no optimisation was claimed).

## 8. Problems, root cause, fix
- Stale `__pycache__` served old bytecode during tests; fixed by deleting `src`/`tests` `__pycache__` before final runs.
- OOXML required-member constant had wrong letter case (`[Content_TYPES].xml`); fixed to `[Content_Types].xml`.
- FFmpeg `stream_copy` command was missing the output path; fixed and retested.
- Batch manifest builder used a non-existent result attribute; fixed to read the stored item result JSON.
- Input hash was missing for rejected inputs in the manifest; fixed by recording the fingerprint on inspect failure.
- Audio lossiness for lossless-to-lossy conversion returned `potentially_lossy`; fixed to `lossy` (needs opt-in).
- Opus output uses the Ogg container; accepted as alias in validation.

## 9. Remaining limits and risk
See the phase section above, `docs/reports/WINDOWS_COMPATIBILITY.md`, `docs/security/THREAT_MODEL.md` and `docs/reports/RELEASE_CHECKLIST.md`.

## 10. Commit / resume point
BASE: branch `freebuff/41ee5608e33fffa80a00ae96`, base commit `cc6981bf`. No commit was made for this work; all changes are in the uncommitted worktree.
Next resume point: close the open release gates in `docs/reports/RELEASE_CHECKLIST.md` (Windows run, real optional tools, OCR validation, Pillow advisory, CI run, wheel build) and commit the worktree when approved.

## Seventh pass - strict audit (2026-12-28)
- Detection no longer treats plain text that starts with `BM`, `ID3` or `BZh` as BMP/MP3/bzip2; full header checks with valid-header tests.
- CLI text options use shared parsers: `"false"`, `"0"`, `"off"` are false; bad numbers return `CONVERSION_FAILED` with the option name.
- Unexpected CLI exceptions return `INTERNAL_ERROR` (exit 4) with clean text/JSON, not a traceback.
- New `tests/test_properties.py`: Hypothesis arbitrary bytes for `detect_format`, arbitrary member names for `safe_member_path`, format spec consistency and option parser contract.
- Full suite 199 passed, 8 skipped, 87% coverage; details: `docs/reports/AUDIT_2026-12-28.md`.
