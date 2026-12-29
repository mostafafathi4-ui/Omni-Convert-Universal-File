"""OCRmyPDF adapter: add a searchable text layer to scanned PDF files."""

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
    option_bool,
    option_float,
    resolve_executable,
    run_tool,
)
from omnifile.errors import ConversionFailedError, ToolMissingError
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


class OcrAdapter(Adapter):
    adapter_id: ClassVar[str] = "ocrmypdf"
    display_name: ClassVar[str] = "OCRmyPDF"

    def probe(self, *, timeout: float | None = None) -> AdapterProbe:
        ocrmypdf = resolve_executable(self.settings.tools.ocrmypdf, ("ocrmypdf",))
        tesseract = resolve_executable(self.settings.tools.tesseract, ("tesseract",))
        missing = []
        if ocrmypdf is None:
            missing.append("ocrmypdf")
        if tesseract is None:
            missing.append("tesseract")
        if ocrmypdf is None or tesseract is None:
            return make_probe(
                self.adapter_id,
                available=False,
                message=(
                    "OCR tools were not found: "
                    + ", ".join(missing)
                    + ". Install OCRmyPDF and Tesseract to create searchable PDF files."
                ),
                details={"missing": missing},
            )
        probe_timeout = timeout or self.settings.resources.probe_timeout_seconds
        try:
            ocr_version = first_line(
                run_tool([str(ocrmypdf), "--version"], timeout=probe_timeout).stdout
            )
            tess_version = first_line(
                run_tool([str(tesseract), "--version"], timeout=probe_timeout).stdout
            )
        except Exception as exc:
            return make_probe(
                self.adapter_id,
                available=False,
                path=str(ocrmypdf),
                message=f"OCR tools were found but did not run: {exc}",
            )
        return make_probe(
            self.adapter_id,
            available=True,
            version=ocr_version or None,
            path=str(ocrmypdf),
            message="OCRmyPDF and Tesseract are available.",
            details={
                "ocrmypdf": str(ocrmypdf),
                "tesseract": str(tesseract),
                "tesseract_version": tess_version,
            },
        )

    def capabilities(self, probe: AdapterProbe) -> list[Capability]:
        return [
            build_capability(
                adapter_id=self.adapter_id,
                engine=self.display_name,
                engine_version=probe.version,
                source=FormatId.PDF,
                target=FormatId.PDF,
                operation_kind=OperationKind.BINARY_CONVERSION,
                lossiness=Lossiness.POTENTIALLY_LOSSY,
                metadata_preservation=MetadataPreservation.PARTIAL,
                verified=False,
                priority=15,
                requires=["OCRmyPDF", "Tesseract"],
                quality_notes=[
                    "Adds a text layer to an image PDF; OCR text quality depends on the language data."
                ],
                supported_options=[
                    "language",
                    "force_ocr",
                    "deskew",
                    "rotate_pages",
                    "clean",
                    "clean_final",
                    "rotate_pages_threshold",
                    "output_type",
                ],
                test_id="tests/test_optional_adapters.py::test_ocr_fake_tool_searchable_pdf",
            )
        ]

    def convert(
        self, request: ConversionRequest, step: RouteStep, ctx: AdapterContext
    ) -> AdapterOutcome:
        ocrmypdf = resolve_executable(self.settings.tools.ocrmypdf, ("ocrmypdf",))
        if ocrmypdf is None:
            raise ToolMissingError(
                "ocrmypdf is not available.", details={"tool": "ocrmypdf"}
            )
        options = request.options
        language = str(options.get("language", "eng"))
        out = ctx.workspace / "output.pdf"
        args = [
            str(ocrmypdf),
            "--output-type",
            "pdf",
            "--jobs",
            "1",
            "-l",
            language,
        ]
        if option_bool(options, "force_ocr"):
            args.append("--force-ocr")
        else:
            args.append("--skip-text")
        if option_bool(options, "deskew"):
            args.append("--deskew")
        if option_bool(options, "rotate_pages"):
            args.append("--rotate-pages")
        threshold = option_float(options, "rotate_pages_threshold", minimum=0.0)
        if threshold is not None:
            args += ["--rotate-pages-threshold", str(threshold)]
        if option_bool(options, "clean"):
            args.append("--clean")
        if option_bool(options, "clean_final"):
            args.append("--clean-final")
        output_type = str(options.get("output_type", "pdf"))
        if output_type not in ("pdf", "pdfa", "pdfa-1", "pdfa-2", "pdfa-3"):
            raise ConversionFailedError(
                f"Invalid OCR output_type: {output_type!r}",
                details={"option": "output_type", "value": output_type},
            )
        if output_type != "pdf":
            args[args.index("--output-type") + 1] = output_type
        args += [str(Path(request.input)), str(out)]
        ctx.report(f"ocrmypdf language={language}")
        run_tool(
            args,
            timeout=self.settings.resources.timeout_seconds,
            cancel=ctx.cancel,
        )
        if not out.exists():
            raise ConversionFailedError("OCRmyPDF produced no output file.")
        return AdapterOutcome(
            files=[out],
            metadata={
                "language": language,
                "producer": "ocrmypdf",
                "deskew": option_bool(options, "deskew"),
                "clean": option_bool(options, "clean"),
                "output_type": output_type,
            },
        )

    def validate(
        self, path: Path, target: FormatId, request: ConversionRequest
    ) -> ValidationEvidence:
        evidence = self._basic_validation(
            path, level=ValidationLevel.MAGIC, validator="ocrmypdf"
        )
        if not evidence.passed:
            return evidence
        try:
            with path.open("rb") as handle:
                head = handle.read(5)
        except OSError as exc:
            evidence.passed = False
            evidence.details["error"] = str(exc)
            return evidence
        if head != b"%PDF-":
            evidence.passed = False
            evidence.details["error"] = "missing %PDF- header"
        else:
            evidence.details["pdf_header"] = True
            evidence.details["note"] = (
                "Text layer quality is not checked by this adapter validation."
            )
        return evidence
