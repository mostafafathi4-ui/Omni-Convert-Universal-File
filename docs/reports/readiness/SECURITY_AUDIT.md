# Security Audit — 2026-12-30 (fourth pass)

Commit under test: current candidate on branch
`freebuff/41ee5608e33fffa80a00ae96` (host-only audit tools installed in
`omnifile/.venv` and `/tmp/omni-ocr-venv`, not added to `uv.lock`).

## Tools and results

| Tool | Version | Scope | Result | Raw evidence |
| --- | --- | --- | --- | --- |
| Ruff (S rules) | 0.17.2 | `omnifile/src`, `omnifile/tests`, `omnifile/scripts` | `All checks passed!` | `.venv/bin/ruff check src tests scripts` |
| Bandit | 1.9.4 | `omnifile/src` (9,590 LOC, 0 nosec) | 0 high, 5 medium, 6 low | `artifacts/test-reports/security/20261229/bandit.json` |
| pip-audit (base venv) | 2.10.1 | installed venv (106 dists: 89 locked + host audit tools) | 1 advisory: pillow 13.0.0 CVE-2026-137940 (no fix release) | `artifacts/test-reports/security/20261229/pip-audit.json` |
| pip-audit (OCR venv) | 2.10.1 | OCR lane venv (124 dists, host-only) | 1 advisory: pillow 13.0.0 CVE-2026-137940 (no fix release). Setuptools 78.1.0 advisories (PYSEC-2025-49, PYSEC-2026-3447, GHSA-xmj3-9gf7-h52w) were found and fixed by upgrading setuptools in the OCR venv; no advisory remains there. | `artifacts/test-reports/security/20261229/pip-audit-ocr.json` |
| detect-secrets | 1.5.0 | product paths (`omnifile/src`, `omnifile/tests`, `omnifile/scripts`, `omnifile/pyproject.toml`), workflow, `docs/security`, `docs/reports/readiness`, `FINAL_PRODUCTION_READINESS_REPORT.md` | 0 findings in product paths and workflow. 3 generated readiness files flagged (RELEASE_GATE.json 2, TASK_LEDGER.jsonl 1, generate_ledger.py 6): SHA/CI identifiers, not credentials. Full tracked-file scan from the previous pass had 53 flags, all upstream Docling/test data or generated hashes. | `artifacts/test-reports/security/20261229/detect-secrets.json` |
| SBOM | prior pass | 90 dists (`docs/oss/SBOM.md`, `artifacts/sbom/packages.json`) | lock unchanged this pass | `docs/oss/SBOM.md` |
| OSV-Scanner / Gitleaks / Semgrep / Trivy | not installed | — | not run this pass; pip-audit covers PyPI/OSV advisory data, detect-secrets covers secret scan, Trivy is not applicable (no container image produced) | — |

## Bandit findings and justification

| Test | Count | Location | Assessment |
| --- | --- | --- | --- |
| B608 (medium) | 4 | `store.py` `recover`, `update_job`, `update_item` | False positive. Dynamic SQL only inserts `?` placeholders (`",".join("?" for _ in stale)`) or a fixed allow-listed column set (`allowed` set in `update_job` / `update_item`). Values are bound parameters. Inline `# noqa: S608` comments already state this. |
| B314 / B405 (medium/low) | 1 / 1 | `verify.py` `ET.fromstring` | Stdlib `ElementTree` does not resolve external entities or load external DTDs. `tests/test_security.py::test_xml_external_entity_is_not_expanded` passes with a file entity and confirms the secret is not exposed. XML verification accepts the file only for structural reopen; no network access. |
| B404 / B603 (low) | 1 / 2 | `adapters/base.py` subprocess import and calls | Expected: `run_tool` is the single controlled subprocess boundary with `shell=False`, argv list, timeout, cancel, bounded output and process-tree termination. Reviewed in H13-T02. |
| B110 (low) | 2 | `pandoc.py`, `registry.py` | Intentional cleanup/fallback: best-effort temp cleanup and ignoring a corrupt probe cache entry; both are covered by tests. |

No high or critical static-analysis finding is open.

## Dependency advisory

`pillow 13.0.0` has **CVE-2026-137940** (GHSA-rr9w-vmjp-9cg9). No fixed
release exists on PyPI on 2026-12-29/30; 13.1.0 is scheduled for 2027-01-02.
OmniFile and Docling do not call `ImageMath` (the affected API). The lock and
Docling pin stay unchanged. Fix plan: upgrade to the first fixed Pillow release
through a normal lock update and rerun pip-audit and image tests. Details:
`docs/reports/PILLOW_ADVISORY.md`.

## Security-relevant tests added or re-run in this pass

- Error catalog conformance: all `ERROR_CATALOG` classes, exit codes and
  retryable flags match code; subprocess CLI exit codes 0/2/3/4/5/6/7/8
  verified; JSON errors contain no traceback or secret sentinel
  (`tests/test_error_catalog.py`). Fixed two real defects:
  `InterruptedError.retryable` is now `True` and `ProtectedFileError.exit_code`
  is now 3 (same class as `PermissionError`).
- CLI/API contract equivalence: CLI subprocess output bytes, summaries,
  manifests and reports match `JobManager.run_file`/`run_batch`
  (`tests/test_contracts.py`).
- Fault injection: report write ENOSPC, batch manifest and report ENOSPC, DB
  lock wait, corrupt DB clean error and CLI `INTERNAL_ERROR` exit 4, SIGTERM
  clean interrupt (exit 8) and resume, batch resume after input changed or
  deleted (`tests/test_fault_injection.py`).
- Detection: text sniffing now runs when no magic matches (before this pass
  the text branch was unreachable and `note` stayed empty); container ambiguity,
  polyglot determinism and UTF-16 BOM/Unicode tests added
  (`tests/test_detection.py`).
- Registry evidence: `CapabilityEvidence` schema; `last_verified_at` only from
  recorded test evidence, never probe time (`tests/test_registry.py`).
- Verify: HEIC/AVIF without Pillow plugin uses ImageMagick `identify
  -regard-warnings` or returns MAGIC fallback with an explicit `magic only`
  note (`tests/test_verify.py`).
- Prior security suite (`tests/test_security.py`: shell characters in names,
  XXE, encrypted ZIP, bounds, temp leaks) re-runs in the full suite with all
  host tools.

## Secret scan notes

Filtered to OmniFile-owned paths (`omnifile/**`, `.github/workflows/omnifile-ci.yml`,
`FINAL_PRODUCTION_READINESS_REPORT.md`), there are **zero** findings. The only
findings in this pass are inside generated readiness evidence
(`docs/reports/readiness/TASK_LEDGER.jsonl`, `RELEASE_GATE.json`,
`generate_ledger.py` constants) — SHA/CI identifiers, not credentials. Root
`docling/` and root `tests/` are upstream and are left untouched per
`AGENTS.md`.

## Verdict for H13-T03

Static analysis: zero high/critical. Secret scan of product paths: clean.
Open advisory: Pillow CVE-2026-137940 has no fixed release, so H13-T03 stays
**IN_PROGRESS** with a documented fix plan. No unresolved high/critical static
finding exists.
