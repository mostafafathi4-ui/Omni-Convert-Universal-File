# Windows Compatibility Report (PHASE-15) — BLOCKED

Status: **not tested on Windows**. All evidence in this repository comes from a
Linux container (Python 3.12.3). No Windows 10/11 machine, no PowerShell 5.1
and no UNC/network path were available.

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
