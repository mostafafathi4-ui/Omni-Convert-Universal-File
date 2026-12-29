# OmniFile Engine — Final Production Readiness Report

Date: 2026-12-29 (UTC), second readiness pass
Plan: [MASTER_PRODUCTION_READINESS_PLAN.md](MASTER_PRODUCTION_READINESS_PLAN.md)
Candidate commit: `7f557f1f` on `freebuff/41ee5608e33fffa80a00ae96`
(baseline `2b758006`).
Repository: https://github.com/mostafafathi4-ui/Omni-Convert-Universal-File
Final CI run: https://github.com/mostafafathi4-ui/Omni-Convert-Universal-File/actions/runs/52483981495
(completed `success`, all 5 jobs).

## 1. Verdict

**Overall: NOT_READY for general production release.** Linux host, Ubuntu CI
and native Windows Server 2025 CI lanes pass their full automated suites,
including real FFmpeg/7z/Pandoc tools and the route matrix. Windows 10 and
Windows 11 desktop gates (G3, G4) are **BLOCKED** and not verified. Coverage
(85%/77% on Linux host, 80%/71% on Windows Server), mutation testing, OCR and
Persian/Arabic quality, remaining real tools (LibreOffice, Calibre, OCRmyPDF,
Tesseract), Windows Job Objects and a Pillow advisory fix remain open. See
[RELEASE_GATE.json](docs/reports/readiness/RELEASE_GATE.json).

| System | Status | Basis |
| --- | --- | --- |
| Linux host + Ubuntu CI | READY_WITH_LIMITATIONS | Host tools lane: 232 passed / 6 skipped / 85% line / 77.02% branch; SIMULATED_WINDOWS 66 passed; Ubuntu CI base 238 tests / 0 failed / 21 skipped / 81% line; tools-linux 238 / 0 / 6 skipped; route matrix 434/434 passed |
| Windows Server 2025 CI (`windows-latest`) | READY_WITH_LIMITATIONS | Base 238 tests / 0 failed / 33 skipped / 80% line; tools-windows (FFmpeg 9.1, 7zip 26.6.0, Pandoc 3.15) 238 tests / 0 failed / 19 skipped and route matrix 434/434 passed; pwsh + PowerShell 5.1 smoke pass. **Not Windows 10/11 desktop.** |
| Windows 10 desktop (G3) | BLOCKED / UNVERIFIED | No native host; see section 7 |
| Windows 11 desktop (G4) | BLOCKED / UNVERIFIED | No native host; see section 7 |
| Wine lane | FAILED | `wineboot` hangs under gVisor; no Windows result claimed |

## 2. Changes in this pass (commit `ffbbb817` + `7f557f1f`)

1. **Multi-file publish rollback** — `runner.py::_publish_batch` publishes the
   primary output and all auxiliary files as one batch. Existing files are
   moved to a temp backup and restored on error; new files are removed. Tests
   cover existing files, new files, cross-volume fallback and an auxiliary
   failure after the primary output succeeded.
2. **Cross-platform fake tools** — `tests/fake_tools.py` writes a Python fake
   tool plus a POSIX `sh` launcher or a Windows `.cmd` launcher. The
   `test_optional_adapters.py` module skip and the fake-7z Windows skips are
   removed; these contract tests now pass on native Windows Server CI.
3. **Capability test evidence** — five stale `test_id` values pointed to test
   files that do not exist; they now point to real tests.
   `test_capability_test_ids_reference_real_tests` enforces this.
4. **Route matrix** — `scripts/generate_route_matrix.py` joins every
   capability with its declared test file/function and JUnit outcome. Linux
   and Windows tools CI each report 434 capabilities, 434 valid test IDs,
   434 passed, 0 problems ([ROUTE_MATRIX.md](docs/reports/readiness/ROUTE_MATRIX.md)).
5. **Fuzz, soak and resource checks** — `scripts/fuzz_targets.py` (Atheris,
   4 targets, 20 s each, ~2.12M runs, 0 crashes) and `scripts/soak.py`
   (32 conversions + 3 batch rounds + same-output collisions; RSS growth
   5.2 MB; RLIMIT_NOFILE=64 and RLIMIT_AS=1GiB children pass).
6. **CI tools lanes** — Linux installs FFmpeg, Pandoc, 7z (7zip 26.0) and
   ImageMagick; Windows installs FFmpeg 9.1, 7zip 26.6.0 and Pandoc 3.15.
   Both run the full suite and generate the route matrix. `tools-windows` is
   no longer `continue-on-error`.
7. **Docs and inventory** — SBOM refreshed (90 distributions: 89 locked +
   host-only `atheris` 3.1.0); `INVENTORY.md`, `PROVISION_MANIFEST.md`,
   `ROUTE_MATRIX.md` added; benchmark baseline re-run
   (`artifacts/bench/after-2026-12-29b.json`) and hotspot profile refreshed.

Earlier-pass fixes (7z preflight/verify, atomic job claim, orphan workspaces,
cross-volume fsync, FFmpeg 9 filter/loudnorm, POSIX process-group cleanup,
Windows console/WinAPI/taskkill/winerror) remain in place.

## 3. Test and quality results

| Platform / lane | Commit | Tests | Passed | Failed | Skipped | Coverage | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Linux host baseline (no tools) | `2b758006` | 207 | 199 | 0 | 8 | 85% line | `artifacts/test-reports/2b758006/linux/base/20261228T235032Z/` |
| Linux host tools (FFmpeg, 7z, Pandoc) | `ffbbb817` code / `7f557f1f` HEAD | 238 | 232 | 0 | 6 | 85% line (4277/4884) / 77.02% branch (1314/1706) | `artifacts/test-reports/ffbbb817/linux-x86_64/linux-base/20261229T083301Z/` |
| SIMULATED_WINDOWS contracts | same | 66 | 66 | 0 | 0 | — | `artifacts/test-reports/ffbbb817/linux-x86_64/simulated-windows/20261229T083301Z/` |
| Ubuntu CI base | `7f557f1f` | 238 | 238 | 0 | 21 | 81% line (4099/4884) / 71.45% branch (1219/1706) | `artifacts/test-reports/ci/7f557f1f/ubuntu-test/` |
| Ubuntu CI tools-linux | `7f557f1f` | 238 | 238 | 0 | 6 | — | `artifacts/test-reports/ci/7f557f1f/linux-tools/`; route matrix 434/434 |
| Windows Server 2025 CI base | `7f557f1f` | 238 | 238 | 0 | 33 | 80% line (4077/4884) / 70.93% branch (1210/1706) | `artifacts/test-reports/ci/7f557f1f/win-test/` |
| Windows Server 2025 CI tools | `7f557f1f` | 238 | 238 | 0 | 19 | — | `artifacts/test-reports/ci/7f557f1f/win-tools/`; route matrix 434/434 |

Capabilities (`doctor --json` with FFmpeg, 7z, Pandoc): 434 — 242 supported,
150 optional, 42 unavailable. Without 7z and Pandoc: 242 / 128 / 54.
Skip reasons are listed in
[COMPATIBILITY_MATRIX.md](docs/reports/readiness/COMPATIBILITY_MATRIX.md):
Linux host 6 (4 missing tools + 2 OCR model), Windows tools 19 (13
POSIX-simulation tests + 4 missing tools + 2 OCR model), Ubuntu tools 6.

## 4. Open quality, security and performance items

- **Coverage**: below the 95% line / 90% branch target on every lane
  (Linux host 85%/77.02%, Ubuntu CI 81%/71.45%, Windows Server 80%/70.93%).
  No exclusions or pragmas were added.
- **Fuzz / mutation**: bounded Atheris fuzzing done (4 targets, 0 crashes);
  mutation testing not run.
- **OCR / Persian / Arabic**: not provisioned; no CER/WER claim.
- **Real optional tools**: FFmpeg, 7z and Pandoc executed on Linux host,
  Ubuntu CI and Windows Server CI. LibreOffice, Calibre, OCRmyPDF, Tesseract
  and OCR models are absent everywhere; ImageMagick probe reports unavailable
  on CI; HEIC/AVIF delegates are not verified.
- **Dependency audit**: `pip-audit` over 89 packages reports pillow 13.0.0,
  CVE-2026-137940, no fixed release (13.1.0 scheduled 2027-01-02). Lock and
  Docling pin unchanged.
- **Security**: publish rollback and cross-platform tool fixtures add tests;
  runtime memory/disk quotas for 7z are not enforced; Windows Job Objects are
  not implemented. Bandit/Semgrep/OSV/Gitleaks sweeps were not re-run.
- **Benchmark**: re-run on this host shows `wav_to_mp3` 0.097→0.991 s,
  `mp4_to_mkv` 0.189→1.08 s and `pdf_text_to_md` 0.249→3.54 s against the
  Dec 26 baseline. Direct FFmpeg startup on this host is 0.45 s; the profile
  shows 4.75 s of the 5.04 s `pdf_text_to_md` time is the one-time Docling
  import. No speedup is claimed.
- **Human visual review (P07-T04-S02)**: outstanding.

## 5. CI and evidence

- Final CI run `52483981495` on `7f557f1f`: 5/5 jobs success (base ubuntu,
  base windows, tools-linux, tools-windows, wheel build + clean install).
- Raw local evidence (not committed): `artifacts/test-reports/`
  - `ffbbb817/linux-x86_64/{linux-base,simulated-windows}/20261229T083301Z/`
  - `local-tools/20261229T082731Z/` — doctor JSON with FFmpeg/7z/Pandoc
  - `fuzz/20261229T081610Z/` — four target logs and corpora
  - `soak/20261229T082537Z/soak.json`
  - `ci/7f557f1f/{ubuntu-test,win-test,linux-tools,win-tools}/`
- Committed evidence: `docs/reports/readiness/ROUTE_MATRIX.md`,
  `INVENTORY.md`, `PROVISION_MANIFEST.md`, `COMPATIBILITY_MATRIX.md`,
  `RELEASE_GATE.json`, `TASK_LEDGER.jsonl`, `H00.md`..`H19.md`,
  `artifacts/bench/after-2026-12-29*.json`, `artifacts/bench/profile.txt`,
  `artifacts/sbom/packages.json`, `docs/oss/SBOM.md`.

## 6. Task ledger summary

95 tasks tracked in [TASK_LEDGER.jsonl](docs/reports/readiness/TASK_LEDGER.jsonl):
**36 PASSED, 48 IN_PROGRESS, 3 BLOCKED, 6 PENDING, 1 FAILED, 1 NOT_APPLICABLE**.
Plan checkboxes match. PASSED is set only with evidence. Newly PASSED in this
pass: H00-T03, H01-T05, H04-T06, H06-T03, H07-T03, H08-T01, H10-T05, H14-T02,
H15-T02, H15-T03, H16-T01, H16-T02, H16-T03.

## 7. Blocked items and alternatives tried

1. **Windows 10/11 desktop (G3/G4)** — no `/dev/kvm`, no nested
   virtualization, no qemu/libvirt/docker, no root, 8 GiB RAM / 17 GiB disk
   and no legal Windows ISO/license in this gVisor container. KVM unavailable;
   QEMU TCG not installable and capacity/installer do not fit; Wine 12/8 hung
   in `wineboot`; GitHub-hosted Windows Server 2025 works but is not a
   desktop substitute; no self-hosted runner or Windows PC.
2. **Remaining real tools and OCR models** — LibreOffice, Calibre, OCRmyPDF,
   Tesseract, ImageMagick delegates and Torch/model weights were not
   provisioned on any lane. Optional routes stay optional/unavailable.
3. **Pillow advisory** — no fixed release exists; lock unchanged.
4. **Mutation testing and coverage targets** — not completed.
5. **Human visual review P07-T04-S02** — outstanding; the agent cannot sign it.

## 8. Reproduction

```bash
cd omnifile
uv sync --frozen
.venv/bin/ruff format --check src tests scripts
.venv/bin/ruff check src tests scripts
.venv/bin/ty check src
.venv/bin/python scripts/run_lanes.py --lane linux-base --lane simulated-windows
.venv/bin/python scripts/soak.py --iterations 30 --out /tmp/soak.json
cd ..
python docs/reports/readiness/generate_ledger.py
```
