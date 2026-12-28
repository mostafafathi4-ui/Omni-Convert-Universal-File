"""Docling content adapter: document -> Markdown/HTML/JSON/Text/DocTags/DocLang.

This adapter uses only the public Docling API: DocumentConverter, FormatOption
classes, InputFormat and the DoclingDocument export methods.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import shutil
import threading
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
)
from omnifile.errors import (
    ConversionFailedError,
    ProtectedFileError,
    UnsupportedRouteError,
)
from omnifile.models import (
    AdapterProbe,
    Capability,
    ConversionRequest,
    ErrorInfo,
    FormatId,
    Lossiness,
    MetadataPreservation,
    OperationKind,
    RouteStep,
    ValidationEvidence,
    ValidationLevel,
    WarningInfo,
)
from omnifile.pdfinfo import analyze_pdf

_TESSERACT_LANG = {
    "en": "eng",
    "fa": "fas",
    "de": "deu",
    "fr": "fra",
    "ar": "ara",
    "es": "spa",
    "ru": "rus",
    "tr": "tur",
}
_MD_IMAGE_RE = re.compile(r"!\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_HTML_IMAGE_RE = re.compile(r"<img[^>]+src=[\"']([^\"']+)[\"']", re.IGNORECASE)


def _local_links(text: str, target: FormatId) -> list[str]:
    if target == FormatId.MD:
        candidates = _MD_IMAGE_RE.findall(text)
    elif target == FormatId.HTML:
        candidates = _HTML_IMAGE_RE.findall(text)
    else:
        return []
    links = []
    for link in candidates:
        if link.startswith(("http://", "https://", "data:", "mailto:", "#")):
            continue
        links.append(link)
    return links


# Product FormatId -> Docling InputFormat attribute name.
FORMAT_TO_INPUT: dict[FormatId, str] = {
    FormatId.PDF: "PDF",
    FormatId.DOCX: "DOCX",
    FormatId.DOC: "DOC",
    FormatId.RTF: "RTF",
    FormatId.ODT: "ODT",
    FormatId.PPTX: "PPTX",
    FormatId.PPT: "PPT",
    FormatId.ODP: "ODP",
    FormatId.XLSX: "XLSX",
    FormatId.XLS: "XLS",
    FormatId.ODS: "ODS",
    FormatId.HTML: "HTML",
    FormatId.MHTML: "MHTML",
    FormatId.MD: "MD",
    FormatId.TXT: "MD",
    FormatId.CSV: "CSV",
    FormatId.EPUB: "EPUB",
    FormatId.EML: "EMAIL",
    FormatId.MSG: "EMAIL",
    FormatId.PNG: "IMAGE",
    FormatId.JPG: "IMAGE",
    FormatId.TIFF: "IMAGE",
    FormatId.BMP: "IMAGE",
    FormatId.GIF: "IMAGE",
    FormatId.WEBP: "IMAGE",
    FormatId.VTT: "VTT",
}

# Target FormatId -> (DoclingDocument export method, extension, MIME)
EXPORTS: dict[FormatId, tuple[str, str, str]] = {
    FormatId.MD: ("export_to_markdown", "md", "text/markdown"),
    FormatId.HTML: ("export_to_html", "html", "text/html"),
    FormatId.TXT: ("export_to_text", "txt", "text/plain"),
    FormatId.JSON: ("export_to_dict", "json", "application/json"),
    FormatId.DOCTAGS: ("export_to_doctags", "doctags", "text/plain"),
    FormatId.DOCLANG: ("export_to_doclang", "doclang", "application/xml"),
    FormatId.VTT: ("export_to_vtt", "vtt", "text/vtt"),
}
EXPORT_TARGETS = {
    FormatId.MD,
    FormatId.HTML,
    FormatId.TXT,
    FormatId.JSON,
    FormatId.DOCTAGS,
    FormatId.DOCLANG,
    FormatId.VTT,
}

# Sources covered by the automated tests on real documents in this repository.
_VERIFIED_SOURCES = {
    FormatId.PDF,
    FormatId.DOCX,
    FormatId.HTML,
    FormatId.MD,
    FormatId.TXT,
    FormatId.CSV,
    FormatId.XLSX,
    FormatId.PPTX,
    FormatId.VTT,
}
_VERIFIED_TARGETS = {
    FormatId.MD,
    FormatId.HTML,
    FormatId.TXT,
    FormatId.JSON,
    FormatId.DOCTAGS,
    FormatId.DOCLANG,
}
_MODEL_SOURCES = {
    FormatId.PNG,
    FormatId.JPG,
    FormatId.TIFF,
    FormatId.BMP,
    FormatId.GIF,
    FormatId.WEBP,
}


class DoclingAdapter(Adapter):
    adapter_id: ClassVar[str] = "docling"
    display_name: ClassVar[str] = "Docling"

    def __init__(self, settings) -> None:
        super().__init__(settings)
        self._converters: dict[tuple[str, str], Any] = {}
        self._lock = threading.Lock()
        self._convert_lock = threading.Lock()

    def release(self) -> None:
        """Drop cached converters and release model memory."""
        with self._lock:
            self._converters.clear()

    def probe(self, *, timeout: float | None = None) -> AdapterProbe:
        # Do not import docling here: importing DocumentConverter costs about
        # 3.2 s on this machine (measured), while a module spec check costs
        # almost nothing. The real import is lazy in _get_converter.
        if importlib.util.find_spec("docling.document_converter") is None:
            return make_probe(
                self.adapter_id,
                available=False,
                message="Docling import failed: module not found",
            )
        try:
            version = metadata.version("docling-slim")
        except metadata.PackageNotFoundError:  # pragma: no cover
            version = None
        extras: dict[str, bool] = {}
        for module in ("docling_parse", "pypdfium2", "torch"):
            try:
                __import__(module)
                extras[module] = True
            except Exception:
                extras[module] = False
        ocr_backends = {
            "rapidocr": bool(
                importlib.util.find_spec("rapidocr_onnxruntime")
                or importlib.util.find_spec("rapidocr")
            ),
            "tesseract": bool(
                importlib.util.find_spec("tesserocr") or shutil.which("tesseract")
            ),
            "easyocr": bool(importlib.util.find_spec("easyocr")),
            "torch": extras["torch"],
        }
        return make_probe(
            self.adapter_id,
            available=True,
            version=version,
            message="Docling public API is available.",
            details={
                "modules": extras,
                "ocr_backends": ocr_backends,
                "pdf_profile": self.settings.docling.pdf_profile,
            },
        )

    def capabilities(self, probe: AdapterProbe) -> list[Capability]:
        caps: list[Capability] = []
        if not probe.available:
            return caps
        for source, input_name in FORMAT_TO_INPUT.items():
            for target in sorted(EXPORT_TARGETS, key=lambda x: x.value):
                requires: list[str] = []
                notes: list[str] = []
                if source in _MODEL_SOURCES:
                    requires.append("Docling layout models (torch, models-local extra)")
                    notes.append(
                        "Image input uses the standard Docling PDF pipeline and may need model downloads."
                    )
                if source in (FormatId.DOC, FormatId.RTF, FormatId.PPT, FormatId.XLS):
                    requires.append("LibreOffice (legacy conversion before parsing)")
                if input_name == "PDF" and target is not None:
                    notes.append(
                        "PDF text uses the model-free native pipeline by default; "
                        "the standard pipeline with OCR is optional."
                    )
                verified = (
                    source in _VERIFIED_SOURCES
                    and target in _VERIFIED_TARGETS
                    and not requires
                )
                if target == FormatId.VTT:
                    verified = False
                    notes.append("VTT export is useful only for transcript documents.")
                caps.append(
                    build_capability(
                        adapter_id=self.adapter_id,
                        engine=self.display_name,
                        engine_version=probe.version,
                        source=source,
                        target=target,
                        operation_kind=OperationKind.CONTENT_EXTRACTION,
                        lossiness=Lossiness.POTENTIALLY_LOSSY,
                        metadata_preservation=MetadataPreservation.PARTIAL,
                        verified=verified,
                        priority=10,
                        requires=requires,
                        quality_notes=notes,
                        test_id="tests/test_content_adapter.py",
                        supported_options=[
                            "profile",
                            "extract_images",
                            "ocr_engine",
                            "ocr_language",
                        ],
                    )
                )
        return caps

    def _input_format(self, input_name: str):
        from docling.datamodel.base_models import InputFormat

        value = getattr(InputFormat, input_name, None)
        if value is None:
            raise UnsupportedRouteError(
                f"Docling InputFormat.{input_name} is not available in this version."
            )
        return value

    def _ocr_options(self, engine: str, language: str):
        """Build Docling OCR options for the selected engine on CPU."""
        from docling.datamodel import pipeline_options as po

        lang = [chunk.strip() for chunk in language.split(",") if chunk.strip()]
        if not lang:
            lang = ["en"]
        if engine == "auto":
            return None
        if engine == "rapidocr":
            return po.RapidOcrOptions(lang=lang)
        if engine == "tesseract":
            return po.TesseractOcrOptions(
                lang=[_TESSERACT_LANG.get(code, code) for code in lang]
            )
        if engine == "tesseract_cli":
            return po.TesseractCliOcrOptions(
                lang=[_TESSERACT_LANG.get(code, code) for code in lang]
            )
        if engine == "easyocr":
            return po.EasyOcrOptions(lang=lang, use_gpu=False)
        raise ConversionFailedError(
            f"Unknown Docling OCR engine: {engine!r}",
            details={"ocr_engine": engine},
        )

    def _standard_options(self):
        from docling.datamodel.accelerator_options import (
            AcceleratorDevice,
            AcceleratorOptions,
        )
        from docling.datamodel.pipeline_options import PdfPipelineOptions

        doc = self.settings.docling
        extra: dict[str, Any] = {}
        if doc.do_ocr:
            ocr_options = self._ocr_options(doc.ocr_engine, doc.ocr_language)
            if ocr_options is not None:
                extra["ocr_options"] = ocr_options
        return PdfPipelineOptions(
            do_ocr=doc.do_ocr,
            do_table_structure=doc.do_table_structure,
            document_timeout=doc.pdf_document_timeout,
            generate_page_images=doc.generate_page_images,
            artifacts_path=Path(doc.artifacts_path) if doc.artifacts_path else None,
            enable_remote_services=False,
            accelerator_options=AcceleratorOptions(device=AcceleratorDevice.CPU),
            **extra,
        )

    def _get_converter(self, input_name: str, profile: str):
        key = (input_name, profile)
        with self._lock:
            if key in self._converters:
                return self._converters[key]
            from docling.datamodel.pipeline_options import NativePdfPipelineOptions
            from docling.document_converter import (
                DocumentConverter,
                ImageFormatOption,
                NativePdfFormatOption,
                PdfFormatOption,
            )

            input_format = self._input_format(input_name)
            doc = self.settings.docling
            kwargs: dict[str, Any] = {"allowed_formats": [input_format]}
            if input_name == "PDF":
                if profile == "native":
                    pipeline_options = NativePdfPipelineOptions(
                        document_timeout=doc.pdf_document_timeout,
                        generate_page_images=doc.generate_page_images,
                    )
                    kwargs["format_options"] = {
                        input_format: NativePdfFormatOption(
                            pipeline_options=pipeline_options
                        )
                    }
                else:
                    standard_options = self._standard_options()
                    kwargs["format_options"] = {
                        input_format: PdfFormatOption(pipeline_options=standard_options)
                    }
            elif input_name == "IMAGE":
                image_options = self._standard_options()
                kwargs["format_options"] = {
                    input_format: ImageFormatOption(pipeline_options=image_options)
                }
            converter = DocumentConverter(**kwargs)
            self._converters[key] = converter
            return converter

    def convert_all_documents(
        self,
        paths: list[Path],
        *,
        input_name: str = "DOCX",
        profile: str | None = None,
    ) -> list[Any]:
        """Convert several documents with one cached converter (convert_all)."""
        chosen = profile or self.settings.docling.pdf_profile
        converter = self._get_converter(input_name, chosen)
        with self._convert_lock:
            return list(
                converter.convert_all(
                    [Path(p) for p in paths],
                    raises_on_error=False,
                    max_num_pages=self.settings.docling.max_pages,
                    max_file_size=self.settings.docling.max_file_size,
                )
            )

    @staticmethod
    def _finalize_assets(
        text: str, workspace: Path, assets_dir: Path, target: FormatId
    ) -> tuple[str, list[Path], list[str]]:
        """Deduplicate extracted images by content hash and check links."""
        warnings: list[str] = []
        if not assets_dir.is_dir():
            return text, [], warnings
        canonical_by_hash: dict[str, Path] = {}
        rewritten = text
        for path in sorted(p for p in assets_dir.rglob("*") if p.is_file()):
            digest = hashlib.sha256(path.read_bytes()).hexdigest()[:16]
            canonical = assets_dir / f"{digest}{path.suffix.lower()}"
            old_link = path.relative_to(workspace).as_posix()
            new_link = canonical.relative_to(workspace).as_posix()
            if digest in canonical_by_hash:
                path.unlink()
            elif path != canonical:
                if canonical.exists():
                    canonical.unlink()
                path.rename(canonical)
                canonical_by_hash[digest] = canonical
            else:
                canonical_by_hash[digest] = path
            if old_link != new_link:
                rewritten = rewritten.replace(old_link, new_link)
        assets = sorted(p for p in assets_dir.rglob("*") if p.is_file())
        for link in _local_links(rewritten, target):
            if not (workspace / link).is_file():
                warnings.append(f"local asset link is missing: {link}")
        return rewritten, assets, warnings

    def convert(
        self, request: ConversionRequest, step: RouteStep, ctx: AdapterContext
    ) -> AdapterOutcome:
        input_name = FORMAT_TO_INPUT[step.source_format]
        target = step.target_format
        profile = request.pdf_profile or self.settings.docling.pdf_profile
        if profile not in ("native", "standard"):
            raise ConversionFailedError(
                f"Unknown PDF profile: {profile!r}. Use native or standard.",
                details={"pdf_profile": profile},
            )
        try:
            converter = self._get_converter(input_name, profile)
        except ImportError as exc:
            raise ConversionFailedError(
                f"Docling extra missing for {step.source_format.value}: {exc}",
                details={"source_format": step.source_format.value},
            ) from exc
        src = Path(request.input)
        pdf_analysis: dict[str, Any] | None = None
        pre_warnings: list[WarningInfo] = []
        if step.source_format == FormatId.PDF:
            analysis = analyze_pdf(src, max_pages=self.settings.docling.max_pages)
            pdf_analysis = analysis.to_dict()
            if analysis.encrypted:
                raise ProtectedFileError(
                    f"PDF {src.name} is encrypted or password protected. "
                    "OmniFile does not bypass PDF protection.",
                    details={"path": str(src), "notes": analysis.notes},
                )
            if analysis.kind == "scanned":
                pre_warnings.append(
                    WarningInfo(
                        code="PDF_NO_TEXT_LAYER",
                        message=(
                            "PDF has no usable text layer; use an OCR route for "
                            "scanned pages."
                        ),
                        details=pdf_analysis,
                    )
                )
            elif analysis.ocr_quality == "suspicious":
                pre_warnings.append(
                    WarningInfo(
                        code="PDF_BAD_OCR",
                        message=(
                            "PDF text layer looks like poor OCR; consider a fresh "
                            "OCR route."
                        ),
                        details=pdf_analysis,
                    )
                )
        ctx.report(f"docling convert {src.name} -> {target.value}")
        try:
            with self._convert_lock:
                result = converter.convert(
                    src,
                    raises_on_error=False,
                    max_num_pages=self.settings.docling.max_pages,
                    max_file_size=self.settings.docling.max_file_size,
                )
        except Exception as exc:
            raise ConversionFailedError(
                f"Docling conversion failed for {src.name}: {exc}",
                details={"source_format": step.source_format.value, "error": str(exc)},
            ) from exc

        status = getattr(result.status, "value", str(result.status))
        errors: list[ErrorInfo] = []
        for item in getattr(result, "errors", []) or []:
            errors.append(
                ErrorInfo(
                    code="DOCLING_ERROR_ITEM",
                    message=str(getattr(item, "error_message", item)),
                    details={"component": str(getattr(item, "component_type", ""))},
                )
            )
        if status in ("failure", "skipped"):
            detail = "; ".join(e.message for e in errors) or "no error detail"
            raise ConversionFailedError(
                f"Docling could not convert {src.name} ({status}): {detail}",
                details={"status": status, "errors": [e.model_dump() for e in errors]},
            )

        document = result.document
        method_name, ext, mime = EXPORTS[target]
        method = getattr(document, method_name, None)
        if method is None:
            raise UnsupportedRouteError(
                f"DoclingDocument.{method_name} is not available in this Docling version."
            )
        extract_images = option_bool(request.options, "extract_images") and target in (
            FormatId.MD,
            FormatId.HTML,
        )
        assets_dir = ctx.workspace / "assets"
        export_kwargs: dict[str, Any] = {}
        if extract_images:
            from docling_core.types.doc.base import ImageRefMode

            export_kwargs = {
                "image_mode": ImageRefMode.REFERENCED,
                "image_dir": str(assets_dir),
                "image_uri_prefix": "assets/",
            }
        try:
            exported = method(**export_kwargs)
        except Exception as exc:
            raise ConversionFailedError(
                f"Docling export {method_name} failed: {exc}",
                details={"target": target.value, "error": str(exc)},
            ) from exc
        if isinstance(exported, dict):
            text = json.dumps(exported, ensure_ascii=False, indent=2)
        elif isinstance(exported, str):
            text = exported
        else:
            raise ConversionFailedError(
                f"Unexpected export result type: {type(exported).__name__}"
            )
        assets: list[Path] = []
        asset_warnings: list[str] = []
        if extract_images:
            text, assets, asset_warnings = self._finalize_assets(
                text, ctx.workspace, assets_dir, target
            )
        out = ctx.workspace / f"output.{ext}"
        out.write_text(text, encoding="utf-8", newline="\n")

        warnings: list[WarningInfo] = list(pre_warnings)
        for message in asset_warnings:
            warnings.append(WarningInfo(code="ASSET_LINK_MISSING", message=message))
        if status == "partial_success":
            warnings.append(
                WarningInfo(
                    code="PARTIAL_SUCCESS",
                    message="Docling reported partial success; some items failed.",
                )
            )
        for error in errors:
            warnings.append(
                WarningInfo(
                    code="DOCLING_ERROR_ITEM",
                    message=error.message,
                    details=error.details,
                )
            )
        pages = len(getattr(document, "pages", {}) or {})
        doc_meta = getattr(document, "metadata", None)
        metadata: dict[str, Any] = {
            "docling_status": status,
            "pages": pages,
            "mime": mime,
            "export": method_name,
            "assets": len(assets),
        }
        if pdf_analysis is not None:
            metadata["pdf_analysis"] = pdf_analysis
        if doc_meta is not None:
            origin = getattr(doc_meta, "origin", None)
            if origin is not None:
                filename = getattr(origin, "filename", None)
                if filename:
                    metadata["origin_filename"] = str(filename)
        return AdapterOutcome(
            files=[out, *assets], warnings=warnings, metadata=metadata
        )

    def validate(
        self, path: Path, target: FormatId, request: ConversionRequest
    ) -> ValidationEvidence:
        evidence = self._basic_validation(
            path, level=ValidationLevel.REOPEN, validator="docling_adapter"
        )
        if not evidence.passed:
            return evidence
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            evidence.passed = False
            evidence.details["error"] = str(exc)
            return evidence
        if target == FormatId.JSON:
            try:
                json.loads(text)
            except json.JSONDecodeError as exc:
                evidence.passed = False
                evidence.details["error"] = f"invalid JSON: {exc}"
                return evidence
            evidence.details["json_valid"] = True
        elif target == FormatId.VTT:
            if not text.lstrip().startswith("WEBVTT"):
                evidence.passed = False
                evidence.details["error"] = "WebVTT header not found"
                return evidence
            evidence.details["vtt_header"] = True
        else:
            if not text.strip():
                evidence.passed = False
                evidence.details["error"] = "exported text is empty"
                return evidence
        if target in (FormatId.MD, FormatId.HTML):
            links = _local_links(text, target)
            missing = [link for link in links if not (path.parent / link).is_file()]
            evidence.details["links_checked"] = len(links)
            if missing:
                evidence.passed = False
                evidence.details["links_missing"] = missing
                evidence.details["error"] = "missing local asset link: " + missing[0]
                return evidence
        evidence.details["chars"] = len(text)
        return evidence
