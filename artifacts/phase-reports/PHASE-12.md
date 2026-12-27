# PHASE-12 — Batch, job persistence, resume and atomic output

Branch: `freebuff/41ee5608e33fffa80a00ae96` (base `cc6981bf`)
Date: 2026-12-26
Machine: Linux container (gvisor), Python 3.12.3, CPU only, single worker.

## 1. Tasks done / not done / blocked
- Done: SQLite store (`store.py`) with jobs, job_items, stages, outputs, adapter_runs and transactional migrations v1; statuses queued/running/verifying/succeeded/failed/cancelled/interrupted/blocked; input SHA-256/size/mtime, target, config hash, adapter runs and output hash stored.
- Done: atomic output (private workspace -> validate -> move/replace), overwrite policies error/overwrite/rename, collision-safe `name (1).ext`, temp cleanup; input==output refused.
- Done: batch scan (recursive; excludes hidden dirs, symlinks, output dir), manifest JSON with per-item hashes/status/result, failure isolation, sequential only (`max_workers=1`).
- Done: resume reuses outputs only when SHA-256 matches, reruns missing/invalid items, rejects changed input (`INPUT_CHANGED`), recovery scan marks running/verifying jobs `interrupted`, cancel token reaches the process runner.
- Files: `store.py`, `runner.py`; tests `test_store.py`, `test_runner.py`, `test_cli.py`.
- Bugs fixed: manifest used a non-existent result field (now reads stored item result JSON); input hash now recorded when inspect rejects a file; cancel checked before each adapter step.
- Limits: automatic retry with backoff and config/tool-version comparison before resume are not implemented; `verifying` status is defined but not used as a separate phase.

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
- P12-T02-S01: resume computes the config hash again and compares recorded adapter versions from `adapter_runs` with current probes; a mismatch raises `CONFIG_CHANGED` (exit 4) and no output is written. Tests: `test_resume_refuses_when_config_changes`, `test_resume_refuses_when_tool_version_changes`.
- P12-T05-S02: `resources.max_retries` (default 2) and `retry_backoff_seconds` (default 0.5, exponential) retry only errors marked retryable (tool failure, timeout); cancel stops the wait; retry count is in `engine_metadata.retries`. Tests: `test_retry_with_backoff_for_retryable_errors`, `test_non_retryable_error_is_not_retried`.
