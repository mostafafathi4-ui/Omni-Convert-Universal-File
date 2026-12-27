"""Compare two benchmark result files (regression guard, P14-T04-S02).

Usage (from the repo root):
    python artifacts/bench/compare_benchmark.py \
        artifacts/bench/baseline.json artifacts/bench/after.json

Rules:
- For each case present in both files, a time increase above 10% or a peak RSS
  increase above 10% is a regression.
- Exit code 0 when there is no regression, 1 when a regression is found.
- The output is a Markdown table on stdout and a JSON summary next to the
  new file (``<new>.compare.json``).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

TIME_THRESHOLD = 0.10
RAM_THRESHOLD = 0.10


def _cases(payload: dict) -> dict[str, dict]:
    return {
        case["case"]: case
        for case in payload.get("cases", [])
        if "seconds" in case
    }


def compare(
    before: dict, after: dict, explanations: dict[str, str] | None = None
) -> dict:
    explanations = explanations or {}
    old = _cases(before)
    new = _cases(after)
    rows = []
    regressions = []
    for name in sorted(set(old) & set(new)):
        a, b = old[name], new[name]
        time_delta = (b["seconds"] - a["seconds"]) / a["seconds"] if a["seconds"] else 0.0
        ram_delta = 0.0
        if "peak_rss_mb_after" in a and "peak_rss_mb_after" in b:
            ram_delta = (
                (b["peak_rss_mb_after"] - a["peak_rss_mb_after"])
                / a["peak_rss_mb_after"]
                if a["peak_rss_mb_after"]
                else 0.0
            )
        failed = time_delta > TIME_THRESHOLD or ram_delta > RAM_THRESHOLD
        row = {
            "case": name,
            "baseline_seconds": a["seconds"],
            "new_seconds": b["seconds"],
            "time_delta_pct": round(time_delta * 100, 2),
            "baseline_peak_rss_mb": a.get("peak_rss_mb_after"),
            "new_peak_rss_mb": b.get("peak_rss_mb_after"),
            "ram_delta_pct": round(ram_delta * 100, 2),
            "regression": failed,
            "explained": explanations.get(name) if failed else None,
        }
        rows.append(row)
        if failed and not row["explained"]:
            regressions.append(row)
    process_delta = None
    if "peak_rss_mb_process" in before and "peak_rss_mb_process" in after:
        old_mb = before["peak_rss_mb_process"]
        new_mb = after["peak_rss_mb_process"]
        process_delta = round((new_mb - old_mb) / old_mb * 100, 2) if old_mb else None
    return {
        "time_threshold_pct": TIME_THRESHOLD * 100,
        "ram_threshold_pct": RAM_THRESHOLD * 100,
        "process_peak_rss_delta_pct": process_delta,
        "regressions": regressions,
        "rows": rows,
    }


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    before = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    after = json.loads(Path(argv[2]).read_text(encoding="utf-8"))
    known_path = Path(__file__).resolve().parent / "known_regressions.json"
    explanations = (
        json.loads(known_path.read_text(encoding="utf-8"))
        if known_path.is_file()
        else {}
    )
    summary = compare(before, after, explanations)
    out = Path(argv[2]).with_suffix(".compare.json")
    out.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("| Case | Baseline s | New s | Time % | RAM % | Regression |")
    print("| --- | --- | --- | --- | --- | --- |")
    for row in summary["rows"]:
        if row["regression"]:
            status = "explained" if row["explained"] else "YES"
        else:
            status = "no"
        print(
            f"| {row['case']} | {row['baseline_seconds']} | {row['new_seconds']} | "
            f"{row['time_delta_pct']:+.2f} | {row['ram_delta_pct']:+.2f} | "
            f"{status} |"
        )
    print(f"\nProcess peak RSS delta: {summary['process_peak_rss_delta_pct']}%")
    print(f"Regressions: {len(summary['regressions'])}")
    return 1 if summary["regressions"] else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
