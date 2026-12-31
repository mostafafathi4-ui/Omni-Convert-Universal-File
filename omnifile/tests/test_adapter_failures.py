"""Adapter failure matrix (H08-T04).

Covers missing executables, invalid binaries, nonzero version exits, malformed
or empty version output, PATH lookup with spaces/Unicode/leading dash in the
folder name (Unicode folder tests are POSIX-only because the .cmd fake-tool
launcher cannot resolve a non-ASCII path on Windows), and isolation of a
failing optional adapter from other routes.
Real child processes are used through the fake-tool launchers.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from omnifile.adapters.calibre import CalibreAdapter
from omnifile.adapters.image import ImageAdapter
from omnifile.adapters.imagemagick import ImageMagickAdapter
from omnifile.adapters.ocr import OcrAdapter
from omnifile.adapters.office import OfficeAdapter
from omnifile.adapters.pandoc import PandocAdapter
from omnifile.config import Settings
from omnifile.models import JobStatus
from omnifile.registry import CapabilityRegistry
from omnifile.runner import JobManager
from tests.fake_tools import python_tool
from tests.helpers import make_md, make_png, request

ADAPTERS = [
    (OfficeAdapter, "soffice"),
    (PandocAdapter, "pandoc"),
    (CalibreAdapter, "ebook_convert"),
    (OcrAdapter, "ocrmypdf"),
    (ImageMagickAdapter, "magick"),
]


def _settings(tmp_path: Path, tools: dict[str, str]) -> Settings:
    return Settings(
        tools=tools,
        storage={
            "db_path": str(tmp_path / "state.sqlite"),
            "artifacts_dir": str(tmp_path / "artifacts"),
            "probe_cache_ttl_seconds": 0,
        },
        resources={"timeout_seconds": 20.0, "probe_timeout_seconds": 3.0},
    )


def _tool_config(key: str, value: str) -> dict[str, str]:
    tools = {key: value}
    if key == "ocrmypdf":
        tools["tesseract"] = value
    return tools


@pytest.mark.parametrize(("adapter_cls", "key"), ADAPTERS)
def test_missing_configured_executable_marks_adapter_unavailable(
    tmp_path: Path, adapter_cls: type, key: str
) -> None:
    missing = str(tmp_path / "definitely-missing-tool")
    probe = adapter_cls(_settings(tmp_path, _tool_config(key, missing))).probe()
    assert probe.available is False
    assert "not found" in probe.message.lower()


@pytest.mark.parametrize(("adapter_cls", "key"), ADAPTERS)
def test_invalid_binary_marks_adapter_unavailable(
    tmp_path: Path, adapter_cls: type, key: str
) -> None:
    bad = tmp_path / "not-a-binary"
    bad.write_text("this is not an executable program\n", encoding="utf-8")
    if os.name != "nt":
        bad.chmod(0o644)
    probe = adapter_cls(_settings(tmp_path, _tool_config(key, str(bad)))).probe()
    assert probe.available is False
    assert (
        "did not run" in probe.message.lower() or "not found" in probe.message.lower()
    )


NONZERO_VERSION = """
import sys
print("fatal: cannot start", file=sys.stderr)
raise SystemExit(7)
"""


@pytest.mark.parametrize(("adapter_cls", "key"), ADAPTERS)
def test_nonzero_version_exit_marks_adapter_unavailable(
    tmp_path: Path, adapter_cls: type, key: str
) -> None:
    tool = python_tool(tmp_path, key, NONZERO_VERSION)
    probe = adapter_cls(_settings(tmp_path, _tool_config(key, str(tool)))).probe()
    assert probe.available is False
    assert "did not run" in probe.message.lower()


EMPTY_VERSION = """
import sys
args = sys.argv[1:]
if args[:1] == ["--version"]:
    raise SystemExit(0)
if args[:1] in (["--list-input-formats"], ["--list-output-formats"]):
    raise SystemExit(0)
print("", end="")
"""


@pytest.mark.parametrize(
    ("adapter_cls", "key"),
    [
        (OfficeAdapter, "soffice"),
        (PandocAdapter, "pandoc"),
        (CalibreAdapter, "ebook_convert"),
    ],
)
def test_empty_version_output_is_tolerated(
    tmp_path: Path, adapter_cls: type, key: str
) -> None:
    tool = python_tool(tmp_path, key, EMPTY_VERSION)
    probe = adapter_cls(_settings(tmp_path, _tool_config(key, str(tool)))).probe()
    assert probe.available is True
    assert probe.version is None


WEIRD_VERSION = """
import sys
if sys.argv[1:2] == ["--version"]:
    print("not a version string at all")
"""


def test_nonstandard_version_string_is_recorded_without_claiming_a_version(
    tmp_path: Path,
) -> None:
    tool = python_tool(tmp_path, "soffice", WEIRD_VERSION)
    probe = OfficeAdapter(_settings(tmp_path, {"soffice": str(tool)})).probe()
    assert probe.available is True
    assert probe.version == "not a version string at all"


PANDOC_VERSION_ONLY = """
import sys
if sys.argv[1:2] == ["--version"]:
    print("pandoc 9.9 fake")
    raise SystemExit(0)
if sys.argv[1:2] in (["--list-input-formats"], ["--list-output-formats"]):
    print("markdown")
    raise SystemExit(0)
raise SystemExit(0)
"""


def test_tool_path_with_spaces_and_leading_dash(tmp_path: Path) -> None:
    folder = tmp_path / "- tool folder with space"
    folder.mkdir()
    tool = python_tool(folder, "pandoc", PANDOC_VERSION_ONLY)
    settings = _settings(tmp_path, {"pandoc": str(tool)})
    probe = PandocAdapter(settings).probe()
    assert probe.available is True
    assert probe.version == "pandoc 9.9 fake"


@pytest.mark.skipif(
    os.name == "nt",
    reason=(
        "The .cmd fake-tool launcher cannot resolve a non-ASCII folder on "
        "Windows; Unicode input paths are covered by test_security.py and runner tests"
    ),
)
def test_tool_path_with_unicode_folder(tmp_path: Path) -> None:
    folder = tmp_path / "ابزار ها"  # noqa: RUF001
    folder.mkdir()
    tool = python_tool(folder, "pandoc", PANDOC_VERSION_ONLY)
    settings = _settings(tmp_path, {"pandoc": str(tool)})
    probe = PandocAdapter(settings).probe()
    assert probe.available is True
    assert probe.version == "pandoc 9.9 fake"


def test_path_lookup_finds_tool_in_folder_with_spaces(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "tool folder"
    folder.mkdir()
    python_tool(folder, "soffice", WEIRD_VERSION)
    monkeypatch.setenv("PATH", str(folder))
    settings = _settings(tmp_path, {})
    probe = OfficeAdapter(settings).probe()
    assert probe.available is True
    assert probe.path is not None
    assert str(folder) in probe.path


@pytest.mark.skipif(
    os.name == "nt",
    reason=(
        "The .cmd fake-tool launcher cannot resolve a non-ASCII folder on "
        "Windows; Unicode input paths are covered by test_security.py and runner tests"
    ),
)
def test_path_lookup_finds_tool_in_unicode_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "ابزار ها"  # noqa: RUF001
    folder.mkdir()
    python_tool(folder, "soffice", WEIRD_VERSION)
    monkeypatch.setenv("PATH", str(folder))
    settings = _settings(tmp_path, {})
    probe = OfficeAdapter(settings).probe()
    assert probe.available is True
    assert probe.path is not None
    assert str(folder) in probe.path


FAILING_PANDOC = """
import sys
if sys.argv[1:2] == ["--version"]:
    print("pandoc 9.9 fake")
    raise SystemExit(0)
if sys.argv[1:2] in (["--list-input-formats"], ["--list-output-formats"]):
    print("markdown\\nhtml")
    raise SystemExit(0)
print("conversion failed: invalid input", file=sys.stderr)
raise SystemExit(2)
"""


def test_failing_adapter_route_does_not_break_other_routes(tmp_path: Path) -> None:
    tool = python_tool(tmp_path, "pandoc", FAILING_PANDOC)
    settings = _settings(tmp_path, {"pandoc": str(tool)})
    registry = CapabilityRegistry(
        settings, adapters=[PandocAdapter(settings), ImageAdapter(settings)]
    )
    registry.probe_all()
    assert registry.probes()["pandoc"].available is True
    with JobManager(settings, registry=registry) as manager:
        md = make_md(tmp_path / "notes.md")
        html = tmp_path / "notes.html"
        failed = manager.run_file(request(md, "html", html))
        assert failed.status == JobStatus.FAILED
        assert failed.errors and failed.errors[0].code != "INTERNAL_ERROR"
        assert not html.exists()

        png = make_png(tmp_path / "source.png")
        bmp = tmp_path / "source.bmp"
        ok = manager.run_file(request(png, "bmp", bmp))
        assert ok.status == JobStatus.SUCCEEDED
        assert bmp.exists()
