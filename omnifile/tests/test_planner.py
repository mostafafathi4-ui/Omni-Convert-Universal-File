from __future__ import annotations

from pathlib import Path

from hypothesis import given
from hypothesis import settings as hypothesis_settings
from hypothesis import strategies as st

from omnifile.models import (
    Capability,
    CapabilityStatus,
    FormatId,
    Lossiness,
    MetadataPreservation,
    OperationKind,
)
from omnifile.planner import (
    aggregate_lossiness,
    aggregate_metadata,
    estimate_route,
    plan_route,
)


class StubRegistry:
    def __init__(self, capabilities: list[Capability]) -> None:
        self._capabilities = capabilities

    def all_capabilities(self) -> list[Capability]:
        return list(self._capabilities)


def cap(
    source: FormatId,
    target: FormatId,
    *,
    adapter: str = "a",
    status: CapabilityStatus = CapabilityStatus.SUPPORTED,
    lossiness: Lossiness = Lossiness.LOSSLESS,
    metadata: MetadataPreservation = MetadataPreservation.PARTIAL,
    verified: bool = True,
    priority: int = 50,
    kind: OperationKind = OperationKind.BINARY_CONVERSION,
) -> Capability:
    return Capability(
        capability_id=f"{adapter}:{source.value}:{target.value}:{kind.value}",
        source_format=source,
        target_format=target,
        adapter_id=adapter,
        engine=adapter,
        operation_kind=kind,
        lossiness=lossiness,
        metadata_preservation=metadata,
        verified=verified,
        priority=priority,
        status=status,
    )


def test_route_cost_estimates_and_notes() -> None:
    caps = [
        cap(FormatId.PNG, FormatId.BMP, adapter="s1"),
        cap(FormatId.BMP, FormatId.JPG, adapter="s2"),
    ]
    plan = plan_route(StubRegistry(caps), FormatId.PNG, FormatId.JPG)
    assert plan is not None
    assert plan.estimated_seconds is not None and plan.estimated_seconds > 0
    assert plan.estimated_memory_mb is not None and plan.estimated_memory_mb > 0
    notes = " ".join(plan.cost_notes)
    assert "lossiness" in notes
    assert "metadata preservation" in notes
    assert "steps: 2" in notes
    small = estimate_route(plan.model_copy(deep=True), input_size=1_000)
    large = estimate_route(plan.model_copy(deep=True), input_size=100_000_000)
    assert large.estimated_seconds > small.estimated_seconds
    # Memory estimate is the peak of the steps, not the sum.
    assert large.estimated_memory_mb <= 400


def test_direct_is_preferred_over_two_step() -> None:
    caps = [
        cap(FormatId.PNG, FormatId.JPG, adapter="direct", lossiness=Lossiness.LOSSY),
        cap(FormatId.PNG, FormatId.BMP, adapter="s1"),
        cap(FormatId.BMP, FormatId.JPG, adapter="s2"),
    ]
    plan = plan_route(StubRegistry(caps), FormatId.PNG, FormatId.JPG, allow_lossy=True)
    assert plan is not None
    assert len(plan.steps) == 1
    assert plan.steps[0].adapter_id == "direct"


def test_multi_step_route_and_lossiness_aggregation() -> None:
    caps = [
        cap(FormatId.PNG, FormatId.BMP, adapter="s1"),
        cap(
            FormatId.BMP,
            FormatId.JPG,
            adapter="s2",
            lossiness=Lossiness.LOSSY,
            metadata=MetadataPreservation.PARTIAL,
        ),
        cap(FormatId.PNG, FormatId.BMP, adapter="other", priority=60),
    ]
    registry = StubRegistry(caps)
    plan = plan_route(registry, FormatId.PNG, FormatId.JPG, allow_lossy=True)
    assert plan is not None and plan.allowed
    assert [s.adapter_id for s in plan.steps] == ["s1", "s2"]
    assert plan.lossiness == Lossiness.LOSSY
    assert plan.metadata_preservation == MetadataPreservation.PARTIAL

    blocked = plan_route(registry, FormatId.PNG, FormatId.JPG, allow_lossy=False)
    assert blocked is not None and blocked.allowed is False
    assert "--allow-lossy" in blocked.explanation


def test_unverified_or_unavailable_edges_are_not_used() -> None:
    caps = [
        cap(
            FormatId.PNG, FormatId.BMP, status=CapabilityStatus.OPTIONAL, verified=False
        ),
        cap(
            FormatId.BMP,
            FormatId.TIFF,
            status=CapabilityStatus.OPTIONAL,
            verified=False,
        ),
        cap(FormatId.PNG, FormatId.GIF, status=CapabilityStatus.UNAVAILABLE),
        cap(FormatId.PNG, FormatId.WEBP, status=CapabilityStatus.DISABLED),
    ]
    registry = StubRegistry(caps)
    assert plan_route(registry, FormatId.PNG, FormatId.TIFF) is None
    assert plan_route(registry, FormatId.PNG, FormatId.GIF) is None
    assert plan_route(registry, FormatId.PNG, FormatId.WEBP) is None
    direct = plan_route(registry, FormatId.PNG, FormatId.BMP)
    assert direct is not None
    assert any("optional" in warning for warning in direct.warnings)
    not_allowed = plan_route(
        registry, FormatId.PNG, FormatId.BMP, allow_unverified_direct=False
    )
    assert not_allowed is None


def test_cycles_and_max_hops() -> None:
    caps = [
        cap(FormatId.PNG, FormatId.BMP),
        cap(FormatId.BMP, FormatId.PNG),
        cap(FormatId.BMP, FormatId.TIFF),
        cap(FormatId.TIFF, FormatId.GIF),
    ]
    registry = StubRegistry(caps)
    one_hop = plan_route(registry, FormatId.PNG, FormatId.GIF, max_hops=1)
    assert one_hop is None
    plan = plan_route(registry, FormatId.PNG, FormatId.GIF, max_hops=3)
    assert plan is not None
    assert len(plan.steps) == 3
    visited = [FormatId.PNG] + [step.target_format for step in plan.steps]
    assert len(visited) == len(set(visited))
    assert not plan_route(
        registry, FormatId.PNG, FormatId.GIF, allow_multistep=False, max_hops=3
    )


def test_tie_break_uses_priority_then_adapter_id() -> None:
    caps = [
        cap(FormatId.PNG, FormatId.BMP, adapter="slow", priority=50),
        cap(FormatId.PNG, FormatId.BMP, adapter="fast", priority=10),
        cap(FormatId.PNG, FormatId.TIFF, adapter="b", priority=10),
        cap(FormatId.PNG, FormatId.TIFF, adapter="a", priority=10),
    ]
    registry = StubRegistry(caps)
    first = plan_route(registry, FormatId.PNG, FormatId.BMP)
    assert first is not None and first.steps[0].adapter_id == "fast"
    second = plan_route(registry, FormatId.PNG, FormatId.TIFF)
    assert second is not None and second.steps[0].adapter_id == "a"


def test_direct_lossy_route_needs_explicit_opt_in() -> None:
    caps = [
        cap(
            FormatId.PNG,
            FormatId.JPG,
            adapter="direct",
            lossiness=Lossiness.LOSSY,
        )
    ]
    plan = plan_route(StubRegistry(caps), FormatId.PNG, FormatId.JPG)
    assert plan is not None
    assert plan.allowed is False
    assert "--allow-lossy" in plan.explanation
    allowed = plan_route(
        StubRegistry(caps), FormatId.PNG, FormatId.JPG, allow_lossy=True
    )
    assert allowed is not None and allowed.allowed is True


def test_supported_direct_route_works_without_multistep() -> None:
    caps = [cap(FormatId.PNG, FormatId.JPG, adapter="direct")]
    plan = plan_route(
        StubRegistry(caps),
        FormatId.PNG,
        FormatId.JPG,
        allow_multistep=False,
    )
    assert plan is not None
    assert [step.adapter_id for step in plan.steps] == ["direct"]


def test_multistep_route_never_revisits_a_node() -> None:
    # A round trip back to the source would repeat PNG. No direct self route
    # exists, so the planner must return None instead of a cyclic walk.
    caps = [
        cap(FormatId.PNG, FormatId.BMP, adapter="a"),
        cap(FormatId.BMP, FormatId.PNG, adapter="b"),
    ]
    assert (
        plan_route(StubRegistry(caps), FormatId.PNG, FormatId.PNG, max_hops=2) is None
    )


def test_lossiness_and_metadata_aggregation() -> None:
    assert aggregate_lossiness([]) == Lossiness.UNKNOWN
    assert aggregate_lossiness([Lossiness.LOSSLESS] * 3) == Lossiness.LOSSLESS
    assert (
        aggregate_lossiness([Lossiness.LOSSLESS, Lossiness.POTENTIALLY_LOSSY])
        == Lossiness.POTENTIALLY_LOSSY
    )
    assert (
        aggregate_lossiness([Lossiness.POTENTIALLY_LOSSY, Lossiness.LOSSY])
        == Lossiness.LOSSY
    )
    assert (
        aggregate_lossiness([Lossiness.LOSSLESS, Lossiness.UNKNOWN])
        == Lossiness.UNKNOWN
    )
    assert aggregate_metadata([]) == MetadataPreservation.UNKNOWN
    assert (
        aggregate_metadata([MetadataPreservation.FULL] * 2) == MetadataPreservation.FULL
    )
    assert (
        aggregate_metadata([MetadataPreservation.FULL, MetadataPreservation.PARTIAL])
        == MetadataPreservation.PARTIAL
    )
    assert (
        aggregate_metadata([MetadataPreservation.PARTIAL, MetadataPreservation.NONE])
        == MetadataPreservation.NONE
    )


FORMATS = [FormatId.PNG, FormatId.JPG, FormatId.BMP, FormatId.TIFF, FormatId.GIF]
LOSSES = [Lossiness.LOSSLESS, Lossiness.POTENTIALLY_LOSSY, Lossiness.LOSSY]


@hypothesis_settings(max_examples=120, deadline=None)
@given(
    edges=st.lists(
        st.tuples(
            st.sampled_from(FORMATS),
            st.sampled_from(FORMATS),
            st.sampled_from(LOSSES),
            st.booleans(),
            st.booleans(),
        ),
        max_size=9,
    ),
    source=st.sampled_from(FORMATS),
    target=st.sampled_from(FORMATS),
    allow_lossy=st.booleans(),
    max_hops=st.integers(min_value=1, max_value=4),
)
def test_plan_properties(edges, source, target, allow_lossy, max_hops) -> None:
    capabilities = []
    verified_supported: set[str] = set()
    for index, (a, b, loss, verified, optional) in enumerate(edges):
        if a == b:
            continue
        if verified and not optional:
            verified_supported.add(f"a{index}")
        capabilities.append(
            cap(
                a,
                b,
                adapter=f"a{index}",
                lossiness=loss,
                verified=verified,
                status=(
                    CapabilityStatus.OPTIONAL
                    if optional
                    else CapabilityStatus.SUPPORTED
                ),
            )
        )
    plan = plan_route(
        StubRegistry(capabilities),
        source,
        target,
        allow_lossy=allow_lossy,
        max_hops=max_hops,
    )
    if plan is None:
        return
    assert plan.steps
    assert plan.steps[0].source_format == source
    assert plan.steps[-1].target_format == target
    for previous, current in zip(plan.steps, plan.steps[1:], strict=False):
        assert previous.target_format == current.source_format
    assert len(plan.steps) <= max_hops
    nodes = [source] + [step.target_format for step in plan.steps]
    if len(plan.steps) > 1:
        # A multi-step route is a simple path: no repeated source, intermediate or target.
        assert len(nodes) == len(set(nodes))
        # Multi-step edges are verified supported capabilities only.
        assert all(step.adapter_id in verified_supported for step in plan.steps)
    assert plan.lossiness == aggregate_lossiness(step.lossiness for step in plan.steps)
    if not allow_lossy and plan.lossiness in (Lossiness.LOSSY, Lossiness.UNKNOWN):
        assert plan.allowed is False


def _reference_best_path(
    edges: list[tuple[FormatId, FormatId, Lossiness, str, int]],
    source: FormatId,
    target: FormatId,
    max_hops: int,
) -> tuple[str, ...] | None:
    """Brute-force reference model: best simple path by the documented rank."""
    loss_rank = {
        Lossiness.LOSSLESS: 0,
        Lossiness.POTENTIALLY_LOSSY: 1,
        Lossiness.LOSSY: 2,
        Lossiness.UNKNOWN: 3,
    }
    candidates: list[tuple[tuple, tuple[str, ...]]] = []

    def extend(node: FormatId, visited: set[FormatId], path: list[tuple]) -> None:
        if len(path) >= max_hops:
            return
        for a, b, loss, adapter, priority in edges:
            if a != node or b == node or b in visited:
                continue
            step = (b, loss, adapter, priority)
            new_path = [*path, step]
            if b == target:
                rank = (
                    len(new_path),
                    sum(loss_rank[item[1]] for item in new_path),
                    sum(item[3] for item in new_path),
                    tuple(item[2] for item in new_path),
                )
                candidates.append((rank, tuple(item[2] for item in new_path)))
            else:
                extend(b, visited | {b}, new_path)

    extend(source, {source}, [])
    if not candidates:
        return None
    # Planner rank also includes the estimated time before the priority sum.
    # With the default cost all adapters have the same base time, so the order
    # of (length, loss, priority, adapter tuple) equals the planner order.
    candidates.sort(key=lambda item: item[0])
    return candidates[0][1]


def test_planner_matches_reference_graph() -> None:
    edges_in = [
        (FormatId.PNG, FormatId.BMP, Lossiness.LOSSLESS, "a", 50),
        (FormatId.BMP, FormatId.TIFF, Lossiness.LOSSLESS, "b", 50),
        (FormatId.TIFF, FormatId.GIF, Lossiness.LOSSLESS, "c", 50),
        (FormatId.PNG, FormatId.TIFF, Lossiness.POTENTIALLY_LOSSY, "d", 50),
        (FormatId.BMP, FormatId.GIF, Lossiness.LOSSY, "e", 50),
        (FormatId.PNG, FormatId.GIF, Lossiness.LOSSY, "f", 50),
    ]
    caps = [
        cap(a, b, adapter=adapter, lossiness=loss, priority=priority)
        for a, b, loss, adapter, priority in edges_in
    ]
    registry = StubRegistry(caps)
    for source in FORMATS:
        for target in FORMATS:
            if source == target:
                continue
            for max_hops in (1, 2, 3):
                plan = plan_route(
                    registry, source, target, allow_lossy=True, max_hops=max_hops
                )
                expected = _reference_best_path(edges_in, source, target, max_hops)
                actual = (
                    tuple(step.adapter_id for step in plan.steps)
                    if plan is not None
                    else None
                )
                assert actual == expected, (source, target, max_hops, plan)


def test_real_srt_to_vtt_to_md_route(tmp_path: Path) -> None:
    """The live registry must pick the real SRT -> VTT -> MD multi-step route."""
    from omnifile.adapters.content import DoclingAdapter
    from omnifile.adapters.subtitle import SubtitleAdapter
    from omnifile.config import Settings
    from omnifile.models import JobStatus
    from omnifile.registry import CapabilityRegistry
    from omnifile.runner import JobManager
    from tests.helpers import make_srt, request

    settings = Settings(
        storage={
            "db_path": str(tmp_path / "state.sqlite"),
            "artifacts_dir": str(tmp_path / "artifacts"),
            "probe_cache_ttl_seconds": 0,
        },
        resources={"timeout_seconds": 120.0, "probe_timeout_seconds": 10.0},
    )
    registry = CapabilityRegistry(
        settings,
        adapters=[SubtitleAdapter(settings), DoclingAdapter(settings)],
    )
    registry.probe_all()
    plan = plan_route(registry, FormatId.SRT, FormatId.MD)
    assert plan is not None
    assert plan.allowed is True
    assert [
        (step.source_format, step.target_format, step.adapter_id) for step in plan.steps
    ] == [
        (FormatId.SRT, FormatId.VTT, "pysubs2"),
        (FormatId.VTT, FormatId.MD, "docling"),
    ]
    source = make_srt(tmp_path / "captions.srt")
    output = tmp_path / "captions.md"
    with JobManager(settings, registry=registry) as manager:
        result = manager.run_file(request(source, FormatId.MD, output))
    assert result.status == JobStatus.SUCCEEDED, result.errors
    assert result.route is not None and len(result.route.steps) == 2
    text = output.read_text(encoding="utf-8")
    assert "Hello" in text and "world" in text


def test_plan_route_is_deterministic_under_edge_order() -> None:
    from itertools import permutations

    caps = [
        cap(FormatId.PNG, FormatId.BMP, adapter="b"),
        cap(FormatId.BMP, FormatId.JPG, adapter="c"),
        cap(FormatId.PNG, FormatId.JPG, adapter="d"),
        cap(FormatId.PNG, FormatId.JPG, adapter="e"),
    ]
    plans = []
    for order in permutations(caps):
        plan = plan_route(StubRegistry(list(order)), FormatId.PNG, FormatId.JPG)
        assert plan is not None
        plans.append(tuple(step.adapter_id for step in plan.steps))
    assert len(set(plans)) == 1
