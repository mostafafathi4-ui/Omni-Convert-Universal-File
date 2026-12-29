"""FFmpeg/ffprobe adapter for audio, video and frame extraction."""

from __future__ import annotations

import json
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
    option_bool,
    option_float,
    option_int,
    resolve_executable,
    run_tool,
)
from omnifile.config import PROFILE_OPTION_DEFAULTS
from omnifile.errors import ConversionFailedError, ToolMissingError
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

AUDIO_FORMATS = [
    FormatId.WAV,
    FormatId.MP3,
    FormatId.FLAC,
    FormatId.AAC,
    FormatId.M4A,
    FormatId.OGG,
    FormatId.OPUS,
]
VIDEO_FORMATS = [
    FormatId.MP4,
    FormatId.MKV,
    FormatId.MOV,
    FormatId.AVI,
    FormatId.WEBM,
]
FRAME_FORMATS = [FormatId.PNG, FormatId.JPG]
AUDIO_ENCODERS: dict[FormatId, str] = {
    FormatId.WAV: "pcm_s16le",
    FormatId.MP3: "libmp3lame",
    FormatId.FLAC: "flac",
    FormatId.AAC: "aac",
    FormatId.M4A: "aac",
    FormatId.OGG: "libvorbis",
    FormatId.OPUS: "libopus",
}
VIDEO_ENCODERS: dict[FormatId, tuple[str, str]] = {
    FormatId.MP4: ("libx264", "aac"),
    FormatId.MKV: ("libx264", "aac"),
    FormatId.MOV: ("libx264", "aac"),
    FormatId.AVI: ("mpeg4", "libmp3lame"),
    FormatId.WEBM: ("libvpx-vp9", "libopus"),
}
LOSSLESS_AUDIO = {FormatId.WAV, FormatId.FLAC}
REQUIRED_ENCODERS = (
    set(AUDIO_ENCODERS.values())
    | {codec for pair in VIDEO_ENCODERS.values() for codec in pair}
    | {"png", "mjpeg"}
)
_CONTAINER_TOKEN = {
    FormatId.MP4: ("mp4", "mov"),
    FormatId.MKV: ("matroska", "webm"),
    FormatId.MOV: ("mov",),
    FormatId.AVI: ("avi",),
    FormatId.WEBM: ("webm",),
    FormatId.WAV: ("wav",),
    FormatId.MP3: ("mp3",),
    FormatId.FLAC: ("flac",),
    FormatId.AAC: ("adts", "aac"),
    FormatId.M4A: ("mp4", "m4a"),
    FormatId.OGG: ("ogg",),
    FormatId.OPUS: ("ogg",),
    FormatId.PNG: ("png_pipe", "image2"),
    FormatId.JPG: ("jpeg_pipe", "image2"),
}
_RELEVANT_FILTERS = ("scale", "fps", "loudnorm", "select", "aresample")
_ENCODER_RE = re.compile(r"^\s*[A-Z.]{6}\s+(\S+)")
_CONTAINER_LIST_RE = re.compile(r"^\s*[D ]?E?\s+(\S+)\s+")
# FFmpeg <= 8 prints three flag columns (TSC), FFmpeg 9 prints two (TS).
# Real filter rows include the input->output signature (for example V->V).
_FILTER_RE = re.compile(r"^\s*[T.][S.][C.]?\s+([A-Za-z0-9_]+)\s+\S*->")
_CODEC_NAME_RE = re.compile(r"^[A-Za-z0-9_]+$")
# loudnorm emits 76800-sample frames; FLAC rejects blocks over 65535, so re-chunk.
_LOUDNORM = "loudnorm=I=-16:TP=-1.5:LRA=11,asetnsamples=n=4096:p=0"


def _audio_lossiness(source: FormatId, target: FormatId) -> Lossiness:
    if target in LOSSLESS_AUDIO:
        return (
            Lossiness.LOSSLESS
            if source in LOSSLESS_AUDIO
            else Lossiness.POTENTIALLY_LOSSY
        )
    return Lossiness.LOSSY


def _profile_value(request: ConversionRequest, settings: Any, key: str) -> Any:
    profile = request.profile or settings.conversion.profile
    return PROFILE_OPTION_DEFAULTS.get(profile, {}).get(key)


def _codec_option(options: dict[str, Any], key: str) -> str | None:
    value = options.get(key)
    if value is None or value == "":
        return None
    text = str(value).strip()
    if not _CODEC_NAME_RE.match(text):
        raise ConversionFailedError(
            f"Invalid codec name for option {key}: {value!r}",
            details={"option": key, "value": str(value)},
        )
    return text


class MediaAdapter(Adapter):
    adapter_id: ClassVar[str] = "ffmpeg"
    display_name: ClassVar[str] = "FFmpeg"

    def _tools(self) -> tuple[Path | None, Path | None]:
        ffmpeg = resolve_executable(self.settings.tools.ffmpeg, ("ffmpeg",))
        ffprobe = resolve_executable(self.settings.tools.ffprobe, ("ffprobe",))
        return ffmpeg, ffprobe

    def probe(self, *, timeout: float | None = None) -> AdapterProbe:
        ffmpeg, ffprobe = self._tools()
        if ffmpeg is None or ffprobe is None:
            missing = []
            if ffmpeg is None:
                missing.append("ffmpeg")
            if ffprobe is None:
                missing.append("ffprobe")
            return make_probe(
                self.adapter_id,
                available=False,
                message=(
                    "FFmpeg tools were not found: "
                    + ", ".join(missing)
                    + ". Install FFmpeg to enable audio/video conversions."
                ),
                details={"missing": missing, "encoders": []},
            )
        probe_timeout = timeout or self.settings.resources.probe_timeout_seconds
        try:
            version_run = run_tool([str(ffmpeg), "-version"], timeout=probe_timeout)
            encoders_run = run_tool(
                [str(ffmpeg), "-hide_banner", "-encoders"], timeout=probe_timeout
            )
            decoders_run = run_tool(
                [str(ffmpeg), "-hide_banner", "-decoders"], timeout=probe_timeout
            )
            muxers_run = run_tool(
                [str(ffmpeg), "-hide_banner", "-muxers"], timeout=probe_timeout
            )
            demuxers_run = run_tool(
                [str(ffmpeg), "-hide_banner", "-demuxers"], timeout=probe_timeout
            )
            filters_run = run_tool(
                [str(ffmpeg), "-hide_banner", "-filters"], timeout=probe_timeout
            )
        except Exception as exc:
            return make_probe(
                self.adapter_id,
                available=False,
                path=str(ffmpeg),
                message=f"FFmpeg was found but did not run: {exc}",
            )
        version_line = first_line(version_run.stdout)
        version = None
        parts = version_line.split()
        if len(parts) >= 3 and parts[0] == "ffmpeg":
            version = parts[2]
        encoders = set()
        for line in encoders_run.stdout.splitlines():
            match = _ENCODER_RE.match(line)
            if match:
                encoders.add(match.group(1))
        decoders = set()
        for line in decoders_run.stdout.splitlines():
            match = _ENCODER_RE.match(line)
            if match:
                decoders.add(match.group(1))
        muxers: set[str] = set()
        for line in muxers_run.stdout.splitlines():
            match = _CONTAINER_LIST_RE.match(line)
            if match:
                muxers.update(part for part in match.group(1).split(",") if part)
        demuxers: set[str] = set()
        for line in demuxers_run.stdout.splitlines():
            match = _CONTAINER_LIST_RE.match(line)
            if match:
                demuxers.update(part for part in match.group(1).split(",") if part)
        filters = {
            match.group(1)
            for line in filters_run.stdout.splitlines()
            if (match := _FILTER_RE.match(line))
        }
        relevant_muxers = {
            name
            for token in _CONTAINER_TOKEN.values()
            for name in token
            if name in muxers
        }
        relevant_demuxers = {
            name
            for token in _CONTAINER_TOKEN.values()
            for name in token
            if name in demuxers
        }
        relevant_filters = [name for name in _RELEVANT_FILTERS if name in filters]
        available_encoders = {
            name: name in encoders for name in sorted(REQUIRED_ENCODERS)
        }
        return make_probe(
            self.adapter_id,
            available=True,
            version=version or version_line or None,
            path=str(ffmpeg),
            message="FFmpeg and ffprobe are available.",
            details={
                "ffmpeg": str(ffmpeg),
                "ffprobe": str(ffprobe),
                "encoders": available_encoders,
                "decoder_count": len(decoders),
                "muxer_count": len(muxers),
                "demuxer_count": len(demuxers),
                "filter_count": len(filters),
                "muxers": sorted(relevant_muxers),
                "demuxers": sorted(relevant_demuxers),
                "filters": relevant_filters,
            },
        )

    def capabilities(self, probe: AdapterProbe) -> list[Capability]:
        caps: list[Capability] = []
        encoders = probe.details.get("encoders") or {}
        muxers = set(probe.details.get("muxers") or [])
        filters = set(probe.details.get("filters") or [])
        if not probe.available:
            # List the potential capabilities as unavailable so users see the gap.
            encoders = dict.fromkeys(REQUIRED_ENCODERS, True)

        def has_enc(name: str) -> bool:
            return bool(encoders.get(name, False))

        def has_muxer(fmt: FormatId) -> bool:
            if not probe.available:
                return True
            tokens = _CONTAINER_TOKEN.get(fmt, ())
            return any(token in muxers for token in tokens)

        audio_targets = [
            fmt
            for fmt in AUDIO_FORMATS
            if has_enc(AUDIO_ENCODERS[fmt]) and has_muxer(fmt)
        ]
        video_targets = [
            fmt
            for fmt in VIDEO_FORMATS
            if all(has_enc(codec) for codec in VIDEO_ENCODERS[fmt]) and has_muxer(fmt)
        ]
        for source in AUDIO_FORMATS:
            for target in audio_targets:
                if source == target:
                    continue
                caps.append(
                    build_capability(
                        adapter_id=self.adapter_id,
                        engine=self.display_name,
                        engine_version=probe.version,
                        source=source,
                        target=target,
                        operation_kind=OperationKind.BINARY_CONVERSION,
                        lossiness=_audio_lossiness(source, target),
                        metadata_preservation=MetadataPreservation.PARTIAL,
                        verified=True,
                        priority=20,
                        requires=["FFmpeg", "ffprobe"],
                        quality_notes=[
                            "Lossy to lossy transcoding adds generation loss."
                            if _audio_lossiness(source, target) == Lossiness.LOSSY
                            else ""
                        ],
                        supported_options=[
                            "bitrate",
                            "sample_rate",
                            "channels",
                            "codec",
                            "quality",
                            "normalize",
                        ],
                        test_id="tests/test_media_adapter.py",
                    )
                )
        video_notes = [
            "Video is re-encoded by default; stream_copy avoids re-encoding only when the containers are compatible."
        ]
        if probe.available and not {"scale", "fps", "loudnorm"} <= filters:
            video_notes.append(
                "Some optional filters are missing in this FFmpeg build: "
                + ", ".join(sorted({"scale", "fps", "loudnorm"} - filters))
            )
        for source in VIDEO_FORMATS:
            for target in video_targets:
                if source == target:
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
                        verified=True,
                        priority=20,
                        requires=["FFmpeg", "ffprobe"],
                        quality_notes=list(video_notes),
                        supported_options=[
                            "crf",
                            "video_bitrate",
                            "fps",
                            "scale",
                            "stream_copy",
                            "include_audio",
                            "codec",
                            "preset",
                            "audio_codec",
                            "bitrate",
                            "audio_stream",
                            "subtitle_stream",
                            "subtitle_codec",
                            "map_all",
                        ],
                        test_id="tests/test_media_adapter.py",
                    )
                )
        for source in VIDEO_FORMATS:
            for target in audio_targets:
                caps.append(
                    build_capability(
                        adapter_id=self.adapter_id,
                        engine=self.display_name,
                        engine_version=probe.version,
                        source=source,
                        target=target,
                        operation_kind=OperationKind.BINARY_CONVERSION,
                        lossiness=_audio_lossiness(FormatId.WAV, target),
                        metadata_preservation=MetadataPreservation.PARTIAL,
                        verified=True,
                        priority=20,
                        requires=["FFmpeg", "ffprobe"],
                        quality_notes=["Audio stream extraction from video."],
                        supported_options=[
                            "bitrate",
                            "sample_rate",
                            "channels",
                            "codec",
                            "quality",
                            "normalize",
                            "audio_stream",
                        ],
                        test_id="tests/test_media_adapter.py",
                    )
                )
        frame_filters_ok = not probe.available or "select" in filters
        if frame_filters_ok:
            for source in VIDEO_FORMATS:
                for target in FRAME_FORMATS:
                    encoder = "png" if target == FormatId.PNG else "mjpeg"
                    if not (has_enc(encoder) and has_muxer(target)):
                        continue
                    caps.append(
                        build_capability(
                            adapter_id=self.adapter_id,
                            engine=self.display_name,
                            engine_version=probe.version,
                            source=source,
                            target=target,
                            operation_kind=OperationKind.FRAME_EXTRACTION,
                            lossiness=Lossiness.POTENTIALLY_LOSSY,
                            metadata_preservation=MetadataPreservation.NONE,
                            verified=True,
                            priority=20,
                            requires=["FFmpeg", "ffprobe"],
                            quality_notes=[
                                "Extracts one frame as an image; time and frame index options select the frame."
                            ],
                            supported_options=[
                                "frame_time",
                                "frame_index",
                                "scale",
                            ],
                            test_id="tests/test_media_adapter.py",
                        )
                    )
        for cap in caps:
            cap.quality_notes = [note for note in cap.quality_notes if note]
        return caps

    def _audio_args(
        self,
        ffmpeg: Path,
        src: Path,
        out: Path,
        target: FormatId,
        options: dict[str, Any],
        request: ConversionRequest,
    ) -> list[str]:
        args = [str(ffmpeg), "-hide_banner", "-nostdin", "-y", "-i", str(src), "-vn"]
        args += ["-map", "0:a:0"]
        codec = _codec_option(options, "codec") or AUDIO_ENCODERS[target]
        args += ["-c:a", codec]
        quality = option_int(options, "quality", minimum=0, maximum=10)
        if quality is not None:
            args += ["-q:a", str(quality)]
        elif target not in LOSSLESS_AUDIO:
            bitrate = options.get("bitrate") or _profile_value(
                request, self.settings, "bitrate"
            )
            args += ["-b:a", str(bitrate)]
        sample_rate = option_int(options, "sample_rate", minimum=1)
        if sample_rate is not None:
            args += ["-ar", str(sample_rate)]
        channels = option_int(options, "channels", minimum=1, maximum=8)
        if channels is not None:
            args += ["-ac", str(channels)]
        if option_bool(options, "normalize"):
            args += ["-af", _LOUDNORM]
            if target in LOSSLESS_AUDIO:
                # FFmpeg 9 keeps loudnorm output in fltp; FLAC and PCM need s16.
                args += ["-sample_fmt", "s16"]
        args += [str(out)]
        return args

    def _video_args(
        self,
        ffmpeg: Path,
        src: Path,
        out: Path,
        target: FormatId,
        options: dict[str, Any],
        request: ConversionRequest,
    ) -> list[str]:
        args = [str(ffmpeg), "-hide_banner", "-nostdin", "-y", "-i", str(src)]
        vcodec, default_acodec = VIDEO_ENCODERS[target]
        if option_bool(options, "stream_copy"):
            args += ["-c", "copy", "-map", "0", "-map_metadata", "0", str(out)]
            return args
        vcodec = _codec_option(options, "codec") or vcodec
        acodec = _codec_option(options, "audio_codec") or default_acodec
        map_all = option_bool(options, "map_all")
        subtitle_stream = options.get("subtitle_stream")
        if subtitle_stream is not None and subtitle_stream != "none":
            option_int(options, "subtitle_stream", minimum=0)
        audio_stream = option_int(options, "audio_stream", minimum=0)
        if map_all or (subtitle_stream is not None and subtitle_stream != "none"):
            args += ["-map", "0:v:0", "-map", "0:a?", "-map", "0:s?"]
        elif audio_stream is not None:
            args += ["-map", "0:v:0", "-map", f"0:a:{audio_stream}"]
        else:
            args += ["-map", "0:v:0", "-map", "0:a?"]
        args += ["-map_metadata", "0", "-c:v", vcodec]
        if options.get("video_bitrate"):
            args += ["-b:v", str(options["video_bitrate"])]
        else:
            crf = option_int(options, "crf", minimum=0, maximum=51)
            if crf is None:
                crf = int(_profile_value(request, self.settings, "crf") or 23)
            preset = options.get("preset") or _profile_value(
                request, self.settings, "preset"
            )
            args += ["-crf", str(crf)]
            if preset:
                args += ["-preset", str(preset)]
        filters: list[str] = []
        if options.get("scale"):
            filters.append(f"scale={options['scale']}")
        if filters:
            args += ["-vf", ",".join(filters)]
        if options.get("fps"):
            args += ["-r", str(options["fps"])]
        if option_bool(options, "include_audio", default=True):
            audio_bitrate = (
                options.get("audio_bitrate")
                or options.get("bitrate")
                or _profile_value(request, self.settings, "bitrate")
                or "192k"
            )
            args += ["-c:a", acodec, "-b:a", str(audio_bitrate)]
        else:
            args += ["-an"]
        if subtitle_stream is None:
            if target in (FormatId.MP4, FormatId.MOV):
                args += ["-sn"]
        elif subtitle_stream == "none":
            args += ["-sn"]
        else:
            subtitle_codec = options.get("subtitle_codec") or (
                "mov_text" if target in (FormatId.MP4, FormatId.MOV) else "copy"
            )
            args += ["-c:s", str(subtitle_codec)]
        args += [str(out)]
        return args

    def _frame_args(
        self,
        ffmpeg: Path,
        src: Path,
        out: Path,
        target: FormatId,
        options: dict[str, Any],
    ) -> list[str]:
        args = [str(ffmpeg), "-hide_banner", "-nostdin", "-y"]
        frame_time = option_float(options, "frame_time", minimum=0.0)
        if frame_time is not None:
            args += ["-ss", str(frame_time)]
        args += ["-i", str(src)]
        filters: list[str] = []
        index = option_int(options, "frame_index", minimum=0)
        if index is not None:
            filters.append(f"select=eq(n\\,{index})")
        if options.get("scale"):
            filters.append(f"scale={options['scale']}")
        if filters:
            args += ["-vf", ",".join(filters)]
        args += ["-frames:v", "1"]
        if target == FormatId.JPG:
            args += ["-q:v", "2"]
        args += ["-f", "image2", str(out)]
        return args

    def convert(
        self, request: ConversionRequest, step: RouteStep, ctx: AdapterContext
    ) -> AdapterOutcome:
        ffmpeg, ffprobe = self._tools()
        if ffmpeg is None or ffprobe is None:
            raise ToolMissingError(
                "FFmpeg and ffprobe are required for media conversion.",
                details={"tool": "ffmpeg"},
            )
        options = request.options
        src = Path(request.input)
        target = step.target_format
        out = ctx.workspace / f"output.{extension_for(target)}"
        is_frame = step.operation_kind == OperationKind.FRAME_EXTRACTION or (
            step.source_format in VIDEO_FORMATS and target in FRAME_FORMATS
        )
        if is_frame:
            args = self._frame_args(ffmpeg, src, out, target, options)
        elif step.source_format in AUDIO_FORMATS:
            args = self._audio_args(ffmpeg, src, out, target, options, request)
        elif target in VIDEO_FORMATS:
            args = self._video_args(ffmpeg, src, out, target, options, request)
        else:
            args = self._audio_args(ffmpeg, src, out, target, options, request)
        ctx.report(f"ffmpeg -> {target.value}")
        run_tool(
            args,
            timeout=self.settings.resources.timeout_seconds,
            cancel=ctx.cancel,
        )
        if not out.exists():
            raise ConversionFailedError("FFmpeg produced no output file.")
        metadata: dict[str, Any] = {
            "producer": "ffmpeg",
            "stream_copy": option_bool(options, "stream_copy")
            and target in VIDEO_FORMATS,
            "frame_extraction": is_frame,
            "normalized": option_bool(options, "normalize"),
            "map_all": option_bool(options, "map_all"),
        }
        if options.get("codec"):
            metadata["codec"] = str(options["codec"])
        return AdapterOutcome(files=[out], metadata=metadata)

    def validate(
        self, path: Path, target: FormatId, request: ConversionRequest
    ) -> ValidationEvidence:
        _, ffprobe = self._tools()
        evidence = self._basic_validation(
            path, level=ValidationLevel.REOPEN, validator="ffprobe"
        )
        if not evidence.passed:
            return evidence
        if ffprobe is None:
            evidence.passed = False
            evidence.details["error"] = "ffprobe not available"
            return evidence
        try:
            run = run_tool(
                [
                    str(ffprobe),
                    "-v",
                    "error",
                    "-print_format",
                    "json",
                    "-show_format",
                    "-show_streams",
                    str(path),
                ],
                timeout=self.settings.resources.probe_timeout_seconds,
            )
            info = json.loads(run.stdout)
        except Exception as exc:
            evidence.passed = False
            evidence.details["error"] = f"ffprobe failed: {exc}"
            return evidence
        format_names = str(info.get("format", {}).get("format_name", ""))
        streams = info.get("streams", [])
        kinds = [s.get("codec_type") for s in streams]
        evidence.details.update(
            {
                "format_name": format_names,
                "stream_types": kinds,
                "codecs": [s.get("codec_name") for s in streams],
                "duration": info.get("format", {}).get("duration"),
                "stream_count": len(streams),
            }
        )
        expected_tokens = _CONTAINER_TOKEN.get(target, ())
        if expected_tokens and not any(tok in format_names for tok in expected_tokens):
            evidence.passed = False
            evidence.details["error"] = (
                f"container {format_names!r} does not match {target.value}"
            )
            return evidence
        if target in AUDIO_FORMATS and "audio" not in kinds:
            evidence.passed = False
            evidence.details["error"] = "no audio stream found"
        if target in VIDEO_FORMATS + FRAME_FORMATS and "video" not in kinds:
            evidence.passed = False
            evidence.details["error"] = "no video stream found"
        return evidence

    def estimate(self, request: ConversionRequest) -> dict[str, Any]:
        return {"seconds": None, "memory_mb": None}
