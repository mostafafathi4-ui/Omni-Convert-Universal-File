"""Archive adapter: ZIP and TAR create/extract with path and size safety.

ZIP and TAR use the Python standard library. 7z is optional and needs the 7z
binary. Every member name is validated before a file is written, and limits
limit member count, member size, total size and compression ratio.
"""

from __future__ import annotations

import os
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
    RunLimits,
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
    stem = part.split(".", 1)[0].rstrip(" .").lower()
    return stem in _RESERVED_WINDOWS


_WINDOWS_INVALID_CHARS = frozenset('<>:"|?*')


def _validate_member_part(part: str, name: str) -> None:
    if any(ord(ch) < 32 for ch in part) or any(
        ch in _WINDOWS_INVALID_CHARS for ch in part
    ):
        raise SecurityError(
            "Archive member has a name that is not valid on Windows.",
            details={"member": name},
        )
    if part.endswith((" ", ".")):
        raise SecurityError(
            "Archive member name ends with a space or dot.", details={"member": name}
        )
    if _is_reserved_windows(part):
        raise SecurityError(
            "Archive member uses a reserved Windows name.", details={"member": name}
        )


def _member_key(parts: tuple[str, ...]) -> str:
    return "/".join(parts).casefold()


def safe_member_path(name: str, destination: Path) -> tuple[Path, tuple[str, ...]]:
    """Validate an archive member name and return its path inside destination.

    The checks also apply on Linux so the extraction result is the same on
    Windows: no absolute/UNC/drive paths, no traversal, no alternate data
    stream or invalid Windows character, no trailing dot or space, no reserved
    device name.
    """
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
    for part in parts:
        _validate_member_part(part, name)
    root = destination.resolve()
    target = (root / Path(*parts)).resolve() if parts else root
    if target != root and root not in target.parents:
        raise SecurityError(
            "Archive member resolves outside the destination.",
            details={"member": name},
        )
    return target, parts


def _check_collision(seen: dict[str, str], parts: tuple[str, ...], name: str) -> None:
    key = _member_key(parts)
    if not key:
        return
    previous = seen.get(key)
    if previous is not None and previous != name:
        raise SecurityError(
            "Archive has two member names that collide on Windows.",
            details={"members": [previous, name]},
        )
    seen[key] = name


def _parse_7z_listing(output: str) -> list[dict[str, str]]:
    """Parse `7z l -slt -ba` output. Raise on ambiguous or incomplete data."""
    blocks: list[dict[str, str]] = []
    current: dict[str, str] = {}
    for raw_line in output.splitlines():
        line = raw_line.rstrip("\r")
        if not line.strip():
            if current:
                blocks.append(current)
                current = {}
            continue
        if " = " not in line:
            if line.strip():
                raise ConversionFailedError(
                    "7z listing has a malformed line; refusing archive.",
                    details={"line": line[:200]},
                )
            continue
        key, value = line.split(" = ", 1)
        key = key.strip()
        if key in current:
            raise ConversionFailedError(
                "7z listing has a duplicate field; refusing archive.",
                details={"field": key},
            )
        current[key] = value.strip()
    if current:
        blocks.append(current)
    if not blocks:
        raise ConversionFailedError("7z listing has no members.")
    for block in blocks:
        if "Path" not in block or not block["Path"]:
            raise ConversionFailedError("7z listing member has no path.")
    return blocks


def _list_7z_members(
    tool: Path,
    src: Path,
    *,
    timeout: float,
    cancel,
    security,
) -> tuple[list[tuple[str, int, bool]], set[str]]:
    run = run_tool(
        [
            str(tool),
            "l",
            "-slt",
            "-ba",
            "-mmt=1",
            "--",
            str(src.resolve()),
        ],
        timeout=timeout,
        cancel=cancel,
    )
    blocks = _parse_7z_listing(run.stdout)
    if len(blocks) > security.max_archive_members:
        raise SecurityError(
            "Archive has too many members.",
            details={"members": len(blocks), "limit": security.max_archive_members},
        )
    members: list[tuple[str, int, bool]] = []
    file_keys: set[str] = set()
    seen: dict[str, str] = {}
    total_size = 0
    total_packed = 0
    packed_known = True
    for block in blocks:
        name = block["Path"]
        if any(key in block for key in ("Symbolic Link", "Hard Link", "Reparse")):
            raise SecurityError(
                "Archive contains a link or reparse point member.",
                details={"member": name},
            )
        attributes = block.get("Attributes", "")
        if attributes.startswith("l"):
            raise SecurityError(
                "Archive contains a symbolic link member.", details={"member": name}
            )
        if block.get("Encrypted") == "+":
            raise UnsupportedFormatError(
                "Encrypted archives are not supported.", details={"member": name}
            )
        is_dir = name.replace("\\", "/").endswith("/") or (
            "D" in attributes.split()[0] if attributes.split() else False
        )
        if "Size" in block:
            try:
                size = int(block["Size"])
            except ValueError as exc:
                raise ConversionFailedError(
                    "7z listing has an invalid member size.", details={"member": name}
                ) from exc
            if size < 0:
                raise ConversionFailedError(
                    "7z listing has a negative member size.", details={"member": name}
                )
        elif is_dir:
            size = 0
        else:
            raise ConversionFailedError(
                "7z listing member has no size.", details={"member": name}
            )
        target, parts = safe_member_path(name, Path("."))
        del target
        if not parts:
            raise SecurityError(
                "Archive member has an empty path.", details={"member": name}
            )
        _check_collision(seen, parts, name)
        if is_dir:
            members.append(("/".join(parts), size, True))
            continue
        packed_text = block.get("Packed Size")
        if packed_text is not None and packed_text.strip():
            try:
                total_packed += int(packed_text)
            except ValueError:
                packed_known = False
        else:
            packed_known = False
        if size > security.max_archive_member_bytes:
            raise SecurityError(
                "Archive member is too large.",
                details={
                    "member": name,
                    "size": size,
                    "limit": security.max_archive_member_bytes,
                },
            )
        total_size += size
        if total_size > security.max_archive_total_bytes:
            raise SecurityError(
                "Archive expands beyond the total size limit.",
                details={
                    "total": total_size,
                    "limit": security.max_archive_total_bytes,
                },
            )
        key = _member_key(parts)
        file_keys.add(key)
        members.append(("/".join(parts), size, False))
    if (
        total_packed > 0
        and packed_known
        and total_size / total_packed > security.max_archive_ratio
    ):
        raise SecurityError(
            "Archive has a suspicious compression ratio.",
            details={"ratio": round(total_size / total_packed, 2)},
        )
    return members, file_keys


def _verify_extracted_7z(
    destination: Path,
    members: list[tuple[str, int, bool]],
    file_keys: set[str],
    security,
) -> None:
    """Check the real extracted tree against the listing and limits."""
    extracted: set[str] = set()
    expected_sizes = {
        name.casefold(): size
        for name, size, is_dir in members
        if not is_dir and name.casefold() != ".omnifile-workspace.json"
    }
    total = 0
    file_count = 0
    for root, dirs, files in os.walk(destination, followlinks=False):
        root_path = Path(root)
        for name in list(dirs):
            candidate = root_path / name
            if candidate.is_symlink() or (
                hasattr(candidate, "is_junction") and candidate.is_junction()
            ):
                raise SecurityError(
                    "Extraction created a link or junction.",
                    details={"path": str(candidate)},
                )
        for name in files:
            candidate = root_path / name
            info = os.lstat(candidate)
            if stat.S_ISLNK(info.st_mode):
                raise SecurityError(
                    "Extraction created a symbolic link.",
                    details={"path": str(candidate)},
                )
            if not stat.S_ISREG(info.st_mode):
                raise SecurityError(
                    "Extraction created a special file.",
                    details={"path": str(candidate)},
                )
            rel = candidate.relative_to(destination)
            if rel.parts and rel.parts[0].casefold() == ".omnifile-workspace.json":
                continue
            key = rel.as_posix().casefold()
            file_count += 1
            if file_count > security.max_archive_members:
                raise SecurityError("Extraction created too many files.")
            listed_size = expected_sizes.get(key)
            if listed_size is not None and info.st_size != listed_size:
                raise SecurityError(
                    "Extracted member size does not match the safe listing.",
                    details={
                        "member": rel.as_posix(),
                        "size": info.st_size,
                        "listed": listed_size,
                    },
                )
            if info.st_size > security.max_archive_member_bytes:
                raise SecurityError(
                    "Extracted member is too large.",
                    details={"member": rel.as_posix(), "size": info.st_size},
                )
            total += info.st_size
            if total > security.max_archive_total_bytes:
                raise SecurityError("Extraction exceeds the total size limit.")
            extracted.add(key)
    expected = {
        name.casefold()
        for name, _size, is_dir in members
        if not is_dir and name.casefold() != ".omnifile-workspace.json"
    }
    expected |= file_keys
    if extracted != expected:
        missing = sorted(expected - extracted)[:10]
        extra = sorted(extracted - expected)[:10]
        raise ConversionFailedError(
            "7z extraction does not match the safe member list.",
            details={"missing": missing, "extra": extra},
        )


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
                        test_id="tests/test_real_tools.py::test_real_7z_archive_roundtrip",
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
                        test_id="tests/test_real_tools.py::test_real_7z_archive_roundtrip",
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
            seen: dict[str, str] = {}
            for info in infos:
                if info.flag_bits & 0x1:
                    raise UnsupportedFormatError(
                        "Encrypted archives are not supported.",
                        details={"member": info.filename},
                    )
                target, parts = safe_member_path(info.filename, destination)
                _check_collision(seen, parts, info.filename)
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
            seen: dict[str, str] = {}
            for member in members:
                target, parts = safe_member_path(member.name, destination)
                _check_collision(seen, parts, member.name)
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
        security = self.settings.security
        members, file_keys = _list_7z_members(
            tool,
            src,
            timeout=self.settings.resources.timeout_seconds,
            cancel=ctx.cancel,
            security=security,
        )
        destination.mkdir(parents=True, exist_ok=True)
        timeout = self.settings.resources.timeout_seconds
        # Runtime limits do not trust the archive metadata: a lying listing
        # cannot make 7z write more files, more bytes or more memory than the
        # configured caps. The workspace cap also limits a solid archive by
        # the ratio against its real compressed size.
        source_size = max(src.stat().st_size, 1)
        ratio_cap = int(source_size * security.max_archive_ratio) + 1
        limits = RunLimits(
            memory_bytes=self.settings.resources.max_tool_memory_bytes,
            cpu_seconds=max(int(timeout), 1),
            file_size_bytes=security.max_archive_member_bytes + 1,
            max_open_files=self.settings.resources.max_tool_open_files,
            workspace=destination,
            max_workspace_bytes=min(security.max_archive_total_bytes, ratio_cap),
            max_workspace_files=security.max_archive_members,
        )
        run_tool(
            [
                str(tool),
                "x",
                "-y",
                "-bd",
                "-mmt=1",
                f"-o{destination}",
                "--",
                str(src.resolve()),
            ],
            timeout=timeout,
            cancel=ctx.cancel,
            limits=limits,
        )
        _verify_extracted_7z(destination, members, file_keys, security)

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
            timeout = self.settings.resources.timeout_seconds
            limits = RunLimits(
                memory_bytes=self.settings.resources.max_tool_memory_bytes,
                cpu_seconds=max(int(timeout), 1),
                file_size_bytes=self.settings.security.max_archive_total_bytes + 1,
                max_open_files=self.settings.resources.max_tool_open_files,
            )
            run_tool(
                [str(tool), "a", "-t7z", "-bd", str(out), "."],
                timeout=timeout,
                cancel=ctx.cancel,
                cwd=extract_dir,
                limits=limits,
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
                tool = resolve_executable(
                    self.settings.tools.seven_zip, ("7z", "7za", "7zz")
                )
                if tool is None:
                    evidence.passed = False
                    evidence.details["error"] = (
                        "7z is not installed; cannot reopen-check 7z output"
                    )
                    return evidence
                timeout = self.settings.resources.timeout_seconds
                run_tool(
                    [
                        str(tool),
                        "t",
                        "-bd",
                        "-mmt=1",
                        "--",
                        str(path.resolve()),
                    ],
                    timeout=timeout,
                    limits=RunLimits(
                        memory_bytes=self.settings.resources.max_tool_memory_bytes,
                        cpu_seconds=max(int(timeout), 1),
                        max_open_files=self.settings.resources.max_tool_open_files,
                    ),
                )
                evidence.details["verification"] = "7z test"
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
