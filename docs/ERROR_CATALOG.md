# Error Catalog

Each error has `code`, `message`, `retryable` and optional `details`.
`ConversionResult.errors[]` carries the same structure. CLI exits with the
code from the table.

| Code | Class | Exit | Retryable | Meaning / user action |
| --- | --- | --- | --- | --- |
| `USAGE_ERROR` | `UsageError` | 2 | no | Bad argument, unknown format id, job not found, bad option syntax. Check `--help` and `omnifile formats list`. |
| `CONFIG_ERROR` | `ConfigError` | 2 | no | Config file missing/invalid or bad env override. Run `omnifile doctor --json`. |
| `UNSUPPORTED_FORMAT` | `UnsupportedFormatError` | 3 | no | Content format is unknown or blocked (encrypted archive). Check `omnifile inspect FILE`. |
| `UNSUPPORTED_ROUTE` | `UnsupportedRouteError` | 3 | no | No usable route, or the route is lossy/unknown and needs `--allow-lossy`. Run `omnifile capabilities --source X --target Y`. |
| `TOOL_MISSING` | `ToolMissingError` | 3 | no | Required external tool is missing. Install it or choose another route. `omnifile doctor`. |
| `CONVERSION_FAILED` | `ConversionFailedError` | 4 | no | Engine could not convert (malformed input, adapter failure, page limit). Output is not written. |
| `INVALID_INPUT` | `InvalidInputError` | 4 | no | File missing, empty, not a regular file, not decodable with the given encoding. |
| `TOOL_FAILED` | `ToolFailedError` | 4 | yes | External tool exited non-zero. Details include return code and stderr tail. |
| `TIMEOUT` | `ToolTimeoutError` | 4 | yes | Tool exceeded `resources.timeout_seconds` or page limit; process tree was stopped. |
| `CANCELLED` | `CancelledError` | 7 | no | Job cancel was requested. Resume creates a fresh run for remaining items. |
| `INTERRUPTED` | `InterruptedError` | 8 | yes | Process was interrupted (Ctrl+C or crash detected by the recovery scan). Use `omnifile jobs resume ID`. |
| `VALIDATION_FAILED` | `ValidationFailedError` | 5 | no | Output failed adapter validation or content does not match the target. No output is kept. |
| `OUTPUT_EXISTS` | `OutputExistsError` | 6 | no | Output file exists and policy is `error`. Use `--overwrite-policy overwrite` or `rename`. |
| `OUTPUT_LOCKED` | `OutputLockedError` | 4 | no | Windows file lock or access denial (antivirus, open viewer): close the file and retry, or run `omnifile jobs resume ID`. |
| `OUTPUT_ACCESS_DENIED` | `OutputAccessDeniedError` | 4 | no | Permission denied or read-only location on any OS: choose a writable output folder. |
| `PATH_TOO_LONG` | `PathTooLongError` | 4 | no | Windows winerror 206 or POSIX `ENAMETOOLONG`: use a shorter output folder or file name. |
| `DISK_FULL` | `DiskFullError` | 4 | no | The output disk has no free space: free space and retry, or run `omnifile jobs resume ID`. |
| `SECURITY_VIOLATION` | `SecurityError` | 6 | no | Path equals input, leaves allowed roots, exceeds size/archive limits, or uses a forbidden archive member. |
| `INPUT_CHANGED` | `InputChangedError` | 4 | no | Input SHA-256 differs from the stored job. Start a new job. |
| `CONFIG_CHANGED` | `ConfigChangedError` | 4 | no | Settings/options hash or a tool version differs from the stored job. Start a new job. |
| `PROTECTED_FILE` | `ProtectedFileError` | 3 | no | PDF is encrypted or password protected. Protection is not bypassed; remove the password with an authorized tool first. |
| `INTERNAL_ERROR` | any other exception | 4 | no | Unexpected error captured in the result, report or clean CLI error output. |

## Warnings (`result.warnings[]`)

| Code | Meaning |
| --- | --- |
| `FORMAT_MISMATCH` | Extension and content disagree; content wins. |
| `MULTIFRAME_FLATTENED` | Multi-frame image keeps only the first frame in the target. |
| `MULTI_CUE_LOSS` | Subtitle conversion dropped cue content. |
| `NESTED_VALUES_STRINGIFIED` | JSON nested values were written as JSON text in CSV/TSV. |
| `PARTIAL_SUCCESS` | Docling reported partial success; the output exists and some items failed. |
| `DOCLING_ERROR_ITEM` | One Docling item (for example one page) failed; see details. |
| `PDF_NO_TEXT_LAYER` | PDF looks scanned (no usable text layer); an OCR route is needed. |
| `PDF_BAD_OCR` | PDF text layer looks like poor OCR; consider a fresh OCR route. |
| `ASSET_LINK_MISSING` | A local image link in Markdown/HTML points to a missing asset; validation fails. |
| `OFFICE_MACROS_PRESENT` | Input has VBA/StarBasic macros; macros are not run or converted. |
| `OFFICE_EXTERNAL_LINKS` | Input has external links; linked content is not fetched. |
| `OFFICE_FORMULAS_PRESENT` | Spreadsheet formulas are exported as displayed values only. |
| `OFFICE_FONTS_UNKNOWN` | LibreOffice resolves fonts locally; missing fonts can change layout. |
| `FORMATTING_LOSS_RISK` | Pandoc conversion can drop layout/styling without an equivalent. |
| `EBOOK_LAYOUT_RISK` | PDF to ebook conversion is high risk; reflow can lose layout. |
| Archive warnings | Duplicate member names, skipped links/special files, member count/size limits. |

Route-level warnings from the planner state when an optional (unverified)
direct adapter or lossy step was used.
