from __future__ import annotations

import pytest
from pydantic import ValidationError

from omnifile.models import (
    SCHEMA_VERSION,
    Capability,
    ConversionRequest,
    ConversionResult,
    FormatId,
    JobStatus,
    Lossiness,
    MetadataPreservation,
    OperationKind,
    RoutePlan,
    RouteStep,
    ValidationLevel,
)


def test_models_round_trip_json() -> None:
    request = ConversionRequest(
        input="in.pdf", target=FormatId.MD, options={"profile": "native"}
    )
    assert ConversionRequest.model_validate_json(request.model_dump_json()) == request
    step = RouteStep(
        adapter_id="docling",
        capability_id="docling:pdf:md:content_extraction",
        source_format=FormatId.PDF,
        target_format=FormatId.MD,
        operation_kind=OperationKind.CONTENT_EXTRACTION,
        lossiness=Lossiness.POTENTIALLY_LOSSY,
        metadata_preservation=MetadataPreservation.PARTIAL,
    )
    plan = RoutePlan(
        source_format=FormatId.PDF,
        target_format=FormatId.MD,
        steps=[step],
        lossiness=Lossiness.POTENTIALLY_LOSSY,
        metadata_preservation=MetadataPreservation.PARTIAL,
    )
    result = ConversionResult(
        job_id="abc",
        status=JobStatus.SUCCEEDED,
        source_format=FormatId.PDF,
        target_format=FormatId.MD,
        validation_level=ValidationLevel.REOPEN,
        route=plan,
    )
    data = result.model_dump(mode="json")
    assert data["schema_version"] == SCHEMA_VERSION
    assert data["status"] == "succeeded"
    assert data["route"]["steps"][0]["adapter_id"] == "docling"
    restored = ConversionResult.model_validate_json(result.model_dump_json())
    assert restored == result


def test_extra_fields_are_rejected() -> None:
    with pytest.raises(ValidationError):
        ConversionRequest(input="a.md", target=FormatId.HTML, unknown=1)


def test_invalid_format_and_status_rejected() -> None:
    with pytest.raises(ValidationError):
        ConversionRequest(input="a.xyz", target="not-a-format")
    with pytest.raises(ValidationError):
        ConversionRequest(input="a.md", target=FormatId.HTML, overwrite="silent")


def test_capability_defaults() -> None:
    capability = Capability(
        capability_id="x:png:jpg:binary_conversion",
        source_format=FormatId.PNG,
        target_format=FormatId.JPG,
        adapter_id="x",
        engine="X",
        operation_kind=OperationKind.BINARY_CONVERSION,
        lossiness=Lossiness.LOSSY,
        metadata_preservation=MetadataPreservation.PARTIAL,
    )
    assert capability.verified is False
    assert capability.status.value == "optional"
    assert capability.direct is True
    assert capability.priority == 50


def test_enum_values_are_stable() -> None:
    assert [item.value for item in JobStatus] == [
        "queued",
        "running",
        "verifying",
        "succeeded",
        "failed",
        "cancelled",
        "interrupted",
        "blocked",
    ]
    assert FormatId.PDF.value == "pdf"
    assert OperationKind.ARCHIVE_OPERATION.value == "archive_operation"
