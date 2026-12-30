#!/usr/bin/env python3
"""Pairwise conversion matrix with per-pair results and N/A reasons (H11-T01).

Usage (from the omnifile folder):
    .venv/bin/python scripts/pairwise_matrix.py \
        --work-dir ../artifacts/test-reports/local-tools/pairwise \
        --out-json ../artifacts/test-reports/local-tools/pairwise/pairwise.json \
        --out-md ../docs/reports/readiness/PAIRWISE_MATRIX.md

Factors:
- route: 14 representative direct and multi-step routes from the live registry
- variant: normal, empty, truncated, misextension, missing input
- policy: default, overwrite-error, overwrite-overwrite, overwrite-rename,
  no-allow-lossy

A greedy covering array covers every pair of factor values at least once.
Each row runs a real JobManager conversion with a synthetic input and checks
state invariants: inputs are never changed, failed rows leave no output, and
successful outputs pass verify_file.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.helpers import (  # noqa: E402
    make_csv,
    make_docx,
    make_epub,
    make_json_array,
    make_md,
    make_pdf,
    make_png,
    make_srt,
    make_wav,
    make_xlsx,
    request,
)

from omnifile.config import Settings  # noqa: E402
from omnifile.models import FormatId, JobStatus, OverwritePolicy  # noqa: E402
from omnifile.planner import plan_route  # noqa: E402
from omnifile.registry import CapabilityRegistry  # noqa: E402
from omnifile.runner import JobManager  # noqa: E402
from omnifile.verify import verify_file  # noqa: E402

ROUTES: list[tuple[str, FormatId, FormatId, bool]] = [
    # name, source, target, lossy opt-in needed
    ("png_to_bmp", FormatId.PNG, FormatId.BMP, False),
    ("png_to_jpg", FormatId.PNG, FormatId.JPG, True),
    ("wav_to_mp3", FormatId.WAV, FormatId.MP3, True),
    ("srt_to_vtt", FormatId.SRT, FormatId.VTT, False),
    ("srt_to_md", FormatId.SRT, FormatId.MD, False),
    ("csv_to_json", FormatId.CSV, FormatId.JSON, False),
    ("json_to_csv", FormatId.JSON, FormatId.CSV, False),
    ("md_to_html", FormatId.MD, FormatId.HTML, False),
    ("docx_to_md", FormatId.DOCX, FormatId.MD, False),
    ("xlsx_to_md", FormatId.XLSX, FormatId.MD, False),
    ("pdf_to_md", FormatId.PDF, FormatId.MD, False),
    ("docx_to_pdf", FormatId.DOCX, FormatId.PDF, True),
    ("epub_to_azw3", FormatId.EPUB, FormatId.AZW3, False),
    ("png_to_heic", FormatId.PNG, FormatId.HEIC, True),
]
VARIANTS = ["normal", "empty", "truncated", "misextension", "missing"]
POLICIES = [
    "default",
    "overwrite_error",
    "overwrite_overwrite",
    "overwrite_rename",
    "no_allow_lossy",
]
EXISTING_SENTINEL = b"OLD-CONTENT-SENTINEL"


def covering_array(
    factors: dict[str, list[str]],
) -> list[dict[str, str]]:
    """Greedy pairwise covering array (deterministic order)."""
    from itertools import product

    names = list(factors)
    all_rows = [
        dict(zip(names, values, strict=True))
        for values in product(*(factors[name] for name in names))
    ]

    def pairs_of(row: dict[str, str]) -> set[tuple[str, str, str, str]]:
        return {
            (names[i], row[names[i]], names[j], row[names[j]])
            for i in range(len(names))
            for j in range(i + 1, len(names))
        }

    row_pairs = [pairs_of(row) for row in all_rows]
    uncovered: set[tuple[str, str, str, str]] = set().union(*row_pairs)
    chosen: list[dict[str, str]] = []
    used: set[int] = set()
    while uncovered:
        best_index = -1
        best_hits: set[tuple[str, str, str, str]] = set()
        for index, pairs in enumerate(row_pairs):
            if index in used:
                continue
            hits = pairs & uncovered
            if len(hits) > len(best_hits):
                best_index, best_hits = index, hits
        if best_index < 0 or not best_hits:
            raise RuntimeError("covering array search stalled")
        used.add(best_index)
        uncovered -= best_hits
        chosen.append(all_rows[best_index])
    return chosen


def build_corpus(directory: Path) -> dict[str, Path]:
    directory.mkdir(parents=True, exist_ok=True)
    return {
        "png": make_png(directory / "image.png"),
        "wav": make_wav(directory / "tone.wav"),
        "srt": make_srt(directory / "captions.srt"),
        "csv": make_csv(directory / "people.csv"),
        "json": make_json_array(directory / "people.json"),
        "md": make_md(directory / "note.md"),
        "docx": make_docx(directory / "plan.docx"),
        "xlsx": make_xlsx(directory / "sheet.xlsx"),
        "pdf": make_pdf(directory / "report.pdf"),
        "epub": make_epub(directory / "book.epub"),
    }


def corpus_hash(corpus: dict[str, Path]) -> str:
    digest = hashlib.sha256()
    for name in sorted(corpus):
        digest.update(name.encode("utf-8"))
        digest.update(hashlib.sha256(corpus[name].read_bytes()).digest())
    return digest.hexdigest()


def route_source_key(route: str, source: FormatId) -> str:
    del route
    mapping = {
        FormatId.PNG: "png",
        FormatId.WAV: "wav",
        FormatId.SRT: "srt",
        FormatId.CSV: "csv",
        FormatId.JSON: "json",
        FormatId.MD: "md",
        FormatId.DOCX: "docx",
        FormatId.XLSX: "xlsx",
        FormatId.PDF: "pdf",
        FormatId.EPUB: "epub",
    }
    return mapping[source]


def make_input(
    corpus: dict[str, Path],
    variant: str,
    key: str,
    source: FormatId,
    directory: Path,
) -> tuple[Path, bytes | None]:
    directory.mkdir(parents=True, exist_ok=True)
    base = corpus[key]
    target_name = f"input.{source.value}"
    path = directory / target_name
    if variant == "missing":
        return directory / "missing-file.bin", None
    data = base.read_bytes()
    if variant == "empty":
        path.write_bytes(b"")
    elif variant == "truncated":
        path.write_bytes(data[: max(1, len(data) // 2)])
    elif variant == "misextension":
        path = directory / "input.bin"
        path.write_bytes(data)
    else:
        shutil.copyfile(base, path)
    return path, path.read_bytes()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--work-dir", type=Path, required=True)
    parser.add_argument("--out-json", type=Path, required=True)
    parser.add_argument("--out-md", type=Path, required=True)
    parser.add_argument(
        "--corpus", type=Path, default=ROOT.parent / "artifacts" / "corpus"
    )
    args = parser.parse_args()

    work_dir = args.work_dir.resolve()
    work_dir.mkdir(parents=True, exist_ok=True)
    corpus = build_corpus(args.corpus.resolve())
    rows_plan = covering_array(
        {
            "route": [route[0] for route in ROUTES],
            "variant": VARIANTS,
            "policy": POLICIES,
        }
    )

    settings = Settings(
        storage={
            "db_path": str(work_dir / "state.sqlite"),
            "artifacts_dir": str(work_dir / "artifacts"),
            "probe_cache_ttl_seconds": 0,
        },
        resources={"timeout_seconds": 120.0, "probe_timeout_seconds": 15.0},
    )
    registry = CapabilityRegistry(settings)
    registry.probe_all()
    route_by_name = {route[0]: route for route in ROUTES}
    probes = registry.probes()

    results: list[dict[str, object]] = []
    problems: list[str] = []
    started = time.monotonic()
    with JobManager(settings, registry=registry) as manager:
        for index, row in enumerate(rows_plan):
            route_name = route_by_name[row["route"]]
            _, source, target, lossy = route_name
            variant = row["variant"]
            policy = row["policy"]
            row_dir = work_dir / "rows" / f"{index:03d}"
            if row_dir.exists():
                shutil.rmtree(row_dir)
            row_dir.mkdir(parents=True)
            key = route_source_key(row["route"], source)
            try:
                source_path, _ = make_input(
                    corpus, variant, key, source, row_dir / "in"
                )
            except OSError as exc:  # pragma: no cover - disk failure
                problems.append(f"{index}: input setup failed: {exc}")
                continue

            plan = plan_route(
                registry,
                source,
                target,
                allow_lossy=lossy,
                allow_multistep=True,
            )
            record: dict[str, object] = {
                "index": index,
                "route": row["route"],
                "source_format": source.value,
                "target_format": target.value,
                "variant": variant,
                "policy": policy,
                "lossy_opt_in_needed": lossy,
            }
            if plan is None:
                record.update(
                    status="N/A",
                    reason="no usable route in the current registry",
                    measured=False,
                )
                results.append(record)
                continue
            if not probes[plan.steps[0].adapter_id].available:
                record.update(
                    status="N/A",
                    reason=f"adapter unavailable: {plan.steps[0].adapter_id}",
                    measured=False,
                )
                results.append(record)
                continue

            overwrite = OverwritePolicy.ERROR
            allow_lossy = lossy
            if policy == "overwrite_error":
                overwrite = OverwritePolicy.ERROR
            elif policy == "overwrite_overwrite":
                overwrite = OverwritePolicy.OVERWRITE
            elif policy == "overwrite_rename":
                overwrite = OverwritePolicy.RENAME
            elif policy == "no_allow_lossy":
                allow_lossy = False

            out_dir = row_dir / "out"
            out_dir.mkdir()
            output = out_dir / f"result.{target.value}"
            preexisting = policy in (
                "overwrite_error",
                "overwrite_overwrite",
                "overwrite_rename",
            )
            if preexisting:
                output.write_bytes(EXISTING_SENTINEL)
            before = source_path.read_bytes() if source_path.is_file() else None
            began = time.monotonic()
            try:
                result = manager.run_file(
                    request(
                        source_path,
                        target,
                        output,
                        allow_lossy=allow_lossy,
                        overwrite=overwrite,
                    )
                )
            except Exception as exc:  # pragma: no cover - unexpected crash
                record.update(
                    status="error",
                    error=f"{type(exc).__name__}: {exc}",
                    seconds=round(time.monotonic() - began, 3),
                )
                problems.append(f"{index} {row['route']}/{variant}/{policy}: {exc}")
                results.append(record)
                continue
            elapsed = round(time.monotonic() - began, 3)
            error_codes = [error.code for error in result.errors]
            warning_codes = [warning.code for warning in result.warnings]
            after = source_path.read_bytes() if source_path.is_file() else None
            input_unchanged = before == after
            files_in_out = sorted(p.name for p in out_dir.iterdir())
            outputs = [Path(item.path) for item in result.outputs]
            verified: bool | None = None
            if result.status == JobStatus.SUCCEEDED and outputs:
                verified = bool(verify_file(outputs[0]).passed)
            record.update(
                status=result.status.value,
                adapter_ids=[step.adapter_id for step in plan.steps],
                steps=len(plan.steps),
                error_codes=error_codes,
                warning_codes=warning_codes,
                input_unchanged=input_unchanged,
                output_files=files_in_out,
                verified=verified,
                seconds=elapsed,
            )

            # Invariant checks independent of the expected result.
            if not input_unchanged:
                problems.append(f"{index} {row['route']}: input file was changed")
            if result.status == JobStatus.SUCCEEDED:
                if not outputs or not all(path.is_file() for path in outputs):
                    problems.append(f"{index} {row['route']}: success without output")
                if verified is False:
                    problems.append(f"{index} {row['route']}: output failed verify")
                if (
                    policy == "overwrite_rename"
                    and preexisting
                    and sum(
                        1
                        for p in out_dir.iterdir()
                        if p.read_bytes() == EXISTING_SENTINEL
                    )
                    != 1
                ):
                    problems.append(
                        f"{index} {row['route']}: rename did not keep old file"
                    )
                if (
                    policy == "overwrite_overwrite"
                    and preexisting
                    and output.read_bytes() == EXISTING_SENTINEL
                ):
                    problems.append(f"{index} {row['route']}: overwrite kept old bytes")
            else:
                if outputs:
                    problems.append(
                        f"{index} {row['route']}: failed row reported outputs"
                    )
                if (
                    policy == "overwrite_overwrite"
                    and preexisting
                    and output.read_bytes() != EXISTING_SENTINEL
                ):
                    problems.append(
                        f"{index} {row['route']}: failed overwrite changed old file"
                    )
                if (
                    policy == "overwrite_rename"
                    and preexisting
                    and output.read_bytes() != EXISTING_SENTINEL
                ):
                    problems.append(
                        f"{index} {row['route']}: failed rename changed old file"
                    )

            # Expected outcomes for deterministic cases.
            if variant == "missing" and result.status == JobStatus.SUCCEEDED:
                problems.append(f"{index} {row['route']}: missing input succeeded")
            if variant == "empty" and result.status == JobStatus.SUCCEEDED:
                problems.append(f"{index} {row['route']}: empty input succeeded")
            if (
                variant == "normal"
                and policy == "overwrite_error"
                and preexisting
                and error_codes[:1] != ["OUTPUT_EXISTS"]
            ):
                problems.append(
                    f"{index} {row['route']}: overwrite_error gave {error_codes}"
                )
            if (
                policy == "no_allow_lossy"
                and lossy
                and variant == "normal"
                and (
                    result.status != JobStatus.BLOCKED
                    or error_codes[:1] != ["UNSUPPORTED_ROUTE"]
                )
            ):
                problems.append(
                    f"{index} {row['route']}: lossy gate gave "
                    f"{result.status.value} {error_codes}"
                )
            results.append(record)

    pair_sets = {
        ("route", "variant"): {(r["route"], r["variant"]) for r in results},
        ("route", "policy"): {(r["route"], r["policy"]) for r in results},
        ("variant", "policy"): {(r["variant"], r["policy"]) for r in results},
    }
    expected_pairs = {
        ("route", "variant"): len(ROUTES) * len(VARIANTS),
        ("route", "policy"): len(ROUTES) * len(POLICIES),
        ("variant", "policy"): len(VARIANTS) * len(POLICIES),
    }
    for key, seen in pair_sets.items():
        if len(seen) != expected_pairs[key]:
            problems.append(
                f"missing pairs for {key}: {len(seen)} of {expected_pairs[key]}"
            )
    summary = {
        "schema": "omnifile-pairwise-matrix/1",
        "synthetic": True,
        "corpus_version": corpus_hash(corpus),
        "corpus_dir": str(args.corpus.resolve()),
        "rows": len(results),
        "by_status": dict(Counter(str(r["status"]) for r in results)),
        "by_variant": dict(Counter(str(r["variant"]) for r in results)),
        "by_policy": dict(Counter(str(r["policy"]) for r in results)),
        "pair_coverage": {
            f"{a}_x_{b}": [len(pair_sets[(a, b)]), expected_pairs[(a, b)]]
            for a, b in pair_sets
        },
        "problems": problems,
        "seconds": round(time.monotonic() - started, 1),
    }
    payload = {"summary": summary, "rows": results}
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    lines = [
        "# Pairwise Conversion Matrix (H11-T01)",
        "",
        f"- Rows: {summary['rows']} (greedy pairwise covering array)",
        f"- Status counts: {json.dumps(summary['by_status'], sort_keys=True)}",
        f"- Corpus (synthetic, CC0-1.0) hash: `{summary['corpus_version']}`",
        "- Pair coverage: "
        + ", ".join(
            f"{key}={value[0]}/{value[1]}"
            for key, value in summary["pair_coverage"].items()
        ),
        f"- Problems: {len(problems)}",
        "",
        "| # | Route | Variant | Policy | Status | Adapter(s) | Error codes | Verified |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in results:
        lines.append(
            "| {index} | {route} | {variant} | {policy} | {status} | {adapters} | "
            "{codes} | {verified} |".format(
                index=row["index"],
                route=row["route"],
                variant=row["variant"],
                policy=row["policy"],
                status=row["status"],
                adapters=",".join(row.get("adapter_ids", [])),  # type: ignore[arg-type]
                codes=",".join(row.get("error_codes", [])),  # type: ignore[arg-type]
                verified=row.get("verified", ""),
            )
        )
    lines += [
        "",
        "N/A rows have an explicit reason in `pairwise.json` (missing route or",
        "unavailable tool). Measured failures are expected for empty, truncated,",
        "misextension and missing inputs; every success is verified and every",
        "input hash is checked unchanged.",
        "",
    ]
    args.out_md.parent.mkdir(parents=True, exist_ok=True)
    args.out_md.write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    if problems:
        for line in problems[:40]:
            print(f"PROBLEM: {line}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
