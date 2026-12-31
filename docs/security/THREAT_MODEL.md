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
| Two processes claim or recover the same job (check-then-act race) | One `BEGIN IMMEDIATE` transaction in `claim_job`; a live, unknown or foreign owner is never overwritten; `recover` only marks jobs with a dead owner | `tests/test_concurrency.py::test_two_process_claim_race_has_one_winner`, `test_recover_marks_dead_owner_interrupted`, `test_foreign_host_owner_is_unknown_and_not_stolen` |
| PID reuse makes a dead owner look alive (or a live one dead) | Owner records process start token (POSIX `/proc/<pid>/stat` start time, Windows creation time); mismatch counts as dead; unreadable token counts as unknown | `tests/test_concurrency.py::test_pid_reuse_is_not_treated_as_live_owner`; `store.py::process_info` |
| Stale or invented probe cache hides a missing/changed tool | Cache stores schema version and SHA-256 fingerprint of tool paths, PATH, platform and Docling settings; mismatch/TTL expiry/corrupt entry forces a fresh probe | `tests/test_registry.py::test_probe_cache_is_invalidated_when_tool_path_changes`, `test_probe_cache_respects_ttl_and_corruption` |
| Verified capability without test evidence is advertised as supported | `_finalize` downgrades verified capabilities missing `test_id` or validation level to optional; conflicting adapters keep the supported one | `tests/test_registry.py::test_verified_capability_without_test_id_becomes_optional`, `test_conflicting_capabilities_keep_supported_adapter` |
| Partial publish leaves a mixed or corrupt output set | `_publish_batch` moves existing outputs to backup and restores/removes them if any file fails; temp names are `.omnifile-backup-*`/`.omnifile-publish-*` | `tests/test_windows_contracts.py::test_publish_batch_restores_existing_files_on_later_failure`, `test_publish_batch_removes_new_files_on_failure`, `test_auxiliary_publish_failure_rolls_back_primary_output` |
| Archive member with `..` that resolves inside destination | Any `..` component is rejected before resolving, even when the result stays inside | `tests/test_archive_adapter.py::test_member_with_dotdot_component_is_rejected_even_when_inside` |
| Plain-text or truncated magic prefix parsed as a binary container | Structural checks for BMP/MP3/bzip2/ID3; truncated header returns no format; text sniffing (BOM-aware) runs when no magic matches | `tests/test_detection.py::test_truncated_id3_header_is_not_mp3`, `test_magic_prefixes_in_plain_text_are_not_binary_formats`, `test_container_ambiguity_is_deterministic`, `test_utf16_bom_and_unicode_text_is_detected` |
| A verified capability claims a test time that no test produced | `CapabilityEvidence` schema records test_id, test_commit, test_os, python_version, tool_version and recorded_at; `last_verified_at` comes only from `recorded` evidence, not from probe time; probe time is stored separately in `last_probed_at` | `tests/test_registry.py` evidence schema tests; `omnifile/src/omnifile/registry.py::_build_evidence` |
| Disk full or read-only storage during report or manifest write loses a finished job | Report and manifest writes catch `OSError`, emit `REPORT_WRITE_FAILED`/`MANIFEST_WRITE_FAILED` warnings and keep the job status and conversion result | `tests/test_fault_injection.py::test_report_write_failure_keeps_result`, `test_batch_manifest_and_report_write_failure_keep_results` |
| Termination signal is reported as an internal error or corrupts state | SIGTERM maps to the clean interrupt path (exit code 8, `INTERRUPTED`), state is restored after the run, and resume works | `tests/test_fault_injection.py::test_sigterm_marks_interrupted_and_resume_finishes` |
| HEIC/AVIF file accepted without a real decoder | With no Pillow plugin and no ImageMagick delegate, verification either runs `identify -regard-warnings` or returns MAGIC fallback with an explicit `magic only` note; unreadable content is not claimed as reopened | `tests/test_verify.py::test_verify_heic_magic_fallback_without_codec`, `tests/test_real_tools.py::test_real_imagemagick_heic_roundtrip` |
| Process dies after output publish but before the store commit | On next start the dead owner is recovered as `interrupted`; resume reruns the item, keeps a valid output and leaves the DB integrity check clean | `tests/test_fault_injection.py::test_recovery_after_crash_between_publish_and_commit` |
| Resume runs with changed configuration or tool version | Config hash and recorded adapter versions are checked; resume is refused with `CONFIG_CHANGED` (exit 4) and no output is written | `tests/test_runner.py::test_resume_refuses_when_config_changes`, `test_resume_refuses_when_tool_version_changes`, `tests/test_fault_injection.py::test_resume_refuses_config_change_between_runs` |
| Nested batch cancel leaves queued or stale outputs | Cancel marks the running item and remaining items cancelled; resume after cancel finishes all nested items with manifest and report | `tests/test_fault_injection.py::test_nested_batch_cancel_then_resume_writes_nested_outputs_and_report` |
| Old SQLite schema cannot be opened after upgrade | Migrations v1 -> v2 -> v3 are transactional and idempotent; existing jobs survive migration and integrity check stays ok | `tests/test_store.py::test_database_migrates_from_version_1` |

## Limits of the evidence

- Process-tree termination and cancel were tested on Linux only. The Windows
  branch (`taskkill /T /F`) is not executed here; Windows Job Objects and 7z
  memory/disk quotas are not implemented.
- On the Linux host, real FFmpeg 7.0.2, 7z 25.01, Pandoc 3.1.11.1, LibreOffice
  26.2.7.3, Calibre 9.21.0, OCRmyPDF 17.16.0, Tesseract 5.5.6 and ImageMagick
  7.1.2-31 (HEIC + AVIF) are covered by `tests/test_real_tools.py` and the
  pairwise matrix. Ubuntu and Windows Server CI lanes have only FFmpeg, 7z,
  Pandoc and (Ubuntu) ImageMagick; LibreOffice, Calibre, OCRmyPDF and Tesseract
  use fake tools on those lanes. Windows Server has no ImageMagick, Calibre,
  LibreOffice or HEIF delegate evidence.
- `pip-audit` and `OSV-Scanner` 2.8.1 report one Pillow 13.0.0 advisory
  **CVE-2026-137940 / GHSA-rr9w-vmjp-9cg9** (checked again 2026-12-31). No
  fixed PyPI release exists; Pillow 13.1.0 is scheduled for 2027-01-02. The upstream fix commit was built as `13.1.0.dev0` and passed the
  PoC and 35 tests; OmniFile and Docling do not call `ImageMath`. The package
  stays pinned to 13.0.0 until the fixed release exists. Details:
  `docs/reports/PILLOW_ADVISORY.md`.
- Fuzzing: Atheris coverage-guided runs covered `detect_format`,
  `safe_member_path`, `seven_zip_listing` and option parsing (4 targets,
  20 s each, 0 crashes). This is a bounded campaign, not exhaustive testing and
  not malware analysis. Hypothesis property tests also cover arbitrary byte
  input and member names. `max_file_size`, `max_pages` and archive limits are
  the main resource guards.
- The optional 7z extraction path runs the external `7z` binary; ZIP/TAR size
  and member checks do not apply to it. 7z extraction is optional and stays
  unverified in the acceptance matrix; its timeout and process-tree kill still
  apply.

## Defaults

`network_fetch=false`, `allow_symlinks=false`, `allow_lossy=false`,
`allow_unverified_direct=true` (optional adapters still need an installed
tool), `max_hops=2`, `max_workers=1`, `keep_temp=false`.
