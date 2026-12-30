"""Shared data contracts for OmniFile Engine.

These Pydantic models are the stable schema for requests, results,
capabilities and route plans. Every serialized model carries ``schema_version``
where it is a top-level document.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION = 1


class FormatId(StrEnum):
    # documents
    PDF = "pdf"
    DOCX = "docx"
    DOC = "doc"
    RTF = "rtf"
    ODT = "odt"
    PPTX = "pptx"
    PPT = "ppt"
    ODP = "odp"
    XLSX = "xlsx"
    XLS = "xls"
    ODS = "ods"
    HTML = "html"
    MHTML = "mhtml"
    MD = "md"
    TXT = "txt"
    CSV = "csv"
    TSV = "tsv"
    XML = "xml"
    JSON = "json"
    EPUB = "epub"
    MOBI = "mobi"
    AZW3 = "azw3"
    EML = "eml"
    MSG = "msg"
    # images
    PNG = "png"
    JPG = "jpg"
    TIFF = "tiff"
    BMP = "bmp"
    GIF = "gif"
    WEBP = "webp"
    HEIC = "heic"
    AVIF = "avif"
    # audio
    WAV = "wav"
    MP3 = "mp3"
    FLAC = "flac"
    AAC = "aac"
    M4A = "m4a"
    OGG = "ogg"
    OPUS = "opus"
    # video
    MP4 = "mp4"
    MKV = "mkv"
    MOV = "mov"
    AVI = "avi"
    WEBM = "webm"
    # subtitles
    SRT = "srt"
    ASS = "ass"
    SSA = "ssa"
    VTT = "vtt"
    # Docling content export formats
    DOCTAGS = "doctags"
    DOCLANG = "doclang"
    # archives
    ZIP = "zip"
    TAR = "tar"
    TAR_GZ = "tar.gz"
    TAR_BZ2 = "tar.bz2"
    TAR_XZ = "tar.xz"
    SEVEN_ZIP = "7z"


class FormatFamily(StrEnum):
    DOCUMENT = "document"
    IMAGE = "image"
    AUDIO = "audio"
    VIDEO = "video"
    SUBTITLE = "subtitle"
    EBOOK = "ebook"
    ARCHIVE = "archive"
    DATA = "data"
    UNKNOWN = "unknown"


class OperationKind(StrEnum):
    BINARY_CONVERSION = "binary_conversion"
    CONTENT_EXTRACTION = "content_extraction"
    CONTENT_RENDERING = "content_rendering"
    ARCHIVE_OPERATION = "archive_operation"
    TRANSCRIPTION = "transcription"
    FRAME_EXTRACTION = "frame_extraction"


class Lossiness(StrEnum):
    LOSSLESS = "lossless"
    POTENTIALLY_LOSSY = "potentially_lossy"
    LOSSY = "lossy"
    UNKNOWN = "unknown"


class MetadataPreservation(StrEnum):
    FULL = "full"
    PARTIAL = "partial"
    NONE = "none"
    UNKNOWN = "unknown"


class ValidationLevel(StrEnum):
    NONE = "none"
    EXISTENCE = "existence"
    MAGIC = "magic"
    REOPEN = "reopen"
    DEEP = "deep"


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    VERIFYING = "verifying"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    INTERRUPTED = "interrupted"
    BLOCKED = "blocked"


class CapabilityStatus(StrEnum):
    SUPPORTED = "supported"
    OPTIONAL = "optional"
    UNAVAILABLE = "unavailable"
    DISABLED = "disabled"


class OverwritePolicy(StrEnum):
    ERROR = "error"
    OVERWRITE = "overwrite"
    RENAME = "rename"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class WarningInfo(_Model):
    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class ErrorInfo(_Model):
    code: str
    message: str
    retryable: bool = False
    details: dict[str, Any] = Field(default_factory=dict)


class ValidationEvidence(_Model):
    level: ValidationLevel
    validator: str
    passed: bool
    details: dict[str, Any] = Field(default_factory=dict)


class OutputArtifact(_Model):
    path: str
    format: FormatId
    mime: str | None = None
    size: int = 0
    sha256: str = ""
    validation_level: ValidationLevel = ValidationLevel.EXISTENCE
    validation_passed: bool = False


class SourceMetadata(_Model):
    path: str
    filename: str
    size: int
    sha256: str
    mtime: float
    format: FormatId | None = None
    mime: str | None = None
    evidence: list[str] = Field(default_factory=list)


class Timings(_Model):
    total_seconds: float = 0.0
    stages: dict[str, float] = Field(default_factory=dict)


class RouteStep(_Model):
    adapter_id: str
    capability_id: str
    source_format: FormatId
    target_format: FormatId
    operation_kind: OperationKind
    lossiness: Lossiness
    metadata_preservation: MetadataPreservation
    engine: str = ""
    engine_version: str | None = None


class RoutePlan(_Model):
    schema_version: int = SCHEMA_VERSION
    source_format: FormatId
    target_format: FormatId
    steps: list[RouteStep] = Field(default_factory=list)
    lossiness: Lossiness = Lossiness.UNKNOWN
    metadata_preservation: MetadataPreservation = MetadataPreservation.UNKNOWN
    allowed: bool = True
    explanation: str = ""
    warnings: list[str] = Field(default_factory=list)
    estimated_seconds: float | None = None
    estimated_memory_mb: float | None = None
    cost_notes: list[str] = Field(default_factory=list)


class CapabilityEvidence(_Model):
    """Versioned record of the test evidence behind a verified capability.

    ``origin`` is ``declared`` when the capability table only names a test, and
    ``recorded`` when an executed test run supplied commit/OS/time metadata.
    A probe time is never stored here: see ``Capability.last_probed_at``.
    """

    schema_version: int = 1
    test_id: str
    origin: str = "declared"
    test_commit: str | None = None
    test_os: str | None = None
    python_version: str | None = None
    tool_version: str | None = None
    recorded_at: str | None = None


class Capability(_Model):
    capability_id: str
    source_format: FormatId
    target_format: FormatId
    adapter_id: str
    engine: str
    engine_version: str | None = None
    operation_kind: OperationKind
    direct: bool = True
    lossiness: Lossiness = Lossiness.UNKNOWN
    metadata_preservation: MetadataPreservation = MetadataPreservation.UNKNOWN
    validation_level: ValidationLevel = ValidationLevel.NONE
    quality_notes: list[str] = Field(default_factory=list)
    requires: list[str] = Field(default_factory=list)
    supported_options: list[str] = Field(default_factory=list)
    resource_profile: str = "cpu-only, sequential"
    test_id: str | None = None
    verified: bool = False
    priority: int = 50
    status: CapabilityStatus = CapabilityStatus.OPTIONAL
    last_verified_at: str | None = None
    last_verified_version: str | None = None
    last_probed_at: str | None = None
    test_evidence: CapabilityEvidence | None = None
    disabled_reason: str | None = None


class AdapterProbe(_Model):
    adapter_id: str
    available: bool
    version: str | None = None
    path: str | None = None
    message: str = ""
    probed_at: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class ConversionRequest(_Model):
    input: str
    target: FormatId
    output: str | None = None
    options: dict[str, Any] = Field(default_factory=dict)
    overwrite: OverwritePolicy = OverwritePolicy.ERROR
    allow_lossy: bool = False
    max_hops: int | None = None
    profile: str | None = None
    pdf_profile: str | None = None


class ConversionResult(_Model):
    schema_version: int = SCHEMA_VERSION
    job_id: str
    status: JobStatus
    operation_kind: OperationKind | None = None
    source_format: FormatId | None = None
    target_format: FormatId | None = None
    engine: str | None = None
    adapter_id: str | None = None
    adapter_version: str | None = None
    lossiness: Lossiness | None = None
    metadata_preservation: MetadataPreservation | None = None
    validation_level: ValidationLevel = ValidationLevel.NONE
    outputs: list[OutputArtifact] = Field(default_factory=list)
    warnings: list[WarningInfo] = Field(default_factory=list)
    metadata: SourceMetadata | None = None
    timings: Timings = Field(default_factory=Timings)
    errors: list[ErrorInfo] = Field(default_factory=list)
    route: RoutePlan | None = None
    engine_metadata: dict[str, Any] = Field(default_factory=dict)
    report_path: str | None = None


class JobRecord(_Model):
    id: str
    kind: str
    status: JobStatus
    target: FormatId
    options: dict[str, Any] = Field(default_factory=dict)
    allow_lossy: bool = False
    overwrite: OverwritePolicy = OverwritePolicy.ERROR
    output_dir: str | None = None
    created_at: str
    updated_at: str
    cancel_requested: bool = False
    config_hash: str | None = None
    error: str | None = None
    owner_pid: int | None = None
    owner_host: str | None = None
    owner_started: str | None = None


class JobItemRecord(_Model):
    job_id: str
    seq: int
    input_path: str
    input_sha256: str | None = None
    input_size: int | None = None
    input_mtime: float | None = None
    status: JobStatus
    output_path: str | None = None
    output_sha256: str | None = None
    error: str | None = None
    attempts: int = 1
    updated_at: str | None = None
