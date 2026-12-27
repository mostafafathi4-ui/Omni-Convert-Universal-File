"""Subtitle adapter built on pysubs2."""

from __future__ import annotations

from importlib import metadata
from pathlib import Path
from typing import ClassVar

from omnifile.adapters.base import (
    Adapter,
    AdapterContext,
    AdapterOutcome,
    build_capability,
    make_probe,
)
from omnifile.errors import ConversionFailedError, UnsupportedRouteError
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

SUBTITLE_FORMATS: dict[FormatId, str] = {
    FormatId.SRT: "srt",
    FormatId.ASS: "ass",
    FormatId.SSA: "ssa",
    FormatId.VTT: "vtt",
}


def _available_identifiers() -> set[str]:
    from pysubs2.formats import FORMAT_IDENTIFIER_TO_FORMAT_CLASS

    return set(FORMAT_IDENTIFIER_TO_FORMAT_CLASS)


class SubtitleAdapter(Adapter):
    adapter_id: ClassVar[str] = "pysubs2"
    display_name: ClassVar[str] = "pysubs2"

    def probe(self, *, timeout: float | None = None) -> AdapterProbe:
        try:
            import pysubs2

            version = getattr(pysubs2, "__version__", None) or metadata.version(
                "pysubs2"
            )
            identifiers = sorted(_available_identifiers())
        except Exception as exc:  # pragma: no cover
            return make_probe(
                self.adapter_id,
                available=False,
                message=f"pysubs2 import failed: {exc}",
            )
        return make_probe(
            self.adapter_id,
            available=True,
            version=version,
            message="pysubs2 is available.",
            details={"format_identifiers": identifiers},
        )

    def _supported(self) -> list[FormatId]:
        identifiers = _available_identifiers()
        return [fmt for fmt, ident in SUBTITLE_FORMATS.items() if ident in identifiers]

    def capabilities(self, probe: AdapterProbe) -> list[Capability]:
        caps: list[Capability] = []
        if not probe.available:
            return caps
        supported = self._supported()
        for source in supported:
            for target in supported:
                if source == target:
                    continue
                if source in (FormatId.ASS, FormatId.SSA) and target in (
                    FormatId.SRT,
                    FormatId.VTT,
                ):
                    lossiness = Lossiness.LOSSY
                    notes = ["Styles, positions and override tags are lost."]
                else:
                    lossiness = Lossiness.POTENTIALLY_LOSSY
                    notes = [
                        "Basic cues and timing are kept; advanced styling may change."
                    ]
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
                        priority=20,
                        quality_notes=notes,
                        supported_options=["source_encoding", "encoding"],
                        test_id="tests/test_subtitle_adapter.py",
                    )
                )
        return caps

    def convert(
        self, request: ConversionRequest, step: RouteStep, ctx: AdapterContext
    ) -> AdapterOutcome:
        import pysubs2

        target = step.target_format
        target_ident = SUBTITLE_FORMATS.get(target)
        if target_ident is None or target not in self._supported():
            raise UnsupportedRouteError(
                f"pysubs2 does not support the target format {target.value}."
            )
        source_encoding = str(request.options.get("source_encoding", "utf-8-sig"))
        target_encoding = str(request.options.get("encoding", "utf-8"))
        src = Path(request.input)
        try:
            subs = pysubs2.load(str(src), encoding=source_encoding)
        except UnicodeDecodeError:
            try:
                subs = pysubs2.load(str(src), encoding="utf-8")
            except Exception as exc:
                raise ConversionFailedError(
                    f"pysubs2 cannot read {src.name}: {exc}"
                ) from exc
        except Exception as exc:
            raise ConversionFailedError(
                f"pysubs2 cannot read {src.name}: {exc}"
            ) from exc
        if not [event for event in subs.events if event.plaintext.strip()]:
            raise ConversionFailedError("Subtitle file has no cues with text.")
        out = ctx.workspace / f"output.{extension_for(target)}"
        try:
            subs.save(str(out), format_=target_ident, encoding=target_encoding)
        except Exception as exc:
            raise ConversionFailedError(
                f"pysubs2 cannot write {target.value}: {exc}",
                details={"target": target.value, "error": str(exc)},
            ) from exc
        warnings: list[WarningInfo] = []
        if step.lossiness == Lossiness.LOSSY:
            warnings.append(
                WarningInfo(
                    code="STYLING_LOST",
                    message="Styles and positions that the target format cannot store were dropped.",
                )
            )
        metadata = {
            "cues": len(subs.events),
            "first_start_ms": subs.events[0].start,
            "last_end_ms": subs.events[-1].end,
            "source_encoding": source_encoding,
            "target_encoding": target_encoding,
        }
        return AdapterOutcome(files=[out], warnings=warnings, metadata=metadata)

    def validate(
        self, path: Path, target: FormatId, request: ConversionRequest
    ) -> ValidationEvidence:
        import pysubs2

        evidence = self._basic_validation(
            path, level=ValidationLevel.REOPEN, validator="pysubs2"
        )
        if not evidence.passed:
            return evidence
        target_encoding = str(request.options.get("encoding", "utf-8"))
        try:
            subs = pysubs2.load(str(path), encoding=target_encoding)
            evidence.details["cues"] = len(subs.events)
            if subs.events:
                evidence.details["first_start_ms"] = subs.events[0].start
                evidence.details["last_end_ms"] = subs.events[-1].end
            evidence.details["format_identifier"] = getattr(
                subs, "format", None
            ) or SUBTITLE_FORMATS.get(target)
        except Exception as exc:
            evidence.passed = False
            evidence.details["error"] = str(exc)
        return evidence
