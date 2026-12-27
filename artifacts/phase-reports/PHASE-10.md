# PHASE-10 — Subtitles, archives and side formats

Branch: `freebuff/41ee5608e33fffa80a00ae96` (base `cc6981bf`)
Date: 2026-12-26
Machine: Linux container (gvisor), Python 3.12.3, CPU only, single worker.

## 1. Tasks done / not done / blocked
- Done: `subtitle.py` with pysubs2 1.9.1: SRT, VTT, ASS, SSA; timing preserved in tests; Unicode/Persian/RTL text; empty input rejected; cue count in validation; style-loss warning for ASS/SSA to plain formats.
- Done: `archive.py` with Python stdlib ZIP and TAR/TAR.GZ/TAR.BZ2/TAR.XZ: create, list, extract; member checks (absolute path, `..`, reserved Windows names); symlink/special member skip; member count, size, total size and ratio limits; nested archive and bomb tests; encrypted ZIP rejected as `UNSUPPORTED_FORMAT`; 7z optional (binary absent, capability unavailable).
- Done: `textdata.py` CSV/TSV/JSON: encoding detection (BOM, UTF-8, `source_encoding`), newline policy (`lf`, `crlf`, `native`), duplicate header rename, nested JSON values stringified with `NESTED_VALUES_STRINGIFIED` warning.
- Files: `adapters/subtitle.py`, `adapters/archive.py`, `adapters/textdata.py`; tests `test_subtitle_adapter.py`, `test_archive_adapter.py`, `test_textdata_adapter.py`.
- Limits: 7z not verified with a real binary; DRM content is not supported and not bypassed.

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

## Real tools pass (2026-12-27)
- 7-Zip 26.06 real binary: ZIP -> 7z -> ZIP succeeded; 7z header verified; real-tool test `test_real_7z_archive_roundtrip`. Archive adapter probe reports the binary; `7z` capabilities are enabled as optional.
