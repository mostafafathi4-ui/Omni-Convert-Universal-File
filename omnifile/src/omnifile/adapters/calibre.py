"""Calibre ``ebook-convert`` adapter (optional external tool)."""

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

CALIBRE_PAIRS: list[tuple[FormatId, FormatId, Lossiness]] = [
    (FormatId.EPUB, FormatId.MOBI, Lossiness.POTENTIALLY_LOSSY),
    (FormatId.EPUB, FormatId.AZW3, Lossiness.POTENTIALLY_LOSSY),
    (FormatId.MOBI, FormatId.EPUB, Lossiness.POTENTIALLY_LOSSY),
    (FormatId.AZW3, FormatId.EPUB, Lossiness.POTENTIALLY_LOSSY),
    (FormatId.PDF, FormatId.EPUB, Lossiness.LOSSY),
    (FormatId.PDF, FormatId.MOBI, Lossiness.LOSSY),
    (FormatId.PDF, FormatId.AZW3, Lossiness.LOSSY),
]


class CalibreAdapter(Adapter):
    adapter_id: ClassVar[str] = "calibre"
    display_name: ClassVar[str] = "Calibre ebook-convert"

    def probe(self, *, timeout: float | None = None) -> AdapterProbe:
        tool = resolve_executable(
            self.settings.tools.ebook_convert, ("ebook-convert", "ebook-convert.exe")
        )
        if tool is None:
            return make_probe(
                self.adapter_id,
                available=False,
                message="Calibre ebook-convert was not found. Install Calibre to enable ebook conversions.",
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
                message=f"ebook-convert was found but did not run: {exc}",
            )
        return make_probe(
            self.adapter_id,
            available=True,
            version=first_line(run.stdout) or first_line(run.stderr) or None,
            path=str(tool),
            message="Calibre ebook-convert is available.",
        )

    def capabilities(self, probe: AdapterProbe) -> list[Capability]:
        caps: list[Capability] = []
        for source, target, lossiness in CALIBRE_PAIRS:
            notes = []
            if source == FormatId.PDF:
                notes.append(
                    "PDF to ebook conversion is high risk and needs --allow-lossy."
                )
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
                    verified=False,
                    priority=25,
                    requires=["Calibre"],
                    quality_notes=notes,
                    test_id="tests/test_optional_adapters.py::test_calibre_fake_tool_epub_to_mobi",
                )
            )
        return caps

    def convert(
        self, request: ConversionRequest, step: RouteStep, ctx: AdapterContext
    ) -> AdapterOutcome:
        tool = resolve_executable(
            self.settings.tools.ebook_convert, ("ebook-convert", "ebook-convert.exe")
        )
        if tool is None:
            raise ConversionFailedError(
                "Calibre ebook-convert is not available.",
                details={"tool": "ebook-convert"},
            )
        out = ctx.workspace / f"output.{extension_for(step.target_format)}"
        ctx.report(f"ebook-convert -> {step.target_format.value}")
        run_tool(
            [str(tool), str(Path(request.input).resolve()), str(out)],
            timeout=self.settings.resources.timeout_seconds,
            cancel=ctx.cancel,
        )
        if not out.exists():
            raise ConversionFailedError("ebook-convert produced no output file.")
        warnings: list[WarningInfo] = []
        if step.source_format == FormatId.PDF:
            warnings.append(
                WarningInfo(
                    code="EBOOK_LAYOUT_RISK",
                    message=(
                        "PDF to ebook conversion is high risk; reflow can lose page "
                        "layout and styling."
                    ),
                )
            )
        return AdapterOutcome(
            files=[out],
            warnings=warnings,
            metadata={
                "producer": "calibre",
                "warning_codes": [w.code for w in warnings],
            },
        )

    def validate(
        self, path: Path, target: FormatId, request: ConversionRequest
    ) -> ValidationEvidence:
        evidence = self._basic_validation(
            path, level=ValidationLevel.MAGIC, validator="calibre"
        )
        if not evidence.passed:
            return evidence
        head = path.open("rb").read(128)
        if target in (FormatId.MOBI, FormatId.AZW3) and b"BOOKMOBI" in head:
            evidence.details["detected"] = "mobi/azw3 (BOOKMOBI)"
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
