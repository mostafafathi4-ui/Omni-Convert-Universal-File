"""LibreOffice adapter (optional external tool ``soffice``)."""

from __future__ import annotations

import shutil
import zipfile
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

SOFFICE_NAMES = ("soffice", "soffice.com", "libreoffice")
WRITER = [FormatId.DOC, FormatId.DOCX, FormatId.RTF, FormatId.ODT]
CALC = [FormatId.XLS, FormatId.XLSX, FormatId.ODS]
IMPRESS = [FormatId.PPT, FormatId.PPTX, FormatId.ODP]
OFFICE_FORMATS = WRITER + CALC + IMPRESS

_PDF_FILTERS = {
    **dict.fromkeys(WRITER, "pdf:writer_pdf_Export"),
    **dict.fromkeys(CALC, "pdf:calc_pdf_Export"),
    **dict.fromkeys(IMPRESS, "pdf:impress_pdf_Export"),
}


def _office_warnings(path: Path, target: FormatId) -> list[WarningInfo]:
    """Report conversion risks that the input package already shows."""
    warnings: list[WarningInfo] = []
    if path.suffix.lower() not in (
        ".docx",
        ".docm",
        ".xlsx",
        ".xlsm",
        ".pptx",
        ".pptm",
        ".odt",
        ".ods",
        ".odp",
    ):
        return warnings
    try:
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            has_macro = any("vbaProject.bin" in name for name in names) or any(
                name.startswith("Basic/") for name in names
            )
            external = False
            for name in names:
                if name.endswith(".rels"):
                    data = archive.read(name)
                    if b'TargetMode="External"' in data:
                        external = True
                        break
            has_formula = False
            for name in names:
                if (
                    name.startswith("xl/worksheets/")
                    and name.endswith(".xml")
                    and b"<f" in archive.read(name)
                ):
                    has_formula = True
                    break
    except (zipfile.BadZipFile, OSError, RuntimeError):
        return warnings
    if has_macro:
        warnings.append(
            WarningInfo(
                code="OFFICE_MACROS_PRESENT",
                message="Input contains VBA/StarBasic macros; macros are not run or converted.",
            )
        )
    if external:
        warnings.append(
            WarningInfo(
                code="OFFICE_EXTERNAL_LINKS",
                message="Input contains external links; linked content is not fetched.",
            )
        )
    if has_formula:
        warnings.append(
            WarningInfo(
                code="OFFICE_FORMULAS_PRESENT",
                message="Spreadsheet formulas are exported as their displayed values; formula logic is not preserved.",
            )
        )
    if target in (
        FormatId.PDF,
        FormatId.DOCX,
        FormatId.PPTX,
        FormatId.XLSX,
        FormatId.ODT,
        FormatId.ODP,
        FormatId.ODS,
    ):
        warnings.append(
            WarningInfo(
                code="OFFICE_FONTS_UNKNOWN",
                message="LibreOffice resolves fonts on this machine; a missing font can change layout.",
            )
        )
    return warnings


def _office_pairs() -> list[tuple[FormatId, FormatId]]:
    pairs: list[tuple[FormatId, FormatId]] = [
        (fmt, FormatId.PDF) for fmt in OFFICE_FORMATS
    ]
    for group in (WRITER, CALC, IMPRESS):
        for source in group:
            for target in group:
                if source != target:
                    pairs.append((source, target))
    return pairs


class OfficeAdapter(Adapter):
    adapter_id: ClassVar[str] = "libreoffice"
    display_name: ClassVar[str] = "LibreOffice"

    def probe(self, *, timeout: float | None = None) -> AdapterProbe:
        tool = resolve_executable(self.settings.tools.soffice, SOFFICE_NAMES)
        if tool is None:
            return make_probe(
                self.adapter_id,
                available=False,
                message="LibreOffice (soffice) was not found. Install LibreOffice to enable office conversions.",
                details={"executable": None},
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
                message=f"LibreOffice was found but did not run: {exc}",
            )
        version_line = first_line(run.stdout) or first_line(run.stderr)
        return make_probe(
            self.adapter_id,
            available=True,
            version=version_line or None,
            path=str(tool),
            message="LibreOffice is available.",
            details={"version_output": version_line},
        )

    def capabilities(self, probe: AdapterProbe) -> list[Capability]:
        caps: list[Capability] = []
        for source, target in _office_pairs():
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
                    requires=["LibreOffice"],
                    quality_notes=[
                        "Layout can change; missing fonts, macros and external links are not converted."
                    ],
                    test_id="tests/test_optional_adapters.py::test_office_fake_tool_convert_and_optional_status",
                )
            )
        return caps

    def convert(
        self, request: ConversionRequest, step: RouteStep, ctx: AdapterContext
    ) -> AdapterOutcome:
        tool = resolve_executable(self.settings.tools.soffice, SOFFICE_NAMES)
        if tool is None:
            raise ConversionFailedError(
                "LibreOffice (soffice) is not available.", details={"tool": "soffice"}
            )
        out_dir = ctx.workspace / "lo_out"
        profile_dir = ctx.workspace / "lo_profile"
        out_dir.mkdir(parents=True, exist_ok=True)
        profile_dir.mkdir(parents=True, exist_ok=True)
        target = step.target_format
        if target == FormatId.PDF:
            convert_to = _PDF_FILTERS.get(step.source_format, "pdf")
        else:
            convert_to = extension_for(target)
        args = [
            str(tool),
            "--headless",
            "--nologo",
            "--nodefault",
            "--norestore",
            "--nolockcheck",
            f"-env:UserInstallation={profile_dir.resolve().as_uri()}",
            "--convert-to",
            convert_to,
            "--outdir",
            str(out_dir),
            str(Path(request.input).resolve()),
        ]
        src_path = Path(request.input)
        warnings: list[WarningInfo] = _office_warnings(src_path, target)
        ctx.report(f"libreoffice convert -> {target.value}")
        run_tool(
            args,
            timeout=self.settings.resources.timeout_seconds,
            cancel=ctx.cancel,
        )
        produced = sorted(p for p in out_dir.iterdir() if p.is_file())
        if not produced:
            raise ConversionFailedError(
                "LibreOffice produced no output file.",
                details={"outdir": str(out_dir), "convert_to": convert_to},
            )
        expected_ext = extension_for(target)
        chosen = next(
            (p for p in produced if p.name.lower().endswith("." + expected_ext)),
            produced[0],
        )
        out = ctx.workspace / f"output.{expected_ext}"
        shutil.move(str(chosen), str(out))
        return AdapterOutcome(
            files=[out],
            warnings=warnings,
            metadata={
                "convert_to": convert_to,
                "producer": "libreoffice",
                "warning_codes": [warning.code for warning in warnings],
            },
        )

    def validate(
        self, path: Path, target: FormatId, request: ConversionRequest
    ) -> ValidationEvidence:
        evidence = self._basic_validation(
            path, level=ValidationLevel.MAGIC, validator="office"
        )
        if not evidence.passed:
            return evidence
        detection = detect_format(path)
        evidence.details["detected"] = (
            detection.format.value if detection.format else None
        )
        if target == FormatId.PDF:
            head = path.open("rb").read(5)
            if head != b"%PDF-":
                evidence.passed = False
                evidence.details["error"] = "missing %PDF- header"
        elif detection.format != target:
            evidence.passed = False
            evidence.details["error"] = (
                f"expected {target.value}, detected "
                f"{detection.format.value if detection.format else 'unknown'}"
            )
        return evidence
