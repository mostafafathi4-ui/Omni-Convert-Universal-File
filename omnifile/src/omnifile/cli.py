"""Command line interface for OmniFile Engine.

The CLI only parses arguments, prints results and calls the JobManager or the
registry. It never calls an adapter directly.
"""

from __future__ import annotations

import argparse
import json
import platform
import shutil
import signal
import sys
import threading
from contextlib import suppress
from importlib import metadata
from pathlib import Path
from typing import Any

from omnifile import __version__
from omnifile.config import Settings, default_paths, load_settings, settings_to_dict
from omnifile.detection import detect_format
from omnifile.errors import OmniFileError, UsageError
from omnifile.formats import FORMAT_SPECS
from omnifile.logging import setup_logging
from omnifile.models import (
    SCHEMA_VERSION,
    CapabilityStatus,
    ConversionRequest,
    ErrorInfo,
    FormatId,
    JobStatus,
    OverwritePolicy,
)
from omnifile.pdfinfo import analyze_pdf
from omnifile.registry import CapabilityRegistry
from omnifile.runner import BatchSummary, JobManager, exit_code_for_result
from omnifile.store import JobStore
from omnifile.verify import sha256_file, verify_file

EXIT_OK = 0


def _print_json(payload: Any) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))


def _print_table(headers: list[str], rows: list[list[str]]) -> None:
    widths = [len(h) for h in headers]
    for row in rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))
    line = "  ".join(h.ljust(widths[i]) for i, h in enumerate(headers))
    print(line)
    print("  ".join("-" * w for w in widths))
    for row in rows:
        print("  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)))


def _format_id(value: str) -> FormatId:
    try:
        return FormatId(value.lower())
    except ValueError as exc:
        raise UsageError(
            f"Unknown format id: {value!r}. Run 'omnifile formats list'."
        ) from exc


def _parse_options(pairs: list[str]) -> dict[str, str]:
    options: dict[str, str] = {}
    for pair in pairs or []:
        if "=" not in pair:
            raise UsageError(f"Option must use KEY=VALUE form: {pair!r}")
        key, value = pair.split("=", 1)
        key = key.strip()
        if not key:
            raise UsageError(f"Option has an empty key: {pair!r}")
        options[key] = value
    return options


def _store_for(settings: Settings) -> JobStore:
    paths = default_paths()
    db_path = (
        Path(settings.storage.db_path)
        if settings.storage.db_path
        else paths.data_dir / "jobs.sqlite"
    )
    return JobStore(db_path)


def _artifacts_dir(settings: Settings) -> Path:
    if settings.storage.artifacts_dir:
        return Path(settings.storage.artifacts_dir)
    return default_paths().artifacts_dir


def _registry(settings: Settings) -> CapabilityRegistry:
    registry = CapabilityRegistry(settings, use_cache=True)
    registry.probe_all()
    return registry


# Commands
def cmd_doctor(args: argparse.Namespace, settings: Settings) -> int:
    paths = default_paths()
    registry = _registry(settings)
    probes = registry.probes()
    capabilities = registry.all_capabilities()
    counts = {status.value: 0 for status in CapabilityStatus}
    for cap in capabilities:
        counts[cap.status.value] += 1
    try:
        docling_version = metadata.version("docling-slim")
    except metadata.PackageNotFoundError:
        docling_version = None
    try:
        disk_free = shutil.disk_usage(Path.cwd()).free
    except OSError:
        disk_free = 0
    payload = {
        "schema_version": SCHEMA_VERSION,
        "omnifile_version": __version__,
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "docling_version": docling_version,
        "paths": {
            "config_dir": str(paths.config_dir),
            "config_file": str(paths.config_file),
            "cache_dir": str(paths.cache_dir),
            "data_dir": str(paths.data_dir),
            "artifacts_dir": str(_artifacts_dir(settings)),
            "jobs_db": settings.storage.db_path or str(paths.data_dir / "jobs.sqlite"),
        },
        "disk_free_bytes": disk_free,
        "settings": settings_to_dict(settings),
        "adapters": [probe.model_dump(mode="json") for probe in probes.values()],
        "capability_counts": counts,
    }
    if args.json:
        _print_json(payload)
        return EXIT_OK
    print(f"OmniFile Engine {__version__} (Python {payload['python']})")
    print(f"Docling: {docling_version or 'not installed'}")
    print(f"Platform: {payload['platform']}")
    print(f"Disk free: {disk_free / (1024**3):.1f} GiB")
    print("Paths:")
    for key, value in payload["paths"].items():
        print(f"  {key}: {value}")
    print("Adapters:")
    rows = []
    for probe in probes.values():
        rows.append(
            [
                probe.adapter_id,
                "available" if probe.available else "unavailable",
                (probe.version or "-")[:50],
                (probe.message or "")[:70],
            ]
        )
    _print_table(["ADAPTER", "STATUS", "VERSION", "MESSAGE"], rows)
    print(
        "Capabilities: " + ", ".join(f"{key}={value}" for key, value in counts.items())
    )
    return EXIT_OK


def cmd_formats(args: argparse.Namespace, settings: Settings) -> int:
    registry = _registry(settings)
    capabilities = registry.all_capabilities()
    rows = []
    payload = []
    for spec in FORMAT_SPECS.values():
        inputs = sum(
            1
            for c in capabilities
            if c.source_format == spec.id
            and c.status in (CapabilityStatus.SUPPORTED, CapabilityStatus.OPTIONAL)
        )
        outputs = sum(
            1
            for c in capabilities
            if c.target_format == spec.id
            and c.status in (CapabilityStatus.SUPPORTED, CapabilityStatus.OPTIONAL)
        )
        rows.append(
            [
                spec.id.value,
                spec.family.value,
                ", ".join(spec.extensions),
                str(inputs),
                str(outputs),
            ]
        )
        payload.append(
            {
                "format": spec.id.value,
                "family": spec.family.value,
                "extensions": list(spec.extensions),
                "mimes": list(spec.mimes),
                "description": spec.description,
                "available_input_capabilities": inputs,
                "available_output_capabilities": outputs,
            }
        )
    if args.json:
        _print_json({"schema_version": SCHEMA_VERSION, "formats": payload})
    else:
        _print_table(["FORMAT", "FAMILY", "EXTENSIONS", "IN", "OUT"], rows)
    return EXIT_OK


def cmd_capabilities(args: argparse.Namespace, settings: Settings) -> int:
    registry = _registry(settings)
    source = _format_id(args.source) if args.source else None
    target = _format_id(args.target) if args.target else None
    if args.path:
        detection = detect_format(args.path)
        if detection.format is None:
            raise UsageError(
                f"Cannot detect format for {args.path}: {detection.evidence}"
            )
        source = detection.format
    capabilities = registry.capabilities_for(source=source, target=target)
    payload = {
        "schema_version": SCHEMA_VERSION,
        "source": source.value if source else None,
        "target": target.value if target else None,
        "adapters": [
            probe.model_dump(mode="json") for probe in registry.probes().values()
        ],
        "capabilities": [cap.model_dump(mode="json") for cap in capabilities],
        "conflicts": registry.conflicts,
    }
    if args.json:
        _print_json(payload)
        return EXIT_OK
    rows = []
    for cap in capabilities:
        rows.append(
            [
                cap.source_format.value,
                cap.target_format.value,
                cap.operation_kind.value,
                cap.adapter_id,
                cap.lossiness.value,
                cap.status.value,
                "yes" if cap.verified else "no",
            ]
        )
    if not rows:
        print("No capabilities match.")
    else:
        _print_table(
            ["FROM", "TO", "OPERATION", "ADAPTER", "LOSSINESS", "STATUS", "VERIFIED"],
            rows,
        )
        print(
            "Supported = available and covered by automated tests; "
            "optional = adapter present but not covered by automated tests; "
            "unavailable = required tool is missing."
        )
    return EXIT_OK


def cmd_inspect(args: argparse.Namespace, settings: Settings) -> int:
    path = Path(args.path).expanduser()
    if not path.is_file():
        raise UsageError(f"File not found: {path}")
    detection = detect_format(path)
    size = path.stat().st_size
    registry = _registry(settings)
    targets: list[dict[str, Any]] = []
    if detection.format is not None:
        for cap in registry.capabilities_for(source=detection.format):
            if cap.status in (CapabilityStatus.SUPPORTED, CapabilityStatus.OPTIONAL):
                targets.append(
                    {
                        "target": cap.target_format.value,
                        "operation": cap.operation_kind.value,
                        "adapter": cap.adapter_id,
                        "lossiness": cap.lossiness.value,
                        "status": cap.status.value,
                        "verified": cap.verified,
                    }
                )
    pdf_info = None
    if detection.format == FormatId.PDF:
        pdf_info = analyze_pdf(path).to_dict()
    payload = {
        "schema_version": SCHEMA_VERSION,
        "path": str(path.resolve()),
        "size": size,
        "sha256": sha256_file(path),
        "format": detection.format.value if detection.format else None,
        "family": FORMAT_SPECS[detection.format].family.value
        if detection.format
        else None,
        "evidence": detection.evidence,
        "warnings": [warning.model_dump(mode="json") for warning in detection.warnings],
        "pdf": pdf_info,
        "targets": targets,
    }
    if args.json:
        _print_json(payload)
        return EXIT_OK
    print(f"Path: {payload['path']}")
    print(f"Size: {size} bytes")
    print(f"SHA256: {payload['sha256']}")
    print(f"Format: {payload['format'] or 'unknown'} ({payload['family'] or '-'})")
    print("Evidence: " + "; ".join(detection.evidence))
    if pdf_info is not None:
        print(
            f"PDF: kind={pdf_info['kind']} pages={pdf_info['pages']} "
            f"image_only={pdf_info['image_only_pages']} "
            f"text_density={pdf_info['text_density']} "
            f"ocr_quality={pdf_info['ocr_quality']} "
            f"encrypted={pdf_info['encrypted']}"
        )
    for warning in detection.warnings:
        print(f"WARNING [{warning.code}]: {warning.message}")
    print("Targets:")
    seen: set[str] = set()
    rows = []
    for item in targets:
        key = item["target"]
        if key in seen:
            continue
        seen.add(key)
        rows.append(
            [
                key,
                item["adapter"],
                item["operation"],
                item["lossiness"],
                item["status"],
            ]
        )
    if rows:
        _print_table(["TARGET", "ADAPTER", "OPERATION", "LOSSINESS", "STATUS"], rows)
    else:
        print("  no usable target")
    return EXIT_OK


def cmd_convert(args: argparse.Namespace, settings: Settings) -> int:
    overwrite = (
        OverwritePolicy(args.overwrite_policy)
        if args.overwrite_policy
        else settings.conversion.overwrite
    )
    request = ConversionRequest(
        input=args.input,
        target=_format_id(args.to),
        output=args.output,
        options=_parse_options(args.option),
        overwrite=overwrite,
        allow_lossy=bool(args.allow_lossy),
        profile=args.profile,
        pdf_profile=args.pdf_profile,
    )
    with JobManager(settings, use_cache=True) as manager:
        result = manager.run_file(request)
    if args.json:
        _print_json(result.model_dump(mode="json"))
    else:
        print(f"Job: {result.job_id}")
        print(f"Status: {result.status.value}")
        if result.outputs:
            for output in result.outputs:
                print(
                    f"Output: {output.path} ({output.size} bytes, "
                    f"{output.format.value}, validation={output.validation_level.value})"
                )
        if result.engine:
            print(f"Engine: {result.engine}")
        if result.lossiness:
            print(f"Lossiness: {result.lossiness.value}")
        if result.route and result.route.explanation:
            print(result.route.explanation)
        for warning in result.warnings:
            print(f"WARNING [{warning.code}]: {warning.message}")
        for error in result.errors:
            print(f"ERROR [{error.code}]: {error.message}")
        if result.report_path:
            print(f"Report: {result.report_path}")
    return exit_code_for_result(result)


def _batch_exit_code(summary: BatchSummary) -> int:
    if summary.status == JobStatus.SUCCEEDED:
        return 0
    if summary.status == JobStatus.CANCELLED:
        return 7
    return 4


def _print_batch(summary: BatchSummary, as_json: bool) -> None:
    if as_json:
        _print_json(summary.to_dict())
        return
    print(f"Job: {summary.job_id}")
    print(f"Status: {summary.status.value}")
    print(
        f"Items: total={summary.total} succeeded={summary.succeeded} "
        f"failed={summary.failed} cancelled={summary.cancelled}"
    )
    for result in summary.items:
        if result.outputs:
            target = result.outputs[0].path
        elif result.errors:
            target = f"error: {result.errors[0].message}"
        else:
            target = ""
        print(f"  [{result.status.value}] {target}")
    if summary.manifest_path:
        print(f"Manifest: {summary.manifest_path}")
    if summary.report_path:
        print(f"Report: {summary.report_path}")


def cmd_batch(args: argparse.Namespace, settings: Settings) -> int:
    overwrite = (
        OverwritePolicy(args.overwrite_policy)
        if args.overwrite_policy
        else settings.conversion.overwrite
    )
    with JobManager(settings, use_cache=True) as manager:
        summary = manager.run_batch(
            input_dir=args.input_dir,
            target=_format_id(args.to),
            output_dir=args.output_dir,
            options=_parse_options(args.option),
            overwrite=overwrite,
            allow_lossy=bool(args.allow_lossy),
            recursive=not args.no_recursive,
            profile=args.profile,
        )
    _print_batch(summary, args.json)
    return _batch_exit_code(summary)


def cmd_jobs(args: argparse.Namespace, settings: Settings) -> int:
    action = args.jobs_action
    if action == "list":
        store = _store_for(settings)
        try:
            jobs = store.list_jobs(limit=args.limit)
        finally:
            store.close()
        if args.json:
            _print_json(
                {
                    "schema_version": SCHEMA_VERSION,
                    "jobs": [job.model_dump(mode="json") for job in jobs],
                }
            )
        else:
            rows = [
                [
                    job.id,
                    job.kind,
                    job.status.value,
                    job.target.value,
                    job.created_at,
                    (job.error or "")[:40],
                ]
                for job in jobs
            ]
            if rows:
                _print_table(
                    ["JOB", "KIND", "STATUS", "TARGET", "CREATED", "ERROR"], rows
                )
            else:
                print("No jobs.")
        return EXIT_OK
    if action == "show":
        store = _store_for(settings)
        try:
            job = store.get_job(args.job_id)
            if job is None:
                raise UsageError(f"Job not found: {args.job_id}")
            items = store.get_items(args.job_id)
        finally:
            store.close()
        payload = {
            "schema_version": SCHEMA_VERSION,
            "job": job.model_dump(mode="json"),
            "items": [item.model_dump(mode="json") for item in items],
        }
        if args.json:
            _print_json(payload)
        else:
            print(f"Job: {job.id} ({job.kind}) status={job.status.value}")
            rows = [
                [
                    str(item.seq),
                    item.status.value,
                    (item.output_path or ""),
                    (item.error or "")[:40],
                ]
                for item in items
            ]
            _print_table(["SEQ", "STATUS", "OUTPUT", "ERROR"], rows)
        return EXIT_OK
    if action == "cancel":
        store = _store_for(settings)
        try:
            job = store.get_job(args.job_id)
            if job is None:
                raise UsageError(f"Job not found: {args.job_id}")
            cancelled = store.request_cancel(args.job_id)
        finally:
            store.close()
        payload = {"job_id": args.job_id, "cancel_requested": cancelled}
        if args.json:
            _print_json(payload)
        else:
            print(
                f"Cancel requested for job {args.job_id}."
                if cancelled
                else f"Job {args.job_id} is not active."
            )
        return EXIT_OK if cancelled else 4
    if action == "resume":
        with JobManager(settings, use_cache=True) as manager:
            outcome = manager.resume_job(args.job_id)
        if isinstance(outcome, BatchSummary):
            _print_batch(outcome, args.json)
            return _batch_exit_code(outcome)
        if args.json:
            _print_json(outcome.model_dump(mode="json"))
        else:
            print(f"Job: {outcome.job_id}")
            print(f"Status: {outcome.status.value}")
            for output in outcome.outputs:
                print(f"Output: {output.path}")
            for error in outcome.errors:
                print(f"ERROR [{error.code}]: {error.message}")
            if outcome.report_path:
                print(f"Report: {outcome.report_path}")
        return exit_code_for_result(outcome)
    raise UsageError(f"Unknown jobs action: {action}")


def cmd_report(args: argparse.Namespace, settings: Settings) -> int:
    report_path = _artifacts_dir(settings) / "reports" / f"{args.job_id}.json"
    store = _store_for(settings)
    try:
        job = store.get_job(args.job_id)
        if job is None:
            raise UsageError(f"Job not found: {args.job_id}")
        items = store.get_items(args.job_id)
    finally:
        store.close()
    if report_path.is_file():
        payload = json.loads(report_path.read_text(encoding="utf-8"))
        if args.json:
            _print_json(payload)
            return EXIT_OK
        print(f"Report: {report_path}")
        print(f"Job: {payload.get('job_id')} status={payload.get('status')}")
        if payload.get("manifest_path"):
            print(f"Manifest: {payload['manifest_path']}")
        print(f"Items recorded: {len(items)}")
        return EXIT_OK
    payload = {
        "schema_version": SCHEMA_VERSION,
        "job": job.model_dump(mode="json"),
        "items": [item.model_dump(mode="json") for item in items],
    }
    if args.json:
        _print_json(payload)
    else:
        print(f"Job: {job.id} status={job.status.value}")
        print("No report file on disk; showing job store state.")
        for item in items:
            print(
                f"  [{item.seq}] {item.status.value} {item.output_path or item.error or ''}"
            )
    return EXIT_OK


def cmd_verify(args: argparse.Namespace, settings: Settings) -> int:
    result = verify_file(args.path)
    if args.json:
        _print_json(result.to_dict())
    else:
        print(f"Path: {result.path}")
        print(f"Format: {result.format.value if result.format else 'unknown'}")
        print(f"Level: {result.level.value}")
        print(f"Passed: {result.passed}")
        if result.error:
            print(f"Error: {result.error}")
        if result.details:
            print(
                f"Details: {json.dumps(result.details, ensure_ascii=False, default=str)}"
            )
    return 0 if result.passed else 5


# Parser
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="omnifile",
        description="OmniFile Engine: local, adapter-based file conversion around Docling.",
    )
    parser.add_argument(
        "--config",
        help="Path to a TOML or JSON config file (default: platform config path).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser(
        "doctor", help="Show environment, tools, paths and capability summary."
    )
    p.add_argument("--json", action="store_true")
    p.set_defaults(handler=cmd_doctor)

    p = sub.add_parser("formats", help="List canonical formats.")
    formats_sub = p.add_subparsers(dest="formats_action", required=True)
    p_list = formats_sub.add_parser("list", help="List all formats.")
    p_list.add_argument("--json", action="store_true")
    p_list.set_defaults(handler=cmd_formats)

    p = sub.add_parser(
        "capabilities", help="List real capabilities or targets for a file."
    )
    p.add_argument("path", nargs="?", help="Input file to inspect.")
    p.add_argument("--source", help="Filter by source format id.")
    p.add_argument("--target", help="Filter by target format id.")
    p.add_argument("--json", action="store_true")
    p.set_defaults(handler=cmd_capabilities)

    p = sub.add_parser(
        "inspect", help="Detect the real format of a file with evidence."
    )
    p.add_argument("path")
    p.add_argument("--json", action="store_true")
    p.set_defaults(handler=cmd_inspect)

    p = sub.add_parser("convert", help="Convert one file.")
    p.add_argument("input")
    p.add_argument(
        "--to", required=True, help="Target format id (for example md, pdf, webp)."
    )
    p.add_argument("--output", "-o", help="Output file or directory.")
    p.add_argument(
        "--overwrite-policy",
        choices=["error", "overwrite", "rename"],
        help="Policy when the output file exists.",
    )
    p.add_argument(
        "--allow-lossy", action="store_true", help="Allow lossy or unknown-loss routes."
    )
    p.add_argument(
        "--option", action="append", default=[], help="Adapter option as KEY=VALUE."
    )
    p.add_argument(
        "--profile",
        choices=["economy", "balanced", "quality"],
        help="Quality/resource profile for encoder defaults.",
    )
    p.add_argument(
        "--pdf-profile", choices=["native", "standard"], help="Docling PDF profile."
    )
    p.add_argument("--json", action="store_true")
    p.set_defaults(handler=cmd_convert)

    p = sub.add_parser("batch", help="Convert all supported files in a folder.")
    p.add_argument("input_dir")
    p.add_argument("--to", required=True)
    p.add_argument("--output-dir", required=True)
    p.add_argument("--no-recursive", action="store_true")
    p.add_argument(
        "--overwrite-policy",
        choices=["error", "overwrite", "rename"],
    )
    p.add_argument("--allow-lossy", action="store_true")
    p.add_argument("--option", action="append", default=[])
    p.add_argument(
        "--profile",
        choices=["economy", "balanced", "quality"],
        help="Quality/resource profile for encoder defaults.",
    )
    p.add_argument("--json", action="store_true")
    p.set_defaults(handler=cmd_batch)

    p = sub.add_parser("jobs", help="List, show, cancel or resume jobs.")
    jobs_sub = p.add_subparsers(dest="jobs_action", required=True)
    j_list = jobs_sub.add_parser("list")
    j_list.add_argument("--limit", type=int, default=50)
    j_list.add_argument("--json", action="store_true")
    j_list.set_defaults(handler=cmd_jobs)
    j_show = jobs_sub.add_parser("show")
    j_show.add_argument("job_id")
    j_show.add_argument("--json", action="store_true")
    j_show.set_defaults(handler=cmd_jobs)
    j_cancel = jobs_sub.add_parser("cancel")
    j_cancel.add_argument("job_id")
    j_cancel.add_argument("--json", action="store_true")
    j_cancel.set_defaults(handler=cmd_jobs)
    j_resume = jobs_sub.add_parser("resume")
    j_resume.add_argument("job_id")
    j_resume.add_argument("--json", action="store_true")
    j_resume.set_defaults(handler=cmd_jobs)

    p = sub.add_parser("report", help="Show the stored report for a job.")
    p.add_argument("job_id")
    p.add_argument("--json", action="store_true")
    p.set_defaults(handler=cmd_report)

    p = sub.add_parser(
        "verify", help="Verify an output file by content and reopen checks."
    )
    p.add_argument("path")
    p.add_argument("--json", action="store_true")
    p.set_defaults(handler=cmd_verify)
    return parser


def _use_utf8_console() -> None:
    """Make redirected stdout/stderr UTF-8 on Windows and other consoles."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        with suppress(ValueError, OSError):
            reconfigure(encoding="utf-8", errors="backslashreplace")


def _install_sigterm_handler():
    """Turn SIGTERM into the same clean interrupt path as Ctrl+C.

    The handler is only installed in the main thread and restored in finally.
    """
    if threading.current_thread() is not threading.main_thread():
        return None
    sigterm = getattr(signal, "SIGTERM", None)
    if sigterm is None:
        return None

    def _interrupt(signum, frame):  # signal handler signature
        raise KeyboardInterrupt

    try:
        return signal.signal(sigterm, _interrupt)
    except (ValueError, OSError):  # pragma: no cover - platform dependent
        return None


def main(argv: list[str] | None = None) -> int:
    _use_utf8_console()
    parser = build_parser()
    args = parser.parse_args(argv)
    previous_sigterm = _install_sigterm_handler()
    try:
        settings = load_settings(args.config)
        setup_logging(settings)
        handler = args.handler
        return int(handler(args, settings))
    except OmniFileError as exc:
        if getattr(args, "json", False):
            _print_json({"ok": False, "error": exc.to_error_info()})
        else:
            print(f"ERROR [{exc.code}]: {exc.message}", file=sys.stderr)
            if exc.details and exc.code in ("USAGE_ERROR", "CONFIG_ERROR"):
                print(
                    json.dumps(exc.details, ensure_ascii=False, default=str)[:1000],
                    file=sys.stderr,
                )
        return exc.exit_code
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        return 8
    except Exception as exc:
        error = ErrorInfo(
            code="INTERNAL_ERROR",
            message=f"{type(exc).__name__}: {exc}",
            retryable=False,
        )
        if getattr(args, "json", False):
            _print_json({"ok": False, "error": error.model_dump(mode="json")})
        else:
            print(f"ERROR [{error.code}]: {error.message}", file=sys.stderr)
        return 4
    finally:
        if previous_sigterm is not None:
            signal.signal(signal.SIGTERM, previous_sigterm)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
