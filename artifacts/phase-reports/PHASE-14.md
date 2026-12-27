# PHASE-14 — CPU/RAM optimisation and benchmark

Branch: `freebuff/41ee5608e33fffa80a00ae96` (base `cc6981bf`)
Date: 2026-12-26
Machine: Linux container (gvisor), Python 3.12.3, CPU only, single worker.

## 1. Tasks done / not done / blocked
- Done: repeatable benchmark script `artifacts/bench/run_benchmark.py`; baseline `artifacts/bench/baseline.json`; report `docs/reports/BENCHMARK.md`.
- Measured (CPU only, sequential, small synthetic files): pdf_text_to_md 0.249 s, docx 0.092 s, xlsx 0.065 s, pptx 0.097 s, html 0.052 s, png->webp 0.036 s, wav->mp3 0.097 s, mp4->mkv 0.189 s, batch 8 PNG->BMP 0.217 s; process peak RSS about 312 MB (Docling import).
- Not done: `economy`/`balanced`/`quality` profiles, profiler run and optimisation, lazy model release, same-hash result cache, automated 10% regression guard, 8 GB Windows measurement, scanned PDF and large-document throughput, concurrency above 1.
- Risk: the baseline is small and shows startup cost, not large-file throughput.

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

## Second pass (2026-12-26)
- P14-T02-S01: profiles `economy` / `balanced` / `quality` map to real image quality, audio bitrate, video CRF and preset defaults; explicit options win; unknown profile is `USAGE_ERROR`. Tests: `test_profile_changes_quality_and_rejects_unknown`, `test_convert_profile_and_pdf_profile_options`. CLI now has `--profile` (resource profile) and `--pdf-profile` (Docling PDF profile).
- P14-T02-S03: Docling probe is lazy (`find_spec` + version instead of importing `DocumentConverter`, about 3.2 s saved per probe); converters release on `JobManager.close()`.
- P14-T02-S04: output reuse on resume requires matching input SHA-256, output SHA-256 and stored valid result (existing tests).
- P14-T03: profiler script and output (`artifacts/bench/profile.txt`); shallow capability copies in the registry (png->bmp profile 0.138 s -> 0.091 s); quality tests pass before/after. See `docs/reports/REGRESSION_GUARD.md`.
- P14-T04: regression guard with 10% time/RAM threshold and known-regression decisions; peak RSS about 313 MB, no OOM or crash in benchmark and test runs.
