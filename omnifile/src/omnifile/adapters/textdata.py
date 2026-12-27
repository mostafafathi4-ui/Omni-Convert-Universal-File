"""Text and tabular data adapter: CSV, TSV, JSON and TXT encoding handling.

Uses only the Python standard library. BOM and encoding are handled explicitly.
"""

from __future__ import annotations

import csv
import io
import json
import sys
from pathlib import Path
from typing import Any, ClassVar

from omnifile.adapters.base import (
    Adapter,
    AdapterContext,
    AdapterOutcome,
    build_capability,
    make_probe,
)
from omnifile.errors import ConversionFailedError, InvalidInputError
from omnifile.formats import extension_for
from omnifile.models import (
    AdapterProbe,
    Capability,
    ConversionRequest,
    FormatId,
    Lossiness,
    MetadataPreservation,
    OperationKind,
    RouteStep,
    ValidationEvidence,
    ValidationLevel,
    WarningInfo,
)

PAIRS: list[tuple[FormatId, FormatId]] = [
    (FormatId.CSV, FormatId.TSV),
    (FormatId.TSV, FormatId.CSV),
    (FormatId.CSV, FormatId.JSON),
    (FormatId.TSV, FormatId.JSON),
    (FormatId.JSON, FormatId.CSV),
    (FormatId.JSON, FormatId.TSV),
    (FormatId.TXT, FormatId.TXT),
]


def decode_text(data: bytes, encoding: str | None) -> tuple[str, str]:
    """Decode bytes with an explicit encoding or BOM/UTF-8 detection."""
    if encoding and encoding.lower() != "auto":
        try:
            return data.decode(encoding), encoding
        except (LookupError, UnicodeDecodeError) as exc:
            raise InvalidInputError(
                f"Cannot decode input with encoding {encoding}: {exc}",
                details={"encoding": encoding},
            ) from exc
    if data.startswith(b"\xef\xbb\xbf"):
        return data.decode("utf-8-sig"), "utf-8-sig"
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16"), "utf-16"
    try:
        return data.decode("utf-8"), "utf-8"
    except UnicodeDecodeError as exc:
        raise InvalidInputError(
            "Input is not valid UTF-8. Set the option source_encoding.",
            details={"error": str(exc)},
        ) from exc


def encode_text(text: str, encoding: str, newline: str) -> bytes:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    if newline == "crlf":
        normalized = normalized.replace("\n", "\r\n")
    elif newline == "native":
        normalized = normalized.replace(
            "\n", "\n" if sys.platform != "win32" else "\r\n"
        )
    elif newline != "lf":
        raise ConversionFailedError(
            f"Invalid newline option: {newline!r} (use lf, crlf or native)"
        )
    try:
        return normalized.encode(encoding)
    except (LookupError, UnicodeEncodeError) as exc:
        raise ConversionFailedError(
            f"Cannot encode output with encoding {encoding}: {exc}",
            details={"encoding": encoding},
        ) from exc


def _read_delimited(text: str, delimiter: str) -> list[list[str]]:
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    return [row for row in reader if row]


def _write_delimited(rows: list[list[str]], delimiter: str, newline: str) -> str:
    buffer = io.StringIO()
    writer = csv.writer(
        buffer,
        delimiter=delimiter,
        lineterminator="\r\n" if newline == "crlf" else "\n",
    )
    writer.writerows(rows)
    return buffer.getvalue()


def _rows_to_json(rows: list[list[str]]) -> tuple[list[dict[str, str]], list[str]]:
    warnings: list[str] = []
    if not rows:
        raise InvalidInputError("Tabular input is empty.")
    header = rows[0]
    headers: list[str] = []
    seen: dict[str, int] = {}
    for index, name in enumerate(header):
        base = name.strip() or f"column_{index + 1}"
        if base in seen:
            seen[base] += 1
            base = f"{base}_{seen[base]}"
            warnings.append(f"Duplicate header renamed to {base}.")
        else:
            seen[base] = 0
        headers.append(base)
    records = []
    for row in rows[1:]:
        record = {
            headers[i]: (row[i] if i < len(row) else "") for i in range(len(headers))
        }
        records.append(record)
    return records, warnings


def _json_to_rows(data: Any) -> tuple[list[list[str]], list[str]]:
    warnings: list[str] = []
    if not isinstance(data, list) or not data:
        raise InvalidInputError("JSON input must be a non-empty array.")
    if all(isinstance(item, dict) for item in data):
        headers: list[str] = []
        for item in data:
            for key in item:
                if key not in headers:
                    headers.append(str(key))
        if not headers:
            raise InvalidInputError("JSON objects have no keys.")
        rows = [headers]
        for item in data:
            row: list[str] = []
            for key in headers:
                value = item.get(key, "")
                if isinstance(value, (dict, list)):
                    row.append(json.dumps(value, ensure_ascii=False))
                    if "NESTED_VALUES_STRINGIFIED" not in warnings:
                        warnings.append("NESTED_VALUES_STRINGIFIED")
                elif value is None:
                    row.append("")
                elif isinstance(value, bool):
                    row.append("true" if value else "false")
                else:
                    row.append(str(value))
            rows.append(row)
        return rows, warnings
    if all(isinstance(item, list) for item in data):
        width = max(len(item) for item in data)
        rows = [
            [str(value) for value in item] + [""] * (width - len(item)) for item in data
        ]
        return rows, warnings
    raise InvalidInputError("JSON array items must all be objects or all be arrays.")


class TextDataAdapter(Adapter):
    adapter_id: ClassVar[str] = "textdata"
    display_name: ClassVar[str] = "Python stdlib text/csv/json"

    def probe(self, *, timeout: float | None = None) -> AdapterProbe:
        return make_probe(
            self.adapter_id,
            available=True,
            version=sys.version.split()[0],
            message="Python standard library text handling is available.",
            details={"python": sys.version.split()[0]},
        )

    def capabilities(self, probe: AdapterProbe) -> list[Capability]:
        caps: list[Capability] = []
        if not probe.available:
            return caps
        for source, target in PAIRS:
            if target == FormatId.JSON:
                lossiness = Lossiness.POTENTIALLY_LOSSY
                notes = ["Cell values are stored as strings; quoting style may change."]
            elif source == FormatId.JSON:
                lossiness = Lossiness.POTENTIALLY_LOSSY
                notes = ["Nested JSON values are written as JSON strings in cells."]
            elif source == FormatId.TXT and target == FormatId.TXT:
                lossiness = Lossiness.LOSSLESS
                notes = ["Encoding and newline are normalized."]
            else:
                lossiness = Lossiness.LOSSLESS
                notes = []
            caps.append(
                build_capability(
                    adapter_id=self.adapter_id,
                    engine=self.display_name,
                    engine_version=probe.version,
                    source=source,
                    target=target,
                    operation_kind=OperationKind.BINARY_CONVERSION,
                    lossiness=lossiness,
                    metadata_preservation=MetadataPreservation.PARTIAL,
                    verified=True,
                    priority=9,
                    quality_notes=notes,
                    supported_options=[
                        "source_encoding",
                        "encoding",
                        "newline",
                    ],
                    test_id="tests/test_textdata_adapter.py",
                )
            )
        return caps

    def convert(
        self, request: ConversionRequest, step: RouteStep, ctx: AdapterContext
    ) -> AdapterOutcome:
        options = request.options
        source = step.source_format
        target = step.target_format
        source_encoding = options.get("source_encoding")
        target_encoding = str(options.get("encoding", "utf-8"))
        newline = str(options.get("newline", "lf"))
        data = Path(request.input).read_bytes()
        text, used_encoding = decode_text(data, source_encoding)
        warnings: list[WarningInfo] = []
        metadata: dict[str, Any] = {
            "source_encoding": used_encoding,
            "target_encoding": target_encoding,
        }
        if source == FormatId.TXT and target == FormatId.TXT:
            payload = encode_text(text, target_encoding, newline)
            metadata["lines"] = text.count("\n") + (1 if text else 0)
        elif target == FormatId.JSON:
            delimiter = "," if source == FormatId.CSV else "\t"
            rows = _read_delimited(text, delimiter)
            records, notes = _rows_to_json(rows)
            payload = encode_text(
                json.dumps(records, ensure_ascii=False, indent=2) + "\n",
                target_encoding,
                newline,
            )
            metadata["rows"] = len(records)
            for note in notes:
                warnings.append(WarningInfo(code="HEADER_RENAMED", message=note))
        elif source == FormatId.JSON:
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError as exc:
                raise InvalidInputError(f"Invalid JSON input: {exc}") from exc
            rows, notes = _json_to_rows(parsed)
            delimiter = "," if target == FormatId.CSV else "\t"
            payload = encode_text(
                _write_delimited(rows, delimiter, newline), target_encoding, newline
            )
            metadata["rows"] = len(rows) - 1
            for note in notes:
                warnings.append(
                    WarningInfo(
                        code=note,
                        message="Nested JSON values were written as strings.",
                    )
                )
        else:  # CSV <-> TSV
            delimiter_in = "," if source == FormatId.CSV else "\t"
            delimiter_out = "," if target == FormatId.CSV else "\t"
            rows = _read_delimited(text, delimiter_in)
            if not rows:
                raise InvalidInputError("Tabular input is empty.")
            payload = encode_text(
                _write_delimited(rows, delimiter_out, newline),
                target_encoding,
                newline,
            )
            metadata["rows"] = len(rows) - 1
        out = ctx.workspace / f"output.{extension_for(target)}"
        out.write_bytes(payload)
        return AdapterOutcome(files=[out], warnings=warnings, metadata=metadata)

    def validate(
        self, path: Path, target: FormatId, request: ConversionRequest
    ) -> ValidationEvidence:
        evidence = self._basic_validation(
            path, level=ValidationLevel.REOPEN, validator="textdata"
        )
        if not evidence.passed:
            return evidence
        encoding = str(request.options.get("encoding", "utf-8"))
        try:
            text = path.read_bytes().decode(encoding)
            if target == FormatId.JSON:
                parsed = json.loads(text)
                if not isinstance(parsed, list):
                    evidence.passed = False
                    evidence.details["error"] = "JSON output is not an array"
                else:
                    evidence.details["records"] = len(parsed)
            elif target in (FormatId.CSV, FormatId.TSV):
                delimiter = "," if target == FormatId.CSV else "\t"
                rows = _read_delimited(text, delimiter)
                evidence.details["rows"] = len(rows)
            else:
                evidence.details["lines"] = text.count("\n") + (1 if text else 0)
        except Exception as exc:
            evidence.passed = False
            evidence.details["error"] = str(exc)
        return evidence
