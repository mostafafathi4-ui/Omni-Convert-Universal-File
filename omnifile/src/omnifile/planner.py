"""Route planner: choose a verified conversion path with clear costs.

Rules (MASTER_PLAN.md section 3.5):
- A direct route is preferred over a multi-step route.
- Multi-step routes use only verified supported edges and have a hop limit.
- Lossiness and metadata loss aggregate over the whole route.
- A lossy or unknown-loss route is not allowed unless the caller opts in.
- Cycles are never part of a route.
"""

from __future__ import annotations

from collections.abc import Iterable

from omnifile.models import (
    Capability,
    CapabilityStatus,
    FormatId,
    Lossiness,
    MetadataPreservation,
    OperationKind,
    RoutePlan,
    RouteStep,
)
from omnifile.registry import CapabilityRegistry

_LOSS_RANK = {
    Lossiness.LOSSLESS: 0,
    Lossiness.POTENTIALLY_LOSSY: 1,
    Lossiness.LOSSY: 2,
    Lossiness.UNKNOWN: 3,
}
_STATUS_RANK = {
    CapabilityStatus.SUPPORTED: 0,
    CapabilityStatus.OPTIONAL: 1,
}
_NEEDS_ALLOW = {Lossiness.LOSSY, Lossiness.UNKNOWN}

# Rough cost model from the recorded benchmark baseline
# (docs/reports/BENCHMARK.md). Values are seconds per MiB of input plus a
# fixed startup, and peak memory in MiB. These are estimates for planning only.
_ADAPTER_COST: dict[str, tuple[float, float, float]] = {
    "docling": (0.10, 0.60, 320.0),
    "ffmpeg": (0.05, 0.40, 120.0),
    "pillow": (0.02, 0.25, 90.0),
    "pysubs2": (0.02, 0.10, 60.0),
    "archive": (0.02, 0.20, 60.0),
    "textdata": (0.02, 0.20, 60.0),
    "libreoffice": (1.50, 0.50, 300.0),
    "pandoc": (0.40, 0.40, 120.0),
    "calibre": (1.50, 0.50, 300.0),
    "ocrmypdf": (2.00, 1.00, 400.0),
    "imagemagick": (0.10, 0.30, 100.0),
}
_DEFAULT_COST = (0.50, 0.50, 200.0)
_METADATA_RANK = {
    MetadataPreservation.FULL: 0,
    MetadataPreservation.PARTIAL: 1,
    MetadataPreservation.NONE: 2,
    MetadataPreservation.UNKNOWN: 3,
}


def _estimate_step(adapter_id: str, input_size: int) -> tuple[float, float]:
    base, per_mb, memory_mb = _ADAPTER_COST.get(adapter_id, _DEFAULT_COST)
    seconds = base + per_mb * (max(input_size, 0) / (1024 * 1024))
    return seconds, memory_mb


def aggregate_lossiness(losses: Iterable[Lossiness]) -> Lossiness:
    values = list(losses)
    if not values:
        return Lossiness.UNKNOWN
    if Lossiness.UNKNOWN in values:
        return Lossiness.UNKNOWN
    if Lossiness.LOSSY in values:
        return Lossiness.LOSSY
    if Lossiness.POTENTIALLY_LOSSY in values:
        return Lossiness.POTENTIALLY_LOSSY
    return Lossiness.LOSSLESS


def aggregate_metadata(values: Iterable[MetadataPreservation]) -> MetadataPreservation:
    items = list(values)
    if not items:
        return MetadataPreservation.UNKNOWN
    if MetadataPreservation.NONE in items:
        return MetadataPreservation.NONE
    if MetadataPreservation.UNKNOWN in items:
        return MetadataPreservation.UNKNOWN
    if MetadataPreservation.PARTIAL in items:
        return MetadataPreservation.PARTIAL
    return MetadataPreservation.FULL


def _step(cap: Capability) -> RouteStep:
    return RouteStep(
        adapter_id=cap.adapter_id,
        capability_id=cap.capability_id,
        source_format=cap.source_format,
        target_format=cap.target_format,
        operation_kind=cap.operation_kind,
        lossiness=cap.lossiness,
        metadata_preservation=cap.metadata_preservation,
        engine=cap.engine,
        engine_version=cap.engine_version,
    )


def _usable_direct(cap: Capability, allow_unverified_direct: bool) -> bool:
    if cap.status == CapabilityStatus.SUPPORTED:
        return True
    return cap.status == CapabilityStatus.OPTIONAL and allow_unverified_direct


def _direct_rank(cap: Capability) -> tuple[int, int, int, int, str]:
    return (
        _STATUS_RANK.get(cap.status, 9),
        _LOSS_RANK[cap.lossiness],
        _METADATA_RANK.get(cap.metadata_preservation, 3),
        cap.priority,
        cap.adapter_id,
    )


def _find_paths(
    edges: list[Capability],
    source: FormatId,
    target: FormatId,
    max_hops: int,
) -> list[list[Capability]]:
    results: list[list[Capability]] = []

    def visit(node: FormatId, path: list[Capability], visited: set[FormatId]) -> None:
        if len(path) >= max_hops:
            return
        for edge in edges:
            if edge.source_format != node:
                continue
            nxt = edge.target_format
            if nxt == node or nxt in visited:
                continue
            path.append(edge)
            if nxt == target:
                results.append(list(path))
            else:
                visited.add(nxt)
                visit(nxt, path, visited)
                visited.discard(nxt)
            path.pop()

    visit(source, [], {source})
    return results


def _path_rank(path: list[Capability]) -> tuple:
    seconds = sum(_estimate_step(edge.adapter_id, 0)[0] for edge in path)
    return (
        len(path),
        sum(_LOSS_RANK[edge.lossiness] for edge in path),
        round(seconds, 4),
        sum(edge.priority for edge in path),
        tuple(edge.adapter_id for edge in path),
    )


def estimate_route(plan: RoutePlan, *, input_size: int = 0) -> RoutePlan:
    """Attach time/memory estimates and cost notes to a route plan."""
    seconds = 0.0
    memory = 0.0
    for step in plan.steps:
        step_seconds, step_memory = _estimate_step(step.adapter_id, input_size)
        seconds += step_seconds
        memory = max(memory, step_memory)
    plan.estimated_seconds = round(seconds, 3)
    plan.estimated_memory_mb = round(memory, 1)
    notes = [
        f"estimated {plan.estimated_seconds:.2f}s and {plan.estimated_memory_mb:.0f} MB peak memory for {input_size} byte input",
        f"lossiness: {plan.lossiness.value}",
        f"metadata preservation: {plan.metadata_preservation.value}",
        f"steps: {len(plan.steps)}",
    ]
    for step in plan.steps:
        if step.adapter_id == "docling" and step.source_format.value in (
            "pdf",
            "docx",
            "html",
            "md",
            "txt",
            "csv",
            "xlsx",
            "pptx",
            "vtt",
        ):
            continue
        notes.append(f"step uses adapter {step.adapter_id}")
    plan.cost_notes = notes
    return plan


def _describe(steps: list[RouteStep]) -> str:
    parts = [
        f"{step.source_format.value}->{step.target_format.value} via {step.adapter_id} "
        f"({step.engine}, {step.operation_kind.value}, {step.lossiness.value})"
        for step in steps
    ]
    return "Route: " + " ; ".join(parts)


def plan_route(
    registry: CapabilityRegistry,
    source: FormatId,
    target: FormatId,
    *,
    allow_lossy: bool = False,
    allow_multistep: bool = True,
    max_hops: int = 2,
    allow_unverified_direct: bool = True,
) -> RoutePlan | None:
    """Return the best route plan, or None when no usable route exists."""
    capabilities = registry.all_capabilities()

    directs = [
        cap
        for cap in capabilities
        if cap.source_format == source
        and cap.target_format == target
        and _usable_direct(cap, allow_unverified_direct)
    ]
    if directs:
        best = min(directs, key=_direct_rank)
        steps = [_step(best)]
        plan = RoutePlan(
            source_format=source,
            target_format=target,
            steps=steps,
            lossiness=best.lossiness,
            metadata_preservation=best.metadata_preservation,
            explanation=_describe(steps),
        )
        if best.status == CapabilityStatus.OPTIONAL:
            plan.warnings.append(
                "This direct route uses an optional adapter that is not covered by "
                "automated tests on this machine."
            )
        if best.quality_notes:
            plan.warnings.extend(best.quality_notes)
        if plan.lossiness in _NEEDS_ALLOW and not allow_lossy:
            plan.allowed = False
            plan.explanation += (
                " This route is lossy or has unknown lossiness and needs explicit "
                "opt-in (--allow-lossy)."
            )
        return estimate_route(plan)

    if not allow_multistep or max_hops < 2:
        return None

    edges = [
        cap
        for cap in capabilities
        if cap.status == CapabilityStatus.SUPPORTED
        and cap.verified
        and cap.source_format != cap.target_format
    ]
    paths = _find_paths(edges, source, target, max_hops)
    if not paths:
        return None
    paths.sort(key=_path_rank)
    chosen = paths[0]
    steps = [_step(edge) for edge in chosen]
    lossiness = aggregate_lossiness(edge.lossiness for edge in chosen)
    metadata = aggregate_metadata(edge.metadata_preservation for edge in chosen)
    plan = RoutePlan(
        source_format=source,
        target_format=target,
        steps=steps,
        lossiness=lossiness,
        metadata_preservation=metadata,
        explanation=_describe(steps),
    )
    if any(edge.operation_kind == OperationKind.CONTENT_EXTRACTION for edge in chosen):
        plan.warnings.append(
            "A multi-step route crosses a content extraction step; the result is normalized content, not a visual copy."
        )
    if lossiness in _NEEDS_ALLOW and not allow_lossy:
        plan.allowed = False
        plan.explanation += (
            " This route is lossy or has unknown lossiness and needs explicit "
            "opt-in (--allow-lossy)."
        )
    return estimate_route(plan)
