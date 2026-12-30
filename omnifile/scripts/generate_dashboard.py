#!/usr/bin/env python3
"""Build the readiness dashboard from raw evidence files (H18-T04).

Usage (from the omnifile folder):
    .venv/bin/python scripts/generate_dashboard.py \
        --evidence ../artifacts \
        --out-md ../docs/reports/readiness/DASHBOARD.md

The dashboard lists every JUnit file, coverage report, doctor probe, and
special lane artifact found under the evidence folder with platform, tool
versions, dates, results and commands. It only summarizes files that exist;
nothing is invented when evidence is missing.
"""

from __future__ import annotations

import argparse
import json
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path


def _junit(path: Path) -> dict[str, object]:
    root = ET.parse(path).getroot()  # noqa: S314 - local evidence XML
    suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
    tests = failures = errors = skipped = 0
    seconds = 0.0
    for suite in suites:
        tests += int(suite.get("tests", 0) or 0)
        failures += int(suite.get("failures", 0) or 0)
        errors += int(suite.get("errors", 0) or 0)
        skipped += int(suite.get("skipped", 0) or 0)
        seconds += float(suite.get("time", 0) or 0)
    return {
        "tests": tests,
        "passed": max(0, tests - failures - errors - skipped),
        "failures": failures,
        "errors": errors,
        "skipped": skipped,
        "seconds": round(seconds, 2),
    }


def _coverage(path: Path) -> dict[str, object] | None:
    try:
        totals = json.loads(path.read_text(encoding="utf-8")).get("totals") or {}
    except (OSError, json.JSONDecodeError):
        return None
    statements = totals.get("num_statements") or 0
    branches = totals.get("num_branches") or 0
    lines = totals.get("covered_lines", 0)
    covered_branches = totals.get("covered_branches", 0)
    return {
        "line": round(100.0 * lines / statements, 2) if statements else 0.0,
        "lines": f"{lines}/{statements}",
        "branch": round(100.0 * covered_branches / branches, 2) if branches else 0.0,
        "branches": f"{covered_branches}/{branches}",
    }


def _platform(
    row: list[str], coverage: dict[str, object] | None, junit: dict[str, object]
):
    row.append(str(junit["tests"]))
    row.append(str(junit["passed"]))
    row.append(str(junit["failures"]))
    row.append(str(junit["errors"]))
    row.append(str(junit["skipped"]))
    row.append(str(junit["seconds"]))
    if coverage:
        row.append(f"{coverage['line']}% ({coverage['lines']})")
        row.append(f"{coverage['branch']}% ({coverage['branches']})")
    else:
        row.append("-")
        row.append("-")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence", type=Path, default=Path("../artifacts"))
    parser.add_argument(
        "--out-md",
        type=Path,
        default=Path("../docs/reports/readiness/DASHBOARD.md"),
    )
    args = parser.parse_args()

    evidence = args.evidence.resolve()
    junit_files = sorted(evidence.rglob("*junit*.xml")) + sorted(
        p
        for p in evidence.rglob("junit.xml")
        if p not in set(evidence.rglob("*junit*.xml"))
    )
    junit_files = sorted(set(junit_files))
    coverage_files = sorted(evidence.rglob("coverage.json"))
    doctor_files = sorted(evidence.rglob("doctor.json"))

    lines: list[str] = [
        "# Readiness Dashboard (H18-T04)",
        "",
        f"- Generated: {datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')} (UTC)",
        f"- Evidence root: `{evidence}`",
        "- Every row below is read from an existing evidence file. Missing data is",
        "  shown as `-` and is not filled with estimates.",
        "",
        "## Test executions (JUnit)",
        "",
        "| Evidence file | Tests | Passed | Failed | Errors | Skipped | Seconds | Line coverage | Branch coverage |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for path in junit_files:
        try:
            result = _junit(path)
        except (ET.ParseError, OSError):
            continue
        coverage = None
        candidate = path.parent / "coverage.json"
        if candidate.is_file():
            coverage = _coverage(candidate)
        row = [f"`{path.relative_to(evidence)}`"]
        _platform(row, coverage, result)
        lines.append("| " + " | ".join(row) + " |")

    lines += [
        "",
        "## Coverage reports",
        "",
        "Coverage targets in the plan are line >= 95% and branch >= 90%. These",
        "targets are NOT met; each number below is the measured value.",
        "",
        "| Coverage file | Line % | Lines | Branch % | Branches |",
        "| --- | --- | --- | --- | --- |",
    ]
    for path in coverage_files:
        coverage = _coverage(path)
        if coverage is None:
            continue
        lines.append(
            f"| `{path.relative_to(evidence)}` | {coverage['line']}% | {coverage['lines']} | "
            f"{coverage['branch']}% | {coverage['branches']} |"
        )

    lines += [
        "",
        "## Tool versions (doctor --json)",
        "",
    ]
    for path in doctor_files:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        lines += [
            f"### `{path.relative_to(evidence)}`",
            "",
            f"- Platform: {payload.get('platform', '-')}",
            f"- Python: {payload.get('python', '-')}; OmniFile: {payload.get('omnifile_version', '-')}; Docling: {payload.get('docling_version', '-')}",
            f"- Capability counts: {json.dumps(payload.get('capability_counts', {}), sort_keys=True)}",
            "",
            "| Adapter | Available | Version | Path |",
            "| --- | --- | --- | --- |",
        ]
        for adapter in payload.get("adapters", []):
            version = (adapter.get("version") or "-").replace("|", "/")[:80]
            tool_path = (adapter.get("path") or "-").replace("|", "/")[:100]
            lines.append(
                f"| {adapter.get('adapter_id')} | {adapter.get('available')} | "
                f"{version} | {tool_path} |"
            )
        lines.append("")

    lines += ["## Special lanes", ""]
    # Pairwise matrix
    for path in sorted(evidence.rglob("pairwise.json")):
        try:
            summary = json.loads(path.read_text(encoding="utf-8"))["summary"]
        except (OSError, json.JSONDecodeError, KeyError):
            continue
        lines += [
            f"### Pairwise matrix (`{path.relative_to(evidence)}`)",
            "",
            f"- Rows: {summary.get('rows')}; status counts: {json.dumps(summary.get('by_status', {}), sort_keys=True)}",
            f"- Pair coverage: {json.dumps(summary.get('pair_coverage', {}), sort_keys=True)}",
            f"- Corpus hash: `{summary.get('corpus_version')}`; problems: {len(summary.get('problems', []))}",
            "",
        ]
    # Recovery drill
    for path in sorted(evidence.rglob("recovery*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        lines += [
            f"### Recovery drill (`{path.relative_to(evidence)}`)",
            "",
            f"- Status: {payload.get('status')}; platform: {payload.get('platform')}; wheel bytes: {payload.get('wheel_bytes')}",
            f"- Module path: `{payload.get('module_path', '-')}`",
            f"- Problems: {payload.get('problems', [])}",
            "",
            "| Step | Data |",
            "| --- | --- |",
        ]
        for step in payload.get("steps", []):
            lines.append(
                f"| {step.get('step')} | {json.dumps(step, sort_keys=True)[:300]} |"
            )
        lines.append("")
    # OCR corpus
    for path in sorted(evidence.rglob("corpus-run/results.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        lines += [
            f"### OCR synthetic corpus (`{path.relative_to(evidence)}`)",
            "",
            "| Language | Engine | CER | WER |",
            "| --- | --- | --- | --- |",
        ]
        rows = payload if isinstance(payload, list) else payload.get("results", [])
        for row in rows:
            if isinstance(row, dict):
                lines.append(
                    f"| {row.get('language', '-')} | {row.get('engine', '-')} | "
                    f"{row.get('cer', '-')} | {row.get('wer', '-')} |"
                )
        lines.append("")
    # Mutation
    for path in sorted(evidence.rglob("mutation*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        lines += [
            f"### Mutation check (`{path.relative_to(evidence)}`)",
            "",
            f"- Summary: {json.dumps(payload.get('summary', {}), sort_keys=True)[:400]}",
            "",
        ]

    args.out_md.parent.mkdir(parents=True, exist_ok=True)
    args.out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "junit_files": len(junit_files),
                "coverage_files": len(coverage_files),
                "doctor_files": len(doctor_files),
                "out": str(args.out_md),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
