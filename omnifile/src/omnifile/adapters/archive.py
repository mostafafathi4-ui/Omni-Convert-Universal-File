"""Archive adapter: ZIP and TAR create/extract with path and size safety.

ZIP and TAR use the Python standard library. 7z is optional and needs the 7z
binary. Every member name is validated before a file is written, and limits
limit member count, member size, total size and compression ratio.
"""

from __future__ import annotations

import re
import stat
import sys
import tarfile
import zipfile
from pathlib import Path
from typing import ClassVar, Literal

from omnifile.adapters.base import (
    Adapter,
    AdapterContext,
    AdapterOutcome,
    build_capability,
    make_probe,
    resolve_executable,
    run_tool,
)
from omnifile.errors import (
    ConversionFailedError,
    SecurityError,
    UnsupportedFormatError,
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

STDLIB_FORMATS = [
    FormatId.ZIP,
    FormatId.TAR,
    FormatId.TAR_GZ,
    FormatId.TAR_BZ2,
    FormatId.TAR_XZ,
]
TAR_MODES: dict[FormatId, Literal["w", "w:gz", "w:bz2", "w:xz"]] = {
    FormatId.TAR: "w",
    FormatId.TAR_GZ: "w:gz",
    FormatId.TAR_BZ2: "w:bz2",
    FormatId.TAR_XZ: "w:xz",
}
_RESERVED_WINDOWS = {
    "con",
    "prn",
    "aux",
    "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
}
_DRIVE_RE = re.compile(r"^[A-Za-z]:")


def _is_reserved_windows(part: str) -> bool:
    stem = part.split(".", 1)[0].lower()
    return stem in _RESERVED_WINDOWS


def safe_member_path(name: str, destination: Path) -> tuple[Path, tuple[str, ...]]:
    """Validate an archive member name and return its path inside destination."""
    if not name or "\x00" in name:
        raise SecurityError("Archive member has an invalid name.")
    normalized = name.replace("\\", "/")
    if normalized.startswith("/") or _DRIVE_RE.match(normalized):
        raise SecurityError(
            "Archive member uses an absolute path.", details={"member": name}
        )
    parts = tuple(p for p in normalized.split("/") if p not in ("", "."))
    if any(part == ".." for part in parts):
        raise SecurityError(
            "Archive member uses path traversal.", details={"member": name}
        )
    if any(_is_reserved_windows(part) for part in parts):
        raise SecurityError(
            "Archive member uses a reserved Windows name.", details={"member": name}
        )
    root = destination.resolve()
    target = (root / Path(*parts)).resolve() if parts else root
    if target != root and root not in target.parents:
        raise SecurityError(
            "Archive member resolves outside the destination.",
            details={"member": name},
        )
    return target, parts


def _copy_limited(
    source,
    target: Path,
    *,
    limit: int,
    total: list[int],
    max_total: int,
) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    try:
        with target.open("wb") as handle:
            while True:
                chunk = source.read(1024 * 1024)
                if not chunk:
                    break
                written += len(chunk)
                total[0] += len(chunk)
                if written > limit:
                    raise SecurityError(
                        "Archive member expands beyond the size limit.",
                        details={"member": str(target)},
                    )
                if total[0] > max_total:
                    raise SecurityError("Archive expands beyond the total size limit.")
                handle.write(chunk)
    except Exception:
        target.unlink(missing_ok=True)
        raise
    if written == 0:
        target.touch()


class ArchiveAdapter(Adapter):
    adapter_id: ClassVar[str] = "archive"
    display_name: ClassVar[str] = "Python stdlib archive + 7-Zip (optional)"

    def probe(self, *, timeout: float | None = None) -> AdapterProbe:
        seven = resolve_executable(self.settings.tools.seven_zip, ("7z", "7za", "7zz"))
        details = {
            "python": sys.version.split()[0],
            "seven_zip": str(seven) if seven else None,
        }
        return make_probe(
            self.adapter_id,
            available=True,
            version="stdlib",
            path=str(seven) if seven else None,
            message="ZIP/TAR via Python stdlib; 7z optional.",
            details=details,
        )

    def capabilities(self, probe: AdapterProbe) -> list[Capability]:
        caps: list[Capability] = []
        if not probe.available:
            return caps
        seven_available = bool(probe.details.get("seven_zip"))
        for source in STDLIB_FORMATS:
            for target in STDLIB_FORMATS:
                if source == target:
                    continue
                caps.append(
                    build_capability(
                        adapter_id=self.adapter_id,
                        engine="Python stdlib zipfile/tarfile",
                        engine_version=probe.details.get("python"),
                        source=source,
                        target=target,
                        operation_kind=OperationKind.ARCHIVE_OPERATION,
                        lossiness=Lossiness.LOSSLESS,
                        metadata_preservation=MetadataPreservation.PARTIAL,
                        verified=True,
                        priority=30,
                        quality_notes=[
                            "File content is kept; some filesystem metadata may change."
                        ],
                        test_id="tests/test_archive_adapter.py",
                    )
                )
        if seven_available:
            for target in STDLIB_FORMATS:
                caps.append(
                    build_capability(
                        adapter_id=self.adapter_id,
                        engine="7-Zip",
                        engine_version=None,
                        source=FormatId.SEVEN_ZIP,
                        target=target,
                        operation_kind=OperationKind.ARCHIVE_OPERATION,
                        lossiness=Lossiness.LOSSLESS,
                        metadata_preservation=MetadataPreservation.PARTIAL,
                        verified=False,
                        priority=30,
                        requires=["7z"],
                        test_id="tests/test_archive_adapter.py::test_7z_optional",
                    )
                )
            for source in STDLIB_FORMATS:
                caps.append(
                    build_capability(
                        adapter_id=self.adapter_id,
                        engine="7-Zip",
                        engine_version=None,
                        source=source,
                        target=FormatId.SEVEN_ZIP,
                        operation_kind=OperationKind.ARCHIVE_OPERATION,
                        lossiness=Lossiness.LOSSLESS,
                        metadata_preservation=MetadataPreservation.PARTIAL,
                        verified=False,
                        priority=30,
                        requires=["7z"],
                        test_id="tests/test_archive_adapter.py::test_7z_optional",
                    )
                )
        return caps

    def _extract_zip(self, src: Path, destination: Path) -> list[WarningInfo]:
        security = self.settings.security
        warnings: list[WarningInfo] = []
        total = [0]
        try:
            archive = zipfile.ZipFile(src)
        except (zipfile.BadZipFile, OSError) as exc:
            raise ConversionFailedError(f"Cannot open ZIP archive: {exc}") from exc
        with archive:
            infos = archive.infolist()
            if len(infos) > security.max_archive_members:
                raise SecurityError(
                    "Archive has too many members.",
                    details={
                        "members": len(infos),
                        "limit": security.max_archive_members,
                    },
                )
            for info in infos:
                if info.flag_bits & 0x1:
                    raise UnsupportedFormatError(
                        "Encrypted archives are not supported.",
                        details={"member": info.filename},
                    )
                target, parts = safe_member_path(info.filename, destination)
                mode = (info.external_attr >> 16) & 0o170000
                if stat.S_ISLNK(mode):
                    warnings.append(
                        WarningInfo(
                            code="SYMLINK_SKIPPED",
                            message="Symbolic link member was skipped.",
                            details={"member": info.filename},
                        )
                    )
                    continue
                if info.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                if not parts:
                    continue
                if info.file_size > security.max_archive_member_bytes:
                    raise SecurityError(
                        "Archive member is too large.",
                        details={
                            "member": info.filename,
                            "size": info.file_size,
                            "limit": security.max_archive_member_bytes,
                        },
                    )
                if (
                    info.compress_size > 0
                    and info.file_size / info.compress_size > security.max_archive_ratio
                ):
                    raise SecurityError(
                        "Archive member has a suspicious compression ratio.",
                        details={"member": info.filename},
                    )
                with archive.open(info) as source_handle:
                    _copy_limited(
                        source_handle,
                        target,
                        limit=security.max_archive_member_bytes,
                        total=total,
                        max_total=security.max_archive_total_bytes,
                    )
        return warnings

    def _extract_tar(self, src: Path, destination: Path) -> list[WarningInfo]:
        security = self.settings.security
        warnings: list[WarningInfo] = []
        total = [0]
        try:
            archive = tarfile.open(src, mode="r:*")  # noqa: SIM115
        except (tarfile.TarError, OSError) as exc:
            raise ConversionFailedError(f"Cannot open TAR archive: {exc}") from exc
        with archive:
            members = archive.getmembers()
            if len(members) > security.max_archive_members:
                raise SecurityError(
                    "Archive has too many members.",
                    details={
                        "members": len(members),
                        "limit": security.max_archive_members,
                    },
                )
            for member in members:
                target, parts = safe_member_path(member.name, destination)
                if (
                    member.issym()
                    or member.islnk()
                    or member.isdev()
                    or member.isfifo()
                ):
                    warnings.append(
                        WarningInfo(
                            code="SPECIAL_MEMBER_SKIPPED",
                            message="Link or special member was skipped.",
                            details={"member": member.name},
                        )
                    )
                    continue
                if member.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                if not member.isfile() or not parts:
                    continue
                if member.size > security.max_archive_member_bytes:
                    raise SecurityError(
                        "Archive member is too large.",
                        details={"member": member.name, "size": member.size},
                    )
                handle = archive.extractfile(member)
                if handle is None:
                    continue
                with handle:
                    _copy_limited(
                        handle,
                        target,
                        limit=security.max_archive_member_bytes,
                        total=total,
                        max_total=security.max_archive_total_bytes,
                    )
        return warnings

    def _pack(self, extract_dir: Path, target: FormatId, out: Path) -> int:
        files = sorted(p for p in extract_dir.rglob("*") if p.is_file())
        if not files:
            raise ConversionFailedError("Archive has no files to pack.")
        if target == FormatId.ZIP:
            with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
                for file in files:
                    archive.write(file, file.relative_to(extract_dir).as_posix())
        else:
            with tarfile.open(out, TAR_MODES[target]) as archive:
                for file in files:
                    archive.add(
                        file,
                        arcname=file.relative_to(extract_dir).as_posix(),
                        recursive=False,
                    )
        return len(files)

    def _extract_7z(self, src: Path, destination: Path, ctx: AdapterContext) -> None:
        tool = resolve_executable(self.settings.tools.seven_zip, ("7z", "7za", "7zz"))
        if not tool:
            raise ConversionFailedError(
                "7z is not available for 7z archive input.", details={"tool": "7z"}
            )
        destination.mkdir(parents=True, exist_ok=True)
        run_tool(
            [str(tool), "x", "-y", "-bd", f"-o{destination}", str(src.resolve())],
            timeout=self.settings.resources.timeout_seconds,
            cancel=ctx.cancel,
        )

    def convert(
        self, request: ConversionRequest, step: RouteStep, ctx: AdapterContext
    ) -> AdapterOutcome:
        src = Path(request.input)
        target = step.target_format
        extract_dir = ctx.workspace / "extract"
        extract_dir.mkdir(parents=True, exist_ok=True)
        warnings: list[WarningInfo] = []
        if step.source_format == FormatId.SEVEN_ZIP:
            self._extract_7z(src, extract_dir, ctx)
        elif step.source_format in (FormatId.ZIP,):
            warnings.extend(self._extract_zip(src, extract_dir))
        elif step.source_format in TAR_MODES:
            warnings.extend(self._extract_tar(src, extract_dir))
        else:
            raise UnsupportedFormatError(
                f"Unsupported archive source: {step.source_format.value}"
            )
        out = ctx.workspace / f"output.{extension_for(target)}"
        if target == FormatId.SEVEN_ZIP:
            tool = resolve_executable(
                self.settings.tools.seven_zip, ("7z", "7za", "7zz")
            )
            if not tool:
                raise ConversionFailedError(
                    "7z is not available for 7z archive output.",
                    details={"tool": "7z"},
                )
            run_tool(
                [str(tool), "a", "-t7z", "-bd", str(out), "."],
                timeout=self.settings.resources.timeout_seconds,
                cancel=ctx.cancel,
                cwd=extract_dir,
            )
            count = sum(1 for p in extract_dir.rglob("*") if p.is_file())
        else:
            count = self._pack(extract_dir, target, out)
        return AdapterOutcome(
            files=[out],
            warnings=warnings,
            metadata={"member_count": count},
        )

    def validate(
        self, path: Path, target: FormatId, request: ConversionRequest
    ) -> ValidationEvidence:
        evidence = self._basic_validation(
            path, level=ValidationLevel.REOPEN, validator="archive"
        )
        if not evidence.passed:
            return evidence
        try:
            if target == FormatId.SEVEN_ZIP:
                evidence.details["note"] = "7z output checked by size only"
                return evidence
            if target == FormatId.ZIP:
                with zipfile.ZipFile(path) as archive:
                    names = archive.namelist()
                    evidence.details["members"] = len(names)
                    bad = archive.testzip()
                    if bad is not None:
                        evidence.passed = False
                        evidence.details["error"] = f"corrupt member: {bad}"
            else:
                with tarfile.open(path, mode="r:*") as archive:
                    names = archive.getnames()
                    evidence.details["members"] = len(names)
        except Exception as exc:
            evidence.passed = False
            evidence.details["error"] = str(exc)
        return evidence
