#!/usr/bin/env python3
"""Coverage-guided fuzz targets for parsers and policy helpers (H14-T02).

Usage (from the omnifile folder, after installing atheris in the venv):
    OMNIFILE_FUZZ_TARGET=detection .venv/bin/python scripts/fuzz_targets.py \
        -max_total_time=30 -max_len=4096 /tmp/corpus-detection

Targets: detection, safe_member_path, seven_zip_listing, options.
"""

from __future__ import annotations

import contextlib
import os
import sys
import tempfile
from pathlib import Path

import atheris

with atheris.instrument_imports():
    from omnifile.adapters.archive import _parse_7z_listing, safe_member_path
    from omnifile.adapters.base import option_bool, option_float, option_int
    from omnifile.detection import detect_format
    from omnifile.errors import OmniFileError

_ROOT = Path(tempfile.mkdtemp(prefix="omnifile-fuzz-root-"))
_EXTENSIONS = ["txt", "pdf", "zip", "md", "json", "html", "png", "bin", "7z", "srt"]


def fuzz_detection(data: bytes) -> None:
    fdp = atheris.FuzzedDataProvider(data)
    payload = fdp.ConsumeBytes(4096)
    ext = fdp.PickValueInList(_EXTENSIONS)
    path = _ROOT / f"input.{ext}"
    path.write_bytes(payload)
    result = detect_format(path)
    if result.format is not None and not result.format.value:
        raise AssertionError("format has no value")
    for warning in result.warnings:
        if not (isinstance(warning.code, str) and warning.code):
            raise AssertionError("warning has no code")


def fuzz_safe_member_path(data: bytes) -> None:
    fdp = atheris.FuzzedDataProvider(data)
    name = fdp.ConsumeUnicodeNoSurrogates(300)
    try:
        target, parts = safe_member_path(name, _ROOT)
    except OmniFileError:
        return
    root = _ROOT.resolve()
    if target != root and root not in target.parents:
        raise AssertionError((name, target))
    if any(part in ("", ".", "..") for part in parts):
        raise AssertionError(("unsafe parts", parts))


def fuzz_seven_zip_listing(data: bytes) -> None:
    fdp = atheris.FuzzedDataProvider(data)
    text = fdp.ConsumeUnicodeNoSurrogates(2048)
    try:
        members = _parse_7z_listing(text)
    except OmniFileError:
        return
    for member in members:
        if member.get("Path") is None:
            raise AssertionError("member without Path")


def fuzz_options(data: bytes) -> None:
    fdp = atheris.FuzzedDataProvider(data)
    key = fdp.PickValueInList(["quality", "crf", "deskew", "flag"])
    raw = fdp.ConsumeUnicodeNoSurrogates(120)
    options = {key: raw}
    for func in (option_bool, option_int, option_float):
        with contextlib.suppress(OmniFileError):
            func(options, key)


TARGETS = {
    "detection": fuzz_detection,
    "safe_member_path": fuzz_safe_member_path,
    "seven_zip_listing": fuzz_seven_zip_listing,
    "options": fuzz_options,
}


def main() -> int:
    target = os.environ.get("OMNIFILE_FUZZ_TARGET", "detection")
    if target not in TARGETS:
        print(f"Unknown target: {target}. Use one of: {', '.join(TARGETS)}")
        return 2
    atheris.Setup(list(sys.argv), TARGETS[target])
    atheris.Fuzz()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
