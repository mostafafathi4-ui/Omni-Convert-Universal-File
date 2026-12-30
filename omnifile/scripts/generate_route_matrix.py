#!/usr/bin/env python3
"""Build the route matrix: capability -> declared test -> executed test result.

Usage (from the omnifile folder):
    .venv/bin/python scripts/generate_route_matrix.py \
        --junit ../artifacts/test-reports/<commit>/<platform>/<lane>/<run-id>/junit.xml \
        --out-json ../artifacts/test-reports/<commit>/<platform>/<lane>/<run-id>/route-matrix.json \
        --out-md ../docs/reports/readiness/ROUTE_MATRIX.md

The command reads the live capability registry, checks that every capability
declares an existing test, joins it with JUnit XML results and fails when a
capability with status ``supported`` has no passing test execution.
"""

from __future__ import annotations

import argparse
import json
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

from omnifile.config import Settings
from omnifile.formats import FORMAT_SPECS
from omnifile.models import CapabilityStatus
from omnifile.planner import plan_route
from omnifile.registry import CapabilityRegistry

TESTS_ROOT = Path(__file__).resolve().parents[1]


def _parse_junit(path: Path) -> list[dict[str, str]]:
    root = ET.parse(path).getroot()  # noqa: S314 - local JUnit file from this test run
    tests: list[dict[str, str]] = []
    for case in root.iter("testcase"):
        classname = case.get("classname", "")
        name = case.get("name", "")
        file_part = classname.replace(".", "/") + ".py"
        outcome = "passed"
        if case.find("failure") is not None or case.find("error") is not None:
            outcome = "failed"
        elif case.find("skipped") is not None:
            outcome = "skipped"
        tests.append(
            {
                "file": file_part,
                "name": name,
                "node": f"{file_part}::{name}",
                "outcome": outcome,
            }
        )
    return tests


def _check_test_id(test_id: str) -> tuple[bool, str]:
    file_part, _, node = test_id.partition("::")
    path = TESTS_ROOT / file_part
    if not path.is_file():
        return False, f"test file does not exist: {file_part}"
    if node:
        base = node.split("[", 1)[0]
        if f"def {base}(" not in path.read_text(encoding="utf-8"):
            return False, f"test function does not exist: {node}"
    return True, ""


def _join(test_id: str, executed: list[dict[str, str]]) -> dict[str, str]:
    file_part, _, node = test_id.partition("::")
    if node:
        base = node.split("[", 1)[0]
        matches = [
            t
            for t in executed
            if t["file"] == file_part
            and (t["name"] == node or t["name"].split("[", 1)[0] == base)
        ]
        if not matches:
            matches = [
                t
                for t in executed
                if t["file"] == file_part
                and (node in t["name"] or node.split("::")[-1] in t["name"])
            ]
    else:
        matches = [t for t in executed if t["file"] == file_part]
    if not matches:
        return {"result": "not_collected", "matched": "0"}
    outcomes = {t["outcome"] for t in matches}
    if "failed" in outcomes:
        result = "failed"
    elif "passed" in outcomes:
        result = "passed"
    else:
        result = "skipped"
    return {"result": result, "matched": str(len(matches))}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--junit", required=True, type=Path)
    parser.add_argument("--out-json", required=True, type=Path)
    parser.add_argument("--out-md", type=Path)
    args = parser.parse_args()

    executed = _parse_junit(args.junit)
    registry = CapabilityRegistry(Settings(storage={"probe_cache_ttl_seconds": 0}))
    probes = registry.probe_all()
    capabilities = registry.all_capabilities()

    rows = []
    problems = []
    for cap in capabilities:
        test_id = cap.test_id or ""
        valid, reason = _check_test_id(test_id) if test_id else (False, "no test_id")
        joined = (
            _join(test_id, executed) if valid else {"result": "no_test", "matched": "0"}
        )
        row = {
            "capability_id": cap.capability_id,
            "source_format": cap.source_format.value,
            "target_format": cap.target_format.value,
            "operation_kind": cap.operation_kind.value,
            "adapter_id": cap.adapter_id,
            "engine": cap.engine,
            "engine_version": cap.engine_version,
            "status": cap.status.value,
            "lossiness": cap.lossiness.value,
            "validation_level": cap.validation_level.value,
            "supported_options": cap.supported_options,
            "requires": cap.requires,
            "test_id": test_id,
            "test_id_valid": valid,
            "test_id_error": reason,
            "test_result": joined["result"],
            "test_matches": int(joined["matched"]),
            "last_probed_at": cap.last_probed_at,
            "last_verified_at": cap.last_verified_at,
            "evidence_origin": cap.test_evidence.origin if cap.test_evidence else None,
            "evidence_tool_version": (
                cap.test_evidence.tool_version if cap.test_evidence else None
            ),
        }
        rows.append(row)
        if not valid:
            problems.append(f"{cap.capability_id}: {reason}")
        elif cap.status == CapabilityStatus.SUPPORTED and joined["result"] != "passed":
            problems.append(
                f"{cap.capability_id}: supported capability test result is "
                f"{joined['result']}"
            )

    # Multi-step routes come from the live planner for every format pair that
    # has no direct capability. Each step must be a supported edge with a
    # valid test ID and a passing executed test.
    direct_pairs = {
        (cap.source_format, cap.target_format)
        for cap in capabilities
        if cap.status in (CapabilityStatus.SUPPORTED, CapabilityStatus.OPTIONAL)
    }
    multistep: list[dict[str, object]] = []
    for source in FORMAT_SPECS:
        for target in FORMAT_SPECS:
            if source == target or (source, target) in direct_pairs:
                continue
            plan = plan_route(registry, source, target, allow_lossy=True, max_hops=3)
            if plan is None or len(plan.steps) < 2:
                continue
            steps = []
            step_results = []
            for step in plan.steps:
                cap = registry.get(step.capability_id)
                test_id = cap.test_id if cap is not None else ""
                valid, reason = (
                    _check_test_id(test_id) if test_id else (False, "no test_id")
                )
                joined = (
                    _join(test_id, executed)
                    if valid
                    else {"result": "no_test", "matched": "0"}
                )
                steps.append(
                    {
                        "capability_id": step.capability_id,
                        "source_format": step.source_format.value,
                        "target_format": step.target_format.value,
                        "adapter_id": step.adapter_id,
                        "operation_kind": step.operation_kind.value,
                        "lossiness": step.lossiness.value,
                        "metadata_preservation": step.metadata_preservation.value,
                        "test_id": test_id,
                        "test_id_valid": valid,
                        "test_id_error": reason,
                        "test_result": joined["result"],
                    }
                )
                step_results.append(joined["result"])
                if not valid:
                    problems.append(
                        f"multistep {source.value}->{target.value}: {reason}"
                    )
                elif joined["result"] != "passed":
                    problems.append(
                        f"multistep {source.value}->{target.value}: step "
                        f"{step.capability_id} test result is {joined['result']}"
                    )
            multistep.append(
                {
                    "source_format": source.value,
                    "target_format": target.value,
                    "steps": steps,
                    "allowed": plan.allowed,
                    "lossiness": plan.lossiness.value,
                    "metadata_preservation": plan.metadata_preservation.value,
                    "estimated_seconds": plan.estimated_seconds,
                    "estimated_memory_mb": plan.estimated_memory_mb,
                    "warnings": plan.warnings,
                    "tests_passed": all(result == "passed" for result in step_results),
                }
            )

    summary = {
        "schema": "omnifile-route-matrix/1",
        "multistep_routes": len(multistep),
        "multistep_without_passing_test": sum(
            1 for route in multistep if not route["tests_passed"]
        ),
        "probe_versions": {
            adapter_id: {
                "available": probe.available,
                "version": probe.version,
            }
            for adapter_id, probe in sorted(probes.items())
        },
        "capabilities": len(rows),
        "by_status": dict(Counter(r["status"] for r in rows)),
        "by_test_result": dict(Counter(r["test_result"] for r in rows)),
        "supported_without_passing_test": sum(
            1
            for r in rows
            if r["status"] == "supported" and r["test_result"] != "passed"
        ),
        "problems": problems,
    }
    payload = {"summary": summary, "routes": rows, "multistep_routes": multistep}
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    if args.out_md is not None:
        args.out_md.parent.mkdir(parents=True, exist_ok=True)
        status_lines = "\n".join(
            f"| {key} | {value} |"
            for key, value in sorted(summary["by_status"].items())
        )
        result_lines = "\n".join(
            f"| {key} | {value} |"
            for key, value in sorted(summary["by_test_result"].items())
        )
        adapter_rows = "\n".join(
            f"| `{r['capability_id']}` | {r['adapter_id']} | {r['status']} | "
            f"`{r['test_id']}` | {r['test_result']} | {r['test_matches']} |"
            for r in rows
        )
        args.out_md.write_text(
            "# Route Matrix (H10-T05)\n\n"
            f"- Capabilities: {summary['capabilities']}\n"
            f"- Declared test IDs: {sum(r['test_id_valid'] for r in rows)} valid "
            f"/ {len(rows)} total\n"
            f"- Supported capabilities without a passing executed test: "
            f"{summary['supported_without_passing_test']}\n"
            f"- Multi-step planner routes: {len(multistep)} "
            f"({summary['multistep_without_passing_test']} without a passing test)\n"
            f"- Problems: {len(problems)}\n\n"
            "## Status counts\n\n| Status | Count |\n| --- | --- |\n"
            f"{status_lines}\n\n"
            "## Executed test result counts\n\n| Result | Count |\n| --- | --- |\n"
            f"{result_lines}\n\n"
            "Full machine-readable data: `route-matrix.json` next to the JUnit\n"
            "evidence of this run. The table below lists every capability.\n\n"
            "| Capability | Adapter | Status | Declared test | Result | Matches |\n"
            "| --- | --- | --- | --- | --- | --- |\n"
            f"{adapter_rows}\n",
            encoding="utf-8",
        )

    print(json.dumps(summary, indent=2))
    if problems:
        for line in problems[:40]:
            print(f"PROBLEM: {line}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
