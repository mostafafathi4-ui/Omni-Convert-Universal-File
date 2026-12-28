"""Property and fuzz tests for parsers, paths and option parsing."""

from __future__ import annotations

from pathlib import Path

from hypothesis import HealthCheck, given
from hypothesis import settings as hypothesis_settings
from hypothesis import strategies as st

from omnifile.adapters.archive import safe_member_path
from omnifile.adapters.base import option_bool, option_float, option_int
from omnifile.detection import detect_format
from omnifile.errors import ConversionFailedError, SecurityError
from omnifile.formats import FORMAT_SPECS, extension_for, format_from_name
from omnifile.models import FormatId


@hypothesis_settings(
    max_examples=60,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
@given(data=st.binary(max_size=256))
def test_detect_format_never_crashes_on_arbitrary_bytes(
    tmp_path: Path, data: bytes
) -> None:
    path = tmp_path / "fuzz.bin"
    path.write_bytes(data)
    result = detect_format(path)
    assert result.format is None or isinstance(result.format, FormatId)
    if not data:
        assert result.format is None


@hypothesis_settings(
    max_examples=80,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
@given(name=st.text(min_size=0, max_size=120))
def test_safe_member_path_never_escapes_destination(tmp_path: Path, name: str) -> None:
    destination = tmp_path / "dest"
    destination.mkdir(exist_ok=True)
    try:
        target, parts = safe_member_path(name, destination)
    except SecurityError:
        return
    root = destination.resolve()
    assert target == root or root in target.parents
    assert "\x00" not in name
    assert not any(part in ("", ".", "..") for part in parts)


@hypothesis_settings(max_examples=80, deadline=None)
@given(fmt=st.sampled_from(list(FormatId)))
def test_every_format_spec_is_self_consistent(fmt: FormatId) -> None:
    spec = FORMAT_SPECS[fmt]
    assert spec.extensions
    assert extension_for(fmt) == spec.extensions[0]
    assert format_from_name(f"sample.{spec.extensions[0]}") == fmt


def test_option_helpers_parse_text_and_reject_bad_values() -> None:
    assert option_bool({}, "flag") is False
    assert option_bool({"flag": "true"}, "flag") is True
    assert option_bool({"flag": "FALSE"}, "flag") is False
    assert option_bool({"flag": "0"}, "flag") is False
    assert option_bool({"flag": "on"}, "flag") is True
    assert option_bool({}, "flag", default=True) is True
    assert option_int({"n": "12"}, "n", minimum=1, maximum=20) == 12
    assert option_int({}, "n", default=7) == 7
    assert option_float({"x": "0.25"}, "x", minimum=0.0) == 0.25
    for call in (
        lambda: option_bool({"flag": "maybe"}, "flag"),
        lambda: option_int({"n": "1.5"}, "n"),
        lambda: option_int({"n": True}, "n"),
        lambda: option_int({"n": 0}, "n", minimum=1),
        lambda: option_int({"n": 30}, "n", maximum=20),
        lambda: option_float({"x": "fast"}, "x"),
        lambda: option_float({"x": -1}, "x", minimum=0.0),
    ):
        try:
            call()
        except ConversionFailedError as exc:
            assert exc.details.get("option")
        else:  # pragma: no cover - the loop must raise for every bad value
            raise AssertionError("bad option value was accepted")
