"""Image adapter built on Pillow."""

from __future__ import annotations

import importlib
from importlib import metadata
from pathlib import Path
from typing import Any, ClassVar

from omnifile.adapters.base import (
    Adapter,
    AdapterContext,
    AdapterOutcome,
    build_capability,
    make_probe,
    option_bool,
    option_int,
)
from omnifile.config import PROFILE_OPTION_DEFAULTS, Settings
from omnifile.errors import (
    ConversionFailedError,
    OmniFileError,
    UnsupportedRouteError,
)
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

PIL_FORMATS: dict[FormatId, str] = {
    FormatId.PNG: "PNG",
    FormatId.JPG: "JPEG",
    FormatId.WEBP: "WEBP",
    FormatId.BMP: "BMP",
    FormatId.TIFF: "TIFF",
    FormatId.GIF: "GIF",
    FormatId.AVIF: "AVIF",
    FormatId.HEIC: "HEIF",
}
VERIFIED_FORMATS = {
    FormatId.PNG,
    FormatId.JPG,
    FormatId.WEBP,
    FormatId.BMP,
    FormatId.TIFF,
    FormatId.GIF,
    FormatId.AVIF,
}
_LOSSLESS_TARGETS = {FormatId.PNG, FormatId.BMP, FormatId.TIFF}
_LOSSLESS_SOURCES = {FormatId.PNG, FormatId.BMP, FormatId.TIFF}
_MULTIFRAME_TARGETS = {FormatId.GIF, FormatId.TIFF, FormatId.WEBP}


def _register_heif() -> bool:
    """Register the optional pillow-heif plugin when it is installed."""
    try:
        pillow_heif = importlib.import_module("pillow_heif")
    except Exception:
        return False
    pillow_heif.register_heif_opener()
    return True


def _supported_pillow_formats() -> list[FormatId]:
    from PIL import Image

    _register_heif()
    Image.init()
    supported: list[FormatId] = []
    for fmt, pil_name in PIL_FORMATS.items():
        if pil_name in Image.OPEN and pil_name in Image.SAVE:
            supported.append(fmt)
    return supported


def _parse_background(value: str) -> tuple[int, int, int]:
    text = value.strip().lstrip("#")
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    if len(text) != 6:
        raise ConversionFailedError(f"Invalid background color: {value!r}")
    try:
        return (int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16))
    except ValueError as exc:
        raise ConversionFailedError(f"Invalid background color: {value!r}") from exc


class ImageAdapter(Adapter):
    adapter_id: ClassVar[str] = "pillow"
    display_name: ClassVar[str] = "Pillow"

    def __init__(self, settings: Settings) -> None:
        super().__init__(settings)
        self._supported: list[FormatId] | None = None

    def supported(self) -> list[FormatId]:
        if self._supported is None:
            try:
                self._supported = _supported_pillow_formats()
            except Exception:  # pragma: no cover - Pillow missing
                self._supported = []
        return self._supported

    def probe(self, *, timeout: float | None = None) -> AdapterProbe:
        try:
            import PIL

            heif = _register_heif()
            supported = [fmt.value for fmt in self.supported()]
        except Exception as exc:  # pragma: no cover
            return make_probe(
                self.adapter_id, available=False, message=f"Pillow import failed: {exc}"
            )
        return make_probe(
            self.adapter_id,
            available=bool(supported),
            version=getattr(PIL, "__version__", metadata.version("pillow")),
            message="Pillow is available.",
            details={"formats": supported, "heif_plugin": heif},
        )

    def capabilities(self, probe: AdapterProbe) -> list[Capability]:
        caps: list[Capability] = []
        if not probe.available:
            return caps
        formats = self.supported()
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
                elif target in (FormatId.WEBP, FormatId.AVIF):
                    lossiness = Lossiness.POTENTIALLY_LOSSY
                else:
                    lossiness = Lossiness.LOSSY
                notes: list[str] = []
                if target == FormatId.JPG and source in (
                    FormatId.PNG,
                    FormatId.GIF,
                    FormatId.WEBP,
                    FormatId.TIFF,
                ):
                    notes.append("Transparency is flattened on the background color.")
                if target not in _MULTIFRAME_TARGETS:
                    notes.append(
                        "Multi-frame inputs keep only the first frame in this target."
                    )
                verified = source in VERIFIED_FORMATS and target in VERIFIED_FORMATS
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
                        verified=verified,
                        priority=20,
                        quality_notes=notes,
                        supported_options=[
                            "quality",
                            "lossless",
                            "background",
                            "max_dimension",
                            "auto_orient",
                            "strip_metadata",
                        ],
                        test_id="tests/test_image_adapter.py",
                    )
                )
        return caps

    def _read_frames(
        self,
        src: Path,
        target: FormatId,
        bg_rgb: tuple[int, int, int],
        *,
        auto_orient: bool,
        max_dimension: Any,
        warnings: list[WarningInfo],
    ) -> tuple[list[Any], list[int], int, Any, Any, Any]:
        from PIL import Image, ImageOps

        with Image.open(src) as im:
            im.load()
            n_frames = int(getattr(im, "n_frames", 1))
            exif = im.info.get("exif")
            icc = im.info.get("icc_profile")
            dpi = im.info.get("dpi")
            keep_frames = n_frames > 1 and target in _MULTIFRAME_TARGETS
            durations: list[int] = []
            loop = int(im.info.get("loop", 0) or 0)
            frames = []
            if n_frames > 1 and not keep_frames:
                warnings.append(
                    WarningInfo(
                        code="MULTIFRAME_FLATTENED",
                        message=(
                            f"Input has {n_frames} frames; target {target.value} keeps "
                            "only the first frame."
                        ),
                        details={"frames": n_frames, "target": target.value},
                    )
                )
                im.seek(0)
                frames.append(im.copy())
            elif keep_frames:
                for index in range(n_frames):
                    im.seek(index)
                    durations.append(int(im.info.get("duration", 100) or 100))
                    frames.append(im.copy())
            else:
                frames.append(im.copy())

        processed = []
        for frame in frames:
            if auto_orient:
                frame = ImageOps.exif_transpose(frame)
            if target == FormatId.JPG:
                if frame.mode in ("RGBA", "LA", "PA") or (
                    frame.mode == "P" and "transparency" in frame.info
                ):
                    rgba = frame.convert("RGBA")
                    canvas = Image.new("RGB", rgba.size, bg_rgb)
                    canvas.paste(rgba, mask=rgba.getchannel("A"))
                    frame = canvas
                elif frame.mode not in ("RGB", "L", "CMYK"):
                    frame = frame.convert("RGB")
            elif target != FormatId.GIF and frame.mode == "P":
                frame = frame.convert("RGBA" if "transparency" in frame.info else "RGB")
            if target == FormatId.BMP and frame.mode not in (
                "RGB",
                "RGBA",
                "L",
                "P",
                "1",
            ):
                frame = frame.convert("RGBA" if frame.mode in ("LA", "PA") else "RGB")
            elif target == FormatId.GIF and frame.mode not in (
                "1",
                "L",
                "P",
                "RGB",
                "RGBA",
            ):
                frame = frame.convert("RGB")
            if max_dimension is not None:
                frame.thumbnail((max_dimension, max_dimension))
            processed.append(frame)
        return processed, durations, loop, exif, icc, dpi

    def convert(
        self, request: ConversionRequest, step: RouteStep, ctx: AdapterContext
    ) -> AdapterOutcome:
        target = step.target_format
        pil_name = PIL_FORMATS.get(target)
        if pil_name is None or target not in self.supported():
            raise UnsupportedRouteError(
                f"Pillow does not support the target format {target.value} in this build."
            )
        options = request.options
        profile = request.profile or self.settings.conversion.profile
        default_quality = PROFILE_OPTION_DEFAULTS.get(profile, {}).get(
            "quality", self.settings.conversion.default_image_quality
        )
        quality = option_int(options, "quality", default=None, minimum=1, maximum=100)
        if quality is None:
            quality = int(default_quality)
        background = str(
            options.get("background", self.settings.conversion.default_background)
        )
        lossless = option_bool(options, "lossless")
        max_dimension = option_int(options, "max_dimension", minimum=1)
        auto_orient = option_bool(options, "auto_orient")
        strip_metadata = option_bool(options, "strip_metadata")
        bg_rgb = _parse_background(background)
        src = Path(request.input)
        warnings: list[WarningInfo] = []
        try:
            processed, durations, loop, exif, icc, dpi = self._read_frames(
                src,
                target,
                bg_rgb,
                auto_orient=auto_orient,
                max_dimension=max_dimension,
                warnings=warnings,
            )
        except OmniFileError:
            raise
        except Exception as exc:
            raise ConversionFailedError(
                f"Cannot read image {src.name}: {exc}",
                details={"path": str(src), "error": str(exc)},
            ) from exc

        save_kwargs: dict[str, Any] = {}
        if target == FormatId.JPG:
            save_kwargs.update(quality=quality, optimize=True)
        elif target == FormatId.WEBP:
            save_kwargs.update(quality=quality, lossless=lossless, method=4)
        elif target == FormatId.AVIF:
            save_kwargs.update(quality=quality, lossless=lossless)
        elif target == FormatId.PNG:
            save_kwargs.update(compress_level=6)
        if not strip_metadata and target in (
            FormatId.JPG,
            FormatId.PNG,
            FormatId.TIFF,
            FormatId.WEBP,
        ):
            if exif:
                save_kwargs["exif"] = exif
            if icc:
                save_kwargs["icc_profile"] = icc
            if dpi:
                save_kwargs["dpi"] = dpi
        out = ctx.workspace / f"output.{extension_for(target)}"
        first, rest = processed[0], processed[1:]
        if rest:
            save_kwargs.update(
                save_all=True,
                append_images=rest,
                duration=durations or 100,
                loop=loop,
            )
        try:
            first.save(out, format=pil_name, **save_kwargs)
        except Exception as exc:
            raise ConversionFailedError(
                f"Pillow could not save {target.value}: {exc}",
                details={"target": target.value, "error": str(exc)},
            ) from exc
        metadata = {
            "source_size": list(first.size),
            "source_mode": first.mode,
            "frames": len(processed),
            "target_pil_format": pil_name,
        }
        return AdapterOutcome(files=[out], warnings=warnings, metadata=metadata)

    def validate(
        self, path: Path, target: FormatId, request: ConversionRequest
    ) -> ValidationEvidence:
        from PIL import Image

        evidence = self._basic_validation(
            path, level=ValidationLevel.REOPEN, validator="pillow"
        )
        if not evidence.passed:
            return evidence
        pil_name = PIL_FORMATS.get(target)
        try:
            with Image.open(path) as im:
                im.verify()
            with Image.open(path) as im:
                im.load()
                evidence.details.update(
                    {
                        "format": im.format,
                        "size": list(im.size),
                        "mode": im.mode,
                        "frames": int(getattr(im, "n_frames", 1)),
                    }
                )
                if im.format != pil_name:
                    evidence.passed = False
                    evidence.details["error"] = f"expected {pil_name}, got {im.format}"
                elif im.size[0] <= 0 or im.size[1] <= 0:
                    evidence.passed = False
                    evidence.details["error"] = "invalid dimensions"
        except Exception as exc:
            evidence.passed = False
            evidence.details["error"] = str(exc)
        return evidence
