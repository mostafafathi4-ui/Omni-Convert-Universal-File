# PHASE-11 — Registry, capability discovery and route planner

Branch: `freebuff/41ee5608e33fffa80a00ae96` (base `cc6981bf`)
Date: 2026-12-26
Machine: Linux container (gvisor), Python 3.12.3, CPU only, single worker.

## 1. Tasks done / not done / blocked
- Done: `registry.py` registers all adapters from bootstrap, caches probes (`probes.json`, TTL setting), disables unavailable adapters without affecting others, dedupes by (source, target, operation) and records conflicts; statuses supported/optional/unavailable/disabled; `test_id` and engine version stored per capability.
- Done: planner: direct route first; multi-step only with verified edges and `max_hops`; cycle avoidance; lossiness and metadata aggregation; lossy/unknown gate with explanation; optional direct warning; deterministic tie-break (priority, then adapter id).
- Tests: `tests/test_registry.py`, `tests/test_planner.py` (direct vs two-step, no path, cycle, max_hops, tie-break, aggregation, disabled/unverified edges, Hypothesis 120 examples).
- CLI: `capabilities --json`, `formats list --json`; snapshot matrix `docs/reports/ACCEPTANCE_MATRIX.md` (414 rows: supported 220, optional 140, unavailable 54).
- Limits: cost model has lossiness, steps, metadata and tool presence, but no estimated time/memory; `last_verified_version` is not a separate field.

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
- P11-T02-S03: every supported capability carries `test_id`, `validation_level`, `last_verified_at` and `last_verified_version` (probe version); the registry downgrades a verified capability without test id/validation level to optional; enforced by `test_dedupe_and_status_invariants`.
- P11-T03-S03: cost model per adapter (base + seconds per MiB, peak memory) adds `estimated_seconds`, `estimated_memory_mb` and `cost_notes` (lossiness, metadata loss, step count) to every plan; multi-step edges must be `verified`; tests in `test_planner.py`.
