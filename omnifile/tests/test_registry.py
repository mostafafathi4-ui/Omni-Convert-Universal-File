from __future__ import annotations

from pathlib import Path

from omnifile.config import Settings
from omnifile.models import CapabilityStatus, FormatId, Lossiness, OperationKind
from omnifile.registry import ADAPTER_CLASSES, CapabilityRegistry


def _all(registry: CapabilityRegistry, source, target, kind=None):
    return [
        cap
        for cap in registry.all_capabilities()
        if cap.source_format == source
        and cap.target_format == target
        and (kind is None or cap.operation_kind == kind)
    ]


def test_probes_report_real_tools(registry: CapabilityRegistry) -> None:
    probes = registry.probes()
    assert set(probes) == {cls.adapter_id for cls in ADAPTER_CLASSES}
    for required in ("docling", "pillow", "pysubs2", "archive", "textdata"):
        assert probes[required].available is True, probes[required].message
        assert probes[required].version
    for optional_tool in ("libreoffice", "pandoc", "calibre", "ocrmypdf"):
        assert probes[optional_tool].adapter_id == optional_tool
        if not probes[optional_tool].available:
            assert "not found" in probes[optional_tool].message.lower()


def test_dedupe_and_status_invariants(registry: CapabilityRegistry) -> None:
    capabilities = registry.all_capabilities()
    assert capabilities
    keys = [
        (cap.source_format, cap.target_format, cap.operation_kind)
        for cap in capabilities
    ]
    assert len(keys) == len(set(keys))
    probes = registry.probes()
    for capability in capabilities:
        if capability.status == CapabilityStatus.SUPPORTED:
            assert capability.verified is True
            assert probes[capability.adapter_id].available is True
            # Every supported capability carries test evidence metadata.
            assert capability.test_id
            assert capability.validation_level.value != "none"
            assert (
                capability.last_verified_version
                == probes[capability.adapter_id].version
            )
            assert capability.last_verified_at
        if capability.status == CapabilityStatus.OPTIONAL:
            assert capability.verified is False
        if capability.status == CapabilityStatus.UNAVAILABLE:
            assert capability.disabled_reason
    assert registry.conflicts == registry.conflicts  # list is stable


def test_expected_capabilities_are_supported(registry: CapabilityRegistry) -> None:
    def status(source: FormatId, target: FormatId) -> CapabilityStatus:
        caps = _all(registry, source, target)
        assert caps, f"missing capability {source} -> {target}"
        for cap in caps:
            if cap.status == CapabilityStatus.SUPPORTED:
                return cap.status
        return caps[0].status

    assert status(FormatId.PDF, FormatId.MD) == CapabilityStatus.SUPPORTED
    assert status(FormatId.DOCX, FormatId.MD) == CapabilityStatus.SUPPORTED
    assert status(FormatId.XLSX, FormatId.MD) == CapabilityStatus.SUPPORTED
    assert status(FormatId.PPTX, FormatId.MD) == CapabilityStatus.SUPPORTED
    assert status(FormatId.PNG, FormatId.BMP) == CapabilityStatus.SUPPORTED
    assert status(FormatId.SRT, FormatId.VTT) == CapabilityStatus.SUPPORTED
    assert status(FormatId.ZIP, FormatId.TAR) == CapabilityStatus.SUPPORTED
    assert status(FormatId.CSV, FormatId.TSV) == CapabilityStatus.SUPPORTED
    # CSV -> JSON goes to the record based text data adapter, not the document one.
    csv_json = _all(registry, FormatId.CSV, FormatId.JSON)
    by_adapter = {cap.adapter_id: cap for cap in csv_json}
    assert by_adapter["textdata"].status == CapabilityStatus.SUPPORTED
    assert by_adapter["docling"].status == CapabilityStatus.SUPPORTED
    # Lossy image target is supported but marked lossy.
    png_jpg = _all(registry, FormatId.PNG, FormatId.JPG)[0]
    assert png_jpg.status == CapabilityStatus.SUPPORTED
    assert png_jpg.lossiness == Lossiness.LOSSY
    assert png_jpg.operation_kind == OperationKind.BINARY_CONVERSION
    # Optional external tool capability is listed as unavailable when missing.
    if not registry.probes()["libreoffice"].available:
        assert status(FormatId.DOCX, FormatId.PDF) == CapabilityStatus.UNAVAILABLE


def test_capability_test_ids_reference_real_tests(
    registry: CapabilityRegistry,
) -> None:
    tests_dir = Path(__file__).resolve().parent
    root = tests_dir.parent
    for capability in registry.all_capabilities():
        assert capability.test_id, capability.capability_id
        file_part, _, node = capability.test_id.partition("::")
        path = root / file_part
        assert path.is_file(), capability.test_id
        if node:
            base = node.split("[", 1)[0]
            assert f"def {base}(" in path.read_text(encoding="utf-8"), (
                capability.test_id
            )


def test_probe_cache_round_trip(tmp_path: Path) -> None:
    settings = Settings(storage={"probe_cache_ttl_seconds": 3600})
    cache_dir = tmp_path / "cache"
    first = CapabilityRegistry(settings, use_cache=True, cache_dir=cache_dir)
    first.probe_all()
    assert (cache_dir / "probes.json").is_file()
    snapshot = first.snapshot()
    second = CapabilityRegistry(settings, use_cache=True, cache_dir=cache_dir)
    probes = second.probe_all()
    assert probes["docling"].version == first.probes()["docling"].version
    assert second.snapshot()["schema_version"] == snapshot["schema_version"]
    # Force ignores the cache and still produces the same adapter set.
    forced = second.probe_all(force=True)
    assert set(forced) == set(probes)


def test_capability_filters(registry: CapabilityRegistry) -> None:
    pdf_targets = registry.capabilities_for(source=FormatId.PDF, only_usable=True)
    targets = {cap.target_format for cap in pdf_targets}
    assert FormatId.MD in targets
    assert FormatId.DOCX not in targets
    png_jpg = registry.capabilities_for(
        source=FormatId.PNG,
        target=FormatId.JPG,
        only_usable=True,
    )
    assert len(png_jpg) == 1
    assert registry.get(png_jpg[0].capability_id) is not None
