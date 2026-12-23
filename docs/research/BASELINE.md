# BASELINE — خط مبنای مخزن و محیط

- تاریخ: 2026-12-23
- فاز: PHASE-00 (تثبیت مخزن، شناخت محیط و خط مبنا)
- مخزن: `mostafafathi4-ui/Omni-Convert-Universal-File` (Private)
- Branch: `main`

## 1. Git baseline

| مورد | مقدار |
|---|---|
| مسیر Workspace | `/workspace/chats/de24d4e6a5b6c4062ae8e627/app` |
| Branch فعال | `main` |
| Commit پایه (پیش از تغییر این فاز) | `3b9cef5e34f5eb047fd3cd35070214860361229f` |
| پیام Commit پایه | `docs: add MASTER_PLAN.md` |
| تاریخ Commit پایه | 2026-12-23 17:43:51 +0000 |
| Remote | `origin` → `https://github.com/mostafafathi4-ui/Omni-Convert-Universal-File.git` |
| تغییرات staged | هیچ |
| تغییرات unstaged | هیچ |
| فایل untracked | هیچ |
| تعداد Branch در Remote | 30 |
| تعداد Tag در Remote | بیش از 100 (صفحه‌بندی‌شده؛ کامل شمرده نشد) |
| عمق Clone محلی | Shallow (`--depth 1`)؛ Tagها محلی نیستند |

هیچ فایل کاربر حذف یا جابه‌جا نشد. مخزن از ابتدا تمیز بود (`git status` خالی).

## 2. وضعیت محتوا

مخزن خالی نیست. کد کامل Docling (پروژه `docling-project/docling`) با تاریخچه Git در آن است.

مسئولیت فایل‌های موجود:

| مسیر | مسئولیت |
|---|---|
| `docling/` | کد کتابخانه Docling — مالکیت پروژه بالادست؛ در نسخه ۱.۰ ما آن را Dependency می‌گیریم و هسته را بازنویسی نمی‌کنیم |
| `packages/` | بسته‌بندی چندبخشی (docling-slim) |
| `tests/` | 301 فایل تست پروژه بالادست |
| `docs/` | مستندات بالادست |
| `MASTER_PLAN.md` | سند پلن ما (افزوده‌شده توسط ما) |
| `artifacts/` | خروجی گزارش‌های فاز ما |
| `docs/research/` | تحقیق و Baseline ما |

## 3. نسخه Core (Baseline تثبیت‌شده)

| مورد | مقدار | منبع |
|---|---|---|
| نام بسته | `docling-slim` | `pyproject.toml` |
| نسخه | `2.159.2` | `pyproject.toml`, `docling/__init__.py` |
| آخرین Release بالادست | `v2.159.2` (انتشار 2026-12-23) | GitHub Releases API |
| مجوز | MIT | `pyproject.toml`, `LICENSE` |
| `requires-python` | `>=3.10,<4.0` | `pyproject.toml` |
| Windows classifier | موجود: `Operating System :: Microsoft :: Windows` | `pyproject.toml` |
| Dependencyهای پایه | pydantic, docling-core, pydantic-settings, filetype, requests, certifi, pluggy, tqdm, langcodes | `pyproject.toml` |
| Extras کلیدی | `convert-core`, `extract-core`, `format-pdf`, `format-docx`, `format-pptx`, `format-xlsx`, `format-office`, `format-html`, `format-markdown`, `format-web` | `pyproject.toml` |
| Entry point CLI | `docling = docling.cli.main:app` | `pyproject.toml` |
| نصب‌کننده پیشنهادی | `uv` (فایل `uv.lock` در مخزن است) | مخزن |

**Baseline تثبیت‌شده:** نسخه `2.159.2`. ارتقای این نسخه بدون Gate مجاز نیست (طبق بخش ۱۲ پلن).

APIهای عمومی که باید بررسی شوند (P00-T03-S03) از همین نسخه در مخزن موجودند:

- `docling/document_converter.py` → کلاس `DocumentConverter`
- `docling/datamodel/document.py` → `DoclingDocument`
- `docling/datamodel/base_models.py` → InputFormat / OutputFormat
- `docling/datamodel/pipeline_options.py` → گزینه‌های Pipeline

## 4. خط مبنای تست

| بررسی | دستور | نتیجه |
|---|---|---|
| Syntax کل پکیج | `python3 -m compileall -q docling` | موفق (exit 0) |
| جمع‌آوری تست‌ها | `pytest --collect-only -q` | شکست: `ModuleNotFoundError: No module named 'docling_core'` |
| تعداد فایل تست | `find tests -name 'test_*.py' \| wc -l` | 301 |

**تفسیر (P00-T04-S03):** شکست بالا مشکل کد نیست؛ مشکل محیط است. Dependencyها در این VM نصب نشده‌اند. مرحله بعد: نصب محیط با `uv sync` (یا extras لازم) و اجرای تست‌های پایه در PHASE-02.

## 5. تصمیم‌های اولیه

1. کد Docling در این مخزن نسخه بالادست است و مالکیت آن با ما نیست. توسعه ما در لایه مستقل (بسته جدید `omnifile`) و Adapterها انجام می‌شود (طبق بخش ۱۷ پلن، بند ۳).
2. نسخه `2.159.2` به‌عنوان Baseline قفل شد.
3. محیط توسعه فعلی Linux است. محیط هدف کاربر Windows 10/11 است. هر تفاوت Windows باید جداگانه روی ماشین کاربر آزموده شود.
4. ابزارهای خارجی (FFmpeg، LibreOffice، Pandoc، Calibre، OCRmyPDF، Tesseract، 7z) در این VM نصب نیستند. این وضعیت برای Adapterها «unavailable» است، نه خطای کد.

## 6. معیار قبولی PHASE-00

| معیار | وضعیت |
|---|---|
| محیط و Git مستند شده | بله — `docs/research/ENVIRONMENT.md` |
| هیچ تغییر کاربر از دست نرفته | بله — مخزن از ابتدا تمیز بود |
| نسخه Core و مجوز روشن است | بله — `2.159.2` / MIT |
| دستور اجرای تست baseline مستند است | بله — بخش ۴ همین سند |
| آزمون PowerShell 5.1 | انجام نشد — Linux است؛ روی ماشین Windows کاربر لازم است |

نتیجه: PHASE-00 تا حدی که این محیط اجازه می‌دهد بسته شد. دو مورد باز است و در گزارش فاز با `[!]` ثبت شده‌اند.
