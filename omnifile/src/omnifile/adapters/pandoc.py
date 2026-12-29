"""Pandoc adapter (optional external tool ``pandoc``)."""

from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from omnifile.adapters.base import (
    Adapter,
    AdapterContext,
    AdapterOutcome,
    build_capability,
    first_line,
    make_probe,
    resolve_executable,
    run_tool,
)
from omnifile.detection import detect_format
from omnifile.errors import ConversionFailedError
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

PANDOC_FORMATS = [FormatId.MD, FormatId.HTML, FormatId.DOCX, FormatId.EPUB]
PANDOC_NAMES: dict[FormatId, str] = {
    FormatId.MD: "markdown",
    FormatId.HTML: "html",
    FormatId.DOCX: "docx",
    FormatId.EPUB: "epub",
}


class PandocAdapter(Adapter):
    adapter_id: ClassVar[str] = "pandoc"
    display_name: ClassVar[str] = "Pandoc"

    def probe(self, *, timeout: float | None = None) -> AdapterProbe:
        tool = resolve_executable(self.settings.tools.pandoc, ("pandoc",))
        if tool is None:
            return make_probe(
                self.adapter_id,
                available=False,
                message="Pandoc was not found. Install Pandoc to enable markup conversions.",
            )
        try:
            run = run_tool(
                [str(tool), "--version"],
                timeout=timeout or self.settings.resources.probe_timeout_seconds,
            )
        except Exception as exc:
            return make_probe(
                self.adapter_id,
                available=False,
                path=str(tool),
                message=f"Pandoc was found but did not run: {exc}",
            )
        version = first_line(run.stdout)
        readers: list[str] = []
        writers: list[str] = []
        try:
            readers_run = run_tool(
                [str(tool), "--list-input-formats"],
                timeout=timeout or self.settings.resources.probe_timeout_seconds,
            )
            writers_run = run_tool(
                [str(tool), "--list-output-formats"],
                timeout=timeout or self.settings.resources.probe_timeout_seconds,
            )
            readers = [
                line.strip() for line in readers_run.stdout.splitlines() if line.strip()
            ]
            writers = [
                line.strip() for line in writers_run.stdout.splitlines() if line.strip()
            ]
        except Exception:  # noqa: S110 - optional format list for capability filtering
            pass
        return make_probe(
            self.adapter_id,
            available=True,
            version=version or None,
            path=str(tool),
            message="Pandoc is available.",
            details={"readers": readers, "writers": writers},
        )

    def capabilities(self, probe: AdapterProbe) -> list[Capability]:
        caps: list[Capability] = []
        readers = set(probe.details.get("readers") or [])
        writers = set(probe.details.get("writers") or [])
        for source in PANDOC_FORMATS:
            for target in PANDOC_FORMATS:
                if source == target:
                    continue
                if readers and PANDOC_NAMES[source] not in readers:
                    continue
                if writers and PANDOC_NAMES[target] not in writers:
                    continue
                caps.append(
                    build_capability(
                        adapter_id=self.adapter_id,
                        engine=self.display_name,
                        engine_version=probe.version,
                        source=source,
                        target=target,
                        operation_kind=OperationKind.BINARY_CONVERSION,
                        lossiness=Lossiness.POTENTIALLY_LOSSY,
                        metadata_preservation=MetadataPreservation.PARTIAL,
                        verified=False,
                        priority=25,
                        requires=["Pandoc"],
                        quality_notes=[
                            "Markup/layout details without an equivalent may be dropped."
                        ],
                        test_id="tests/test_optional_adapters.py::test_pandoc_fake_tool_capabilities_and_convert",
                    )
                )
        return caps

    def convert(
        self, request: ConversionRequest, step: RouteStep, ctx: AdapterContext
    ) -> AdapterOutcome:
        tool = resolve_executable(self.settings.tools.pandoc, ("pandoc",))
        if tool is None:
            raise ConversionFailedError(
                "Pandoc is not available.", details={"tool": "pandoc"}
            )
        out = ctx.workspace / f"output.{extension_for(step.target_format)}"
        args = [
            str(tool),
            "-f",
            PANDOC_NAMES[step.source_format],
            "-t",
            PANDOC_NAMES[step.target_format],
            "-o",
            str(out),
            str(Path(request.input).resolve()),
        ]
        if step.target_format in (FormatId.HTML, FormatId.EPUB):
            args.insert(-1, "--standalone")
        ctx.report(f"pandoc {step.source_format.value} -> {step.target_format.value}")
        run_tool(
            args,
            timeout=self.settings.resources.timeout_seconds,
            cancel=ctx.cancel,
        )
        if not out.exists():
            raise ConversionFailedError("Pandoc produced no output file.")
        warnings = [
            WarningInfo(
                code="FORMATTING_LOSS_RISK",
                message=(
                    "Layout, styling or markup without an equivalent in the target "
                    "format can be dropped."
                ),
            )
        ]
        return AdapterOutcome(
            files=[out],
            warnings=warnings,
            metadata={
                "producer": "pandoc",
                "reader": PANDOC_NAMES[step.source_format],
                "formatted": True,
            },
        )

    def validate(
        self, path: Path, target: FormatId, request: ConversionRequest
    ) -> ValidationEvidence:
        evidence = self._basic_validation(
            path, level=ValidationLevel.MAGIC, validator="pandoc"
        )
        if not evidence.passed:
            return evidence
        detection = detect_format(path)
        evidence.details["detected"] = (
            detection.format.value if detection.format else None
        )
        if detection.format != target:
            evidence.passed = False
            evidence.details["error"] = (
                f"expected {target.value}, detected "
                f"{detection.format.value if detection.format else 'unknown'}"
            )
        return evidence
