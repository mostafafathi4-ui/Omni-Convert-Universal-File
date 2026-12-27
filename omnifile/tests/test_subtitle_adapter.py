from __future__ import annotations

from pathlib import Path

import pysubs2

from omnifile.models import JobStatus
from omnifile.runner import exit_code_for_result
from tests.helpers import make_srt, request


def test_srt_to_vtt_keeps_cues_and_unicode(manager, tmp_path: Path) -> None:
    source = make_srt(tmp_path / "subs.srt")
    vtt = tmp_path / "subs.vtt"
    result = manager.run_file(request(source, "vtt", vtt))
    assert result.status == JobStatus.SUCCEEDED
    assert vtt.read_text(encoding="utf-8").lstrip().startswith("WEBVTT")
    subs = pysubs2.load(str(vtt), encoding="utf-8")
    assert len(subs.events) == 3
    texts = [event.plaintext for event in subs.events]
    assert texts[0] == "Hello world"
    assert "سلام دنیا" in texts[1]
    assert subs.events[0].start == 1000
    assert subs.events[0].end == 3500
    assert subs.events[2].start == 7250


def test_ass_to_srt_is_lossy_and_needs_opt_in(manager, tmp_path: Path) -> None:
    srt = make_srt(tmp_path / "subs.srt")
    ass = tmp_path / "subs.ass"
    assert manager.run_file(request(srt, "ass", ass)).status == JobStatus.SUCCEEDED
    loaded = pysubs2.load(str(ass), encoding="utf-8")
    assert len(loaded.events) == 3
    loaded.styles["Default"].fontsize = 30
    loaded.save(str(ass), format_="ass", encoding="utf-8")

    out = tmp_path / "back.srt"
    blocked = manager.run_file(request(ass, "srt", out))
    assert blocked.status == JobStatus.BLOCKED
    assert blocked.errors[0].code == "UNSUPPORTED_ROUTE"
    assert exit_code_for_result(blocked) == 3

    result = manager.run_file(request(ass, "srt", out, allow_lossy=True))
    assert result.status == JobStatus.SUCCEEDED
    assert result.lossiness.value == "lossy"
    assert any(w.code == "STYLING_LOST" for w in result.warnings)
    reloaded = pysubs2.load(str(out), encoding="utf-8")
    assert len(reloaded.events) == 3
    assert reloaded.events[0].plaintext == "Hello world"
    assert "سلام دنیا" in reloaded.events[1].plaintext


def test_encoding_option_and_ssa(manager, tmp_path: Path) -> None:
    source = make_srt(tmp_path / "subs.srt")
    out = tmp_path / "subs.ssa"
    result = manager.run_file(
        request(source, "ssa", out, options={"encoding": "utf-16"})
    )
    assert result.status == JobStatus.SUCCEEDED
    reloaded = pysubs2.load(str(out), encoding="utf-16")
    assert len(reloaded.events) == 3
    assert "سلام دنیا" in reloaded.events[1].plaintext

    vtt = tmp_path / "subs.vtt"
    manager.run_file(request(source, "vtt", vtt))
    back = tmp_path / "back.srt"
    result = manager.run_file(request(vtt, "srt", back))
    assert result.status == JobStatus.SUCCEEDED
    assert len(pysubs2.load(str(back), encoding="utf-8").events) == 3


def test_empty_subtitle_file_fails(manager, tmp_path: Path) -> None:
    source = tmp_path / "empty.srt"
    source.write_text("1\n00:00:01,000 --> 00:00:02,000\n\n", encoding="utf-8")
    out = tmp_path / "out.vtt"
    result = manager.run_file(request(source, "vtt", out))
    assert result.status == JobStatus.FAILED
    assert result.errors[0].code == "CONVERSION_FAILED"
    assert not out.exists()
