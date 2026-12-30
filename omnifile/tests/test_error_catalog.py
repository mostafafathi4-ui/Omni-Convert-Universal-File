"""ERROR_CATALOG.md cross-check against the public API and CLI (H12-T04)."""

from __future__ import annotations

import inspect
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from omnifile import cli, errors
from omnifile.errors import OmniFileError
from omnifile.models import ConversionResult, ErrorInfo, JobStatus
from omnifile.runner import exit_code_for_result
from tests.helpers import make_encrypted_pdf, make_png, write

REPO = Path(__file__).resolve().parents[1]
CATALOG = REPO.parent / "docs" / "ERROR_CATALOG.md"
SENTINEL_MARK = "SENTINEL-" + "9f3a56"


def catalog_rows() -> dict[str, tuple[str, int, bool]]:
    rows: dict[str, tuple[str, int, bool]] = {}
    in_table = False
    for line in CATALOG.read_text(encoding="utf-8").splitlines():
        if line.startswith("| Code | Class | Exit | Retryable |"):
            in_table = True
            continue
        if not in_table:
            continue
        if not line.startswith("|"):
            break
        if line.startswith("| ---"):
            continue
        cells = [cell.strip().strip("`") for cell in line.strip("|").split("|")]
        code, class_name, exit_code, retryable = cells[:4]
        rows[code] = (class_name, int(exit_code), retryable == "yes")
    return rows


def error_classes() -> list[type[OmniFileError]]:
    found = []
    for _, item in inspect.getmembers(errors, inspect.isclass):
        if (
            issubclass(item, OmniFileError)
            and item is not OmniFileError
            and item.__module__ == "omnifile.errors"
        ):
            found.append(item)
    return found


def test_every_error_class_matches_catalog() -> None:
    rows = catalog_rows()
    assert rows, "ERROR_CATALOG error table was not parsed"
    for cls in error_classes():
        assert cls.code in rows, f"{cls.__name__} code {cls.code} not in catalog"
        class_name, exit_code, retryable = rows[cls.code]
        assert class_name == cls.__name__
        assert cls.exit_code == exit_code, cls.code
        assert cls.retryable == retryable, cls.code
        instance = cls("probe")
        assert instance.exit_code == exit_code
        assert instance.retryable == retryable
        info = instance.to_error_info()
        assert info["code"] == cls.code
        assert info["message"] == "probe"
        assert info["retryable"] == retryable
        assert isinstance(info["details"], dict)


def test_error_catalog_codes_are_all_mapped() -> None:
    rows = catalog_rows()
    class_codes = {cls.code for cls in error_classes()}
    # INTERNAL_ERROR is produced by the CLI catch-all for unexpected errors.
    assert set(rows) - class_codes == {"INTERNAL_ERROR"}
    for code, (_, exit_code, _) in rows.items():
        result = ConversionResult(
            job_id="job",
            status=JobStatus.FAILED,
            errors=[ErrorInfo(code=code, message="x")],
        )
        assert exit_code_for_result(result) == exit_code, code


def _run(tmp_path: Path, *args: str, config: Path | None = None):
    env = os.environ.copy()
    for key in list(env):
        if key.startswith("OMNIFILE"):
            env.pop(key)
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    empty_bin = tmp_path / "emptybin"
    empty_bin.mkdir(exist_ok=True)
    for name, folder in (
        ("XDG_CACHE_HOME", "cache"),
        ("XDG_DATA_HOME", "data"),
        ("XDG_CONFIG_HOME", "config"),
    ):
        (tmp_path / folder).mkdir(exist_ok=True)
        env[name] = str(tmp_path / folder)
    env.update(
        HOME=str(home),
        PATH=str(empty_bin),
        PYTHONPATH=str(REPO / "src"),
        PYTHONIOENCODING="utf-8",
        OMNIFILE_SECRET_TOKEN=SENTINEL_MARK,
    )
    if config is None:
        config = tmp_path / "config.json"
        write(
            config,
            json.dumps(
                {
                    "storage": {
                        "db_path": str(tmp_path / "jobs.sqlite"),
                        "artifacts_dir": str(tmp_path / "artifacts"),
                        "probe_cache_ttl_seconds": 0,
                    },
                    "tools": {
                        name: str(tmp_path / f"missing-{name}")
                        for name in (
                            "soffice",
                            "ebook_convert",
                            "magick",
                            "pandoc",
                            "seven_zip",
                            "ffmpeg",
                            "ffprobe",
                            "ocrmypdf",
                            "tesseract",
                        )
                    },
                }
            ),
        )
    proc = subprocess.run(
        [sys.executable, "-m", "omnifile", "--config", str(config), *args],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )
    combined = proc.stdout + proc.stderr
    assert "Traceback (most recent call last)" not in combined
    assert SENTINEL_MARK not in combined
    return proc


def _job_error(proc) -> tuple[dict, dict]:
    payload = json.loads(proc.stdout)
    assert payload["errors"], payload
    return payload, payload["errors"][0]


def test_cli_exit_codes_for_catalog_scenarios(tmp_path: Path) -> None:
    png = make_png(tmp_path / "image.png")
    blob = write(tmp_path / "blob.bin", bytes(range(256)))
    corrupt = write(tmp_path / "corrupt.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 20)
    locked = make_encrypted_pdf(tmp_path / "locked.pdf")

    # 0: success
    ok = _run(tmp_path, "formats", "list", "--json")
    assert ok.returncode == 0
    assert json.loads(ok.stdout)["formats"]

    # 2: usage error from the public entry point
    usage = _run(tmp_path, "convert", str(png), "--to", "notaformat", "--json")
    assert usage.returncode == 2
    payload = json.loads(usage.stdout)
    assert payload["ok"] is False
    assert payload["error"]["code"] == "USAGE_ERROR"
    assert set(payload["error"]) == {"code", "message", "retryable", "details"}

    # 2: config error
    config_error = _run(
        tmp_path, "doctor", "--json", config=tmp_path / "missing-config.json"
    )
    assert config_error.returncode == 2
    assert json.loads(config_error.stdout)["error"]["code"] == "CONFIG_ERROR"

    # 3: unsupported format
    unsupported_format = _run(tmp_path, "convert", str(blob), "--to", "md", "--json")
    assert unsupported_format.returncode == 3
    _, error = _job_error(unsupported_format)
    assert error["code"] == "UNSUPPORTED_FORMAT"

    # 3: unsupported route
    unsupported_route = _run(tmp_path, "convert", str(png), "--to", "docx", "--json")
    assert unsupported_route.returncode == 3
    _, error = _job_error(unsupported_route)
    assert error["code"] == "UNSUPPORTED_ROUTE"

    # 3: protected PDF is never bypassed
    protected = _run(tmp_path, "convert", str(locked), "--to", "md", "--json")
    assert protected.returncode == 3
    _, error = _job_error(protected)
    assert error["code"] == "PROTECTED_FILE"

    # 4: missing input
    missing = _run(
        tmp_path, "convert", str(tmp_path / "nope.png"), "--to", "bmp", "--json"
    )
    assert missing.returncode == 4
    _, error = _job_error(missing)
    assert error["code"] == "INVALID_INPUT"

    # 4: corrupt input with a valid magic header
    corrupt_run = _run(tmp_path, "convert", str(corrupt), "--to", "bmp", "--json")
    assert corrupt_run.returncode == 4
    _, error = _job_error(corrupt_run)
    assert error["code"] == "CONVERSION_FAILED"

    # 5: verify failure for a truncated output
    verify = _run(tmp_path, "verify", str(corrupt), "--json")
    assert verify.returncode == 5
    assert json.loads(verify.stdout)["passed"] is False

    # 6: output exists with the default error policy
    out = tmp_path / "out.bmp"
    first = _run(tmp_path, "convert", str(png), "--to", "bmp", "-o", str(out), "--json")
    assert first.returncode == 0, first.stderr
    assert out.read_bytes().startswith(b"BM")
    second = _run(
        tmp_path, "convert", str(png), "--to", "bmp", "-o", str(out), "--json"
    )
    assert second.returncode == 6
    _, error = _job_error(second)
    assert error["code"] == "OUTPUT_EXISTS"

    # 6: security violation when output equals input
    same = _run(tmp_path, "convert", str(png), "--to", "bmp", "-o", str(png), "--json")
    assert same.returncode == 6
    _, error = _job_error(same)
    assert error["code"] == "SECURITY_VIOLATION"


def test_cli_keyboard_interrupt_and_internal_error_exit_codes(
    monkeypatch, capsys
) -> None:
    def interrupted(args, settings):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "cmd_formats", interrupted)
    code = cli.main(["formats", "list"])
    captured = capsys.readouterr()
    assert code == 8
    assert "Interrupted." in captured.err

    def crash(args, settings):
        raise RuntimeError("boom")

    monkeypatch.setattr(cli, "cmd_formats", crash)
    code = cli.main(["formats", "list", "--json"])
    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert code == 4
    assert payload["ok"] is False
    assert payload["error"]["code"] == "INTERNAL_ERROR"
    assert "Traceback" not in captured.out + captured.err


def test_cli_cancelled_error_exit_code(tmp_path, monkeypatch, capsys) -> None:
    for name, folder in (
        ("XDG_CACHE_HOME", "cache"),
        ("XDG_DATA_HOME", "data"),
        ("XDG_CONFIG_HOME", "config"),
    ):
        target = tmp_path / folder
        target.mkdir()
        monkeypatch.setenv(name, str(target))

    def cancelled(args, settings):
        raise errors.CancelledError("cancelled by test")

    monkeypatch.setattr(cli, "cmd_formats", cancelled)
    code = cli.main(["formats", "list", "--json"])
    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert code == 7
    assert payload["ok"] is False
    assert payload["error"]["code"] == "CANCELLED"


def test_cli_invalid_arguments_and_empty_option() -> None:
    with pytest.raises(SystemExit) as excinfo:
        cli.build_parser().parse_args(["convert", "a.png"])
    assert excinfo.value.code == 2
    with pytest.raises(errors.UsageError):
        cli._parse_options(["novalue"])
    with pytest.raises(errors.UsageError):
        cli._parse_options(["=x"])
