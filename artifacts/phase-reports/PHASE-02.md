# PHASE-02 — Reusable environment, packaging and development standard

Branch: `freebuff/41ee5608e33fffa80a00ae96` (base `cc6981bf`)
Date: 2026-12-26
Machine: Linux container (gvisor), Python 3.12.3, CPU only, single worker.

## 1. Tasks done / not done / blocked
- Done: separate `omnifile/` package with `pyproject.toml`, `uv.lock`, `.venv`; Python 3.12 baseline; uv 0.14.0; `docling-slim[convert-core,format-pdf,format-office,format-opendocument,format-web,format-email]==2.159.2`; `pysubs2==1.9.1`; dev group: pytest, pytest-cov, pytest-timeout, hypothesis, ruff 0.17.2, ty 0.0.33, reportlab, pip-audit.
- Done: Ruff rules (S, C4, UP, B, SIM, RUF), Pydantic models, typed errors, structured logging, `.gitignore` covers `.venv` and `artifacts/corpus/`.
- Partial: `.github/workflows/omnifile-ci.yml` is written for Linux + Windows Python 3.12 with a tool job and report artifacts. It has never run on GitHub.
- Not verified: clean install of `omnifile` in a second, separate environment (only `omnifile/.venv` sync exists).
- Files: `omnifile/pyproject.toml`, `omnifile/uv.lock`, `omnifile/README.md`, `omnifile/src/omnifile/*`, `omnifile/tests/*`, `.github/workflows/omnifile-ci.yml`.
- Dependencies added: docling-slim extras pinned to 2.159.2, pysubs2 1.9.1, dev tools listed above. External binaries are not Python dependencies.
- Decisions: product layer is a separate package (D-001); no heavy model extras; external tools stay optional.
- Commands: `uv lock`, `uv sync` (91 packages, `.venv` 394 MB), `uv run omnifile doctor`.
- Tests: full suite 128 passed. Build: `uv build` produces wheel + sdist; wheel installs and runs in a clean venv (see PHASE-16).
- Issues: root `make validate` fails because root dev tools (`prek`) are not installed. An accidental deletion of root `tests/__init__.py` was restored with `git checkout`.
- Risk: Windows CI unexecuted; wheel build not done.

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
- Build/package: `uv build` passed (wheel + sdist); no commit or tag made.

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
- CI workflow `.github/workflows/omnifile-ci.yml` ran on GitHub for commit `6468c989` (run 52080998630). All 3 jobs failed in seconds with zero steps. GitHub annotation: "The job was not started because recent account payments have failed or your spending limit needs to be increased." Repository Actions permissions are `allowed` and enabled. The cause is the account billing/spending limit, not the workflow. `P02-T04-S01` and `P02-T04-S02` stay `[!]` until the account owner fixes Billing & plans.
- Commit `6468c989` (`feat(omnifile): add OmniFile Engine product layer and phase evidence`) was pushed on branch `freebuff/41ee5608e33fffa80a00ae96`.
