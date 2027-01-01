"""ImageMagick adapter: optional fallback for image format pairs.

ImageMagick is used only for format pairs that the installed ``magick`` binary
lists as readable and writable. Capabilities stay optional until real tests
cover them on the machine.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, ClassVar

from omnifile.adapters.base import (
    Adapter,
    AdapterContext,
    AdapterOutcome,
    build_capability,
    first_line,
    make_probe,
    option_int,
    resolve_executable,
    run_tool,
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
)

MAGICK_FORMATS: dict[FormatId, str] = {
    FormatId.PNG: "PNG",
    FormatId.JPG: "JPEG",
    FormatId.WEBP: "WEBP",
    FormatId.BMP: "BMP",
    FormatId.TIFF: "TIFF",
    FormatId.GIF: "GIF",
    FormatId.HEIC: "HEIC",
    FormatId.AVIF: "AVIF",
}
_LOSSLESS_TARGETS = {FormatId.PNG, FormatId.BMP, FormatId.TIFF}
_LOSSLESS_SOURCES = {FormatId.PNG, FormatId.BMP, FormatId.TIFF}
_MULTIFRAME_TARGETS = {FormatId.GIF, FormatId.TIFF, FormatId.WEBP}
# ImageMagick 6 prints "Format Mode Description". Version 7 inserts a
# module column: "Format Module Mode Description". Accept both layouts.
_FORMAT_LINE = re.compile(r"^\s*([A-Z0-9]+)\*?\s+(?:[A-Za-z0-9_+-]+\s+)?([rw+-]+)\s")


class ImageMagickAdapter(Adapter):
    adapter_id: ClassVar[str] = "imagemagick"
    display_name: ClassVar[str] = "ImageMagick"

    def _tool(self) -> Path | None:
        return resolve_executable(self.settings.tools.magick, ("magick", "magick.exe"))

    def probe(self, *, timeout: float | None = None) -> AdapterProbe:
        tool = self._tool()
        if tool is None:
            return make_probe(
                self.adapter_id,
                available=False,
                message="ImageMagick (magick) was not found.",
                details={"formats": []},
            )
        probe_timeout = timeout or self.settings.resources.probe_timeout_seconds
        try:
            version_run = run_tool([str(tool), "-version"], timeout=probe_timeout)
            list_run = run_tool([str(tool), "-list", "format"], timeout=probe_timeout)
        except Exception as exc:
            return make_probe(
                self.adapter_id,
                available=False,
                path=str(tool),
                message=f"ImageMagick was found but did not run: {exc}",
            )
        version = first_line(version_run.stdout)
        modes: dict[str, str] = {}
        for line in list_run.stdout.splitlines():
            match = _FORMAT_LINE.match(line)
            if match:
                modes[match.group(1)] = match.group(2)
        formats = [
            fmt.value
            for fmt, name in MAGICK_FORMATS.items()
            if name in modes and "r" in modes[name] and "w" in modes[name]
        ]
        return make_probe(
            self.adapter_id,
            available=bool(formats),
            version=version or None,
            path=str(tool),
            message="ImageMagick is available." if formats else "No usable formats.",
            details={"formats": formats},
        )

    def capabilities(self, probe: AdapterProbe) -> list[Capability]:
        caps: list[Capability] = []
        if not probe.available:
            return caps
        present = set(probe.details.get("formats") or [])
        formats = [fmt for fmt in MAGICK_FORMATS if fmt.value in present]
        for source in formats:
            for target in formats:
                if source == target:
                    continue
                if target in _LOSSLESS_TARGETS:
                    lossiness = (
                        Lossiness.LOSSLESS
                        if source in _LOSSLESS_SOURCES
                        else Lossiness.POTENTIALLY_LOSSY
                    )
                elif target == FormatId.GIF:
                    lossiness = Lossiness.LOSSY
                elif target in (FormatId.WEBP, FormatId.AVIF, FormatId.HEIC):
                    lossiness = Lossiness.POTENTIALLY_LOSSY
                else:
                    lossiness = Lossiness.LOSSY
                notes = [
                    "Fallback engine; Pillow is preferred when it supports the pair."
                ]
                if target not in _MULTIFRAME_TARGETS:
                    notes.append("Multi-frame inputs keep only the first frame.")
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
                        priority=40,
                        requires=["ImageMagick"],
                        quality_notes=notes,
                        supported_options=["quality", "max_dimension"],
                        test_id="tests/test_optional_adapters.py",
                    )
                )
        return caps

    def convert(
        self, request: ConversionRequest, step: RouteStep, ctx: AdapterContext
    ) -> AdapterOutcome:
        tool = self._tool()
        if tool is None:
            raise ConversionFailedError(
                "ImageMagick (magick) is not available.", details={"tool": "magick"}
            )
        target = step.target_format
        if target not in MAGICK_FORMATS:
            raise UnsupportedRouteError(
                f"ImageMagick adapter does not support {target.value}."
            )
        options = request.options
        out = ctx.workspace / f"output.{extension_for(target)}"
        args = [str(tool), str(Path(request.input).resolve())]
        quality = option_int(options, "quality", minimum=1, maximum=100)
        if quality is not None:
            args += ["-quality", str(quality)]
        limit = option_int(options, "max_dimension", minimum=1)
        if limit is not None:
            args += ["-resize", f"{limit}x{limit}>"]
        args += [f"{MAGICK_FORMATS[target]}:{out}"]
        ctx.report(f"imagemagick -> {target.value}")
        run_tool(
            args,
            timeout=self.settings.resources.timeout_seconds,
            cancel=ctx.cancel,
        )
        if not out.exists():
            raise ConversionFailedError("ImageMagick produced no output file.")
        return AdapterOutcome(
            files=[out], metadata={"producer": "imagemagick", "target": target.value}
        )

    def validate(
        self, path: Path, target: FormatId, request: ConversionRequest
    ) -> ValidationEvidence:
        from PIL import Image

        evidence = self._basic_validation(
            path, level=ValidationLevel.REOPEN, validator="imagemagick"
        )
        if not evidence.passed:
            return evidence
        try:
            with Image.open(path) as image:
                image.load()
                evidence.details.update(
                    {
                        "format": image.format,
                        "size": list(image.size),
                        "frames": int(getattr(image, "n_frames", 1)),
                        "decoder": "pillow",
                    }
                )
                return evidence
        except Exception as exc:
            evidence.details["pillow_error"] = str(exc)
        tool = self._tool()
        if tool is not None:
            try:
                run = run_tool(
                    [str(tool), "identify", "-format", "%m %w %h", str(path)],
                    timeout=self.settings.resources.timeout_seconds,
                )
                parts = first_line(run.stdout).split()
                if (
                    len(parts) == 3
                    and parts[0]
                    and parts[1].isdigit()
                    and parts[2].isdigit()
                ):
                    evidence.details.update(
                        {
                            "format": parts[0],
                            "size": [int(parts[1]), int(parts[2])],
                            "decoder": "magick",
                        }
                    )
                    return evidence
            except Exception as exc:
                evidence.details["magick_error"] = str(exc)
        evidence.passed = False
        evidence.details["error"] = (
            "output is not a readable image by Pillow or ImageMagick"
        )
        return evidence

    def estimate(self, request: ConversionRequest) -> dict[str, Any]:
        return {"seconds": None, "memory_mb": None}
