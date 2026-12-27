from __future__ import annotations

import json
from pathlib import Path

from omnifile.models import FormatId, JobStatus
from tests.helpers import make_csv, make_json_array, make_tsv, request, write


def _run(manager, source: Path, target: str, output: Path | None = None, **kwargs):
    if output is None:
        output = source.with_name(source.stem + "." + target)
    return manager.run_file(request(source, target, output, **kwargs))


def test_csv_to_tsv_and_json(manager, tmp_path: Path) -> None:
    csv_file = make_csv(tmp_path / "people.csv")
    tsv_out = tmp_path / "people.tsv"
    result = _run(manager, csv_file, "tsv", tsv_out)
    assert result.status == JobStatus.SUCCEEDED
    assert result.adapter_id == "textdata"
    assert tsv_out.read_text(encoding="utf-8").splitlines()[0] == "name\tage\tcity"
    assert result.outputs[0].validation_passed is True

    json_out = tmp_path / "people.json"
    result = _run(manager, csv_file, "json", json_out)
    assert result.status == JobStatus.SUCCEEDED
    records = json.loads(json_out.read_text(encoding="utf-8"))
    assert records[0] == {"name": "Ali", "age": "30", "city": "Tehran"}
    assert len(records) == 3


def test_json_to_csv_and_tsv(manager, tmp_path: Path) -> None:
    json_file = make_json_array(tmp_path / "people.json")
    csv_out = tmp_path / "people.csv"
    result = _run(manager, json_file, "csv", csv_out)
    assert result.status == JobStatus.SUCCEEDED
    lines = csv_out.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "name,age"
    assert lines[1] == "Ali,30"

    tsv_out = tmp_path / "people.tsv"
    result = _run(manager, json_file, "tsv", tsv_out)
    assert result.status == JobStatus.SUCCEEDED
    assert tsv_out.read_text(encoding="utf-8").splitlines()[0] == "name\tage"


def test_tsv_to_csv(manager, tmp_path: Path) -> None:
    tsv_file = make_tsv(tmp_path / "people.tsv")
    out = tmp_path / "people.csv"
    result = _run(manager, tsv_file, "csv", out)
    assert result.status == JobStatus.SUCCEEDED
    assert out.read_text(encoding="utf-8") == "name,age\nAli,30\nSara,25\n"


def test_txt_encoding_and_newline_normalization(manager, tmp_path: Path) -> None:
    source = tmp_path / "persian.txt"
    source.write_bytes("سلام\r\nline two\r\n".encode("utf-16"))
    out = tmp_path / "out.txt"
    result = manager.run_file(
        request(
            source,
            FormatId.TXT,
            out,
            options={"encoding": "utf-8", "newline": "lf"},
        )
    )
    assert result.status == JobStatus.SUCCEEDED
    assert out.read_bytes() == "سلام\nline two\n".encode()

    crlf_out = tmp_path / "out_crlf.txt"
    result = manager.run_file(
        request(
            source, "txt", crlf_out, options={"encoding": "utf-8", "newline": "crlf"}
        )
    )
    assert result.status == JobStatus.SUCCEEDED
    assert crlf_out.read_bytes() == "سلام\r\nline two\r\n".encode()


def test_unencodable_output_fails_cleanly(manager, tmp_path: Path) -> None:
    source = tmp_path / "persian.txt"
    write(source, "سلام\n")
    out = tmp_path / "out.txt"
    result = manager.run_file(
        request(source, "txt", out, options={"encoding": "ascii"})
    )
    assert result.status == JobStatus.FAILED
    assert result.errors[0].code == "CONVERSION_FAILED"
    assert not out.exists()


def test_invalid_json_input_reports_error(manager, tmp_path: Path) -> None:
    source = write(tmp_path / "broken.json", "[1, 2,")
    out = tmp_path / "out.csv"
    result = manager.run_file(request(source, "csv", out))
    assert result.status == JobStatus.FAILED
    assert result.errors[0].code in ("INVALID_INPUT", "CONVERSION_FAILED")
    assert not out.exists()


def test_nested_json_values_become_strings_with_warning(
    manager, tmp_path: Path
) -> None:
    source = write(
        tmp_path / "nested.json",
        json.dumps([{"id": 1, "tags": ["a", "b"], "meta": {"x": 1}}]),
    )
    out = tmp_path / "out.csv"
    result = manager.run_file(request(source, "csv", out))
    assert result.status == JobStatus.SUCCEEDED
    assert any(w.code == "NESTED_VALUES_STRINGIFIED" for w in result.warnings)
    import csv as csv_module

    rows = list(csv_module.DictReader(out.read_text(encoding="utf-8").splitlines()))
    assert rows[0]["tags"] == '["a", "b"]'
    assert rows[0]["meta"] == '{"x": 1}'
    assert rows[0]["id"] == "1"
