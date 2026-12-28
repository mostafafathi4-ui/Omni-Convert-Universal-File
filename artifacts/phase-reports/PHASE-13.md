# PHASE-13 — Security, stability and hostile input

Branch: `freebuff/41ee5608e33fffa80a00ae96` (base `cc6981bf`)
Date: 2026-12-26
Machine: Linux container (gvisor), Python 3.12.3, CPU only, single worker.

## 1. Tasks done / not done / blocked
- Done: argv-only subprocess (`shell=False`), timeout + process-group termination, cancel polling, bounded stdout/stderr reader threads, allowed roots, input-input overwrite refusal, archive limits and member checks, XML entity test, network off by default, temp cleanup.
- Tests: `tests/test_security.py`, `tests/test_archive_adapter.py`, `test_runner.py` security cases: Unicode/Persian path, spaces, shell metacharacters, long path, XXE, 60 s sleep killed with its process group, cancel token.
- Audit: `uv run --no-sync pip-audit --progress-spinner off` -> 1 advisory: Pillow 13.0.0 **CVE-2026-137940**, no fix version listed; `omnifile-engine` skipped (not on PyPI).
- Docs: `docs/security/THREAT_MODEL.md`, `docs/ERROR_CATALOG.md`, `docs/oss/SBOM.md`, `artifacts/sbom/packages.json` (89 distributions), `THIRD_PARTY_NOTICES.md`.
- Limits/risk: Windows process-tree kill not tested; optional tools tested with fake scripts only; Pillow advisory remains open; no fuzzing.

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

## Later pass (2026-12-28)
- Pillow advisory rechecked: PyPI latest is Pillow 13.0.0 (locked in `omnifile/uv.lock`). OSV `GHSA-rr9w-vmjp-9cg9` (`CVE-2026-137940` alias) has `introduced: 0`, `last_affected: 13.0.0`. No fixed release exists, so no upgrade is possible. `P13-T04-S02` stays `[!]`.

## Seventh pass - audit hardening (2026-12-28)
- Job recovery and resume now use an owner PID and host (store schema v2). A live job is not marked interrupted and cannot be resumed by a second process; after the owner exits, recovery and resume work. Windows owner-PID code path is not run here.
- External tool input paths are resolved before arguments; argument lists stay shell-free.
- New error codes `OUTPUT_ACCESS_DENIED` and `DISK_FULL`; POSIX `ENAMETOOLONG` maps to `PATH_TOO_LONG`. Clear messages replace `INTERNAL_ERROR` for these cases.
- Fuzzing added: Hypothesis arbitrary bytes for `detect_format` (no crash) and arbitrary archive member names for `safe_member_path` (never outside destination). This is not coverage-guided fuzzing or malware analysis.
- Still open: Windows process-tree kill and Windows owner-PID check, Pillow CVE-2026-137940, optional 7z extraction limits, crash-left `.omnifile-*` cleanup. Details: `docs/reports/AUDIT_2026-12-28.md`.
