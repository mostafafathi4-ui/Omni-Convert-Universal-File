# OSS ADOPTION MATRIX — ممیزی مجوز، نسخه و پذیرش

- تاریخ ممیزی: 2026-12-23 (ممیزی تکمیلی PHASE-01)
- دامنه: Dependencyهای مستقیم، Adapterهای اختیاری، گزینه‌های جایگزین
- مرجع تصمیم: `MASTER_PLAN.md` بخش‌های 2، 3.4، 5 و PHASE-01

وضعیت هر جزء یکی از این‌ها است:

- **Adopted**: در نسخه 1.0 استفاده می‌شود.
- **Optional**: Adapter اختیاری است و فقط با ابزار نصب‌شده روی سیستم کاربر فعال می‌شود.
- **Reference only**: فقط به‌عنوان ایده یا مرجع بررسی شد. کد وارد محصول نشد.
- **Rejected**: وارد نسخه 1.0 نمی‌شود.

## 1. Dependencyهای Python

| جزء | نسخه بررسی‌شده | مجوز | Python / Windows | نقش در محصول | وضعیت | منبع |
|---|---|---|---|---|---|---|
| Docling (`docling-slim`) | `2.159.2` (قفل‌شده) | MIT | `>=3.10,<4.0`؛ classifier ویندوز دارد | هسته استخراج محتوا از API عمومی | **Adopted** (pin) | https://github.com/docling-project/docling ; `pyproject.toml` |
| `docling-core` | `>=2.109.0,<3.0.0` (transitive) | MIT | pure Python | مدل `DoclingDocument` و Exporterها | Adopted (transitive) | https://github.com/docling-project/docling-core |
| Pillow | `13.0.0` | MIT-CMU | wheel ویندوز x64 موجود | موتور تصویر | **Adopted** (از `convert-core` Docling) | https://pypi.org/project/pillow/ |
| pysubs2 | `1.9.1` | MIT | pure Python | زیرنویس SRT/ASS/SSA/VTT | **Adopted** | https://pypi.org/project/pysubs2/ |
| RapidOCR | `3.10.1` | Apache-2.0 | از طریق pip؛ مدل‌ها همراه بسته | OCR سبک (فقط در Extra Docling `feat-ocr-rapidocr*`) | Optional (نصب پیش‌فرض ندارد) | https://pypi.org/project/rapidocr/ |
| Xberg Python binding | `1.5.5` (2026-11-30) | MIT (مخزن)؛ اجزای Native: Tesseract Apache-2.0، Leptonica BSD-2، ONNX Runtime MIT؛ بخشی از وزن‌ها Apache-2.0/MIT | `>=3.11`؛ wheel `win_amd64` موجود (~60MB)؛ ساخت از سورس Rust لازم دارد | Provider آزمایشی آینده (استخراج/OCR) | **Reference only** — Dependency اجباری نیست | https://pypi.org/project/xberg/ ; https://github.com/xberg-io/xberg/blob/main/THIRD_PARTY_LICENSES.md |
| Marker | — | کد Apache-2.0؛ وزن‌ها modified OpenRAIL-M (شرط درآمد/بودجه < 5M دلار) | PyTorch | جایگزین احتمالی PDF | **Rejected** در نسخه 1.0 | https://github.com/datalab-to/marker ; `MODEL_LICENSE` |
| UNICONVERT | commit `5d50835` (2026-08-21) | MIT | Python + PySide6 | فقط ایده‌های Registry/Detection/Process/Archive | **Reference only** — کد Copy نشد | https://github.com/YKMadhav/UNICONVERT |

نکته‌های Xberg (P01-T02):

- API پایتون فقط async است: `extract` و `extract_batch`. تابع تبدیل همگام یا تابع conversion مستقل یافت نشد. خروجی از طریق گزینه‌های استخراج (مثل `output_format`) تعیین می‌شود.
- فرمت‌های اعلام‌شده: 116 فرمت سند. OCR: Tesseract (بیش از 100 زبان) و PaddleOCR (بیش از 80 زبان).
- بیشتر وزن‌های مدل در اولین استفاده دانلود می‌شوند؛ فقط داده انگلیسی Tesseract در wheel است.
- `requires-python >= 3.11` و نصب بدون Rust روی wheel آماده ممکن است. تست نصب واقعی در این VM انجام نشد (PHASE-02 فقط Dependency پایه محصول را نصب می‌کند). برای نسخه 1.0 پذیرفته نشد.
- نتیجه: Provider آزمایشی آینده ارزش دارد، ولی افزودن Dependency اجباری مجاز نیست.

## 2. ابزارهای خارجی (Binary)

نسخه‌ها از آخرین Release رسمی در تاریخ ممیزی است. وجود واقعی روی این VM با `command -v` بررسی شد؛ هیچ‌کدام نصب نیستند (جزئیات در `docs/research/ENVIRONMENT.md`). برای همین، Format Pair واقعی هر Binary با Probe روی این VM ساخته نشد و در Capability Registry «unavailable» می‌شود.

| ابزار | نسخه | مجوز | Windows x86_64 | Redistribute توسط محصول؟ | نقش | وضعیت |
|---|---|---|---|---|---|---|
| FFmpeg + ffprobe | 9.1 | LGPL-2.1+ (build پیش‌فرض) یا GPL-2+ اگر `--enable-gpl` | بله (build شخص ثالث؛ FFmpeg خودش installer ویندوز نمی‌سازد) | بله با رعایت مجوز همان build؛ buildهای GPL برای توزیع تجاری محدودیت دارند | صوت/ویدئو/استخراج فریم | **Optional** |
| LibreOffice (`soffice`) | 26.8.4 | MPL-2.0 (+ اجزای با مجوز دیگر) | MSI دارد؛ ZIP یافت نشد | بله با رعایت مجوز اجزا و قوانین علامت تجاری | سند Office/ODF به PDF و بین خودشان | **Optional** |
| Pandoc | 3.15 | GPL-2.0-or-later | MSI و ZIP دارد | بله با رعایت GPL (ارائه سورس/نشانه‌ها) | Markup ↔ DOCX/EPUB | **Optional** |
| Calibre (`ebook-convert`) | 9.21.0 | GPL-3.0 | MSI/portable دارد؛ ZIP یافت نشد | بله با رعایت GPL؛ Calibre می‌گوید خروجی تبدیل آزاد است | EPUB ↔ MOBI/AZW3 | **Optional** |
| OCRmyPDF | 17.15.1 | MPL-2.0 | نصب Python؛ installer یکپارچه یافت نشد؛ به Tesseract و Ghostscript نیاز دارد | بله با رعایت MPL و مجوز Dependencyها | PDF قابل جستجو | **Optional** |
| Tesseract | 5.5.6 | Apache-2.0 | installer ویندوز 64-bit در Release | بله با رعایت Apache-2.0؛ فایل‌های زبان جدا | OCR | **Optional** |
| 7-Zip (`7z`) | 26.06 | LGPL-2.1+ (بعضی کد BSD؛ محدودیت unRAR) | EXE/MSI دارد | بله با تکرار مجوز و اطلاعات LGPL | آرشیوهای غیر از ZIP/TAR | **Optional** |
| ImageMagick | 7.1.2-38 | ImageMagick License | installer و portable x64 دارد | بله با رعایت مجوز و attribution | Fallback تصویر (فقط Format Pair اثبات‌شده) | **Optional، فعلاً غیرفعال** (فقط در صورت نیاز و تست) |

## 3. حق‌نشر، نگهداری و امنیت منبع

| جزء | نگهداری | ارزیابی |
|---|---|---|
| Docling | تیم Docling / IBM، Release منظم | فعال، MIT، تست زیاد؛ Baseline قفل شد |
| Pillow | تیم Pillow | فعال، مجوز ساده |
| pysubs2 | یک نگهدارنده | بالغ، pure Python، مجوز MIT |
| UNICONVERT | یک نویسنده، 5 Commit، Tag `latest` بدون SemVer | برای Dependency مناسب نیست؛ فقط مرجع طراحی |
| Marker | Datalab | کد باز ولی وزن‌ها OpenRAIL-M؛ خارج از نسخه 1.0 |

## 4. جمع‌بندی مجوزها

- تمام Dependencyهای مستقیم نسخه 1.0 مجوز MIT دارند: `docling-slim` و `pysubs2`. Pillow (MIT-CMU) از Extraهای Docling می‌آید.
- هیچ وزن مدلی در نصب پایه دانلود نمی‌شود.
- هیچ کدی از UNICONVERT، Marker یا Xberg وارد مخزن نشد. پرووننس در `docs/oss/PROVENANCE.md` ثبت شده است.
- Binaryهای خارجی همراه محصول توزیع نمی‌شوند. کاربر آن‌ها را جدا نصب می‌کند. پس تعهد توزیع مجدد GPL/LGPL به محصول منتقل نمی‌شود؛ ولی مستندات به کاربر یادآوری می‌کند.
