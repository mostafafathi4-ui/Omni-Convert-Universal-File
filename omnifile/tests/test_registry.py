from __future__ import annotations

from pathlib import Path

from omnifile.config import Settings
from omnifile.models import (
    CapabilityStatus,
    FormatId,
    Lossiness,
    MetadataPreservation,
    OperationKind,
    ValidationLevel,
)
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
            # Probe time and test evidence are separate fields.
            probe = probes[capability.adapter_id]
            assert probe.probed_at
            assert capability.last_probed_at == probe.probed_at
            evidence = capability.test_evidence
            assert evidence is not None
            assert evidence.schema_version == 1
            assert evidence.test_id == capability.test_id
            assert evidence.tool_version == probe.version
            assert evidence.test_os
            assert evidence.python_version
            if evidence.origin == "recorded":
                assert capability.last_verified_at == evidence.recorded_at
            else:
                assert evidence.origin == "declared"
                assert evidence.recorded_at is None
                assert capability.last_verified_at is None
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


def _counting_adapter(adapter, calls: list[str]):
    original = adapter.probe

    def counted(*, timeout=None):
        calls.append(adapter.adapter_id)
        return original(timeout=timeout)

    adapter.probe = counted
    return adapter


def test_probe_cache_respects_ttl_and_corruption(tmp_path: Path) -> None:
    import json
    import time

    from omnifile.adapters.pandoc import PandocAdapter

    cache_dir = tmp_path / "cache"
    settings = Settings(storage={"probe_cache_ttl_seconds": 3600})
    calls: list[str] = []
    adapter = _counting_adapter(PandocAdapter(settings), calls)
    first = CapabilityRegistry(
        settings, adapters=[adapter], use_cache=True, cache_dir=cache_dir
    )
    first.probe_all()
    assert len(calls) == 1

    # A fresh entry is reused without a new probe.
    second_adapter = _counting_adapter(PandocAdapter(settings), calls)
    second = CapabilityRegistry(
        settings, adapters=[second_adapter], use_cache=True, cache_dir=cache_dir
    )
    second.probe_all()
    assert len(calls) == 1

    # An expired entry causes a fresh probe.
    cache_file = cache_dir / "probes.json"
    payload = json.loads(cache_file.read_text(encoding="utf-8"))
    for entry in payload["adapters"].values():
        entry["time"] = time.time() - 7200
    cache_file.write_text(json.dumps(payload), encoding="utf-8")
    third_adapter = _counting_adapter(PandocAdapter(settings), calls)
    third = CapabilityRegistry(
        settings, adapters=[third_adapter], use_cache=True, cache_dir=cache_dir
    )
    third.probe_all()
    assert len(calls) == 2

    # A corrupt entry is ignored and replaced.
    payload = json.loads(cache_file.read_text(encoding="utf-8"))
    payload["adapters"]["pandoc"]["probe"] = {"bad": True}
    cache_file.write_text(json.dumps(payload), encoding="utf-8")
    fourth_adapter = _counting_adapter(PandocAdapter(settings), calls)
    fourth = CapabilityRegistry(
        settings, adapters=[fourth_adapter], use_cache=True, cache_dir=cache_dir
    )
    fourth.probe_all()
    assert len(calls) == 3
    repaired = json.loads(cache_file.read_text(encoding="utf-8"))
    assert "available" in repaired["adapters"]["pandoc"]["probe"]


def test_probe_cache_is_invalidated_when_tool_path_changes(tmp_path: Path) -> None:
    from omnifile.adapters.pandoc import PandocAdapter

    cache_dir = tmp_path / "cache"
    calls: list[str] = []
    base = Settings(storage={"probe_cache_ttl_seconds": 3600})
    adapter = _counting_adapter(PandocAdapter(base), calls)
    first = CapabilityRegistry(
        base, adapters=[adapter], use_cache=True, cache_dir=cache_dir
    )
    first.probe_all()
    assert len(calls) == 1

    changed = Settings(
        tools={"pandoc": str(tmp_path / "missing-pandoc")},
        storage={"probe_cache_ttl_seconds": 3600},
    )
    changed_adapter = _counting_adapter(PandocAdapter(changed), calls)
    second = CapabilityRegistry(
        changed, adapters=[changed_adapter], use_cache=True, cache_dir=cache_dir
    )
    probe = second.probe_all()["pandoc"]
    assert len(calls) == 2
    assert probe.available is False
    assert probe.path is None or probe.path.endswith("missing-pandoc")


def test_conflicting_capabilities_keep_supported_adapter(tmp_path: Path) -> None:
    from omnifile.adapters.base import Adapter, make_probe
    from omnifile.models import AdapterProbe, Capability

    class FakeAdapter(Adapter):
        adapter_id = "fake"
        display_name = "Fake"

        def probe(self, *, timeout=None) -> AdapterProbe:
            return make_probe(self.adapter_id, available=True, version="1")

        def capabilities(self, probe: AdapterProbe) -> list[Capability]:
            return [
                Capability(
                    capability_id="fake:png:bmp:binary_conversion",
                    source_format=FormatId.PNG,
                    target_format=FormatId.BMP,
                    adapter_id="fake",
                    engine="Fake",
                    operation_kind=OperationKind.BINARY_CONVERSION,
                    lossiness=Lossiness.LOSSLESS,
                    metadata_preservation=MetadataPreservation.PARTIAL,
                    validation_level=ValidationLevel.NONE,
                    verified=False,
                    priority=1,
                )
            ]

        def convert(self, request, step, ctx):  # pragma: no cover - not called
            raise NotImplementedError

        def validate(self, path, target, request):  # pragma: no cover - not called
            raise NotImplementedError

    from omnifile.adapters.image import ImageAdapter

    settings = Settings()
    registry = CapabilityRegistry(
        settings, adapters=[FakeAdapter(settings), ImageAdapter(settings)]
    )
    caps = _all(registry, FormatId.PNG, FormatId.BMP)
    assert len(caps) == 1
    assert caps[0].adapter_id == "pillow"
    assert caps[0].status == CapabilityStatus.SUPPORTED
    assert registry.conflicts == [
        {
            "kept": "pillow:png:bmp:binary_conversion",
            "dropped": "fake:png:bmp:binary_conversion",
        }
    ]


def test_verified_capability_without_test_id_becomes_optional() -> None:
    from omnifile.adapters.base import Adapter, make_probe
    from omnifile.models import Capability

    class NoEvidenceAdapter(Adapter):
        adapter_id = "noevidence"
        display_name = "No Evidence"

        def probe(self, *, timeout=None):
            return make_probe(self.adapter_id, available=True, version="1")

        def capabilities(self, probe):
            return [
                Capability(
                    capability_id="noevidence:png:jpg:binary_conversion",
                    source_format=FormatId.PNG,
                    target_format=FormatId.JPG,
                    adapter_id="noevidence",
                    engine="No Evidence",
                    operation_kind=OperationKind.BINARY_CONVERSION,
                    lossiness=Lossiness.LOSSLESS,
                    metadata_preservation=MetadataPreservation.PARTIAL,
                    validation_level=ValidationLevel.MAGIC,
                    verified=True,
                    test_id=None,
                )
            ]

        def convert(self, request, step, ctx):  # pragma: no cover - not called
            raise NotImplementedError

        def validate(self, path, target, request):  # pragma: no cover - not called
            raise NotImplementedError

    settings = Settings()
    registry = CapabilityRegistry(settings, adapters=[NoEvidenceAdapter(settings)])
    capability = _all(registry, FormatId.PNG, FormatId.JPG)[0]
    assert capability.status == CapabilityStatus.OPTIONAL
    assert capability.verified is False


def test_probe_time_does_not_claim_an_executed_test(
    monkeypatch,
) -> None:
    monkeypatch.setenv("OMNIFILE_TEST_COMMIT", "abc1234")
    from omnifile.adapters.base import Adapter, make_probe
    from omnifile.models import Capability

    class DeclaredAdapter(Adapter):
        adapter_id = "declared"
        display_name = "Declared"

        def probe(self, *, timeout=None):
            return make_probe(self.adapter_id, available=True, version="2.0")

        def capabilities(self, probe):
            return [
                Capability(
                    capability_id="declared:png:jpg:binary_conversion",
                    source_format=FormatId.PNG,
                    target_format=FormatId.JPG,
                    adapter_id="declared",
                    engine="Declared",
                    operation_kind=OperationKind.BINARY_CONVERSION,
                    lossiness=Lossiness.LOSSLESS,
                    metadata_preservation=MetadataPreservation.PARTIAL,
                    validation_level=ValidationLevel.MAGIC,
                    verified=True,
                    test_id="tests/test_registry.py::test_probe_time_does_not_claim_an_executed_test",
                )
            ]

        def convert(self, request, step, ctx):  # pragma: no cover - not called
            raise NotImplementedError

        def validate(self, path, target, request):  # pragma: no cover
            raise NotImplementedError

    settings = Settings()
    registry = CapabilityRegistry(settings, adapters=[DeclaredAdapter(settings)])
    capability = registry.all_capabilities()[0]
    probe = registry.probes()["declared"]
    assert capability.status == CapabilityStatus.SUPPORTED
    assert capability.last_probed_at == probe.probed_at
    assert probe.probed_at is not None
    # A positive probe and a declared test ID do not set test time.
    assert capability.last_verified_at is None
    evidence = capability.test_evidence
    assert evidence is not None
    assert evidence.schema_version == 1
    assert evidence.origin == "declared"
    assert evidence.recorded_at is None
    assert evidence.test_commit == "abc1234"
    assert evidence.tool_version == "2.0"
    assert evidence.test_os
    assert evidence.python_version


def test_recorded_evidence_sets_verified_time() -> None:
    from omnifile.adapters.base import Adapter, make_probe
    from omnifile.models import Capability, CapabilityEvidence

    recorded_at = "2026-12-29T10:00:00Z"

    class RecordedAdapter(Adapter):
        adapter_id = "recorded"
        display_name = "Recorded"

        def probe(self, *, timeout=None):
            return make_probe(self.adapter_id, available=True, version="3.1")

        def capabilities(self, probe):
            return [
                Capability(
                    capability_id="recorded:png:jpg:binary_conversion",
                    source_format=FormatId.PNG,
                    target_format=FormatId.JPG,
                    adapter_id="recorded",
                    engine="Recorded",
                    operation_kind=OperationKind.BINARY_CONVERSION,
                    lossiness=Lossiness.LOSSLESS,
                    metadata_preservation=MetadataPreservation.PARTIAL,
                    validation_level=ValidationLevel.REOPEN,
                    verified=True,
                    test_id="tests/test_registry.py::test_recorded_evidence_sets_verified_time",
                    test_evidence=CapabilityEvidence(
                        test_id="tests/test_registry.py::test_recorded_evidence_sets_verified_time",
                        origin="recorded",
                        test_commit="def5678",
                        test_os="Linux-6.8",
                        python_version="3.12.3",
                        tool_version="3.1",
                        recorded_at=recorded_at,
                    ),
                )
            ]

        def convert(self, request, step, ctx):  # pragma: no cover - not called
            raise NotImplementedError

        def validate(self, path, target, request):  # pragma: no cover
            raise NotImplementedError

    settings = Settings()
    registry = CapabilityRegistry(settings, adapters=[RecordedAdapter(settings)])
    capability = registry.all_capabilities()[0]
    evidence = capability.test_evidence
    assert evidence is not None
    assert evidence.origin == "recorded"
    assert evidence.test_commit == "def5678"
    assert evidence.test_os == "Linux-6.8"
    assert evidence.python_version == "3.12.3"
    assert evidence.recorded_at == recorded_at
    assert capability.last_verified_at == recorded_at
    assert capability.last_probed_at != recorded_at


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
