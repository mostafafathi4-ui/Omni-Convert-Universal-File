# Packaging and Clean Install Evidence — 2026-12-29

## Build (Linux host, Python 3.12.3, uv 0.14.0)

Commands: `cd omnifile && uv lock --check && uv build --out-dir /tmp/omni-dist && .venv/bin/twine check /tmp/omni-dist/*`

| Artifact | Bytes | SHA-256 | Notes |
| --- | --- | --- | --- |
| `omnifile_engine-0.1.0-py3-none-any.whl` | 104306 | `19df7add34dfa5f1b8c6e9e11da298fea8287c84b3acdad2a0b2b62cf6945a40` | 32 entries; `twine check`: PASSED |
| `omnifile_engine-0.1.0.tar.gz` | 213971 | `7f972969597b204c6e6a982601df2fa89d8bc8dbd0b5e8ad8fc344f317bad398` | 70 entries; contains `pyproject.toml`; `twine check`: PASSED |

Wheel METADATA: `Name: omnifile-engine`, `Version: 0.1.0`,
`Requires-Python: <3.13,>=3.12`, `License-Expression: MIT`,
`Requires-Dist: docling-slim[convert-core,format-email,format-office,format-opendocument,format-pdf,format-web]==2.159.2`,
`Requires-Dist: pysubs2<2.0.0,>=1.9.0`. Evidence:
`artifacts/test-reports/packaging/20261229/build.json`.

## Clean install outside repo

Installed the wheel into a new venv at `/tmp/omni تست نصب/venv` (path has
space + Persian text), Python 3.12.3, from cwd `/tmp/omni-run`, with isolated
`HOME`/`XDG_*` and `OMNIFILE__STORAGE__*` paths. Module resolved to
`.../site-packages/omnifile/__init__.py` (no source import).

| Command | Result | Evidence |
| --- | --- | --- |
| `omnifile doctor --json` | exit 0 | `artifacts/test-reports/packaging/20261229/doctor.json` |
| `omnifile inspect in/photo.png --json` | exit 0, PNG | `inspect.json` |
| `omnifile convert in/photo.png --to bmp -o out/photo.bmp --json` | exit 0, job `04bdfe69dcc9`, `status=succeeded`, adapter pillow 13.0.0 | `convert.json` |
| `omnifile verify out/photo.bmp --json` | `passed=true`, `level=reopen`, 8×8 RGB | `verify.json` |
| `omnifile batch in --to jpg --allow-lossy --output-dir out/batch --json` | `succeeded`, 2/2 (one input with Persian file name), outputs `photo.jpg` and `دومین عکس.jpg` | `batch.json`; note batch without `--allow-lossy` for a lossy target is correctly `blocked` (exit 4) |
| `omnifile jobs list`, `jobs show 04bdfe69dcc9`, `report 04bdfe69dcc9` | exit 0 | `jobs-list.txt`, `jobs-show.txt`, `report.txt` |
| Uninstall wheel, install sdist, `doctor` | command removed; sdist installs and `doctor` exit 0 | `lifecycle.log` |
| Uninstall sdist, reinstall wheel, `inspect` | exit 0 | `lifecycle.log` |
| `pip install` wheel on Python 3.13.18 | rejected: `ERROR: Package 'omnifile-engine' requires a different Python: 3.13.18 not in '<3.13,>=3.12'` | `lifecycle.log` |

Note: `uv pip install` on 3.13 installed the wheels and dependencies despite
the metadata constraint (uv direct-wheel behavior). Use `pip` or the declared
Python range; Python 3.13 is not supported or locked. Python 3.11 is also
outside `Requires-Python` and is not in the tested matrix.

## Windows clean install

`.github/workflows/omnifile-ci.yml` has a `wheel-windows` job
(`windows-latest`, Python 3.12) that builds wheel+sdist, installs the wheel
into a venv at `..\wheel venv تست` (space + Persian), runs doctor, inspect,
convert, verify, report and batch on a Persian file name, uninstalls,
installs the sdist, then reinstalls the wheel. CI run
<https://github.com/mostafafathi4-ui/Omni-Convert-Universal-File/actions/runs/52616033069>
(commit `30bf1e81`) passed this job in 33 s. Downloaded smoke evidence:
`artifacts/test-reports/ci/30bf1e81/dist-windows/` — convert `succeeded`
(pillow), batch `succeeded` 2/2, `verify-reinstalled.json` present.

## Offline install from a standalone wheelhouse

Tested on 2026-12-29 on Linux, Python 3.12.3, pip 26.3.1:

1. `uv export --frozen --no-dev --no-hashes` listed the product runtime
   requirements. `pip download -r <requirements> --dest /tmp/omni-wheelhouse`
   downloaded 61 wheels (100 MB total), including `docling-slim==2.159.2` and
   all transitive dependencies. Hashes: `wheelhouse.sha256`; file list:
   `wheelhouse-files.txt`.
2. Fresh venv at `/tmp/آفلاین venv تست` (space + Persian path).
3. `pip install --no-index --find-links /tmp/omni-wheelhouse
   /tmp/omni-dist-offline/omnifile_engine-0.1.0-py3-none-any.whl` (network
   disabled by `--no-index`). Exit 0; 63 distributions installed (no torch,
   no OCR packages). Wheel used for this run: SHA-256
   `83bdab0b…830842` (fresh `uv build` from the same commit).
4. Smoke from `/tmp/offline-work` with isolated `OMNIFILE_CONFIG_DIR`:
   `doctor` exit 0; `inspect` exit 0 (PNG); `convert --to bmp` exit 0;
   `verify` exit 0 (`passed=true`); `batch` on a folder with `a.png` and
   `فایل تست.png` exit 0 (2/2 outputs, Persian name preserved); `report
   <job_id>` exit 0; module resolved from `site-packages`.

Evidence: `artifacts/test-reports/packaging/offline-wheelhouse-20261229/`
(`offline-install.log`, `offline-smoke.log`, `wheelhouse.sha256`,
`wheelhouse-files.txt`, `build-offline.sha256`, `packages.txt`). This is a
Linux x86_64 wheelhouse test only; no Windows offline wheelhouse was built
or tested.

## Reproduce

```bash
cd omnifile
uv lock --check && uv build --out-dir /tmp/omni-dist
uv venv "/tmp/omni تست نصب/venv" --python 3.12
uv pip install --python "/tmp/omni تست نصب/venv/bin/python" /tmp/omni-dist/omnifile_engine-0.1.0-py3-none-any.whl
# run commands from a folder outside the repository with isolated HOME/XDG/OMNIFILE__STORAGE__*

# Offline install from a wheelhouse (Linux x86_64)
uv export --frozen --no-dev --no-hashes | grep -v '^-e ' > /tmp/req-prod.txt
python3.12 -m pip download -r /tmp/req-prod.txt --dest /tmp/omni-wheelhouse
python3.12 -m venv "/tmp/آفلاین venv تست"
"/tmp/آفلاین venv تست/bin/python" -m pip install --no-index \
  --find-links /tmp/omni-wheelhouse /tmp/omni-dist-offline/omnifile_engine-0.1.0-py3-none-any.whl
```

See also `docs/reports/readiness/OCR_LANE.md` for the optional OCR lane
environment and models.
