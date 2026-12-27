# PROVENANCE — ثبت منبع کد و ایده‌ها

- تاریخ ایجاد: 2026-12-23
- فاز: PHASE-01 / `P01-T04`
- دامنه: کد محصول `omnifile/`، Dependencyها و الگوهای طراحی

## 1. کد منتقل‌شده (Copy/Adapt)

| شناسه | منبع | Path | Commit SHA | مجوز | فایل Notice | وضعیت |
|---|---|---|---|---|---|---|
| — | — | — | — | — | — | هیچ کدی Copy یا Adapt نشد |

**نتیجه `P01-T04-S01` و `S02`:** هیچ سورسی از پروژه‌های تحقیق‌شده (UNICONVERT، Docling، Xberg، Marker، MarkItDown) کپی نشد. ایده‌های زیر فقط به‌عنوان مفهوم طراحی بررسی شدند و پیاده‌سازی محصول مستقل نوشته شد:

1. Registry فقط موتورهای نصب‌شده را نشان می‌دهد (الگوی رایج؛ از `docs/engines.md` در UNICONVERT).
2. تشخیص با چند شاهد (پسوند، magic، MIME) به‌جای اعتماد به پسوند.
3. سیاست overwrite و محافظت از فایل موجود.
4. اجرای Subprocess با آرگومان‌های جدا، بدون shell، timeout و cancel.
5. اعتبارسنجی مسیر اعضای Archive (zip-slip) — با محدودیت‌های حجم و تعداد عضو که در UNICONVERT یافت نشد.

این ایده‌ها عمومی و مستقل از کد منبع هستند. اگر در آینده کد واقعی Copy/Adapt شود، این جدول باید Source URL، Path، Commit SHA، License و Notice را ثبت کند.

## 2. Dependencyهای مستقیم

| بسته | نسخه | مجوز | Source | یادداشت |
|---|---|---|---|---|
| `docling-slim` | `==2.159.2` | MIT | https://github.com/docling-project/docling | هسته استخراج محتوا؛ فقط API عمومی |
| `pysubs2` | `>=1.9.0,<2.0.0` | MIT | https://github.com/tkarabela/pysubs2 | زیرنویس |
| Pillow (transitive از Docling) | `>=10,<14` | MIT-CMU | https://github.com/python-pillow/Pillow | تصویر |

فهرست کامل مجوزهای بسته‌های transitive در `THIRD_PARTY_NOTICES.md` و SBOM (`artifacts/sbom/`) ثبت می‌شود.

## 3. پروژه‌های بررسی‌شده و پذیرفته‌نشده

| پروژه | مجوز | دلیل پذیرفته‌نشدن |
|---|---|---|
| Xberg (`xberg` 1.5.5) | MIT (اجزای Native با مجوزهای جدا) | Dependency اجباری نیست؛ فقط Provider آزمایشی آینده |
| Marker | کد Apache-2.0، وزن OpenRAIL-M | شرط مجوز وزن‌ها و وابستگی PyTorch؛ خارج از نسخه 1.0 |
| UNICONVERT | MIT | تنهایی نگهدارنده/تاریخچه کوتاه؛ Wrapper است نه موتور |
| Microsoft MarkItDown | — | در تحقیق اولیه بررسی شد؛ جایگزین هسته Docling نشد |

## 4. مدل‌ها و داده‌های تست

- وزن مدلی همراه مخزن یا نصب پایه نیست.
- Test Corpus فقط داده مصنوعی است که اسکریپت‌های تولید در `omnifile/tests/` می‌سازند.
- هیچ فایل شخصی یا محتوای دارای حق‌نشر شخص ثالث در مخزن نیست.

## 5. قواعد افزودن منبع جدید

1. پیش از افزودن Dependency یا Copy کد، ردیف جدید در `OSS_ADOPTION_MATRIX.md` اضافه کن.
2. برای Copy/Adapt، Commit SHA و مجوز را در جدول بخش 1 این سند ثبت کن.
3. فایل Notice را به‌روز کن.
4. اگر مجوز نامشخص است، کد وارد نشود.
