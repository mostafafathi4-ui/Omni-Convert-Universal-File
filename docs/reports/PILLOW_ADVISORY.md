# Pillow Advisory CVE-2026-137940 — Status and Pre-Release Check

Date: 2026-12-28. Owner task: `P13-T04-S02`.

## Advisory

- Advisory: `GHSA-rr9w-vmjp-9cg9`, CVE `CVE-2026-137940`.
- Issue: `ImageMath` integer divide and modulo (`DIV_I`, `MOD_I`) guard only
  against a zero divisor. `INT32_MIN / -1` or `INT32_MIN % -1` raises a
  hardware divide exception (SIGFPE) in a process.
- Affected: all Pillow versions up to and including `13.0.0`.
- Fixed in: Pillow `13.1.0` (advisory text). Upstream fix commit
  `f1d7ae17507a9131ee5f7599dd045a6ef4d40e08` (PR #10641) is merged.
- Release status on 2026-12-28: PyPI latest is still `13.0.0`.
  Release tracking issue python-pillow/Pillow#10276 schedules `13.1.0` for
  2027-01-02. `pip-audit` and OSV report no fixed release yet.

## Exposure in OmniFile Engine

- Pillow comes in as a transitive dependency of Docling. OmniFile does not
  declare it directly in `omnifile/pyproject.toml`.
- No code path in `omnifile/src/` or in the pinned root `docling/` calls
  `ImageMath` (searched 2026-12-28). The product uses Pillow for image
  open/save/resize and Docling for page rendering.
- The PoC needs a mode-`I` image decoded from a crafted TIFF plus an
  `ImageMath` divide or modulo by `-1`. OmniFile does not do that. The
  reachable risk is low, but the advisory stays open until a fixed release is
  installed.

## Pre-release compatibility check with the upstream fix

To remove the wait risk, the fix commit was built and tested before release:

```text
# outside the repository, under /tmp/pillowfix
micromamba env python 3.12 + pip, setuptools, wheel, pybind11,
zlib, libjpeg-turbo, libwebp
pip wheel --no-deps --no-build-isolation ./Pillow-f1d7ae1750... \
  -> pillow-13.1.0.dev0-cp312-cp312-linux_x86_64.whl
cd omnifile
uv pip install --python .venv/bin/python --no-deps --force-reinstall <wheel>
```

Results with the patched wheel in the OmniFile test environment:

- `PIL.__version__` = `13.1.0.dev0`.
- PoC (`INT32_MIN % -1` and `INT32_MIN / -1` through `ImageMath.lambda_eval`)
  returned a mode-`I` image without a crash.
- `pytest -q tests/test_image_adapter.py tests/test_content_adapter.py
  tests/test_e2e.py` -> 35 passed.
- The environment was restored with `uv sync --frozen` (lock stays at Pillow
  `13.0.0`).

## Re-check 2026-12-31

- PyPI JSON API: latest `pillow` release is still `13.0.0`. Fixed release
  `13.1.0` is not published yet.
- `pip-audit` 2.10.1 on the locked base venv: only `pillow 13.0.0`
  `CVE-2026-137940`, no fix version listed
  (`artifacts/test-reports/security/20261231/pip-audit.json`).
- `OSV-Scanner` 2.8.1 on `omnifile/uv.lock` (91 packages): only `pillow 13.0.0`
  `GHSA-rr9w-vmjp-9cg9`
  (`artifacts/test-reports/security/20261231/osv-scanner.json`).
- Decision unchanged: lock stays at `13.0.0`; the owner must accept the low
  exposure or wait for the fixed release.

## Decision and next step

- The product lock stays at Pillow `13.0.0` (PyPI latest, no fixed release).
  Shipping a source build of a development version would break reproducible
  installs, wheels and SBOM provenance.
- `P13-T04-S02` stays `[!]`. When Pillow `13.1.0` is published on PyPI:
  1. `cd omnifile && uv lock --upgrade-package pillow && uv sync --frozen`.
  2. Run the full test suite, Ruff, ty and `pip-audit`.
  3. Update `IMAGE_QUALITY.md`, `SBOM.md`, `RELEASE_CHECKLIST.md` and mark
     `P13-T04-S02` as `[x]`.
- For a release before 2027-01-02 the owner must explicitly accept this
  advisory with the low-exposure evidence above.
