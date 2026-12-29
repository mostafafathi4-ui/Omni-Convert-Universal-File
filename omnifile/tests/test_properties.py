"""Property and fuzz tests for parsers, paths and option parsing."""

from __future__ import annotations

import os
import socket
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given
from hypothesis import settings as hypothesis_settings
from hypothesis import strategies as st

from omnifile.adapters.archive import safe_member_path
from omnifile.adapters.base import option_bool, option_float, option_int
from omnifile.detection import detect_format
from omnifile.errors import ConversionFailedError, SecurityError
from omnifile.formats import FORMAT_SPECS, extension_for, format_from_name
from omnifile.models import FormatId, JobStatus, WarningInfo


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


@hypothesis_settings(max_examples=120, deadline=None)
@given(
    raw=st.text(max_size=20),
    kind=st.sampled_from(["bool", "int", "float"]),
    use_default=st.booleans(),
)
def test_option_parsers_only_raise_conversion_errors(
    raw: str, kind: str, use_default: bool
) -> None:
    options: dict[str, object] = {} if use_default else {"v": raw}
    try:
        if kind == "bool":
            value = option_bool(options, "v")
            assert isinstance(value, bool)
        elif kind == "int":
            value = option_int(options, "v", minimum=-5, maximum=5)
            assert value is None or (-5 <= value <= 5)
        else:
            value = option_float(options, "v", minimum=-1.5)
            assert value is None or value >= -1.5
    except ConversionFailedError as exc:
        assert exc.details.get("option") == "v"


@hypothesis_settings(
    max_examples=60,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
@given(
    data=st.binary(max_size=128),
    extension=st.sampled_from([".png", ".pdf", ".md", ".json", ".zip", ""]),
)
def test_detection_mismatch_warning_matches_content(
    tmp_path: Path, data: bytes, extension: str
) -> None:
    from omnifile.detection import detect_format as detect

    path = tmp_path / f"sample{extension}"
    path.write_bytes(data)
    result = detect(path)
    mismatches = [w for w in result.warnings if w.code == "FORMAT_MISMATCH"]
    assert not [w for w in result.warnings if not isinstance(w, WarningInfo)]
    if mismatches:
        assert result.format is not None
        assert mismatches[0].details["content"] == result.format.value
        assert mismatches[0].details["extension"] != result.format.value


@hypothesis_settings(
    max_examples=25,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
@given(status=st.sampled_from(list(JobStatus)))
def test_job_cancel_state_machine_contract(tmp_path: Path, status: JobStatus) -> None:
    from uuid import uuid4

    from omnifile.models import OverwritePolicy
    from omnifile.store import JobStore

    job_id = uuid4().hex
    store = JobStore(tmp_path / f"{job_id}.sqlite")
    try:
        store.create_job(
            job_id=job_id,
            kind="single",
            target=FormatId.PNG,
            request_json="{}",
            allow_lossy=False,
            overwrite=OverwritePolicy.ERROR,
            output_dir=None,
            config_hash=None,
        )
        store.update_job(job_id, status=status)
        granted = store.request_cancel(job_id)
        cancellable = status in (
            JobStatus.QUEUED,
            JobStatus.RUNNING,
            JobStatus.VERIFYING,
        )
        assert granted is cancellable
        assert store.is_cancel_requested(job_id) is cancellable
        claimed = store.claim_job(
            job_id,
            owner_pid=os.getpid(),
            owner_host=socket.gethostname(),
            owner_started=None,
        )
        assert claimed.status == JobStatus.RUNNING
        assert claimed.cancel_requested is False
    finally:
        store.close()


def test_bad_numeric_options_keep_the_parse_error_cause() -> None:
    for call in (
        lambda: option_int({"n": "abc"}, "n"),
        lambda: option_float({"x": "fast"}, "x"),
    ):
        with pytest.raises(ConversionFailedError) as info:
            call()
        assert isinstance(info.value.__cause__, (TypeError, ValueError))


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


def test_detection_is_metamorphic_over_extension(tmp_path: Path) -> None:
    """Same bytes under different names give the same content format."""
    from PIL import Image

    from omnifile.detection import detect_format as detect

    image = tmp_path / "source.png"
    Image.new("RGB", (8, 8), "white").save(image)
    data = image.read_bytes()
    results = {}
    for name in ("a.png", "a.jpg", "a.dat", "a"):
        path = tmp_path / name
        path.write_bytes(data)
        results[name] = detect(path)
    assert {r.format for r in results.values()} == {FormatId.PNG}
    assert not results["a.png"].warnings
    assert not results["a.dat"].warnings
    assert not results["a"].warnings
    assert [w.code for w in results["a.jpg"].warnings] == ["FORMAT_MISMATCH"]
