# Windows Compatibility Report (PHASE-15) — BLOCKED (Windows 10/11 desktop)

Status: **Windows 10/11 desktop is not tested; Windows Server 2025 CI is**.
All local evidence comes from a Linux container (Python 3.12.3). No Windows
10/11 machine, no Windows 10/11 PowerShell 5.1 and no UNC/network path were
available.

## Update 2027-01-01 (ninth pass, candidate `98d29777`)

- CI run `53194042691` on `98d29777` passes all 8 jobs: Windows Server 2025
  base (399 tests, 0 failed, 39 skipped, 91.68% line / 84.31% branch) with a
  real CMD smoke (`doctor --json`, invalid config exit 2, convert, verify),
  PowerShell 7 and PowerShell 5.1 smokes; tools Windows lane (399 tests, 0
  failed, 21 skipped) with real LibreOffice 26.8.3.1, Calibre 9.22.0,
  OCRmyPDF 17.16.1 + Tesseract, ImageMagick 7.1.2-25 Q16-HDRI, Pandoc 3.15,
  FFmpeg 9.1 and 7z all available and real conversions passing; wheel-windows
  clean install passes; exploratory Windows 11 ARM64 passes 399 tests, 0
  failed, 40 skipped.
- Every Windows `run_tool` call now uses a Job Object (`KILL_ON_JOB_CLOSE`,
  memory/CPU limits, suspended create + assign + resume, `TerminateJobObject`);
  native tests cover grandchild-after-parent-exit, timeout tree kill, cancel,
  limited memory and early-exit cleanup. The old `taskkill` fallback is
  replaced.
- Native filesystem tests pass on Windows Server 2025 and Windows 11 ARM64:
  Unicode/Persian/spaces, drive letters, deep long path with extended prefix,
  300-char component -> `PATH_TOO_LONG` (winerror 123/206), junction rejected,
  exclusive lock -> `OUTPUT_LOCKED`, UNC via localhost admin share.
- Native forced-termination crash test passes on Windows (TerminateProcess):
  orphan `.omnifile-*` workspace cleaned on next start, SQLite integrity ok.
- 7z runtime limits enforced through Job Object memory/CPU limits, workspace
  byte/file monitor and solid ratio cap; fail-closed fake 7z tests pass.
- Windows tools lane skips 21 tests: 13 POSIX-only process/signal tests, 2
  Windows `.cmd` fake-tool Unicode-folder tests, pillow-heif and 2 Docling OCR
  model tests, plus POSIX fake-tool tests. Windows 10/11 x64 desktop is still
  BLOCKED (G3/G4); Windows Server 2025 and Windows 11 ARM64 are not substitutes.
- 2026-12-31 update below is kept as history.

## Update 2026-12-31

- GitHub Actions now runs the `OmniFile CI` workflow. Run `52656738855` on
  commit `8a908bcd` passed 6/6 jobs, including `Base (windows-latest, Python
  3.12)`, `External tools (windows-latest, Python 3.12)` and
  `Build wheel and clean install (windows-latest, Python 3.12)`. The base job
  runs Ruff, ty, the full pytest suite, a `pwsh` smoke and a **Windows
  PowerShell 5.1** smoke; the tools job installs FFmpeg 9.1, 7zip and Pandoc
  via Chocolatey and runs the tools suite and route matrix; the wheel job
  installs the wheel into a path with Persian text and spaces, runs
  batch/report, uninstall/reinstall and sdist checks.
- `windows-latest` is Windows Server 2025, not Windows 10 or Windows 11
  desktop. It satisfies a supplementary Windows Server lane only (G3/G4 stay
  BLOCKED).
- Optional tools other than FFmpeg/7z/Pandoc (LibreOffice, Calibre, ImageMagick
  HEIC/AVIF, OCRmyPDF/Tesseract) and OCR models are absent on Windows CI.
- The GitHub Actions billing block noted below is no longer present.
- The earlier text below (billing block, no CI runs) is kept as history.

## What exists for Windows in the code

| Item | Location | Status |
| --- | --- | --- |
| Default paths `APPDATA` / `LOCALAPPDATA` | `omnifile/src/omnifile/config.py` (`default_paths`) | code exists, not run on Windows |
| Child process group + `taskkill /PID <pid> /T /F` | `omnifile/src/omnifile/adapters/base.py` (`_terminate_process_tree`) | code exists, not run on Windows |
| `CREATE_NEW_PROCESS_GROUP` | `adapters/base.py` (`run_tool`) | code exists, not run on Windows |
| Reserved Windows names in archives (`CON`, `PRN`, ...) | `adapters/archive.py` | rejected by unit test on Linux |
| Newline option `native` (CRLF on win32) | `adapters/textdata.py` | unit-tested on Linux for explicit `crlf` |
| Tool resolution with `.exe`/`.com` names (`soffice.com`, `ebook-convert.exe`) | `adapters/office.py`, `adapters/calibre.py`, `adapters/base.py` | code exists, not run on Windows |
| PowerShell install/run commands | `omnifile/README.md` | written, not run in PowerShell 5.1 |
| CI workflow Linux + Windows Python 3.12 | `.github/workflows/omnifile-ci.yml` | added, never executed on GitHub |

## Status of Windows error handling (2026-12-28)

New code maps common Windows file errors to clear product errors:

| Error | Code | Exit | Code location |
| --- | --- | --- | --- |
| Locked file / access denied (`winerror` 5, 32, 33; antivirus or open viewer) | `OUTPUT_LOCKED` | 4 | `runner.py` `_translate_fs_error`; wrapped publish, aux publish, workspace create, `_error_result` |
| Path over the Windows limit (`winerror` 206) | `PATH_TOO_LONG` | 4 | same helper |

Both mappings are unit-tested on Linux with simulated `winerror` values
(`tests/test_runner.py::test_locked_output_maps_to_output_locked`,
`test_long_windows_path_maps_to_path_too_long`). They still need a real
Windows run. `ERROR_CATALOG.md` lists both codes. Child process tree stop
still uses the `taskkill /PID <pid> /T /F` branch, not yet run on Windows.

## Search result: how to get a Windows run

Checked 2026-12-28 in this container:

- No local option: Linux only, 4 CPUs, 8 GB RAM, 17 GB free, no `/dev/kvm`
  (no hardware virtualization), no Docker, no Windows ISO or VM. Emulating
  Windows 10/11 with QEMU (software CPU) needs more disk and hours of install
  time; not usable for a test gate.
- GitHub Actions: the repository is private. Three runs (push and
  workflow_dispatch) failed before any step started; GitHub reports the account
  payment / spending-limit block. Making the repository public does not bypass
  an account billing lock; the owner must fix Settings -> Billing & Licensing
  (or contact GitHub Support to review a billing lock). After that, the
  existing `Base (windows-latest, Python 3.12)` job runs without changes.
- Other free Windows CI for open source (AppVeyor free OSS plan, Cirrus CI
  free OSS with Windows VMs): they need the repository owner to sign in and
  connect the repository. No account can be created here.
- A Windows 10/11 PC can also run the steps below directly, or connect as a
  self-hosted GitHub runner (self-hosted runners are not metered and are not
  blocked by an Actions spending limit).

## Not verified

- `omnifile doctor`, install (`uv sync --frozen`) and any conversion on Windows.
- Paths with drive letters, spaces, Persian names and UNC paths (`\\server\share`).
- Process cancel/timeout on Windows: no leaked child processes check.
- Long paths (>260 chars), temp deletion on locked files, antivirus file locks.
- PowerShell 5.1 behavior and console encoding.

## Required next steps on a Windows machine

1. Install `uv`, Python 3.12 and run `cd omnifile; uv sync --frozen`.
2. Run `uv run omnifile doctor --json` and save the output.
3. Run `uv run pytest -q` (skips nothing if FFmpeg is in PATH).
4. Run one conversion per available adapter and `omnifile verify` on the result.
5. Test cancel: start a long FFmpeg job, run `omnifile jobs cancel <id>` in a
   second terminal, confirm `ffmpeg.exe` is gone in Task Manager.
6. Test a path with Persian text and spaces, and a folder deeper than 260
   characters.
7. Run the GitHub Actions workflow and attach the logs.

Until these steps pass, Windows support is a claim without evidence.
