# Readiness RESUME

- Updated: 2027-01-01T20:48:05Z (UTC)
- HEAD: `98d29777` on branch `freebuff/41ee5608e33fffa80a00ae96` (pushed to `main`)
- Working tree:
```
## freebuff/41ee5608e33fffa80a00ae96
 M MASTER_PRODUCTION_READINESS_PLAN.md
 M docs/reports/readiness/H00.md
 M docs/reports/readiness/H01.md
 M docs/reports/readiness/H02.md
 M docs/reports/readiness/H03.md
 M docs/reports/readiness/H04.md
 M docs/reports/readiness/H05.md
 M docs/reports/readiness/H06.md
 M docs/reports/readiness/H07.md
 M docs/reports/readiness/H08.md
 M docs/reports/readiness/H09.md
 M docs/reports/readiness/H10.md
 M docs/reports/readiness/H11.md
 M docs/reports/readiness/H12.md
 M docs/reports/readiness/H13.md
 M docs/reports/readiness/H14.md
 M docs/reports/readiness/H15.md
 M docs/reports/readiness/H16.md
 M docs/reports/readiness/H17.md
 M docs/reports/readiness/H18.md
 M docs/reports/readiness/H19.md
 M docs/reports/readiness/RESUME.md
 M docs/reports/readiness/TASK_LEDGER.jsonl
 M docs/reports/readiness/generate_ledger.py
```
- Phase in progress: H19 final reporting; H03/H07/H19 are blocked by missing Windows 10/11 desktop evidence.
- Completed task IDs: 88 / 95
- Open task IDs: H03-T01, H03-T02, H03-T05, H04-T05, H07-T05, H17-T04, H19-T01

## Exact resume commands

```bash
cd omnifile
uv sync --frozen
.venv/bin/python scripts/run_lanes.py --lane linux-base --lane simulated-windows
.venv/bin/python scripts/run_lanes.py --all --dry-run
cd ..
python docs/reports/readiness/generate_ledger.py
```

## Evidence locations

- Linux full suite (latest base14): `artifacts/test-reports/local-tools/20270101-base14/junit.xml; artifacts/test-reports/local-tools/20270101-base14/coverage.json`
- Linux full suite (earlier base): `artifacts/test-reports/ffbbb817/linux-x86_64/linux-base/20261229T083301Z/`
- SIMULATED_WINDOWS contracts: `artifacts/test-reports/ffbbb817/linux-x86_64/simulated-windows/20261229T083301Z/`
- Host probes / doctor / capabilities / pip-audit: `artifacts/test-reports/f2ccffe9/linux-x86_64/host/`
- Tools doctor / host tools: `artifacts/test-reports/local-tools/20261229T082731Z/doctor.json`
- Fuzz evidence: `artifacts/test-reports/fuzz/20261229T081610Z/`
- Soak evidence: `artifacts/test-reports/soak/20261229T082537Z/soak.json`
- Benchmark/profile: `artifacts/bench/after-2026-12-29b.json; artifacts/bench/profile.txt`
- OCR lane and quality corpus: `artifacts/test-reports/ocr/20261229/; docs/reports/readiness/OCR_LANE.md`
- Offline wheelhouse: `artifacts/test-reports/packaging/offline-wheelhouse-20261229/; docs/reports/readiness/PACKAGING.md`
- CI runs: https://github.com/mostafafathi4-ui/Omni-Convert-Universal-File/actions/runs/52418828953 (faf04012); https://github.com/mostafafathi4-ui/Omni-Convert-Universal-File/actions/runs/52420715774 (f2ccffe9); https://github.com/mostafafathi4-ui/Omni-Convert-Universal-File/actions/runs/52483981495 (7f557f1f, all 5 jobs success); https://github.com/mostafafathi4-ui/Omni-Convert-Universal-File/actions/runs/52616033069 (30bf1e81, all 6 jobs success); https://github.com/mostafafathi4-ui/Omni-Convert-Universal-File/actions/runs/52630202220 (edf0c74e, all 6 jobs success); https://github.com/mostafafathi4-ui/Omni-Convert-Universal-File/actions/runs/52656738855 (8a908bcd); https://github.com/mostafafathi4-ui/Omni-Convert-Universal-File/actions/runs/52907977078 (a8f15313, all 7 jobs success); https://github.com/mostafafathi4-ui/Omni-Convert-Universal-File/actions/runs/53057568750 (a4c9cd4e, all 7 jobs success); https://github.com/mostafafathi4-ui/Omni-Convert-Universal-File/actions/runs/53194042691 (98d29777, all 8 jobs success)

## Open blockers

1. Native Windows 10/11 desktop (G3/G4): no KVM/QEMU/ISO, Wine hangs under gVisor, no Windows PC. windows-latest is Windows Server and is not a substitute.
2. Pillow CVE-2026-137940 has no fixed release (13.1.0 scheduled 2027-01-02).
3. Coverage target (H14-T04): the Linux local base lane meets 95.32% line / 90.12% branch (base14). Ubuntu CI 92.08% / 84.99%, Windows Server CI 91.68% / 84.31% and Windows 11 ARM64 (no coverage) stay below 95%/90% because optional tools/coverage are absent there; recorded as a release limitation. Three Windows-only pragmas were added; no mock or test was weakened.
4. Windows tools lane now verifies LibreOffice 26.8.3.1, Calibre 9.22.0, OCRmyPDF 17.16.1+Tesseract, ImageMagick 7.1.2-25, Pandoc 3.15, FFmpeg 9.1 and 7z on Windows Server 2025. pillow-heif and Docling OCR models remain Linux-only; Windows offline wheelhouse not tested; OCR corpus is synthetic; Linux distro matrix (Debian/Fedora/RHEL) was not run.
5. Human visual review of the real photo (P07-T04-S02) is still outstanding.
