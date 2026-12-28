# Threat Model (OmniFile Engine)

Input files are untrusted. External tools are untrusted code paths. The product
must not run a shell, must not overwrite the input, must not fetch the network
by default, and must stop runaway tools.

## Assets and trust boundaries

| Asset | Boundary |
| --- | --- |
| Input files on disk | Read-only; never executed; hash recorded |
| Output files and folders | Written only in a private workspace, then moved; path checks |
| Child processes (ffmpeg, soffice, pandoc, calibre, ocrmypdf, 7z) | Argument lists, no shell, timeout, cancel, process group kill |
| Job database and reports | Local files under configurable storage paths |
| Network | Off by default; Docling remote services disabled |
| User config | Local file plus `OMNIFILE__*` environment overrides |

## Threats and controls

| Threat | Control | Evidence |
| --- | --- | --- |
| Shell injection through file names | `run_tool` uses `shell=False` and argv lists; no command strings | `tests/test_security.py::test_unicode_spaces_and_shell_characters_in_filenames`; `run_tool` in `adapters/base.py` |
| Output overwrites input | `_resolve_output` compares resolved paths | `tests/test_runner.py::test_input_equals_output_is_refused` |
| Output outside allowed folders | `allowed_roots` check for input, output and batch dirs | `test_allowed_roots_block_outside_paths` |
| Archive path traversal / absolute path / Windows reserved names | Member name check before write | `tests/test_archive_adapter.py` |
| Archive bomb (size, count, ratio) | Per-file, total and ratio limits from `security` settings | archive adapter tests |
| XML external entity | XML parsed without entity expansion (test with file entity) | `test_xml_external_entity_is_not_expanded` |
| Runaway tool | Wall-clock timeout + process group terminate (`SIGTERM` then `SIGKILL`; `taskkill /T /F` on Windows code path) | `test_run_tool_timeout_stops_process_tree` (Linux) |
| Cancel while tool runs | Cancel token checked in `run_tool` loop and between route steps | `test_run_tool_cancel_token`, `test_cancel_token_is_wired_to_store` |
| Huge stdout/stderr pipe deadlock | Reader threads with bounded buffers (`max_output`) | `test_run_tool_output_is_bounded` |
| Unexpected local file read from HTML/remote fetch | Remote services disabled in Docling options; no URL fetching code path in product | `test_defaults_disable_network_and_unknown_parsers` |
| Input execution | No code path executes an input file; adapters parse or pass to tools | code review; archive/document tests |
| Temp file leaks | Workspace in storage temp area, removed in `finally` unless `keep_temp` | `test_single_job_persists_report_and_store` checks leftover temp files |
| Encrypted/DRM content | Rejected as unsupported; no bypass | `test_encrypted_zip_is_unsupported`; archive/detection |
| Log leaks | Structured logs record job ids, formats, paths, durations; document text is not logged | `logging.py`, tests review |
| Changed input reused for resume | Input SHA-256 compared on resume | `test_single_resume_refuses_changed_input`, `test_batch_resume_reports_changed_input` |
| Second process interrupts or resumes a live job | Jobs store owner PID and host; recovery skips live owners; resume refuses a live running job | `test_resume_refuses_live_owner_and_recovers_after_exit`, `test_simulation_resume_of_live_job_is_refused` |
| Plain text mistaken for a binary format (short magic prefixes) | BMP, MP3/ID3 and bzip2 headers need full structural checks, not only a short prefix | `test_magic_prefixes_in_plain_text_are_not_binary_formats`, `test_valid_bmp_id3_and_bzip2_headers_are_detected` |
| Adapter option text parsed with Python truthiness (`"false"` is True) | Shared option parsers accept text booleans and validated numbers; bad values fail clearly | option helper tests; image/media option tests |
| External tool treats a relative input path as an option | Input paths are resolved to absolute paths before tool arguments | office, pandoc, calibre, 7z, ImageMagick adapters |

## Limits of the evidence

- Process-tree termination and cancel were tested on Linux only. The Windows
  branch (`taskkill /T /F`) is not executed here.
- External-tool adapters (LibreOffice, Pandoc, Calibre, OCRmyPDF, 7z) were
  tested with fake scripts, not with real binaries.
- `pip-audit` reports Pillow 13.0.0 advisory **CVE-2026-137940**. No fixed
  PyPI release exists on 2026-12-28; Pillow 13.1.0 is scheduled for
  2027-01-02. The upstream fix commit was built as `13.1.0.dev0` and passed the
  PoC and 35 tests; OmniFile and Docling do not call `ImageMath`. The package
  stays pinned to 13.0.0 until the fixed release exists. Details:
  `docs/reports/PILLOW_ADVISORY.md`.
- Fuzzing is limited to Hypothesis property tests: arbitrary byte input for
  `detect_format` (no crash) and arbitrary member names for
  `safe_member_path` (never outside the destination). There is no coverage-
  guided fuzzing or malware analysis. `max_file_size`, `max_pages` and archive
  limits are the main resource guards.
- The optional 7z extraction path runs the external `7z` binary; ZIP/TAR size
  and member checks do not apply to it. 7z extraction is optional and stays
  unverified in the acceptance matrix; its timeout and process-tree kill still
  apply.

## Defaults

`network_fetch=false`, `allow_symlinks=false`, `allow_lossy=false`,
`allow_unverified_direct=true` (optional adapters still need an installed
tool), `max_hops=2`, `max_workers=1`, `keep_temp=false`.
