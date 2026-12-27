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
