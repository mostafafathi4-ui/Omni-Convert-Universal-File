# Security Audit — 2026-12-29 (third pass)

Commit under test: `30bf1e81` (with host-only audit tools installed in
`omnifile/.venv`, not added to `uv.lock`).

## Tools and results

| Tool | Version | Scope | Result | Raw evidence |
| --- | --- | --- | --- | --- |
| Ruff (S rules) | 0.17.2 | `omnifile/src`, `omnifile/tests`, `omnifile/scripts` | `All checks passed!` | `artifacts/test-reports/security/20261229/` run log; `.venv/bin/ruff check src tests scripts` |
| Bandit | 1.9.4 | `omnifile/src` (9,422 LOC) | 0 high, 5 medium, 6 low, 0 nosec | `artifacts/test-reports/security/20261229/bandit.json` |
| pip-audit | 2.10.1 | installed venv (93 dists: 89 locked + host audit tools) | 1 advisory: pillow 13.0.0 CVE-2026-137940 (no fix release) | `artifacts/test-reports/security/20261229/pip-audit.json` |
| detect-secrets | 1.5.0 | all tracked files (`git ls-files`) | `omnifile/src`, `omnifile/tests`, `omnifile/scripts`, workflow: 0 findings; 53 other files flagged, all reviewed false positives (upstream Docling/tests/docs data and generated ledger hashes) | `artifacts/test-reports/security/20261229/detect-secrets.json` |
| SBOM | prior pass | 90 dists (`docs/oss/SBOM.md`, `artifacts/sbom/packages.json`) | refreshed in prior commit; lock unchanged this pass | `docs/oss/SBOM.md` |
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
release exists on PyPI on 2026-12-29; 13.1.0 is scheduled for 2027-01-02.
OmniFile and Docling do not call `ImageMath` (the affected API). The lock and
Docling pin stay unchanged. Fix plan: upgrade to the first fixed Pillow release
through a normal lock update and rerun pip-audit and image tests. Details:
`docs/reports/PILLOW_ADVISORY.md`.

## Secret scan notes

The full-repo scan flags 53 files. Filtered to OmniFile-owned paths
(`omnifile/**`, `.github/workflows/omnifile-ci.yml`, `FINAL_PRODUCTION_READINESS_REPORT.md`),
there are **zero** findings. The only findings in this pass's files are
base64-like strings inside generated readiness evidence
(`docs/reports/readiness/TASK_LEDGER.jsonl`, `RELEASE_GATE.json`,
`generate_ledger.py` constants) — they are SHA/CI identifiers, not credentials.
Root `docling/` and root `tests/` are upstream and are left untouched per
`AGENTS.md`.

## Security tests added in this pass

- Two-process claim race, dead-owner recovery, PID reuse, foreign-host owner,
  missing PID (`tests/test_concurrency.py`).
- Probe cache invalidated when configured tool path / PATH / platform /
  Docling settings change; TTL expiry; corrupt cache repair; conflicting
  adapter selection (`tests/test_registry.py`).
- Traversal member with `..` rejected even when it resolves inside the
  destination (`tests/test_archive_adapter.py`).
- Truncated ID3 header is not MP3 (`tests/test_detection.py`).

## Verdict for H13-T03

Static analysis: zero high/critical. Secret scan of product paths: clean.
Open advisory: Pillow CVE-2026-137940 has no fixed release, so H13-T03 stays
**IN_PROGRESS** with a documented fix plan. No unresolved high/critical static
finding exists.
