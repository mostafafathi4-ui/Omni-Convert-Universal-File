"""CLI parser inventory and CLI/API contract equivalence (H12-T01, H12-T02)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from omnifile import cli
from omnifile.config import Settings
from omnifile.models import (
    Capability,
    ConversionRequest,
    ConversionResult,
    FormatId,
    JobRecord,
    JobStatus,
    RoutePlan,
    SourceMetadata,
    ValidationEvidence,
)
from omnifile.registry import CapabilityRegistry
from omnifile.runner import JobManager
from omnifile.verify import verify_file
from tests.helpers import make_png, request, write

REPO = Path(__file__).resolve().parents[1]


def _subparsers(parser):
    for action in parser._actions:  # argparse has no public API
        if hasattr(action, "choices") and isinstance(action.choices, dict):
            return action.choices
    return {}


def _option_strings(parser) -> set[str]:
    return {option for action in parser._actions for option in action.option_strings}


def test_cli_parser_command_and_option_inventory() -> None:
    parser = cli.build_parser()
    commands = _subparsers(parser)
    assert set(commands) == {
        "doctor",
        "formats",
        "capabilities",
        "inspect",
        "convert",
        "batch",
        "jobs",
        "report",
        "verify",
    }
    assert {"--json"} <= _option_strings(commands["doctor"])
    assert {"--json"} <= _option_strings(commands["inspect"])
    assert {"--json", "--source", "--target"} <= _option_strings(
        commands["capabilities"]
    )
    assert {
        "--to",
        "--output",
        "-o",
        "--overwrite-policy",
        "--allow-lossy",
        "--option",
        "--profile",
        "--pdf-profile",
        "--json",
    } <= _option_strings(commands["convert"])
    assert {
        "--to",
        "--output-dir",
        "--no-recursive",
        "--overwrite-policy",
        "--allow-lossy",
        "--option",
        "--profile",
        "--json",
    } <= _option_strings(commands["batch"])
    assert {"--json"} <= _option_strings(commands["report"])
    assert {"--json"} <= _option_strings(commands["verify"])
    assert set(_subparsers(commands["formats"])) == {"list"}
    assert set(_subparsers(commands["jobs"])) == {
        "list",
        "show",
        "cancel",
        "resume",
    }
    # Choices are typed, not free text.
    convert_target = next(
        action
        for action in commands["convert"]._actions
        if "--overwrite-policy" in action.option_strings
    )
    assert convert_target.choices == ["error", "overwrite", "rename"]
    profile = next(
        action
        for action in commands["convert"]._actions
        if "--profile" in action.option_strings
    )
    assert profile.choices == ["economy", "balanced", "quality"]
    pdf_profile = next(
        action
        for action in commands["convert"]._actions
        if "--pdf-profile" in action.option_strings
    )
    assert pdf_profile.choices == ["native", "standard"]


def test_public_models_round_trip_json() -> None:
    evidence = ValidationEvidence(
        passed=True, level="magic", validator="office", details={"k": "v"}
    )
    assert (
        ValidationEvidence.model_validate_json(evidence.model_dump_json()) == evidence
    )
    plan = RoutePlan(source_format="png", target_format="bmp")
    assert RoutePlan.model_validate_json(plan.model_dump_json()) == plan
    metadata = SourceMetadata(
        path="x.png",
        filename="x.png",
        size=1,
        mtime=1.0,
        sha256="0" * 64,
        evidence=["magic PNG"],
    )
    assert SourceMetadata.model_validate_json(metadata.model_dump_json()) == metadata
    record = JobRecord(
        id="job",
        kind="single",
        status=JobStatus.QUEUED,
        target="bmp",
        created_at="2026-12-29T00:00:00Z",
        updated_at="2026-12-29T00:00:00Z",
    )
    assert JobRecord.model_validate_json(record.model_dump_json()) == record
    capability = Capability(
        capability_id="pillow:png:bmp:binary_conversion",
        source_format="png",
        target_format="bmp",
        adapter_id="pillow",
        engine="Pillow",
        operation_kind="binary_conversion",
    )
    assert Capability.model_validate_json(capability.model_dump_json()) == capability
    request_model = ConversionRequest(
        input="a.png", target="bmp", options={"quality": "80"}
    )
    assert (
        ConversionRequest.model_validate_json(request_model.model_dump_json())
        == request_model
    )


def _isolated_env(tmp_path: Path) -> dict[str, str]:
    env = os.environ.copy()
    for key in list(env):
        if key.startswith("OMNIFILE"):
            env.pop(key)
    for name, folder in (
        ("XDG_CACHE_HOME", "cache"),
        ("XDG_DATA_HOME", "data"),
        ("XDG_CONFIG_HOME", "config"),
    ):
        target = tmp_path / folder
        target.mkdir(parents=True, exist_ok=True)
        env[name] = str(target)
    env.update(
        HOME=str(tmp_path),
        PYTHONPATH=str(REPO / "src"),
        PYTHONIOENCODING="utf-8",
    )
    return env


def test_cli_and_api_produce_equivalent_results(tmp_path: Path) -> None:
    source = make_png(tmp_path / "image.png")
    config = tmp_path / "config.json"
    write(
        config,
        json.dumps(
            {
                "storage": {
                    "db_path": str(tmp_path / "cli.sqlite"),
                    "artifacts_dir": str(tmp_path / "cli-artifacts"),
                    "probe_cache_ttl_seconds": 0,
                }
            }
        ),
    )
    cli_output = tmp_path / "cli.bmp"
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "omnifile",
            "--config",
            str(config),
            "convert",
            str(source),
            "--to",
            "bmp",
            "-o",
            str(cli_output),
            "--json",
        ],
        cwd=tmp_path,
        env=_isolated_env(tmp_path),
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert proc.returncode == 0, proc.stderr
    cli_result = ConversionResult.model_validate_json(proc.stdout)

    settings = Settings(
        storage={
            "db_path": str(tmp_path / "api.sqlite"),
            "artifacts_dir": str(tmp_path / "api-artifacts"),
            "probe_cache_ttl_seconds": 0,
        },
        resources={"timeout_seconds": 90.0, "probe_timeout_seconds": 10.0},
    )
    registry = CapabilityRegistry(settings)
    registry.probe_all()
    api_output = tmp_path / "api.bmp"
    with JobManager(settings, registry=registry) as manager:
        api_result = manager.run_file(request(source, "bmp", api_output))

    assert cli_result.status == api_result.status == JobStatus.SUCCEEDED
    assert cli_result.adapter_id == api_result.adapter_id == "pillow"
    assert cli_result.target_format == api_result.target_format
    assert cli_result.operation_kind == api_result.operation_kind
    assert cli_result.lossiness == api_result.lossiness
    assert cli_result.metadata_preservation == api_result.metadata_preservation
    assert cli_result.validation_level == api_result.validation_level
    assert [w.code for w in cli_result.warnings] == [
        w.code for w in api_result.warnings
    ]
    assert cli_result.errors == api_result.errors == []
    assert cli_output.read_bytes() == api_output.read_bytes()
    assert cli_result.outputs[0].sha256 == api_result.outputs[0].sha256
    assert verify_file(cli_output).passed is True
    assert verify_file(api_output).passed is True


def test_cli_batch_and_api_batch_summary_agree(tmp_path: Path) -> None:
    in_dir = tmp_path / "in"
    in_dir.mkdir()
    make_png(in_dir / "a.png")
    make_png(in_dir / "b.png")
    config = tmp_path / "config.json"
    write(
        config,
        json.dumps(
            {
                "storage": {
                    "db_path": str(tmp_path / "cli.sqlite"),
                    "artifacts_dir": str(tmp_path / "cli-artifacts"),
                    "probe_cache_ttl_seconds": 0,
                }
            }
        ),
    )
    cli_dir = tmp_path / "cli-out"
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "omnifile",
            "--config",
            str(config),
            "batch",
            str(in_dir),
            "--to",
            "bmp",
            "--output-dir",
            str(cli_dir),
            "--json",
        ],
        cwd=tmp_path,
        env=_isolated_env(tmp_path),
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert proc.returncode == 0, proc.stderr
    cli_summary = json.loads(proc.stdout)
    assert cli_summary["total"] == 2
    assert cli_summary["succeeded"] == 2

    settings = Settings(
        storage={
            "db_path": str(tmp_path / "api.sqlite"),
            "artifacts_dir": str(tmp_path / "api-artifacts"),
            "probe_cache_ttl_seconds": 0,
        },
        resources={"timeout_seconds": 90.0, "probe_timeout_seconds": 10.0},
    )
    registry = CapabilityRegistry(settings)
    registry.probe_all()
    api_dir = tmp_path / "api-out"
    with JobManager(settings, registry=registry) as manager:
        api_summary = manager.run_batch(
            input_dir=in_dir, target=FormatId.BMP, output_dir=api_dir
        )
    assert api_summary.total == cli_summary["total"]
    assert api_summary.succeeded == cli_summary["succeeded"]
    assert api_summary.failed == cli_summary["failed"] == 0
    assert api_summary.status.value == cli_summary["status"] == "succeeded"
    assert api_summary.report_path and Path(api_summary.report_path).is_file()
    assert Path(cli_summary["report_path"]).is_file()
    assert sorted(p.name for p in cli_dir.iterdir()) == sorted(
        p.name for p in api_dir.iterdir()
    )
    assert Path(cli_summary["manifest_path"]).is_file()
    assert api_summary.manifest_path and Path(api_summary.manifest_path).is_file()
