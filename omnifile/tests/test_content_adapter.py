"""Integration tests for the Docling content adapter using real documents."""

from __future__ import annotations

import json
import logging
import re
import threading
from pathlib import Path

import pytest

from omnifile.adapters.base import AdapterContext
from omnifile.adapters.content import DoclingAdapter
from omnifile.config import Settings
from omnifile.errors import ConversionFailedError
from omnifile.models import (
    Capability,
    CapabilityStatus,
    FormatId,
    JobStatus,
    OperationKind,
)
from omnifile.planner import plan_route
from omnifile.runner import JobManager, exit_code_for_result
from omnifile.verify import sha256_file
from tests.helpers import (
    make_csv,
    make_docx,
    make_docx_with_image,
    make_html,
    make_md,
    make_pdf,
    make_png,
    make_pptx,
    make_srt,
    make_two_column_pdf,
    make_txt,
    make_xlsx,
    request,
    write,
)


def _out(tmp_path: Path, source: Path, target: str) -> Path:
    return tmp_path / "out" / f"{source.stem}.{target}"


def test_docx_to_markdown_html_json_text(manager, tmp_path: Path) -> None:
    source = make_docx(tmp_path / "plan.docx")
    md = _out(tmp_path, source, "md")
    result = manager.run_file(request(source, "md", md))
    assert result.status == JobStatus.SUCCEEDED
    assert result.route is not None and len(result.route.steps) == 1
    assert result.adapter_id == "docling"
    assert result.operation_kind.value == "content_extraction"
    assert result.metadata is not None
    assert result.metadata.sha256 == sha256_file(source)
    assert result.validation_level.value == "reopen"
    text = md.read_text(encoding="utf-8")
    assert "Project Plan" in text
    assert "Widgets" in text and "42" in text

    html = _out(tmp_path, source, "html")
    assert manager.run_file(request(source, "html", html)).status == JobStatus.SUCCEEDED
    html_text = html.read_text(encoding="utf-8")
    assert "Project Plan" in html_text and "<table" in html_text

    json_out = _out(tmp_path, source, "json")
    result = manager.run_file(request(source, "json", json_out))
    assert result.status == JobStatus.SUCCEEDED
    data = json.loads(json_out.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    assert "texts" in data and "pages" in data
    assert data.get("schema_name") == "DoclingDocument"

    txt = _out(tmp_path, source, "txt")
    assert manager.run_file(request(source, "txt", txt)).status == JobStatus.SUCCEEDED
    txt_text = txt.read_text(encoding="utf-8")
    assert "Project Plan" in txt_text
    assert "**" not in txt_text


def test_pdf_native_pipeline_to_markdown(manager, tmp_path: Path) -> None:
    source = make_pdf(tmp_path / "report.pdf", pages=2)
    md = _out(tmp_path, source, "md")
    result = manager.run_file(request(source, "md", md))
    assert result.status == JobStatus.SUCCEEDED, result.errors
    assert result.adapter_version == "2.159.2"
    text = md.read_text(encoding="utf-8")
    assert "Quarterly Report - page 1" in text
    assert "Revenue grew in the second quarter." in text
    assert "Page 2 of 2" in text
    assert result.engine_metadata.get("pages") == 2
    assert result.engine_metadata.get("docling_status") == "success"
    assert result.timings.total_seconds > 0


def test_pdf_to_doctags_and_doclang(manager, tmp_path: Path) -> None:
    source = make_pdf(tmp_path / "report.pdf", pages=1)
    doctags = _out(tmp_path, source, "doctags")
    result = manager.run_file(request(source, "doctags", doctags))
    assert result.status == JobStatus.SUCCEEDED, result.errors
    assert "Quarterly Report" in doctags.read_text(encoding="utf-8")

    doclang = _out(tmp_path, source, "doclang")
    result = manager.run_file(request(source, "doclang", doclang))
    assert result.status == JobStatus.SUCCEEDED, result.errors
    assert len(doclang.read_text(encoding="utf-8")) > 50


def test_html_markdown_csv_txt_to_markdown(manager, tmp_path: Path) -> None:
    html = make_html(tmp_path / "page.html")
    html_md = _out(tmp_path, html, "md")
    result = manager.run_file(request(html, "md", html_md))
    assert result.status == JobStatus.SUCCEEDED
    text = html_md.read_text(encoding="utf-8")
    assert "Quarterly Summary" in text and "Widgets" in text

    markdown = make_md(tmp_path / "notes.md")
    md_html = _out(tmp_path, markdown, "html")
    result = manager.run_file(request(markdown, "html", md_html))
    assert result.status == JobStatus.SUCCEEDED
    assert "Sample Document" in md_html.read_text(encoding="utf-8")

    csv_file = make_csv(tmp_path / "people.csv")
    csv_md = _out(tmp_path, csv_file, "md")
    result = manager.run_file(request(csv_file, "md", csv_md))
    assert result.status == JobStatus.SUCCEEDED
    csv_text = csv_md.read_text(encoding="utf-8")
    assert "Ali" in csv_text and "Tehran" in csv_text

    txt_file = make_txt(tmp_path / "plain.txt")
    txt_md = _out(tmp_path, txt_file, "md")
    result = manager.run_file(request(txt_file, "md", txt_md))
    assert result.status == JobStatus.SUCCEEDED
    assert "Plain text line one." in txt_md.read_text(encoding="utf-8")


def test_xlsx_and_pptx_to_markdown(manager, tmp_path: Path) -> None:
    xlsx = make_xlsx(tmp_path / "sales.xlsx")
    xlsx_md = _out(tmp_path, xlsx, "md")
    result = manager.run_file(request(xlsx, "md", xlsx_md))
    assert result.status == JobStatus.SUCCEEDED, result.errors
    text = xlsx_md.read_text(encoding="utf-8")
    assert "North" in text and "25" in text and "Synthetic workbook" in text

    pptx = make_pptx(tmp_path / "deck.pptx")
    pptx_md = _out(tmp_path, pptx, "md")
    result = manager.run_file(request(pptx, "md", pptx_md))
    assert result.status == JobStatus.SUCCEEDED, result.errors
    text = pptx_md.read_text(encoding="utf-8")
    assert "Synthetic Deck" in text
    assert "Second Slide" in text
    assert "Text box content" in text


def test_multicolumn_reading_order_and_table_structure(manager, tmp_path: Path) -> None:
    docx = make_docx(tmp_path / "plan.docx")
    md = _out(tmp_path, docx, "md")
    result = manager.run_file(request(docx, "md", md))
    assert result.status == JobStatus.SUCCEEDED, result.errors
    table_text = md.read_text(encoding="utf-8")
    assert re.search(r"\|\s*Item\s*\|\s*Value\s*\|", table_text)
    assert re.search(r"\|\s*Widgets\s*\|\s*42\s*\|", table_text)

    pdf = make_two_column_pdf(tmp_path / "columns.pdf")
    out = _out(tmp_path, pdf, "md")
    result = manager.run_file(request(pdf, "md", out))
    assert result.status == JobStatus.SUCCEEDED, result.errors
    text = out.read_text(encoding="utf-8")
    positions = [
        text.index(line)
        for line in (
            "Left column first line.",
            "Left column second line.",
            "Left column third line.",
            "Right column first line.",
            "Right column second line.",
            "Right column third line.",
        )
    ]
    assert positions == sorted(positions)


def test_multistep_srt_to_markdown(manager, tmp_path: Path) -> None:
    source = make_srt(tmp_path / "subs.srt")
    out = _out(tmp_path, source, "md")
    result = manager.run_file(request(source, "md", out))
    assert result.status == JobStatus.SUCCEEDED, result.errors
    assert result.route is not None
    assert [step.adapter_id for step in result.route.steps] == ["pysubs2", "docling"]
    assert result.adapter_id == "pysubs2+docling"
    assert result.lossiness.value == "potentially_lossy"
    text = out.read_text(encoding="utf-8")
    assert "Hello world" in text


def test_malformed_pdf_fails_without_output(manager, tmp_path: Path) -> None:
    source = write(tmp_path / "broken.pdf", b"%PDF-1.4\nthis is not a real pdf body\n")
    out = _out(tmp_path, source, "md")
    result = manager.run_file(request(source, "md", out))
    assert result.status == JobStatus.FAILED
    assert result.errors[0].code == "CONVERSION_FAILED"
    assert exit_code_for_result(result) == 4
    assert not out.exists()


def test_unsupported_route_is_blocked(manager, tmp_path: Path) -> None:
    source = make_docx(tmp_path / "plan.docx")
    result = manager.run_file(request(source, "bmp", tmp_path / "plan.bmp"))
    assert result.status == JobStatus.BLOCKED
    assert result.errors[0].code == "UNSUPPORTED_ROUTE"
    assert exit_code_for_result(result) == 3


def test_format_mismatch_warning_is_kept(manager, tmp_path: Path) -> None:
    fake = make_png(tmp_path / "photo.docx")
    out = _out(tmp_path, fake, "bmp")
    result = manager.run_file(request(fake, "bmp", out))
    assert result.status == JobStatus.SUCCEEDED
    assert any(w.code == "FORMAT_MISMATCH" for w in result.warnings)


def test_pdf_page_limit_is_enforced(tmp_path: Path, registry) -> None:
    settings = Settings(
        storage={
            "db_path": str(tmp_path / "state.sqlite"),
            "artifacts_dir": str(tmp_path / "artifacts"),
        },
        docling={"max_pages": 1},
        resources={"timeout_seconds": 90.0},
    )
    with JobManager(settings, registry=registry) as manager:
        source = make_pdf(tmp_path / "report.pdf", pages=2)
        out = tmp_path / "report.md"
        result = manager.run_file(request(source, "md", out))
        assert result.status == JobStatus.FAILED
        assert result.errors[0].code == "CONVERSION_FAILED"
        assert not out.exists()


@pytest.mark.parametrize("target", ["pdf", "epub"])
def test_markdown_to_binary_needs_a_markup_adapter(tmp_path: Path, target: str) -> None:
    from omnifile.registry import CapabilityRegistry

    missing = str(tmp_path / "missing-tool")
    isolated = Settings(
        storage={
            "db_path": str(tmp_path / "state.sqlite"),
            "artifacts_dir": str(tmp_path / "artifacts"),
            "probe_cache_ttl_seconds": 0,
        },
        tools={"pandoc": missing, "ebook_convert": missing, "soffice": missing},
        resources={"timeout_seconds": 90.0, "probe_timeout_seconds": 10.0},
    )
    isolated_registry = CapabilityRegistry(isolated)
    isolated_registry.probe_all()
    source = make_md(tmp_path / "notes.md")
    with JobManager(isolated, registry=isolated_registry) as isolated_manager:
        result = isolated_manager.run_file(
            request(source, target, tmp_path / f"notes.{target}")
        )
    # With no markup adapter installed these routes stay unsupported.
    assert result.status in (JobStatus.BLOCKED, JobStatus.FAILED)
    assert result.errors[0].code in ("UNSUPPORTED_ROUTE", "UNSUPPORTED_FORMAT")


def test_converter_is_reused_and_thread_safe(tmp_path: Path, registry) -> None:
    adapter = DoclingAdapter(Settings())
    first = adapter._get_converter("DOCX", "native")
    second = adapter._get_converter("DOCX", "native")
    assert first is second

    plan = plan_route(registry, FormatId.DOCX, FormatId.MD)
    assert plan is not None
    step = plan.steps[0]
    sources = [make_docx(tmp_path / f"doc{index}.docx") for index in range(2)]
    results: list[object] = []
    errors: list[BaseException] = []

    def worker(index: int, source: Path) -> None:
        try:
            workspace = tmp_path / f"work{index}"
            workspace.mkdir()
            ctx = AdapterContext(
                job_id=f"job{index}",
                workspace=workspace,
                settings=Settings(),
                logger=logging.getLogger("test"),
            )
            outcome = adapter.convert(
                request(source, "md", workspace / "out.md"), step, ctx
            )
            assert outcome.files[0].is_file()
            results.append(outcome)
        except BaseException as exc:  # pragma: no cover - test failure detail
            errors.append(exc)

    threads = [
        threading.Thread(target=worker, args=(index, source))
        for index, source in enumerate(sources)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=120)
    assert not errors, errors
    assert len(results) == 2
    assert list(adapter._converters) == [("DOCX", "native")]


def test_convert_all_handles_multiple_documents(tmp_path: Path) -> None:
    from docling.datamodel.base_models import ConversionStatus

    adapter = DoclingAdapter(Settings())
    sources = [
        make_docx(tmp_path / "one.docx"),
        make_docx(tmp_path / "two.docx"),
    ]
    results = adapter.convert_all_documents(sources, input_name="DOCX")
    assert len(results) == 2
    for result in results:
        assert result.status == ConversionStatus.SUCCESS
        assert "Project Plan" in result.document.export_to_markdown()


class _StubRegistry:
    def all_capabilities(self) -> list[Capability]:
        return [
            Capability(
                capability_id="docling:docx:md:content_extraction",
                source_format=FormatId.DOCX,
                target_format=FormatId.MD,
                adapter_id="docling",
                engine="Docling",
                operation_kind=OperationKind.CONTENT_EXTRACTION,
                status=CapabilityStatus.SUPPORTED,
            )
        ]


def _docx_md_step():
    plan = plan_route(_StubRegistry(), FormatId.DOCX, FormatId.MD)
    assert plan is not None
    return plan.steps[0]


def test_partial_success_keeps_error_items_and_warnings(
    tmp_path: Path, monkeypatch
) -> None:
    from docling.datamodel.base_models import ConversionStatus

    class FakeDocument:
        pages: dict = {}
        metadata = None

        def export_to_markdown(self) -> str:
            return "# Partial output\n"

    class FakeError:
        error_message = "page 2 failed"
        component_type = "page"

    class FakeResult:
        status = ConversionStatus.PARTIAL_SUCCESS
        errors = [FakeError()]
        document = FakeDocument()

    class FakeConverter:
        def convert(self, *args, **kwargs):
            return FakeResult()

    adapter = DoclingAdapter(Settings())
    monkeypatch.setattr(adapter, "_get_converter", lambda *a, **k: FakeConverter())
    source = make_docx(tmp_path / "plan.docx")
    workspace = tmp_path / "work"
    workspace.mkdir()
    ctx = AdapterContext(
        job_id="partial",
        workspace=workspace,
        settings=Settings(),
        logger=logging.getLogger("test"),
    )
    outcome = adapter.convert(request(source, "md"), _docx_md_step(), ctx)
    codes = {warning.code for warning in outcome.warnings}
    assert "PARTIAL_SUCCESS" in codes
    assert "DOCLING_ERROR_ITEM" in codes
    assert outcome.metadata["docling_status"] == "partial_success"


def test_failure_status_raises_conversion_error(tmp_path: Path, monkeypatch) -> None:
    from docling.datamodel.base_models import ConversionStatus

    class FakeResult:
        status = ConversionStatus.FAILURE
        errors = []
        document = None

    class FakeConverter:
        def convert(self, *args, **kwargs):
            return FakeResult()

    adapter = DoclingAdapter(Settings())
    monkeypatch.setattr(adapter, "_get_converter", lambda *a, **k: FakeConverter())
    workspace = tmp_path / "work"
    workspace.mkdir()
    ctx = AdapterContext(
        job_id="fail",
        workspace=workspace,
        settings=Settings(),
        logger=logging.getLogger("test"),
    )
    with pytest.raises(ConversionFailedError):
        adapter.convert(
            request(make_docx(tmp_path / "plan.docx"), "md"),
            _docx_md_step(),
            ctx,
        )


def test_extract_images_deduplicates_assets_and_keeps_links(
    manager, tmp_path: Path
) -> None:
    source = make_docx_with_image(tmp_path / "report.docx", duplicate=True)
    out = tmp_path / "out" / "report.md"
    result = manager.run_file(
        request(source, "md", out, options={"extract_images": True})
    )
    assert result.status == JobStatus.SUCCEEDED, result.errors
    text = out.read_text(encoding="utf-8")
    links = re.findall(r"\]\((assets/[^)]+)\)", text)
    assert links, text
    assets_dir = out.parent / "assets"
    assets = sorted(assets_dir.iterdir())
    assert len(assets) == 1
    assert len(assets[0].stem) == 16
    assert all((out.parent / link).is_file() for link in links)
    assert result.engine_metadata["assets"] == 1
    paths = {artifact.path for artifact in result.outputs}
    assert str(out.resolve()) in paths
    assert any("assets" in path for path in paths)


def test_html_export_with_images_has_relative_links(manager, tmp_path: Path) -> None:
    source = make_docx_with_image(tmp_path / "report.docx")
    out = tmp_path / "out" / "report.html"
    result = manager.run_file(
        request(source, "html", out, options={"extract_images": True})
    )
    assert result.status == JobStatus.SUCCEEDED, result.errors
    text = out.read_text(encoding="utf-8")
    links = re.findall(r'src="(assets/[^"]+)"', text)
    assert links
    assert all((out.parent / link).is_file() for link in links)


def test_ocr_options_are_built_for_cpu_backends() -> None:
    adapter = DoclingAdapter(
        Settings(
            docling={"do_ocr": True, "ocr_engine": "tesseract", "ocr_language": "fa,en"}
        )
    )
    tesseract = adapter._ocr_options("tesseract", "fa,en")
    assert tesseract is not None and tesseract.lang == ["fas", "eng"]
    rapid = adapter._ocr_options("rapidocr", "en")
    assert rapid is not None and rapid.lang == ["en"]
    easy = adapter._ocr_options("easyocr", "en")
    assert easy is not None and easy.use_gpu is False
    assert adapter._ocr_options("auto", "en") is None
    with pytest.raises(ConversionFailedError):
        adapter._ocr_options("unknown", "en")
    standard = adapter._standard_options()
    assert standard.do_ocr is True
    assert standard.enable_remote_services is False
    assert standard.accelerator_options.device.value == "cpu"


def test_probe_reports_ocr_backend_availability(registry) -> None:
    probe = registry.probes()["docling"]
    backends = probe.details["ocr_backends"]
    assert set(backends) == {"rapidocr", "tesseract", "easyocr", "torch"}
    assert all(isinstance(value, bool) for value in backends.values())
