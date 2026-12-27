# PHASE-01 — گزارش فاز: ممیزی OSS، API و مجوزها

## 1. شناسه فاز

- فاز: PHASE-01 — ممیزی تکمیلی OSS، API و مجوزها
- تاریخ: 2026-12-23
- Branch: `freebuff/41ee5608e33fffa80a00ae96`
- Commit پایه: `cc6981bf`
- محیط: Linux Ubuntu 24.04 (gVisor)، Python 3.12.3، 2 vCPU، 4 GB RAM، ~7.4 GB آزاد

## 2. وضعیت Taskها

| Task | وضعیت | توضیح |
|---|---|---|
| `P01-T01` ممیزی Docling | `[x]` | Backend/Pipeline، OutputFormat، Export، API عمومی/خصوصی، خطا و محدودیت‌ها از کد `2.159.2` استخراج شد |
| `P01-T02` ممیزی Xberg | `[x]` | نسخه، مجوز، Wheel، API async، فرمت‌ها و OCR از منبع رسمی ثبت شد؛ نصب واقعی انجام نشد (Dependency اجباری نیست) |
| `P01-T03` ممیزی Adapterها | `[x]` | مجوز/نسخه/Windows/Redistribute همه ابزارها ثبت شد؛ جدول Format Pair واقعی در این VM ممکن نشد چون Binaryها غایب‌اند (در Capability Registry در زمان اجرا ساخته می‌شود) |
| `P01-T04` تصمیم انتقال کد | `[x]` | هیچ کدی Copy نشد؛ ایده‌ها ثبت شد؛ Marker رد شد؛ Provenance ساخته شد |

## 3. خروجی‌های فاز

- `docs/research/OSS_ADOPTION_MATRIX.md`
- `docs/oss/PROVENANCE.md`
- `THIRD_PARTY_NOTICES.md`

## 4. یافته‌های کلیدی `P01-T01` (Docling `2.159.2`)

### فرمت ورودی → Backend/Pipeline (`_get_default_option` در `docling/document_converter.py`)

- `SimplePipeline` برای: CSV، BOXNOTE، XLSX/XLS (Excel)، DOCX/DOC/RTF (Word)، PPTX/PPT (PowerPoint)، ODT/ODS/ODP، MD، AsciiDoc، HTML/MHTML، XML (USPTO/JATS/DocLang/XBRL)، MediaWiki، DCLX، JSON_DOCLING، VTT، LaTeX، EMAIL، EPUB، IWork، EBCDIC، AFP، CALENDAR.
- `PDF` → `ThreadedDoclingParseDocumentBackend` + `StandardPdfPipeline` (`PdfFormatOption`)؛ مسیر مدل‌سبک: `NativePdfFormatOption` → `NativePdfPipeline`.
- `IMAGE` → `ImageDocumentBackend` + `StandardPdfPipeline`.
- `METS_GBS` → `StandardPdfPipeline`.
- `AUDIO` → `AsrPipeline`؛ `VIDEO` → `VideoPipeline`.

### API عمومی در برابر خصوصی

- عمومی: `DocumentConverter(allowed_formats, format_options, progress_callback, show_progress)`، `initialize_pipeline()`، `convert()`، `convert_all()`، `convert_string()`؛ `InputFormat`/`OutputFormat`/`FormatToExtensions`؛ `FormatOption`ها؛ `ConversionResult`؛ `DoclingDocument` export methods.
- خصوصی (در محصول استفاده نمی‌شود): `_get_pipeline`، `_execute_pipeline`، `_process_document`، `_DocumentConversionInput`، `_get_default_option`.

### خروجی‌ها

- `OutputFormat`: `md`، `json`، `yaml`، `html`، `html_split_page`، `text`، `doctags`، `vtt`، `doclang`، `dclx`، `chunks`، `latex`.
- Exportهای `DoclingDocument` از `docling_core` می‌آیند: `export_to_markdown`، `export_to_html`، `export_to_text`، `export_to_dict`، `export_to_document_tokens`، `export_to_vtt`، `export_to_latex` (موجود بودن هر کدام در زمان اجرا بررسی می‌شود).
- JSON خروجی lossless است؛ Markdown ستون‌های Span جدول را Flatten می‌کند.

### خطا، محدودیت و Batch

- `convert()` پارامترهای `raises_on_error`، `max_num_pages`، `max_file_size`، `page_range`، `max_zip_member_size`، `max_zip_expanded_size`، `max_zip_member_count`، `progress_callback` دارد.
- `convert_all()` ورودی چندتایی می‌گیرد و Generator برمی‌گرداند؛ منبع چندسندی با `convert()` خطای `ConversionError` می‌دهد.
- `convert_string()` فقط MD، HTML، XML_DOCLANG، MEDIAWIKI را می‌پذیرد.
- `ConversionStatus`: `SUCCESS`، `PARTIAL_SUCCESS`، `FAILURE`، `SKIPPED`؛ `PARTIAL_SUCCESS` باید حفظ شود.
- محدودیت‌های امنیتی موجود: `ArchiveLimits` (`max_file_bytes`، `max_total_bytes`، `max_member_count`)، `max_image_pixels`، `max_remote_image_bytes`، `max_image_data_base64_bytes`، `document_timeout` در Pipeline Options.
- Progress: `progress_callback` در سطح Converter و در سطح هر Call.

## 5. تصمیم‌های فنی

1. هسته Docling با نسخه `2.159.2` به‌عنوان Dependency در بسته جدا `omnifile-engine` مصرف می‌شود. سورس بالادست در ریشه تغییر نمی‌کند.
2. `pysubs2` تنها Dependency مستقیم اضافه است (MIT، pure Python).
3. Xberg در 1.0 نیست. Marker به‌دلیل مجوز وزن‌ها رد شد.
4. هیچ کدی از پروژه‌های تحقیق‌شده کپی نشد.
5. Capabilityهای ابزارهای غایب در این VM با `probe()` در زمان اجرا `unavailable` می‌شوند.

## 6. محدودیت‌ها

- نصب واقعی Xberg و آزمون Rust build انجام نشد (Dependency اجباری نیست).
- Format Pair واقعی هر Binary خارجی در این VM ساخته نشد چون FFmpeg، LibreOffice، Pandoc، Calibre، OCRmyPDF، Tesseract و 7z غایب‌اند. رجیستری محصول در زمان اجرا از Probe می‌سازد.
- آزمون Windows به ماشین کاربر موکول است.

## 7. نقطه Resume بعدی

- PHASE-02 — محیط تکرارپذیر، بسته‌بندی و استاندارد توسعه.
