"""End-to-end tests for the command line interface.

The CLI is called in-process through ``main`` with an isolated config file and
isolated XDG directories, so no user files or home directories are touched.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.helpers import (
    make_docx,
    make_html,
    make_md,
    make_pdf,
    make_png,
    make_srt,
    make_zip,
    write,
)


@pytest.fixture
def cli(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    for name, folder in (
        ("XDG_CACHE_HOME", "cache"),
        ("XDG_DATA_HOME", "data"),
        ("XDG_CONFIG_HOME", "config"),
    ):
        target = tmp_path / folder
        target.mkdir()
        monkeypatch.setenv(name, str(target))
    monkeypatch.delenv("OMNIFILE_CONFIG", raising=False)
    for key in list(__import__("os").environ):
        if key.startswith("OMNIFILE__"):
            monkeypatch.delenv(key, raising=False)
    config = tmp_path / "config.json"
    write(
        config,
        json.dumps(
            {
                "storage": {
                    "db_path": str(tmp_path / "jobs.sqlite"),
                    "artifacts_dir": str(tmp_path / "artifacts"),
                    "probe_cache_ttl_seconds": 0,
                }
            }
        ),
    )

    class Runner:
        def __init__(self) -> None:
            self.tmp = tmp_path
            self.config = config

        def __call__(self, *args: str, capsys=None):
            from omnifile import cli as cli_module

            code = cli_module.main(["--config", str(self.config), *args])
            captured = capsys.readouterr()
            return code, captured.out, captured.err

        def json(self, capsys, *args: str):
            code, out, err = self(*args, capsys=capsys)
            return code, json.loads(out), err

    return Runner()


def test_doctor_json(cli, capsys) -> None:
    code, payload, _ = cli.json(capsys, "doctor", "--json")
    assert code == 0
    assert payload["schema_version"] == 1
    assert payload["docling_version"] == "2.159.2"
    adapters = {item["adapter_id"]: item for item in payload["adapters"]}
    assert adapters["docling"]["available"] is True
    assert adapters["pillow"]["available"] is True
    assert payload["capability_counts"]["supported"] > 0
    paths = payload["paths"]
    assert paths["config_file"]
    assert str(cli.tmp) in payload["settings"]["storage"]["db_path"]

    code, out, _ = cli("doctor", capsys=capsys)
    assert code == 0
    assert "OmniFile Engine" in out
    assert "Docling: 2.159.2" in out
    assert "Adapters:" in out


def test_formats_list(cli, capsys) -> None:
    code, payload, _ = cli.json(capsys, "formats", "list", "--json")
    assert code == 0
    names = {item["format"] for item in payload["formats"]}
    assert {"png", "jpg", "pdf", "md", "html", "docx", "srt", "zip"} <= names
    png = next(item for item in payload["formats"] if item["format"] == "png")
    assert png["family"] == "image"
    assert "png" in png["extensions"]
    assert png["available_output_capabilities"] > 0

    code, out, _ = cli("formats", "list", capsys=capsys)
    assert code == 0
    assert "FORMAT" in out and "png" in out


def test_capabilities_filters_and_path(cli, capsys) -> None:
    code, payload, _ = cli.json(capsys, "capabilities", "--source", "png", "--json")
    assert code == 0
    assert payload["source"] == "png"
    assert all(cap["source_format"] == "png" for cap in payload["capabilities"])
    pairs = {(c["target_format"], c["adapter_id"]) for c in payload["capabilities"]}
    assert ("bmp", "pillow") in pairs
    assert all(cap["source_format"] == "png" for cap in payload["capabilities"])

    source = make_png(cli.tmp / "photo.png")
    code, payload, _ = cli.json(capsys, "capabilities", str(source), "--json")
    assert code == 0
    assert payload["source"] == "png"

    code, out, _ = cli(
        "capabilities", "--source", "png", "--target", "bmp", capsys=capsys
    )
    assert code == 0
    assert "pillow" in out and "VERIFIED" in out

    code, payload, _ = cli.json(capsys, "capabilities", "--source", "nope", "--json")
    assert code == 2
    assert payload["error"]["code"] == "USAGE_ERROR"


def test_inspect_content_first_and_mismatch_warning(cli, capsys) -> None:
    png_bytes_file = cli.tmp / "fake.docx"
    make_png(png_bytes_file)
    code, payload, _ = cli.json(capsys, "inspect", str(png_bytes_file), "--json")
    assert code == 0
    assert payload["format"] == "png"
    assert any(w["code"] == "FORMAT_MISMATCH" for w in payload["warnings"])
    assert payload["sha256"]
    targets = {item["target"] for item in payload["targets"]}
    assert "bmp" in targets and "webp" in targets

    code, out, _ = cli("inspect", str(png_bytes_file), capsys=capsys)
    assert code == 0
    assert "Format: png (image)" in out
    assert "FORMAT_MISMATCH" in out

    code, out, err = cli("inspect", str(cli.tmp / "missing.png"), capsys=capsys)
    assert code == 2
    assert "not found" in err.lower() or "not found" in out.lower()


def test_convert_docx_to_markdown_json_and_text(cli, capsys) -> None:
    source = make_docx(cli.tmp / "plan.docx")
    out = cli.tmp / "out" / "plan.md"
    code, payload, _ = cli.json(
        capsys, "convert", str(source), "--to", "md", "-o", str(out), "--json"
    )
    assert code == 0
    assert payload["status"] == "succeeded"
    assert payload["adapter_id"] == "docling"
    assert payload["outputs"][0]["path"] == str(out.resolve())
    assert payload["route"]["steps"][0]["adapter_id"] == "docling"
    assert out.is_file() and "Project Plan" in out.read_text(encoding="utf-8")

    out2 = cli.tmp / "plan.html"
    code, out_text, _ = cli(
        "convert", str(source), "--to", "html", "-o", str(out2), capsys=capsys
    )
    assert code == 0
    assert "Status: succeeded" in out_text
    assert "Output:" in out_text
    assert "Report:" in out_text

    store_db = cli.tmp / "jobs.sqlite"
    assert store_db.is_file()


def test_convert_lossy_gating_and_exit_codes(cli, capsys) -> None:
    source = make_png(cli.tmp / "photo.png")
    out = cli.tmp / "photo.jpg"
    code, out_text, _ = cli(
        "convert", str(source), "--to", "jpg", "-o", str(out), capsys=capsys
    )
    assert code == 3
    assert not out.exists()
    assert "allow-lossy" in out_text.lower() or "lossy" in out_text.lower()

    code, payload, _ = cli.json(
        capsys,
        "convert",
        str(source),
        "--to",
        "jpg",
        "-o",
        str(out),
        "--allow-lossy",
        "--option",
        "quality=80",
        "--json",
    )
    assert code == 0
    assert payload["status"] == "succeeded"
    assert payload["lossiness"] == "lossy"
    assert out.is_file()

    # Existing output with default policy.
    code, payload, _ = cli.json(
        capsys,
        "convert",
        str(source),
        "--to",
        "jpg",
        "-o",
        str(out),
        "--allow-lossy",
        "--json",
    )
    assert code == 6
    assert payload["errors"][0]["code"] == "OUTPUT_EXISTS"

    code, _, _ = cli(
        "convert",
        str(source),
        "--to",
        "jpg",
        "-o",
        str(out),
        "--allow-lossy",
        "--overwrite-policy",
        "overwrite",
        capsys=capsys,
    )
    assert code == 0

    renamed = cli.tmp / "photo.jpg"
    code, _, _ = cli(
        "convert",
        str(source),
        "--to",
        "jpg",
        "-o",
        str(renamed),
        "--allow-lossy",
        "--overwrite-policy",
        "rename",
        capsys=capsys,
    )
    assert code == 0
    assert (cli.tmp / "photo (1).jpg").is_file()

    broken = write(cli.tmp / "broken.pdf", b"%PDF-1.4\nnot a pdf\n")
    code, _, _ = cli(
        "convert",
        str(broken),
        "--to",
        "md",
        "-o",
        str(cli.tmp / "broken.md"),
        capsys=capsys,
    )
    assert code == 4

    code, out_text, err = cli(
        "convert", str(source), "--to", "not-a-format", capsys=capsys
    )
    assert code == 2
    assert "USAGE_ERROR" in out_text + err

    code, out_text, err = cli(
        "convert", str(cli.tmp / "missing.png"), "--to", "bmp", capsys=capsys
    )
    assert code == 4
    assert not (cli.tmp / "missing.bmp").exists()


def test_convert_multistep_and_batch(cli, capsys) -> None:
    srt = make_srt(cli.tmp / "subs.srt")
    out = cli.tmp / "subs.md"
    code, payload, _ = cli.json(
        capsys, "convert", str(srt), "--to", "md", "-o", str(out), "--json"
    )
    assert code == 0
    assert payload["adapter_id"] == "pysubs2+docling"
    assert len(payload["route"]["steps"]) == 2

    in_dir = cli.tmp / "batch-in"
    in_dir.mkdir()
    make_png(in_dir / "a.png")
    make_png(in_dir / "sub" / "b.png" if False else in_dir / "b.png")
    out_dir = cli.tmp / "batch-out"
    code, payload, _ = cli.json(
        capsys,
        "batch",
        str(in_dir),
        "--to",
        "bmp",
        "--output-dir",
        str(out_dir),
        "--json",
    )
    assert code == 0
    assert payload["total"] == 2 and payload["succeeded"] == 2
    assert (out_dir / "a.bmp").is_file() and (out_dir / "b.bmp").is_file()
    assert payload["manifest_path"] and Path(payload["manifest_path"]).is_file()

    text_dir = cli.tmp / "mixed-in"
    text_dir.mkdir()
    make_png(text_dir / "a.png")
    make_md(text_dir / "notes.md")
    code, payload, _ = cli.json(
        capsys,
        "batch",
        str(text_dir),
        "--to",
        "bmp",
        "--output-dir",
        str(cli.tmp / "mixed-out"),
        "--json",
    )
    assert code == 4
    assert (
        payload["total"] == 2 and payload["succeeded"] == 1 and payload["failed"] == 1
    )

    code, out_text, _ = cli(
        "batch",
        str(in_dir),
        "--to",
        "bmp",
        "--output-dir",
        str(cli.tmp / "batch-out-2"),
        capsys=capsys,
    )
    assert code == 0
    assert "Items: total=2 succeeded=2" in out_text
    assert "Manifest:" in out_text


def test_jobs_show_list_resume_cancel_and_report(cli, capsys) -> None:
    source = make_png(cli.tmp / "photo.png")
    out = cli.tmp / "photo.bmp"
    code, payload, _ = cli.json(
        capsys, "convert", str(source), "--to", "bmp", "-o", str(out), "--json"
    )
    assert code == 0
    job_id = payload["job_id"]

    code, listing, _ = cli.json(capsys, "jobs", "list", "--json")
    assert code == 0
    assert [job["id"] for job in listing["jobs"]] == [job_id]
    assert listing["jobs"][0]["status"] == "succeeded"

    code, shown, _ = cli.json(capsys, "jobs", "show", job_id, "--json")
    assert code == 0
    assert shown["job"]["id"] == job_id
    assert shown["job"]["target"] == "bmp"
    assert shown["items"][0]["status"] == "succeeded"

    code, report, _ = cli.json(capsys, "report", job_id, "--json")
    assert code == 0
    assert report["job_id"] == job_id
    assert report["status"] == "succeeded"

    code, out_text, _ = cli("report", job_id, capsys=capsys)
    assert code == 0
    assert "Report:" in out_text

    code, out_text, _ = cli("jobs", "cancel", job_id, capsys=capsys)
    assert code == 4
    assert "not active" in out_text

    out.unlink()
    code, resumed, _ = cli.json(capsys, "jobs", "resume", job_id, "--json")
    assert code == 0
    assert resumed["status"] == "succeeded"
    assert out.is_file()

    code, payload, _ = cli.json(capsys, "jobs", "show", "no-such-job", "--json")
    assert code == 2
    assert payload["error"]["code"] == "USAGE_ERROR"
    code, payload, _ = cli.json(capsys, "jobs", "resume", "no-such-job", "--json")
    assert code == 2
    code, payload, _ = cli.json(capsys, "report", "no-such-job", "--json")
    assert code == 2
    code, payload, _ = cli.json(capsys, "jobs", "cancel", "no-such-job", "--json")
    assert code == 2

    code, out_text, _ = cli("jobs", "list", capsys=capsys)
    assert code == 0
    assert job_id in out_text


def test_jobs_resume_changed_input_exit_code(cli, capsys) -> None:
    source = make_png(cli.tmp / "photo.png")
    out = cli.tmp / "photo.bmp"
    code, payload, _ = cli.json(
        capsys, "convert", str(source), "--to", "bmp", "-o", str(out), "--json"
    )
    assert code == 0
    out.unlink()
    make_png(source, color=(5, 6, 7))
    code, payload, _ = cli.json(capsys, "jobs", "resume", payload["job_id"], "--json")
    assert code == 4
    assert payload["error"]["code"] == "INPUT_CHANGED"
    assert not out.exists()


def test_verify_command(cli, capsys) -> None:
    image = make_png(cli.tmp / "ok.png")
    code, payload, _ = cli.json(capsys, "verify", str(image), "--json")
    assert code == 0
    assert payload["passed"] is True
    assert payload["level"] == "reopen"
    assert payload["format"] == "png"

    bad = write(cli.tmp / "bad.png", b"not an image")
    code, payload, _ = cli.json(capsys, "verify", str(bad), "--json")
    assert code == 5
    assert payload["passed"] is False

    code, out_text, _ = cli("verify", str(image), capsys=capsys)
    assert code == 0
    assert "Passed: True" in out_text

    archive = make_zip(cli.tmp / "bundle.zip", {"a.txt": "alpha"})
    code, payload, _ = cli.json(capsys, "verify", str(archive), "--json")
    assert code == 0 and payload["details"]["members"] == 1

    pdf = make_pdf(cli.tmp / "report.pdf", pages=1)
    code, payload, _ = cli.json(capsys, "verify", str(pdf), "--json")
    assert code == 0 and payload["format"] == "pdf"

    html = make_html(cli.tmp / "page.html")
    code, payload, _ = cli.json(capsys, "verify", str(html), "--json")
    assert code == 0 and payload["format"] == "html"


def test_convert_profile_and_pdf_profile_options(cli, capsys) -> None:
    source = make_png(cli.tmp / "photo.png")
    out = cli.tmp / "photo.jpg"
    code, payload, _ = cli.json(
        capsys,
        "convert",
        str(source),
        "--to",
        "jpg",
        "--output",
        str(out),
        "--allow-lossy",
        "--profile",
        "economy",
        "--json",
    )
    assert code == 0
    assert payload["status"] == "succeeded"
    assert out.is_file()

    pdf = make_pdf(cli.tmp / "report.pdf", pages=1)
    code, payload, _ = cli.json(
        capsys,
        "convert",
        str(pdf),
        "--to",
        "md",
        "--output",
        str(cli.tmp / "report.md"),
        "--pdf-profile",
        "native",
        "--json",
    )
    assert code == 0
    assert payload["engine_metadata"]["pdf_analysis"]["kind"] == "text"

    with pytest.raises(SystemExit) as excinfo:
        cli(
            "convert",
            str(source),
            "--to",
            "jpg",
            "--profile",
            "turbo",
            capsys=capsys,
        )
    assert excinfo.value.code == 2


def test_unexpected_cli_error_is_reported_without_traceback(cli, capsys) -> None:
    source = make_png(cli.tmp / "photo.png")
    out = cli.tmp / "photo.bmp"
    code, payload, _ = cli.json(
        capsys, "convert", str(source), "--to", "bmp", "-o", str(out), "--json"
    )
    assert code == 0
    job_id = payload["job_id"]
    report = Path(payload["report_path"])
    report.write_text("{broken json", encoding="utf-8")

    code, payload, err = cli.json(capsys, "report", job_id, "--json")
    assert code == 4
    assert payload["ok"] is False
    assert payload["error"]["code"] == "INTERNAL_ERROR"

    code, out_text, err = cli("report", job_id, capsys=capsys)
    assert code == 4
    assert "INTERNAL_ERROR" in err
    assert "Traceback" not in err
    assert "Traceback" not in out_text


def test_cli_fallback_prints_and_error_details(cli, capsys, monkeypatch) -> None:
    from omnifile import cli as cli_module
    from omnifile.config import Settings
    from omnifile.errors import UsageError
    from omnifile.models import ConversionResult, ErrorInfo, FormatId, JobStatus
    from omnifile.runner import BatchSummary

    # Default artifacts directory when the setting is empty.
    assert cli_module._artifacts_dir(Settings()).name == "artifacts"

    # Doctor output with missing package metadata and failed disk query.
    def missing_version(name):
        raise cli_module.metadata.PackageNotFoundError(name)

    def broken_disk(path):
        raise OSError("disk query failed")

    with monkeypatch.context() as patch:
        patch.setattr(cli_module.metadata, "version", missing_version)
        patch.setattr(cli_module.shutil, "disk_usage", broken_disk)
        code, out_text, _ = cli("doctor", capsys=capsys)
    assert code == 0
    assert "Docling: not installed" in out_text
    assert "Disk free: 0.0 GiB" in out_text

    # A file whose format cannot be detected is a usage error.
    unknown = write(cli.tmp / "mystery.bin", bytes(range(256)) * 4)
    code, _, err = cli("capabilities", str(unknown), capsys=capsys)
    assert code == 2
    assert "Cannot detect format" in err

    # No capability matches the filter.
    code, payload, _ = cli.json(
        capsys, "capabilities", "--source", "zip", "--target", "mp3", "--json"
    )
    assert code == 0 and payload["capabilities"] == []
    code, out_text, _ = cli(
        "capabilities", "--source", "zip", "--target", "mp3", capsys=capsys
    )
    assert code == 0
    assert "No capabilities match." in out_text

    # Inspect with an unknown format and non-JSON output.
    code, out_text, _ = cli("inspect", str(unknown), capsys=capsys)
    assert code == 0
    assert "Format: unknown" in out_text
    assert "no usable target" in out_text

    # Inspect text output with targets and the capability note.
    md = make_md(cli.tmp / "note.md")
    code, out_text, _ = cli("inspect", str(md), capsys=capsys)
    assert code == 0
    assert "TARGET" in out_text
    code, out_text, _ = cli(
        "capabilities", "--source", "png", "--target", "bmp", capsys=capsys
    )
    assert code == 0 and "unavailable = required tool is missing" in out_text

    # Duplicate targets from several adapters are shown once.
    from types import SimpleNamespace

    from omnifile.models import CapabilityStatus, Lossiness, OperationKind

    def dup_caps(*, source=None, target=None):
        def cap(adapter):
            return SimpleNamespace(
                source_format=FormatId.PNG,
                target_format=FormatId.BMP,
                operation_kind=OperationKind.BINARY_CONVERSION,
                adapter_id=adapter,
                lossiness=Lossiness.LOSSLESS,
                status=CapabilityStatus.SUPPORTED,
                verified=True,
            )

        return [cap("pillow"), cap("other")]

    fake_registry = SimpleNamespace(capabilities_for=dup_caps, probes=dict)
    with monkeypatch.context() as patch:
        patch.setattr(cli_module, "_registry", lambda settings: fake_registry)
        code, out_text, _ = cli(
            "inspect", str(make_png(cli.tmp / "dup.png")), capsys=capsys
        )
    assert code == 0
    assert out_text.count("pillow") == 1

    # Convert non-JSON prints detection warnings.
    png_as_docx = make_png(cli.tmp / "fake.docx")
    code, out_text, _ = cli(
        "convert",
        str(png_as_docx),
        "--to",
        "bmp",
        "-o",
        str(cli.tmp / "fake.bmp"),
        capsys=capsys,
    )
    assert code == 0
    assert "WARNING [FORMAT_MISMATCH]" in out_text

    # Batch exit code and text printer branches.
    assert cli_module._batch_exit_code(SimpleNamespace(status=JobStatus.CANCELLED)) == 7
    assert cli_module._batch_exit_code(SimpleNamespace(status=JobStatus.FAILED)) == 4
    with_error = ConversionResult(
        job_id="j",
        status=JobStatus.FAILED,
        errors=[ErrorInfo(code="INVALID_INPUT", message="missing input")],
    )
    empty = ConversionResult(job_id="j", status=JobStatus.FAILED)
    summary = BatchSummary(
        job_id="j",
        status=JobStatus.FAILED,
        total=2,
        failed=2,
        items=[with_error, empty],
    )
    cli_module._print_batch(summary, False)
    text = capsys.readouterr().out
    assert "error: missing input" in text

    # Jobs list with an empty store and jobs show text output.
    fresh = cli.tmp / "fresh.sqlite"
    from omnifile.cli import main as cli_main

    config = cli.tmp / "fresh-config.json"
    write(config, json.dumps({"storage": {"db_path": str(fresh)}}))
    code = cli_main(["--config", str(config), "jobs", "list"])
    out_text = capsys.readouterr().out
    assert code == 0 and "No jobs." in out_text

    source = make_png(cli.tmp / "photo.png")
    code, payload, _ = cli.json(
        capsys,
        "convert",
        str(source),
        "--to",
        "bmp",
        "-o",
        str(cli.tmp / "photo.bmp"),
        "--json",
    )
    assert code == 0
    job_id = payload["job_id"]
    code, out_text, _ = cli("jobs", "show", job_id, capsys=capsys)
    assert code == 0
    assert "SEQ" in out_text and job_id in out_text

    code, payload, _ = cli.json(capsys, "jobs", "cancel", job_id, "--json")
    assert code == 4
    assert payload == {"job_id": job_id, "cancel_requested": False}

    # Report without a report file shows the store state.
    report = cli.tmp / "artifacts" / "reports" / f"{job_id}.json"
    assert report.is_file()
    report.unlink()
    code, out_text, _ = cli("report", job_id, capsys=capsys)
    assert code == 0
    assert "No report file on disk" in out_text
    code, payload, _ = cli.json(capsys, "report", job_id, "--json")
    assert code == 0
    assert payload["job"]["id"] == job_id

    # Batch report text output shows the manifest path.
    batch_out = cli.tmp / "batch-print-out"
    batch_in = cli.tmp / "batch-print-in"
    batch_in.mkdir()
    make_png(batch_in / "x.png")
    code, payload, _ = cli.json(
        capsys,
        "batch",
        str(batch_in),
        "--to",
        "bmp",
        "--output-dir",
        str(batch_out),
        "--json",
    )
    assert code == 0
    batch_job = payload["job_id"]
    code, out_text, _ = cli("report", batch_job, capsys=capsys)
    assert code == 0
    assert "Manifest:" in out_text

    # Resume of a batch job prints the batch summary.
    (batch_out / "x.bmp").unlink()
    code, out_text, _ = cli("jobs", "resume", batch_job, capsys=capsys)
    assert code == 0
    assert "Items: total=1 succeeded=1" in out_text
    assert "Manifest:" in out_text

    # Resume prints a single result with outputs and a batch summary.
    out_file = cli.tmp / "photo.bmp"
    out_file.unlink()
    code, out_text, _ = cli("jobs", "resume", job_id, capsys=capsys)
    assert code == 0
    assert "Output:" in out_text and "Report:" in out_text

    # Verify text output prints the failure reason.
    bad = write(cli.tmp / "bad.png", b"not an image")
    code, out_text, _ = cli("verify", str(bad), capsys=capsys)
    assert code == 5
    assert "Passed: False" in out_text
    assert "Error:" in out_text

    # Unknown jobs action is a usage error.
    import argparse

    from omnifile.config import Settings as _Settings

    with pytest.raises(UsageError):
        cli_module.cmd_jobs(
            argparse.Namespace(jobs_action="bogus", json=False), _Settings()
        )

    # Error details of a usage error print in non-JSON mode.
    def usage_with_details(args, settings):
        raise UsageError("bad thing", details={"key": "value"})

    with monkeypatch.context() as patch:
        patch.setattr(cli_module, "cmd_verify", usage_with_details)
        code, out_text, err = cli("verify", str(source), capsys=capsys)
    assert code == 2
    assert "ERROR [USAGE_ERROR]: bad thing" in err
    assert '"key": "value"' in err

    # Console with no reconfigure method is skipped.
    class NoReconfigure:
        def write(self, data):
            return len(data)

        def flush(self):
            pass

    with monkeypatch.context() as patch:
        patch.setattr(cli_module.sys, "stdout", NoReconfigure())
        patch.setattr(cli_module.sys, "stderr", NoReconfigure())
        cli_module._use_utf8_console()

    # SIGTERM handler: skipped without SIGTERM, and the handler interrupts.
    with monkeypatch.context() as patch:
        patch.setattr(cli_module.threading, "current_thread", lambda: "not-main")
        assert cli_module._install_sigterm_handler() is None

    with monkeypatch.context() as patch:
        patch.setattr(cli_module, "signal", SimpleNamespace())
        assert cli_module._install_sigterm_handler() is None

    previous = cli_module._install_sigterm_handler()
    try:
        handler = cli_module.signal.getsignal(cli_module.signal.SIGTERM)
        with pytest.raises(KeyboardInterrupt):
            handler(None, None)
    finally:
        if previous is not None:
            cli_module.signal.signal(cli_module.signal.SIGTERM, previous)
