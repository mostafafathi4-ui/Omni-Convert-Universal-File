# MASTER_PLAN.md

# نقشه راه مادر: ساخت موتور جامع پردازش و تبدیل فایل با هسته Docling

**شناسه پروژه:** OMNIFILE-ENGINE  
**نسخه سند:** 1.0  
**تاریخ تحقیق و تثبیت تصمیم اولیه:** 2026-12-23  
**وضعیت:** آماده شروع اجرا؛ هنوز هیچ فاز اجرایی تأیید نشده است.  
**فایل مرجع کل مأموریت:** `MASTER_PLAN.md` در ریشه مخزن محصول.

---

## 0. دستور اجرایی فوری برای ایجنت کدنویس

تو مدیر فنی، معمار، برنامه‌نویس اصلی، مسئول تحقیق، مسئول تست و مسئول تحویل این مأموریت هستی. باید کل مأموریت را از ابتدا تا انتها اجرا کنی؛ پس از تکمیل و تأیید هر فاز، بدون انتظار برای پیام کاربر فاز بعدی را شروع کن.

### 0.1 تصمیم اصلی که نباید بدون دلیل فنی عوض شود

**هسته اصلی انتخاب‌شده: `docling-project/docling`، با استفاده از بسته Python آن (`docling-slim` / ماژول `docling`).**

نسخه مبنای تحقیق: `v2.159.1` در تاریخ 2026-12-23. قبل از نصب، نسخه پایدار جاری را دوباره بررسی کن. اگر نسخه جدیدتری منتشر شده است، بدون ارتقای خودکار، نسخه مبنا و نسخه جدید را در یک محیط جداگانه مقایسه کن؛ فقط وقتی تست سازگاری، کیفیت، حافظه، ویندوز و مجوزها موفق بود نسخه مبنا را تغییر بده.

**روش حفظ هسته:** Docling را به‌عنوان موتور اصلی فهم، خواندن، نرمال‌سازی و استخراج ساختار محتوای فایل‌ها استفاده کن. در مرحله اول سورس Docling را Fork یا بازنویسی نکن و فایل‌های داخلی آن را تغییر نده. محصول ما یک لایه Python مستقل و کم‌حجم در اطراف API عمومی Docling خواهد بود. قابلیت‌های تبدیل واقعی فرمت‌ها از طریق Adapterهای مستقل و ابزارهای تخصصی به همین محصول وصل می‌شوند.

**نکته غیرقابل مذاکره:** Docling به‌تنهایی یک مبدل باینری «هر فرمت به هر فرمت» نیست. `DocumentConverter` در Docling محتوای ورودی را به مدل ساختاریافته `DoclingDocument` تبدیل می‌کند و از آن خروجی‌هایی مانند Markdown، HTML، JSON، Text و فرمت‌های ساختاریافته دیگر می‌سازد. تبدیل واقعی MP4 به MKV، WAV به FLAC، PNG به WebP، DOCX به PDF و EPUB به MOBI باید با موتور تخصصی انجام شود. این نقشه راه این دو نوع عملیات را در یک محصول واحد، از طریق مسیریاب قابلیت‌ها، هماهنگ می‌کند؛ اما هرگز پشتیبانی ناموجود یا تبدیل غیرممکن را ادعا نمی‌کند.

### 0.2 هدف نهایی

ساخت یک موتور محلی، رایگان، متن‌باز، Python-first، قابل اجرا از CLI و بدون نیاز به UI که:

1. فایل یا پوشه ورودی را بگیرد و نوع واقعی فایل را با شواهد محتوا تشخیص دهد؛ به پسوند فایل به‌تنهایی اعتماد نکند.
2. قابلیت‌های واقعی موتورهای نصب‌شده را در زمان اجرا شناسایی کند.
3. مشخص کند فایل ورودی به کدام خروجی‌ها قابل تبدیل است؛ فقط مسیرهای واقعاً پیاده‌سازی‌شده و قابل آزمایش را نشان دهد.
4. برای استخراج و فهم محتوای سند، Docling را هسته اصلی قرار دهد.
5. برای تبدیل باینری و تخصصی، از Adapterهای FFmpeg، Pillow/ImageMagick، LibreOffice، Pandoc، Calibre، OCRmyPDF و pysubs2 استفاده کند؛ هرکدام فقط در حوزه مسئولیت خود.
6. در صورت وجود چند مسیر تبدیل، مسیر باکیفیت‌تر و کم‌اتلاف‌تر را انتخاب کند؛ تبدیل‌های چندمرحله‌ای فقط وقتی مجاز باشند که هر مرحله تعریف، خروجی قابل اعتبارسنجی و هزینه/افت کیفیت مشخص داشته باشد.
7. خروجی را از نظر وجود، اندازه، فرمت واقعی، قابلیت بازشدن و کیفیت مرتبط اعتبارسنجی کند.
8. فایل اصلی را دست‌نخورده نگه دارد، خروجی را امن ایجاد کند و هیچ‌وقت بی‌صدا فایل موجود را بازنویسی نکند.
9. تبدیل دسته‌ای، گزارش، لغو، زمان‌سنجی، ثبت خطا و ادامه امن پس از توقف داشته باشد.
10. روی Windows 10/11، Python 3.12، CPU-only و سیستم پایه 8GB RAM قابل استفاده باشد. مصرف حافظه و هم‌زمانی باید کنترل شود.
11. بدون حساب کاربری، کلید API، سرویس ابری یا هزینه مصرفی کار کند. هیچ سرویس پولی یا ارسال فایل به بیرون در نسخه پایه مجاز نیست.
12. از طریق معماری Adapter قابل توسعه باشد؛ افزودن موتور جدید نباید مستلزم بازنویسی هسته یا تغییر گسترده در ماژول‌های دیگر باشد.

### 0.3 محدودیت صداقت فنی

عبارت «هر فایل با هر فرمتی به هر فرمتی» به‌صورت ریاضی و مطلق قابل تضمین نیست. بعضی فرمت‌ها مالکیتی، رمزگذاری‌شده، ناقص، آسیب‌دیده یا فاقد مبدل رایگان هستند؛ برخی تبدیل‌ها ذاتاً اتلافی‌اند؛ برخی محتواها اصلاً معادل خروجی ندارند. هدف پیاده‌سازی یک **مجموعه بسیار گسترده و قابل گسترش از تبدیل‌های واقعی** است، با کشف قابلیت پویا و اعلام شفاف محدودیت‌ها. هر Format Pair تنها پس از پیاده‌سازی و تست باید به‌عنوان Supported ثبت شود.

---

## 1. شناخت نیاز و مشخصات محیط

### 1.1 اطلاعات شناخته‌شده و مبنای طراحی

| مورد | مقدار مبنا |
|---|---|
| زبان محصول | Python |
| Python هدف | 3.12 |
| سیستم‌عامل اصلی | Windows 10/11 |
| RAM پایه | 8GB |
| GPU | در دسترس نیست؛ CPU-only باید کار کند |
| رابط کاربری | لازم نیست؛ CLI کافی است |
| اتصال شبکه در زمان استفاده | لازم نیست؛ دانلود ابزار/مدل در مرحله نصب مجاز است |
| بودجه API | صفر؛ API پولی یا Cloud در نسخه اصلی استفاده نشود |
| رویکرد توسعه | حفظ هسته موجود، تغییر کم، استفاده از کد و ابزارهای OSS، تست خودکار |
| سبک تحویل | فازبندی، شناسه تسک، شواهد، Commit و ادامه از آخرین وضعیت موفق |

اگر محیط واقعی اجرای ایجنت با این مشخصات متفاوت است، آن را به‌عنوان «محیط توسعه ایجنت» ثبت کن؛ مشخصات هدف بالا را بدون اجازه تغییر نده.

### 1.2 نیازهای کاربردی که باید پوشش داده شوند

- اسناد: PDF متنی، PDF اسکن‌شده/تصویری، DOC/DOCX، ODT/RTF، PPT/PPTX/ODP، XLS/XLSX/ODS، HTML/MHTML، Markdown، TXT، CSV، XML، JSON، EPUB و فرمت‌های مرتبط.
- تصویر: PNG، JPEG، TIFF، BMP، GIF، WebP و فرمت‌های دیگر فقط در صورت وجود Adapter و پشتیبانی واقعی ابزار نصب‌شده؛ پشتیبانی HEIC/AVIF باید جداگانه بررسی شود.
- صوت: WAV، MP3، FLAC، AAC، M4A، OGG، Opus و سایر فرمت‌های واقعی FFmpeg build.
- ویدئو: MP4، MKV، MOV، AVI، WebM و سایر Container/Codecهای واقعی FFmpeg build.
- زیرنویس: SRT، ASS، SSA، VTT و قالب‌های تأییدشده توسط pysubs2 یا FFmpeg.
- کتاب الکترونیکی: EPUB، MOBI، AZW3 و سایر قالب‌های واقعی Calibre.
- آرشیو: ZIP، 7Z، TAR، GZ، BZ2، XZ و فرمت‌هایی که ابزار در محیط واقعاً پشتیبانی می‌کند.
- خروجی محتوایی: Markdown، HTML، JSON، Text، DocTags، VTT، LaTeX و هر خروجی رسمی قابل استفاده در نسخه Docling نصب‌شده.
- خروجی باینری: فقط قالب‌های واقعی و تست‌شده هر Adapter.

### 1.3 دو نوع عملیات را در سراسر پروژه جدا نگه دار

**A. تبدیل محتوا / Content Extraction & Rendering**

نمونه: PDF اسکن‌شده → DoclingDocument → Markdown/HTML/JSON. این مسیر محتوا، ترتیب خواندن، جدول، صفحه، متن OCR و ساختار را استخراج می‌کند. ممکن است دقیقاً ظاهر اولیه را بازسازی نکند.

**B. تبدیل فایل / Binary Format Conversion**

نمونه: MP4 → MKV، WAV → FLAC، DOCX → PDF، EPUB → AZW3، PNG → WebP. این مسیر باید با موتور مخصوص انجام شود و خروجی باینری واقعی تولید کند.

هر Result باید `operation_kind`، `source_format`، `target_format`، `engine`، `lossiness`، `metadata_preservation` و `validation_level` را ثبت کند. این دو عملیات را در UI/CLI یا مدل داده به‌عنوان یک کار واحد بدون تمایز نشان نده.

---

## 2. گزارش تحقیق و تصمیم انتخاب هسته

### 2.1 هسته منتخب: Docling

مخزن: https://github.com/docling-project/docling  
نسخه‌ای که در تحقیق بررسی شد: `v2.159.1`  
مجوز مخزن: MIT  
زبان اصلی مخزن: Python  
وضعیت GitHub هنگام تحقیق: حدود 72k ستاره، حدود 5.7k Fork، توسعه و Push در 2026-12-23؛ مخزن فعال و غیرآرشیوی. اعداد GitHub لحظه‌ای هستند و ممکن است تغییر کنند.  
Python اعلام‌شده در metadata نسخه بررسی‌شده: `>=3.10,<4.0`؛ شامل Python 3.12 و طبقه‌بندی Windows.  

چرا انتخاب شد:

1. با الزام Python کاربر بیشترین سازگاری را دارد؛ برخلاف Xberg که API پایتون دارد ولی هسته اصلی آن Rust است.
2. مخزن بزرگ، فعال، مستند، دارای Releaseهای منظم، معماری چندلایه و مجموعه تست واقعی است.
3. ورودی‌های متنوعی مانند PDF، Word، PowerPoint، Excel، تصاویر، HTML، Markdown، EPUB، ایمیل، XML، صوت و ویدئو را به یک مدل سند یکپارچه تبدیل می‌کند.
4. `DocumentConverter`، `FormatOption`، `InputFormat`، `OutputFormat`، Backend و Pipeline نقاط توسعه مشخصی دارند.
5. مدل `DoclingDocument` برای نگهداری ساختار، متن، جدول، تصویر، صفحه و ترتیب محتوا مناسب است.
6. Pipelineهای جدا برای PDF استاندارد، PDF Native، Audio و Video دارد و OCRهای مختلف قابل پیکربندی هستند.
7. کد MIT است و برای استفاده و سفارشی‌سازی، نسبت به برخی مدل‌های دارای مجوز محدودکننده، ساده‌تر است؛ مجوز هر وابستگی و وزن مدل همچنان جداگانه باید کنترل شود.
8. حفظ خود هسته با نصب به‌صورت Dependency و توسعه Adapterهای بیرونی، کم‌ریسک‌تر از Fork کردن یا دست‌کاری مستقیم سورس Docling است.

محدودیت‌هایی که باید از ابتدا پذیرفته شوند:

- Docling همه فرمت‌های رسانه‌ای را به یکدیگر تبدیل نمی‌کند.
- پشتیبانی واقعی هر ورودی به Optional Extra، مدل، ابزار جانبی و نسخه نصب‌شده وابسته است.
- OCR/ASR و Pipelineهای ML می‌توانند RAM، CPU و فضای دیسک زیادی مصرف کنند.
- برخی مسیرها به FFmpeg، مدل‌های محلی، ONNX Runtime، Tesseract یا کتابخانه‌های اختیاری نیاز دارند.
- خروجی ساختاریافته لزوماً ظاهر/چیدمان اصلی سند را حفظ نمی‌کند.

### 2.2 چرا گزینه‌های دیگر Core اصلی نشدند

| پروژه | وضعیت بررسی | دلیل انتخاب‌نشدن به‌عنوان هسته اصلی | کاربرد مجاز در این پروژه |
|---|---|---|---|
| UNICONVERT – https://github.com/YKMadhav/UNICONVERT | Python، MIT، CLI/GUI، معماری Engine/Registry، 53 فرمت اعلام‌شده؛ هنگام تحقیق 2 ستاره، 0 Fork، 0 Issue باز، مخزن بسیار جوان، فعالیت عمده ثبت‌شده در 2026-08-21 و تنها یک Branch اصلی | از نظر هدف تبدیل واقعی فرمت‌ها به مسئله نزدیک است، ولی شواهد بلوغ و نگهداری آن برای هسته محصول قابل اتکا کافی نیست. ادعای تست‌های زیاد در README جای تاریخچه توسعه و استفاده واقعی را نمی‌گیرد. | فقط الگوی معماری برای Registry، Capability، Discovery، Process Executor، مدیریت خروجی و تشخیص؛ هر کد احتمالی باید فایل‌به‌فایل بررسی و با تست مستقل تأیید شود. Copy کردن کامل ممنوع است. |
| Xberg – https://github.com/xberg-io/xberg | حدود 9.7k ستاره، MIT برای پروژه، فعال؛ Rust Core با Binding رسمی Python؛ API async؛ 116 فرمت اعلام‌شده | موتور اصلی Rust است و تمرکز آن استخراج/Document Intelligence است، نه تبدیل تمام فرمت‌های باینری به یکدیگر. بسته Python ویژگی‌های بومی گسترده‌ای را به همراه می‌آورد و باید هزینه نصب/حجم/سازگاری Windows آن در محیط واقعی سنجیده شود. | Provider اختیاری استخراج برای مقایسه کیفیت با Docling؛ در صورت برتری روشن و نصب پایدار، Adapter مستقل؛ نه جایگزینی Core. |
| Marker – https://github.com/datalab-to/marker | تبدیل PDF/اسناد به Markdown/JSON/HTML؛ کد Apache-2.0 | مجوز کد و مجوز وزن‌های مدل یکسان نیست؛ وزن‌های مدل در README با مجوز OpenRAIL-M و شرایط جدا معرفی شده‌اند. برای هدف رایگان/قابل استفاده عمومی و کم‌دردسر، در نسخه پایه وارد نشود. | فقط بنچمارک پژوهشی آفلاین در صورت تأیید مجوز مدل، شرایط مصرف و منابع؛ در MVP وابستگی نشود. |
| Microsoft MarkItDown – https://github.com/microsoft/markitdown | Python، MIT، بسیار محبوب، تبدیل انواع سند به Markdown | برای استخراج/مصرف محتوای متنی طراحی شده، نه حفظ دقیق قالب و نه تبدیل واقعی بین تمام فرمت‌ها. با وجود Docling در هسته، ورود آن ریسک تکرار قابلیت دارد. | فقط به‌عنوان مرجع مقایسه کیفیت خروجی Markdown یا Plugin آینده، نه Dependency اولیه. |

### 2.3 پروژه‌ها و فناوری‌های مکمل منتخب

#### الف) FFmpeg – صوت و ویدئو

- مخزن: https://github.com/FFmpeg/FFmpeg
- نقش: تبدیل Container/Codec، استخراج صدا/تصویر/فریم، تغییر Sample Rate، Bitrate، Resolution، Frame Rate، Remux و بررسی رسانه با `ffprobe`.
- روش ادغام: اجرای Binary با `subprocess` از طریق Adapter مستقل؛ استفاده از آرگومان‌های لیستی و بدون `shell=True`.
- استفاده از سورس FFmpeg در پروژه اصلی لازم نیست؛ Binary خارجی با نصب/کشف نسخه و قابلیت‌های واقعی کافی است.
- مجوز: مجوز Build به تنظیمات و Codecهای کامپایل‌شده وابسته است (LGPL یا GPL و برخی اجزای دیگر). در نسخه اولیه Binary را خودمان Redistribute نکن؛ کاربر/نصب‌کننده باید Build معتبر را تهیه کند و مجوز Build ثبت شود.
- ارزش: بسیار بالا؛ مستقیم برای تبدیل رسانه.
- پذیرش: `ffmpeg -version` و `ffprobe -version`، تشخیص Codec، تست واقعی تبدیل و اعتبارسنجی خروجی.

#### ب) Pillow و ImageMagick – تصویر

- Pillow: https://github.com/python-pillow/Pillow
- ImageMagick: https://github.com/ImageMagick/ImageMagick
- نقش Pillow: تبدیل تصویرهای رایج، مدیریت رنگ، اندازه، فرمت، متادیتای پایه و پردازش Python-native.
- نقش ImageMagick: مسیر جایگزین برای بعضی فرمت‌ها/عملیات پیچیده، در صورت اثبات ارزش و وجود Delegate مناسب.
- اولویت ادغام: ابتدا Pillow؛ ImageMagick اختیاری و فقط برای Format Pairهای فاقد پوشش مناسب.
- حفاظت کیفیت: حفظ Alpha، Orientation، ICC Profile، DPI، Animation و Multipage فقط وقتی مقصد پشتیبانی کند؛ هر افت باید گزارش شود.

#### پ) LibreOffice – اسناد Office

- سایت/مخزن: https://www.libreoffice.org/ و https://github.com/LibreOffice/core
- نقش: تبدیل DOC/DOCX/ODT/RTF، XLS/XLSX/ODS، PPT/PPTX/ODP و PDF در مسیرهایی که LibreOffice واقعاً پشتیبانی کند.
- روش ادغام: اجرای `soffice --headless` در Profile موقت و مجزا برای جلوگیری از تداخل Processها.
- از نصب/اتصال مستقیم به فایل‌های داخلی LibreOffice خودداری کن. فقط CLI و مستندات رسمی.
- تست کیفیت: بازکردن خروجی، تعداد صفحه/Sheet/Slide، وجود متن و ساختار، هشدار درباره فونت‌های غایب و بررسی رندر نمونه.

#### ت) Pandoc – تبدیل متن و Document Markup

- مخزن: https://github.com/jgm/pandoc
- نقش: تبدیل Markdown، HTML، DOCX، EPUB، LaTeX، RST و قالب‌های متنی/سندی پشتیبانی‌شده.
- روش ادغام: CLI خارجی؛ `--from` و `--to` فقط از Capabilityهای تأییدشده استفاده شوند.
- نکته: تبدیل Pandoc ممکن است ویژگی‌های ظاهری، جدول‌ها، پاورقی‌ها یا تنظیمات خاص فایل را از دست بدهد. هر مسیر باید Lossiness و محدودیت خود را اعلام کند.
- مجوز پروژه GPL-2.0؛ در نسخه پایه فقط ابزار خارجی اختیاری است، سورس آن را داخل پروژه ادغام نکن.

#### ث) Calibre – کتاب الکترونیکی

- مخزن: https://github.com/kovidgoyal/calibre
- نقش: تبدیل EPUB، AZW3، MOBI و سایر Ebookهای پشتیبانی‌شده؛ ابزار `ebook-convert`.
- روش: اجرای خارجی با آرگومان ساختاریافته؛ بررسی نسخه و فرمت مقصد.
- هشدار: PDF ورودی برای تبدیل به Ebook می‌تواند کیفیت پایینی داشته باشد؛ مسیرهای PDF→EPUB/MOBI باید در دسته «پرریسک/اتلافی» باشند و بدون هشدار اجرا نشوند.
- مجوز Calibre GPL-3.0؛ فقط به‌عنوان برنامه خارجی اختیاری، بدون کپی سورس.

#### ج) OCRmyPDF و Tesseract / RapidOCR

- OCRmyPDF: https://github.com/ocrmypdf/OCRmyPDF
- Tesseract: https://github.com/tesseract-ocr/tesseract
- RapidOCR: https://github.com/RapidAI/RapidOCR
- نقش OCRmyPDF: افزودن لایه متن قابل جستجو به PDF اسکن‌شده، نه تبدیل عمومی سند.
- نقش OCR داخل Docling: استخراج محتوا و ساخت DoclingDocument.
- روش: ابتدا OCR داخلی Docling را اندازه‌گیری کن. اگر نیاز به PDF قابل جستجو با حفظ صفحات/ظاهر بود، OCRmyPDF Adapter مجزا بساز.
- اولویت: Tesseract/RapidOCR سبک برای CPU؛ مدل‌های VLM بزرگ در نسخه پایه نصب نشوند.
- مجوز: OCRmyPDF عمدتاً MPL-2.0؛ Tesseract Apache-2.0؛ مجوز هر مدل OCR جدا بررسی شود.

#### چ) pysubs2 – زیرنویس

- مخزن: https://github.com/tkarabela/pysubs2
- نقش: ویرایش/تبدیل قالب‌های زیرنویس، حفظ Cueها و زمان‌بندی، تغییر Encoding و Format.
- روش: وابستگی Python مستقل و Adapter کوچک؛ فقط Format Pairهایی که با نمونه واقعی تست شده‌اند.
- مجوز مخزن: MIT (در زمان ادغام دوباره بررسی شود).

#### ح) 7-Zip / Python stdlib – آرشیو

- 7-Zip: https://www.7-zip.org/ و https://github.com/ip7z/7zip
- نقش: آرشیو/استخراج/تغییر قالب آرشیو؛ ZIP/TAR/GZ/BZ2/XZ را در صورت پوشش Python stdlib می‌توان با کتابخانه‌های استاندارد مدیریت کرد.
- هیچ‌وقت آرشیو را کورکورانه Extract نکن. Zip-slip، path traversal، symlink، archive bomb، حجم بازشده، تعداد اعضا و نسبت فشرده‌سازی باید کنترل شوند.

### 2.4 وضعیت استفاده از پروژه‌های مکمل

| مورد | تصمیم | روش ادغام |
|---|---|---|
| Docling | Core اجباری | وابستگی Python قفل‌شده؛ استفاده از API عمومی |
| FFmpeg/ffprobe | Adapter اصلی رسانه | Binary خارجی، Capability discovery پویا |
| Pillow | Adapter اصلی تصویر | کتابخانه Python |
| LibreOffice | Adapter اسناد Office | Binary خارجی |
| Pandoc | Adapter اسناد متنی | Binary خارجی |
| Calibre | Adapter Ebook | Binary خارجی |
| OCRmyPDF | Adapter تخصصی PDF searchable | Binary/CLI خارجی |
| Tesseract یا RapidOCR | OCR optional | یکی به‌عنوان مسیر سبک انتخاب شود؛ پس از Benchmark |
| pysubs2 | Adapter زیرنویس | کتابخانه Python |
| Xberg | Provider آزمایشی اختیاری | نصب جدا و خاموش به‌صورت پیش‌فرض؛ تنها پس از مقایسه کیفیت/حافظه/Windows |
| UNICONVERT | مرجع معماری | مطالعه/اقتباس محدود ایده؛ Copy فقط با دلیل و تست |
| Marker | فعلاً کنار گذاشته شود | فقط پژوهش مجوزدار در آینده |
| MarkItDown | فعلاً کنار گذاشته شود | Benchmark، نه Dependency اولیه |

### 2.5 سیاست کپی و انتقال کد

اصل پیش‌فرض **استفاده به‌عنوان Dependency یا CLI مستقل** است، نه Copy کردن انبوه سورس. فقط وقتی کپی مستقیم کد مجاز است که:

1. قابلیت در قالب Dependency/CLI به شکل قابل قبول قابل استفاده نباشد.
2. فایل و تابع دقیق مورد نیاز مشخص شده باشد.
3. مجوز همان فایل و وابستگی‌های آن بررسی شده باشد.
4. تست‌های اصلی آن بخش در پروژه ما بازتولید شده باشند.
5. فایل Notice/License و Attribution حفظ شود.
6. منشأ کد در `docs/oss/PROVENANCE.md` ثبت شود.
7. تغییرات Copy شده کوچک و قابل پیگیری باشند.

کپی کامل UNICONVERT یا Docling ممنوع است. Docling با Dependency استفاده می‌شود. از هر پروژه مکمل ابتدا API عمومی/CLI را استفاده کن.

---

## 3. معماری هدف (منطقی؛ تطبیق با مخزن واقعی الزامی است)

### 3.1 قانون معماری

Docling موتور مرکزی فهم/نرمال‌سازی محتوا باقی می‌ماند. محصول ما نباید منطق داخلی Parserهای Docling را دوباره پیاده کند. منطق تبدیل باینری، انتخاب مسیر، Jobها، اعتبارسنجی و CLI در لایه مستقل خودمان قرار می‌گیرند.

### 3.2 جریان عمومی

```text
User / CLI
   |
   v
Job Manager + Persistent State (SQLite)
   |
   v
Input Validator + Real Format Detector
   |
   v
Capability Registry <---- Engine/Adapter Discovery
   |
   v
Route Planner (direct-first, loss-aware)
   |
   +-------------------------------+
   |                               |
   v                               v
Content Lane                    Binary Lane
Docling Adapter                 FFmpeg / Pillow / ImageMagick
DoclingDocument                 LibreOffice / Pandoc / Calibre
   |                             OCRmyPDF / pysubs2 / Archive
   v                               |
Markdown/HTML/JSON/etc.             v
   |                         Binary Output
   +---------------+---------------+
                   v
       Output Validator / Quality Checks
                   |
                   v
       Atomic Publish + Manifest + Report
```

### 3.3 لایه‌ها و مسئولیت‌ها

- **CLI:** فقط دریافت دستور، اعتبارسنجی Argumentها، نمایش Progress و Result. نباید منطق تبدیل در CLI نوشته شود.
- **Application/Job Manager:** مدیریت Job lifecycle، وقفه، Retry محدود، Cancel، Batch و Resume امن.
- **Format Detection:** تشخیص با Magic Bytes/MIME/ساختار داخلی/پسوند و Confidence. پسوند تنها سرنخ است.
- **Capability Registry:** فهرست Adapterها و Format Pairهای واقعی، پیش‌نیاز، Lossiness، Metadata support و محدودیت‌ها.
- **Route Planner:** یافتن بهترین مسیر تبدیل، ترجیح مسیر مستقیم، جلوگیری از چرخه، جلوگیری از تبدیل اتلافی ناخواسته.
- **Docling Adapter:** تنها رابط برنامه به `DocumentConverter`، `DoclingDocument`، `InputFormat`، `OutputFormat` و Pipeline Options.
- **Format Adapters:** هر Adapter تنها یک خانواده ابزار/فرمت را کنترل کند.
- **Process Runner:** اجرای امن ابزار خارجی، timeout، cancel، ثبت stdout/stderr و پایان‌دادن Process Tree در Windows.
- **Validation:** اعتبارسنجی متناسب با خانواده خروجی؛ صرف وجود فایل کافی نیست.
- **Storage/Manifest:** SQLite برای وضعیت Job و JSON manifest برای خروجی‌ها و شواهد.
- **Configuration:** تمام مسیرها، ابزارها، محدودیت‌ها، کیفیت، Timeout و هم‌زمانی از یک محل تنظیم شوند.

### 3.4 قرارداد مشترک Adapterها

قبل از کدنویسی Adapterها، یک Protocol/ABC واحد و حداقلی طراحی و تست کن. قرارداد باید معادل منطقی موارد زیر را فراهم کند؛ نام دقیق کلاس‌ها با ساختار واقعی تعیین شود:

- `adapter_id`, `display_name`, `version`, `enabled`
- `probe()` برای تشخیص وجود و نسخه ابزار
- `capabilities()` برای اعلام Input→Outputهای واقعی
- `estimate()` برای تخمین هزینه/حافظه/زمان، در صورت امکان
- `convert(request, context)` برای اجرا
- `validate(output, request)` برای بررسی خروجی
- Progress callback و Cancel token
- Structured error با `error_code`, `message`, `retryable`, `details`
- متادیتای تبدیل: `lossiness`, `preserves_metadata`, `may_change_layout`, `requires_network`, `resource_profile`

Adapter نباید مسیر CLI، تنظیمات سراسری یا UI را مستقیماً بشناسد. Adapter فقط درخواست/Context استاندارد را دریافت کند.

### 3.5 مدل Capability و Route

هر Capability باید حداقل این مشخصات را داشته باشد:

- `source_format` و `target_format` با شناسه canonical.
- `adapter_id` و نام/نسخه موتور.
- `operation_kind`: `binary_conversion`، `content_extraction`، `content_rendering`، `archive_operation` یا `transcription`.
- `direct`: آیا تبدیل مستقیم است؟
- `lossiness`: `lossless`، `potentially_lossy`، `lossy`، `unknown`.
- `metadata_preservation`: `full`، `partial`، `none`، `unknown`.
- `quality_notes` و هشدارها.
- `requires`: ابزار/مدل/Extra/ویژگی محیطی.
- `enabled`, `verified`, `last_verified_at`.
- `supported_options` و `resource_profile`.

قواعد Route Planner:

1. مسیر مستقیم و تأییدشده را بر مسیر چندمرحله‌ای ترجیح بده.
2. هیچ Edge تأییدنشده را به کاربر به‌عنوان مسیر پشتیبانی‌شده نشان نده.
3. مسیر چندمرحله‌ای فقط اگر تمام Edgeها verified و فرمت میانی مناسب باشد مجاز است.
4. افت کیفیت یا متادیتا در تمام مسیر تجمیع شود؛ با یک Edge lossy، کل Route حداقل lossy محسوب می‌شود.
5. مسیر lossy بدون گزینه صریح کاربر اجرا نشود؛ برای MVP، مسیرهای تبدیل چندمرحله‌ای lossy به‌صورت پیش‌فرض خاموش باشند.
6. از چرخه‌هایی مثل DOCX→PDF→DOCX جلوگیری کن.
7. اگر مسیر دقیق وجود ندارد، واضح بگو Unsupported؛ فرمت خروجی جعلی نساز.
8. وقتی چند Adapter برای یک مسیر وجود دارد، با شواهد Benchmark و Priority قابل تنظیم انتخاب کن؛ انتخاب تصادفی ممنوع.
9. قبل از اجرای Route، فضای دیسک، ابزار، دسترسی فایل، Timeout و منابع بررسی شوند.

### 3.6 مسیرهای استفاده از Docling

- در شروع، `InputFormat`، `OutputFormat` و `FormatToExtensions` نسخه نصب‌شده را از خود کتابخانه بخوان؛ فهرست فرمت‌ها را در دو جای مختلف Hardcode نکن.
- از `DocumentConverter(allowed_formats=..., format_options=...)` استفاده کن.
- برای ورودی، `convert()` و برای ورودی‌های چندسندی/آرشیو در صورت نیاز `convert_all()` را به‌کار ببر.
- خروجی از `ConversionResult.document` و Exporterهای عمومی DoclingDocument ساخته شود.
- از APIهای خصوصی با پیشوند `_` در محصول استفاده نکن؛ اگر ناچار شدی، Dependency pin و تست Contract مخصوص آن را اضافه کن و دلیل را ثبت کن.
- برای PDF متنی و سبک، مسیر Native/مدل‌سبک را ابتدا آزمایش کن. برای PDF اسکن‌شده، OCR option قابل تنظیم باشد.
- برای Audio/Video، قابلیت Docling فقط برای استخراج Transcript/Frame/ساخت DoclingDocument است؛ تبدیل Codec همچنان در FFmpeg Adapter انجام می‌شود.
- Pipelineهای سنگین نباید در هر Job دوباره Initialize شوند؛ از Pipeline cache خود Docling استفاده کن، ولی حافظه و Thread-safety را در تست بررسی کن.

### 3.7 ساختار پوشه پیشنهادی محصول

این یک پیشنهاد منطقی است، نه مجوز برای بازسازی مخزن موجود. در فاز 00 ساختار را با وضعیت Git تطبیق بده. اگر مخزن خالی است، ساختاری نزدیک به زیر ایجاد کن؛ اگر پروژه موجود است، همین مسئولیت‌ها را با کمترین جابه‌جایی در ساختار فعلی پیاده کن:

```text
MASTER_PLAN.md
pyproject.toml
README.md
CHANGELOG.md
LICENSE
THIRD_PARTY_NOTICES.md
src/omnifile/
  __init__.py
  cli/
  application/
  config/
  core/
    models/
    detection/
    capabilities/
    routing/
    jobs/
  docling_adapter/
  adapters/
    ffmpeg/
    image/
    office/
    pandoc/
    calibre/
    pdf_ocr/
    subtitles/
    archives/
  execution/
  validation/
  storage/
  reporting/
tests/
  unit/
  integration/
  e2e/
  fixtures/
  generators/
docs/
  architecture/
  decisions/
  research/
  testing/
  operations/
artifacts/                 # خارج Git؛ شواهد اجرا/گزارش‌ها
```

قانون: فقط برای پیروی از این نمودار، فایل یا پوشه جدید نساز. تعداد فایل‌ها و لایه‌ها را کنترل کن؛ هر فایل باید مسئولیت مشخصی داشته باشد. اگر ابزار یا ساختار مناسبی در پروژه موجود است، همان را استفاده کن.

---

## 4. نطاق الإصدار الأول وما ليس ضمنه

### 4.1 اجباری در نسخه 1.0

- CLI بدون UI.
- تشخیص فرمت و Capabilityهای موجود.
- Docling برای ورودی و استخراج سند و تبدیل خروجی محتوایی.
- FFmpeg برای صوت/ویدئو و `ffprobe` برای بررسی.
- Pillow برای تصویرهای رایج.
- LibreOffice برای اسناد Office، اگر نصب باشد.
- Pandoc برای مسیرهای متنی/Markup، اگر نصب باشد.
- Calibre برای Ebook، اگر نصب باشد.
- OCR داخلی Docling و یک مسیر PDF OCR قابل انتخاب (OCRmyPDF در صورت نصب).
- pysubs2 برای زیرنویس.
- آرشیو ZIP امن و پشتیبانی اختیاری 7-Zip.
- Batch، Progress، Cancel، گزارش JSON، Manifest و Resume امن از SQLite.
- تنظیمات مستقل برای Quality، Timeout، مسیر ابزارها، حافظه و concurrency.
- تست خودکار واحد، Integration، End-to-End و Windows.

### 4.2 خارج از نسخه 1.0

- UI دسکتاپ/وب.
- سرویس Cloud، API پولی، اشتراک، حساب کاربری و Upload فایل به بیرون.
- VLM بزرگ یا OCR مدل‌های چندگیگابایتی به‌صورت پیش‌فرض.
- تولید محتوای خلاقانه یا ترجمه معنایی با LLM.
- شکستن DRM یا دور زدن رمزگذاری/محدودیت ناشر.
- تبدیل تضمین‌شده برای فرمت‌های ناشناخته/اختصاصی.
- وعده حفظ 100٪ قالب‌بندی در تمام تبدیل‌های Office/PDF/Ebook.
- توزیع و Bundle کردن تمام Binaryها در اولین Release.

### 4.3 دسته‌بندی کیفیت خروجی

برای هر Format Pair یک سطح تعریف کن:

- `Q0_DETECTED`: فقط فرمت شناسایی شده.
- `Q1_VALID_FILE`: خروجی وجود دارد و فرمت واقعی آن تأیید شده است.
- `Q2_CONTENT_VALID`: متن/صوت/تصویر/صفحات قابل خواندن‌اند و تست محتوایی پاس شده است.
- `Q3_STRUCTURE_VALID`: جدول/متادیتا/ترتیب/زمان‌بندی/ساختار مهم نیز بررسی شده است.
- `Q4_VISUAL_OR_PERCEPTUAL_REVIEW`: نمونه خروجی با روش رندر یا سنجه ادراکی بررسی شده است.

هر Capability در Registry باید حداقل Q1 و برای تبدیل‌های مهم Q2 داشته باشد. ادعای کیفیت بالاتر بدون شواهد ممنوع است.

---

## 5. تنظیمات، وابستگی‌ها و سیاست نصب

### 5.1 Python و ابزار مدیریت محیط

- Python baseline: 3.12.
- از یک Virtual Environment محلی استفاده کن.
- یک روش واحد برای Dependency Management انتخاب کن؛ `uv` در صورت نصب/سازگاری گزینه ترجیحی است، در غیر این صورت `pip` به همراه Lock دقیق.
- `pyproject.toml` منبع اصلی تعریف وابستگی مستقیم باشد.
- Lockfile با نسخه‌های Transitive و Platform marker ذخیره شود.
- از `pip install ...[all]` و نصب تمام Extraها خودداری کن.
- نسخه‌ها در محیط CI و تولید از Lock نصب شوند؛ ارتقای خودکار ممنوع.

### 5.2 Docling

نسخه تحقیق‌شده `docling-slim==2.159.1` است؛ نام Distribution با نام Import متفاوت است: نصب `docling-slim`، استفاده از `import docling`.

در فاز نصب، با توجه به نیاز واقعی و Python 3.12/Windows، کوچک‌ترین Extraهای لازم را فعال کن. در نسخه بررسی‌شده Extraهایی مانند `convert-core`، `format-pdf`، `format-office`، `format-opendocument`، `format-web`، `format-email`، `format-audio`، `format-video`، `feat-ocr-rapidocr-onnx` و `models-local` تعریف شده‌اند؛ این فهرست را از PyPI/pyproject نسخه‌ای که واقعاً نصب می‌شود دوباره بخوان.

پیشنهاد پایه برای آزمایش: `convert-core`، `format-pdf`، `format-office`، `format-opendocument` و `format-web`. Extraهای Audio/Video/OCR سنگین و مدل‌های ML تنها بعد از تست سازگاری و حافظه نصب شوند. اگر `docling-slim` برای یک Format Pair خاص به یک Extra نیاز دارد، Dependency همان Feature در Optional Extra جدا باشد.

### 5.3 Binaryهای خارجی

ابزارهای پیشنهادی:

- `ffmpeg`, `ffprobe`
- `soffice`
- `pandoc`
- `ebook-convert`
- `ocrmypdf` و `tesseract` در صورت نیاز
- `7z` در صورت نیاز آرشیوهای غیرپشتیبانی‌شده با stdlib

قانون: ابزارها در Startup تشخیص داده شوند؛ نسخه و مسیر واقعی ثبت شود؛ اگر ابزار نبود، قابلیت‌های مربوطه unavailable اعلام شود، نه اینکه CLI بی‌دلیل Crash کند. نصب خودکار ابزار سیستم‌عامل تنها در صورت امکان و بدون تغییر مخرب انجام شود؛ در غیر این صورت دستور نصب دقیق و وضعیت `BLOCKED_EXTERNAL_DEPENDENCY` ثبت شود و سایر کارها ادامه یابد.

### 5.4 مدیریت مدل

- هیچ مدل VLM بزرگ در نصب اصلی دانلود نشود.
- Cache مدل‌ها باید در مسیر قابل تنظیم باشد.
- وزن مدل‌ها و مجوزشان در فهرست مجزا ثبت شوند.
- Download تکراری مدل ممنوع؛ فایل موجود با SHA256/size بررسی شود.
- در تست CI به مدل آنلاین وابسته نشو؛ از Mock یا Test double استفاده کن.
- برای تست آفلاین، همه نمونه‌های لازم و مدل‌های مجاز مورد استفاده در آزمون مستند شوند.

### 5.5 تنظیمات قابل تغییر

حداقل گروه‌های تنظیمات:

- `tools`: path و expected executable name و version constraints.
- `docling`: allowed formats، PDF pipeline، OCR provider، page limit، thread count، cache path.
- `conversion`: default quality، overwrite policy، temp directory، atomic publish.
- `routing`: direct-first، allow_lossy، allow_multistep، max_hops.
- `resources`: max_workers، memory budget، max file size، timeout.
- `security`: archive limits، network disabled، allowed roots، symlink policy.
- `storage`: SQLite path، artifact path، retention days.
- `logging`: level، rotation، redact paths option.

Defaultها باید CPU-only، sequential و safe باشند. تنظیمات نباید در چند فایل مستقل Hardcode شوند.

---

## 6. تست، داده آزمایشی و معیارهای کیفیت

### 6.1 اصل تست

کد جدید بدون تست مرتبط تکمیل‌شده محسوب نمی‌شود. تست ناموفق یا اجرا نشده را به‌عنوان موفق علامت نزن. تست Mock تنها برای رفتار Adapter کافی نیست؛ هر Adapter باید در مرحله Integration با Binary واقعی و در E2E با یک فایل نمونه واقعی/تولیدشده بررسی شود.

### 6.2 ساخت Test Corpus

با ابزارهای Python، نمونه‌های مصنوعی بساز:

- PDF متنی با عنوان، پاراگراف، جدول، چند صفحه، لینک و Footer.
- PDF تصویری/اسکن‌شده با متن معلوم و زبان انگلیسی؛ اگر فارسی OCR هدف پروژه است، یک Test Corpus فارسی جدا بساز و کیفیت آن را مستقل اندازه بگیر.
- DOCX با Heading، Table، Image، Header/Footer و Hyperlink.
- XLSX با چند Sheet، فرمول، Cell Format و Merged Cell.
- PPTX با عنوان، متن، شکل، تصویر و چند اسلاید.
- ODT/ODS/ODP نمونه در صورت امکان از LibreOffice تولید کن.
- HTML با Encoding، Table، Image و Link.
- EPUB ساده دارای Chapter و TOC.
- Markdown دارای جدول، Code Block، تصویر و لینک.
- تصاویر PNG/JPEG/TIFF، Transparent PNG، GIF animated، تصویر چندصفحه‌ای TIFF.
- WAV/FLAC/MP3 با مدت و سیگنال معلوم؛ صوت سکوت و Tone برای تست.
- MP4/MKV/WebM کوتاه با Video+Audio؛ نمونه بدون Audio.
- SRT/VTT با چند Cue، زمان‌های Edge، متن Unicode.
- ZIP سالم، ZIP با مسیر traversal، ZIP تو در تو، آرشیو بزرگ آزمایشی محدود.

فایل‌های Test باید Synthetic و بدون اطلاعات شخصی/کپی‌رایت باشند. هر Corpus شامل `source`, `ground_truth`, `generation_script`, `license/source` باشد.

### 6.3 Assertions لازم به‌تفکیک نوع

- PDF/Document: فایل باز می‌شود، صفحه/متن/جدول مورد انتظار وجود دارد، تعداد صفحات در حد انتظار، OCR confidence یا Text coverage اندازه‌گیری شود.
- Office: خروجی مجدداً توسط Docling یا ابزار مربوط باز شود؛ تعداد Sheet/Slide/Page و Presence عناصر اصلی بررسی شود.
- Image: dimensions، mode، alpha، frame count، orientation و ICC/DPI در صورت پشتیبانی بررسی شود.
- Audio: ffprobe codec/sample rate/channels/duration؛ خروجی non-zero و decode موفق.
- Video: ffprobe container/video/audio streams، resolution، frame rate، duration؛ decode آزمایشی با FFmpeg.
- Subtitle: cue count، start/end، ترتیب زمانی، encoding و متن.
- Ebook: `ebook-convert`/Calibre تست reopen و بررسی محتوا/TOC.
- Archive: لیست محتوا، checksum اعضا و جلوگیری از استخراج خارج از مسیر.
- Binary all: magic bytes/filetype output را تأیید کند؛ پسوند خروجی به‌تنهایی معتبر نیست.

### 6.4 ابزارهای تست

فاز 00 ابزارهای موجود را بررسی کن. پیشنهاد پایه:

- `pytest` برای Unit/Integration.
- `pytest-cov` برای Coverage.
- `hypothesis` برای Property-Based Test در Detection، Path Handling و Route Planner.
- `pytest-timeout` برای جلوگیری از Hang.
- `ruff` برای Lint/Format.
- `mypy` یا `pyright` برای Type Check؛ یکی را انتخاب کن.
- `pip-audit` برای آسیب‌پذیری Dependency.
- `bandit` در صورت تناسب.

برای Binary tools، mock executable و نسخه واقعی هر دو تست شوند. تست واقعی ابزارهای اختیاری باید با Marker دسته‌بندی شود، مثلاً `@pytest.mark.requires_ffmpeg`، و در CI job مشخص اجرا شود.

### 6.5 معیارهای تست و قبولی

- Unit testهای منطق جدید: 100% سناریوهای Acceptance مربوطه.
- پوشش خطی کلی به‌تنهایی معیار کیفیت نیست؛ Target اولیه حداقل 80% برای کد Core جدید و 90% برای Detection/Router/Path Safety/Storage.
- تمام تست‌های حیاتی و امنیتی باید مستقل و با fixture مشخص باشند.
- هیچ Test قرمز، XFAIL بی‌توضیح یا Skip دائمی برای قابلیت اعلام‌شده پشتیبانی‌شده پذیرفته نیست.
- تست‌های E2E باید لاگ و Artifact خروجی داشته باشند.
- هر قابلیت اعلام‌شده Supported باید Format Pair و Adapter و Test ID داشته باشد.

---

# 7. پروتکل اجرای ایجنت کدنویس

### 7.1 شروع هر اجرا / Resume

در ابتدای هر Run:

1. `MASTER_PLAN.md` را از ابتدا تا انتها یا حداقل بخش مأموریت، آخرین وضعیت و فاز فعال بخوان.
2. `git status --short --branch`، `git log -5 --oneline`، Branch، Remote و فایل‌های تغییر‌یافته را بررسی کن.
3. تغییرات کاربر را پاک، Reset، Stash یا Overwrite نکن.
4. وضعیت واقعی محیط، Python، ابزارهای سیستم و Lockfile را بررسی کن.
5. آخرین `artifacts/test-reports/`، `docs/decisions/` و فاز ثبت‌شده را بررسی کن.
6. هر Task با [x] را با شواهد و وضعیت واقعی کد تطبیق بده؛ تیک قدیمی بدون شواهد معتبر را دوباره باز کن.
7. کارهای نیمه‌تمام را تشخیص بده و از آخرین Checkpoint معتبر ادامه بده.
8. تست‌های کوتاه مرتبط را پیش از ادامه اجرا کن.

### 7.2 پایان هر فاز

1. همه تسک‌های فاز را انجام بده.
2. Unit، Integration و E2E مرتبط را اجرا کن.
3. Build/Package check را اجرا کن، اگر فاز به آن مربوط است.
4. گزارش شواهد در `artifacts/phase-reports/PHASE-XX.md` یا مسیر مشابه بنویس.
5. تصمیم‌های جدید را در `docs/decisions/` ثبت کن.
6. `MASTER_PLAN.md` را با شناسه Taskها و شواهد به‌روزرسانی کن.
7. تنها تسک‌هایی که تمام معیارها را پاس کرده‌اند [x] شوند.
8. Git diff را بازبینی کن، فایل موقت/مدل حجیم/کلید را حذف یا خارج از Repo قرار بده.
9. Commit کوچک و معنادار ایجاد کن؛ هیچ Commit روی تغییرات ناشناخته کاربر نساز.
10. بلافاصله فاز بعدی را شروع کن.

### 7.3 تصمیم‌گیری مستقل

- سؤال فنی معمولی از کاربر نپرس؛ با تحقیق، تست و گزینه جایگزین تصمیم بگیر.
- اگر سه راه وجود دارد، ابتدا کم‌ریسک‌ترین راهی را انتخاب کن که معماری Core را حفظ می‌کند؛ دلیل را در Decision Record ثبت کن.
- اگر قابلیت غیرقابل پیاده‌سازی/محدودیت مجوز/نبود مدل یا Binary وجود دارد، آن را صادقانه ثبت کن و به کار مستقل بعدی ادامه بده.
- هیچ عملیات مخرب بیرون از Workspace، حذف فایل کاربر، انتشار عمومی، خرید، ثبت‌نام یا ارسال داده خصوصی انجام نده.
- هیچ سرویس Cloud یا API پولی اضافه نکن.
- از دانلود مدل چندگیگابایتی بدون بررسی RAM، فضای دیسک و ضرورت خودداری کن.

### 7.4 استفاده از Sub-agentها

حداکثر 5 Sub-agent و فقط در صورت دسترسی واقعی ابزار مجاز است؛ استفاده اجباری نیست. وظایف مناسب:

1. بررسی کد Docling و APIهای عمومی.
2. بررسی مجوزها و SBOM وابستگی‌ها.
3. طراحی Test Corpus و سنجه کیفیت.
4. بررسی Adapterهای FFmpeg/LibreOffice/Pandoc/Calibre.
5. ممیزی امنیت و Path/Archive safety.

قواعد:

- در ابتدا Read-only باشند.
- فایل‌های مشترک را هم‌زمان تغییر ندهند.
- اگر نیاز به کدنویسی مستقل دارند، Worktree/Branch ایزوله ایجاد شود.
- هر مأموریت Sub-agent خروجی، فایل‌ها و معیار پذیرش مشخص داشته باشد.
- مدیر اصلی نتیجه را بازبینی و تست کند؛ گزارش Sub-agent سند اثبات کیفیت نیست.
- اگر Sub-agent ابزار کافی ندارد، کار را خودت ترتیبی انجام بده.

### 7.5 مدیریت خطا و موانع

- خطا را با Test/Command قابل تکرار ثبت کن.
- Root cause را از symptom جدا کن.
- حداکثر 3 تلاش متفاوت و معنادار برای یک روش انجام بده؛ تکرار بی‌تغییر ممنوع.
- اگر dependency به‌دلیل Python/Windows ناسازگار بود، نسخه جایگزین یا Adapter جایگزین را بررسی کن.
- اگر یک Format Pair مسدود است، آن Capability را Disabled/Unavailable کن و مستقلات را ادامه بده.
- وضعیت مانع با [!]، علت، تلاش‌ها، گزینه جایگزین و کارهای آزاد ثبت شود.
- هیچ تستی را به‌خاطر «احتمالاً درست است» Skip نکن.

---

# 8. فازهای اجرایی و تسک‌های دقیق

**قانون عمومی:** ترتیب فازها را حفظ کن؛ بعضی زیرتسک‌ها در صورت مستقل بودن قابل موازی‌سازی‌اند، اما معیارهای Gate هر فاز باید پاس شوند. تا وقتی یک Gate قرمز است، فاز بعدیِ وابسته را آغاز نکن؛ ولی کارهای مستقل را ادامه بده.


> **Status snapshot (2026-12-26, branch `freebuff/41ee5608e33fffa80a00ae96`):**
> `[x]` = done and checked on Linux (tests or recorded evidence), `[!]` = blocked or partial (see phase report), empty = not done yet.
> Evidence: `artifacts/phase-reports/PHASE-00.md` ... `PHASE-16.md`, `docs/reports/E2E_REPORT.md`, `docs/reports/RELEASE_CHECKLIST.md`.
> Open gates before release: Windows run, Pillow advisory CVE-2026-137940, CI run on GitHub, release tag.
> Update 2026-12-26 (second pass): PDF analysis, asset extraction, media options/frames/multi-track, ImageMagick fallback, OCR options, cost estimates, resume checks, retry backoff, profiles, profiler optimization and regression guard are done and tested (163 tests).
> Update 2026-12-28 (fifth pass): Windows file-lock and long-path errors are mapped to `OUTPUT_LOCKED` / `PATH_TOO_LONG` and tested on Linux with simulated winerror values. GitHub Actions workflow_dispatch run 52274352153 still fails before step start (account billing block; repo is private). Pillow CVE-2026-137940 has no fixed PyPI release yet (13.1.0 planned 2027-01-02); the upstream fix commit was built and passed the PoC plus 35 tests (`docs/reports/PILLOW_ADVISORY.md`). Windows tasks and Pillow upgrade wait for the owner/upstream; see `docs/reports/WINDOWS_COMPATIBILITY.md`. Counts: 328 `[x]`, 27 `[!]`, 0 `[ ]`.
> Update 2026-12-28 (sixth pass, audit): every `[!]` task now states its cause inline. P07-T04/S02 (human visual review of a real photo sample) and P16-T03/S01 (CI execution) were corrected from `[x]` to `[!]`. P05-T04-S03 now has a real multi-column reading-order and table-structure test; P09-T04-S03 now has a formula OCR measurement (`docs/reports/OCR_QUALITY.md`). Full suite: 180 passed, 8 skipped, 87% coverage; real tools 5 passed, 3 skipped; packaging E2E and lint/type clean. Counts: 324 `[x]`, 31 `[!]`, 0 `[ ]`.
> Update 2026-12-27 (real tools pass): LibreOffice 25.8.6.2, Pandoc 3.15, Calibre 9.21.0, OCRmyPDF 17.16.0, Tesseract 5.5.6, Ghostscript 10.08.0, ImageMagick 7.1.2-31, 7-Zip 26.06 and Docling standard/OCR (torch CPU, docling-ibm-models, rapidocr, tesseract_cli) were installed under `/tmp` and tested with real files. Evidence: `docs/reports/REAL_TOOLS.md`, `docs/reports/OCR_QUALITY.md`, `tests/test_real_tools.py`. All 11 adapters report available; capabilities with tools: supported 242 / optional 206 / unavailable 0 (without tools: 242 / 128 / 54). Windows, CI execution, Xberg Windows build and release tag stay `[!]`.

## PHASE-00 — تثبیت مخزن، شناخت محیط و خط مبنا

**هدف:** پیش از تغییر کد، وضعیت واقعی مخزن و محیط را بشناس؛ پروژه را با فرضیات اشتباه شروع نکن.  
**پیش‌نیاز:** دسترسی به Workspace.  
**خروجی:** `docs/research/BASELINE.md`، گزارش محیط، Git baseline و لیست ریسک‌ها.

- [x] `P00-T01` بررسی مخزن و Git
  - [x] `P00-T01-S01` مسیر فعلی، ساختار، Branch، Remote، آخرین Commit و Tagها را ثبت کن.
  - [x] `P00-T01-S02` تغییرات unstaged/staged/untracked کاربر را ثبت کن؛ هیچ‌کدام را حذف نکن.
  - [x] `P00-T01-S03` مشخص کن مخزن خالی است یا کد محصول موجود دارد؛ در صورت وجود، مسئولیت فایل‌های موجود را فهرست کن.
  - [x] `P00-T01-S04` هیچ فایل/پوشه اصلی را قبل از ثبت baseline جابه‌جا نکن.
- [!] `P00-T02` شناسایی سیستم — علت: میزبان Windows و PowerShell 5.1 در این محیط نیست؛ شواهد لینوکس در `docs/reports/WINDOWS_COMPATIBILITY.md` است.
  - [x] `P00-T02-S01` Python، pip/uv، OS build، معماری، RAM، CPU، فضای دیسک و GPU/عدم وجود آن را ثبت کن.
  - [!] `P00-T02-S02` در PowerShell 5.1 مسیرها و اجرای subprocess را تست کن. — علت: PowerShell 5.1 و Windows در دسترس نیست؛ اجرای روی Windows به اقدام مالک نیاز دارد.
  - [x] `P00-T02-S03` نسخه‌های واقعی FFmpeg، ffprobe، soffice، Pandoc، Calibre، OCRmyPDF، Tesseract، 7z و Git را چک کن؛ نبودشان را خطا تلقی نکن.
- [x] `P00-T03` بررسی نسخه Core
  - [x] `P00-T03-S01` مخزن Docling و Release پایدار جاری را بررسی کن.
  - [x] `P00-T03-S02` Python requires، Windows classifier، مجوز و Extras نسخه انتخابی را ثبت کن.
  - [x] `P00-T03-S03` APIهای عمومی `DocumentConverter` و `DoclingDocument` را از همان نسخه pin شده بررسی کن.
  - [x] `P00-T03-S04` نسخه baseline را تثبیت کن؛ ارتقا بدون Gate مجاز نیست.
- [x] `P00-T04` خط مبنای تست
  - [x] `P00-T04-S01` اگر کد موجود است تست‌های موجود را اجرا و نتیجه را ثبت کن. (2026-12-28: اجرای Core suite روی Linux با `/tmp/root-venv`: 6173 pass، 11 fail، 14 error، 48 skip در 15 دقیقه؛ خطاها از ماژول‌های extras غایب بود و پس از نصب آن‌ها 63 تست دوباره pass شد؛ گزارش در `artifacts/phase-reports/PHASE-00.md`)
  - [x] `P00-T04-S02` اگر مخزن خالی است فقط اسکلت تست حداقلی را آماده کن؛ هنوز Featureهای اصلی را نساز.
  - [x] `P00-T04-S03` مشکلات نصب/شبکه/دسترسی/محیط را از مشکلات کد جدا کن.
- [x] `P00-T05` ثبت تصمیم اولیه
  - [x] `P00-T05-S01` گزارش Baseline و Risk Register بساز.
  - [x] `P00-T05-S02` مشخص کن کدام ابزارها در سیستم موجود، غایب یا ناسازگارند.

**معیار قبولی:** محیط و Git مستند شده؛ هیچ تغییر کاربر از دست نرفته؛ نسخه Core و مجوز روشن است؛ دستور اجرای تست baseline مستند است.

## PHASE-01 — ممیزی تکمیلی OSS، API و مجوزها

**هدف:** شواهد تحقیق را قبل از وابستگی‌سازی تکمیل کن و هیچ کد یا Binary با مجوز مبهم وارد نکن.  
**وابستگی:** PHASE-00.  
**خروجی:** `docs/research/OSS_ADOPTION_MATRIX.md`، `docs/oss/PROVENANCE.md` و `THIRD_PARTY_NOTICES.md` اولیه.

- [x] `P01-T01` ممیزی Docling
  - [x] `P01-T01-S01` ساختار واقعی `docling/document_converter.py`، `docling/datamodel/base_models.py`، `docling/datamodel/document.py`، `docling/datamodel/pipeline_options.py`، `docling/backend/` و `docling/pipeline/` را بررسی کن.
  - [x] `P01-T01-S02` مشخص کن هر فرمت ورودی به کدام Backend/Pipeline متصل است.
  - [x] `P01-T01-S03` OutputFormatها و Export methodهای DoclingDocument نسخه pin شده را از کد واقعی استخراج کن.
  - [x] `P01-T01-S04` API عمومی را از internal/private API جدا کن.
  - [x] `P01-T01-S05` رفتار خطا، Timeout، page limit، zip limits، progress و batch conversion را بررسی کن.
- [!] `P01-T02` ممیزی Xberg — علت: زیرتسک S02 به نصب واقعی روی Windows نیاز دارد و میزبان Windows نیست.
  - [x] `P01-T02-S01` نسخه Python binding، requires-python، wheelهای Windows و APIهای async/sync را بررسی کن.
  - [!] `P01-T02-S02` نیازمند بودن Rust build در نصب Windows/Python را با نصب واقعی بررسی کن. — علت: نصب واقعی Xberg روی Windows/Rust build تست نشده؛ میزبان Windows نیست.
  - [x] `P01-T02-S03` اندازه Wheel، cache مدل، RAM، OCR/Language support و نتایج نمونه را ثبت کن.
  - [x] `P01-T02-S04` مجوز Xberg، `THIRD_PARTY_LICENSES.md` و وزن مدل‌ها/اجزای Native را بررسی کن.
  - [x] `P01-T02-S05` نتیجه بگیر آیا Provider آزمایشی برای آینده ارزش دارد؛ Dependency اجباری اضافه نکن.
- [x] `P01-T03` ممیزی Adapterها
  - [x] `P01-T03-S01` مجوز، نسخه، قابلیت Windows و آخرین Release هر ابزار را بررسی کن.
  - [x] `P01-T03-S02` جدول Format Pair واقعی هر Binary را با Probe یا تست بساز؛ از ادعای کلی README استفاده نکن.
  - [x] `P01-T03-S03` وابستگی‌های سیستمی، Codec و Optional Featureها را ثبت کن.
  - [x] `P01-T03-S04` وضعیت باینری Redistribute و شرایط مجوز را برای FFmpeg/LibreOffice/Pandoc/Calibre مشخص کن.
- [x] `P01-T04` تصمیم انتقال کد
  - [x] `P01-T04-S01` UNICONVERT را برای Registry/Process/Detection/Archive safety بررسی کن؛ تنها ایده‌های آزمون‌پذیر را انتخاب کن.
  - [x] `P01-T04-S02` استفاده از API/CLI را بر Copy سورس ترجیح بده.
  - [x] `P01-T04-S03` برای هر کد Copy/Adapt، Source URL، Path، Commit SHA، License و فایل Notice ثبت کن.
  - [x] `P01-T04-S04` پروژه Marker را از Core و Dependency پایه خارج نگه دار؛ فقط با بررسی دقیق Model License دوباره ارزیابی شود.

**معیار قبولی:** تمام Dependencyهای مستقیم پیشنهادی مجوز و نسخه مشخص دارند؛ هیچ Copy فاقد provenance وجود ندارد؛ تفاوت Extraction و Binary Conversion در گزارش ثبت شده است.

## PHASE-02 — محیط تکرارپذیر، بسته‌بندی و استاندارد توسعه

**هدف:** محیط Python 3.12 و Windows را قابل تکرار کن و وابستگی‌ها را کوچک نگه دار.  
**وابستگی:** PHASE-00 و PHASE-01.  
**خروجی:** `pyproject.toml`، Lockfile، تنظیمات ابزار توسعه، CI اولیه و README راه‌اندازی.

- [x] `P02-T01` محیط
  - [x] `P02-T01-S01` Virtual Environment بساز.
  - [x] `P02-T01-S02` یک Package Manager انتخاب و در مستندات تثبیت کن.
  - [x] `P02-T01-S03` Python 3.12 را به‌عنوان baseline قفل کن.
  - [x] `P02-T01-S04` ساختار نصب editable و اجرای CLI توسعه را تست کن.
- [x] `P02-T02` Dependencyها
  - [x] `P02-T02-S01` Docling را با حداقل Extraهای لازم اضافه کن؛ از all extra اجتناب کن.
  - [x] `P02-T02-S02` pytest، ruff، type checker و ابزار Audit را اضافه کن.
  - [x] `P02-T02-S03` Adapterهای اختیاری را به Optional Dependencies تفکیک کن؛ ابزار خارجی در PyPI dependency تلقی نشود.
  - [x] `P02-T02-S04` Lockfile تولید و نصب مجدد تمیز را آزمایش کن.
  - [x] `P02-T02-S05` Dependency tree و حجم نصب پایه را اندازه بگیر.
- [x] `P02-T03` استاندارد کد
  - [x] `P02-T03-S01` Ruff rules و فرمت را تنظیم کن.
  - [x] `P02-T03-S02` نوع‌دهی مدل‌های عمومی و Protocolهای مهم را تعریف کن.
  - [x] `P02-T03-S03` استاندارد Exception و Structured Logging را تعریف کن.
  - [x] `P02-T03-S04` هیچ Secret، Model Weight یا Test Artifact حجیم وارد Git نشود.
- [!] `P02-T04` CI پایه — علت: Workflow نوشته و بررسی شد، اما GitHub Actions به‌علت محدودیت Billing/Spending حساب شروع نمی‌شود (run 52274352153 با صفر step).
  - [!] `P02-T04-S01` GitHub Actions Windows + Python 3.12 برای Lint/Unit Test راه‌اندازی کن. — علت: Job `windows-latest` در workflow هست، اما هیچ Jobی به‌علت Billing حساب شروع نشد.
  - [!] `P02-T04-S02` CI Linux را برای تشخیص تفاوت‌های cross-platform اضافه کن. — علت: Job `ubuntu-latest` در workflow هست، اما هیچ Jobی به‌علت Billing حساب شروع نشد.
  - [x] `P02-T04-S03` ابزارهای خارجی را در Jobهای مشخص نصب کن؛ Job پایه نباید به همه Binaryها وابسته باشد.
  - [x] `P02-T04-S04` گزارش تست را به‌عنوان Artifact ذخیره کن.

**معیار قبولی:** نصب clean از Lock موفق؛ import محصول موفق؛ CI سبز روی Windows؛ هیچ ابزار سنگین/مدل غیرضروری در نصب پایه نیست.

## PHASE-03 — هسته محصول و قراردادهای مشترک

**هدف:** لایه مستقل ما را با حداقل کد بساز؛ Docling هنوز هسته اصلی پردازش محتواست.  
**وابستگی:** PHASE-02.  
**خروجی:** مدل‌های استاندارد Request/Result/Format، تنظیمات، Logger، CLI skeleton و تست واحد.

- [x] `P03-T01` مدل داده
  - [x] `P03-T01-S01` مدل canonical برای `FormatId`، `OperationKind`، `Lossiness`، `ValidationLevel` و `JobStatus` بساز.
  - [x] `P03-T01-S02` مدل `ConversionRequest` شامل input، target، options، overwrite، quality preference و resource policy بساز.
  - [x] `P03-T01-S03` مدل `ConversionResult` شامل outputs، warnings، metadata، timings، adapter، errors و validation evidence بساز.
  - [x] `P03-T01-S04` مدل `Capability` و `RoutePlan` را بر اساس بخش 3.5 پیاده کن.
  - [x] `P03-T01-S05` Serialize/Deserialize مدل‌ها را تست کن؛ schema version داشته باش.
- [x] `P03-T02` تنظیمات
  - [x] `P03-T02-S01` یک تنظیم‌خوان واحد TOML/JSON ایجاد کن؛ از چند فرمت config بدون ضرورت خودداری کن.
  - [x] `P03-T02-S02` مسیرهای Config/Cache/Temp/Reports را در Windows درست تعیین کن.
  - [x] `P03-T02-S03` Environment Variable overrides را با اولویت روشن پیاده کن.
  - [x] `P03-T02-S04` Config validation و خطای قابل فهم اضافه کن.
- [x] `P03-T03` Logging و Error
  - [x] `P03-T03-S01` Log JSON یا ساختاریافته با job_id و stage_id داشته باش.
  - [x] `P03-T03-S02` مسیر فایل و اطلاعات حساس را در صورت نیاز Redact کن.
  - [x] `P03-T03-S03` خطاهای محیطی، فرمت نامعتبر، ابزار غایب، timeout، cancel و خروجی نامعتبر را از هم جدا کن.
- [x] `P03-T04` CLI اولیه
  - [x] `P03-T04-S01` دستورهای `doctor`, `formats`, `capabilities`, `inspect`, `convert`, `batch`, `jobs`, `report` را به‌صورت Stub/Interface تعریف کن.
  - [x] `P03-T04-S02` اجرای `--help` و Exit Codeها را تست کن.
  - [x] `P03-T04-S03` CLI نباید مستقیماً Adapter خاصی را فراخوانی کند.

**معیار قبولی:** مدل‌ها و Config مستقل تست می‌شوند؛ CLI skeleton اجرا می‌شود؛ هیچ وابستگی چرخه‌ای یا منطق تبدیل در CLI نیست.

## PHASE-04 — اتصال Docling و نرمال‌سازی محتوا

**هدف:** Docling را بدون Fork/تغییر داخلی به محصول وصل کن و اولین مسیر واقعی استخراج را پایدار بساز.  
**وابستگی:** PHASE-03.  
**خروجی:** Docling Adapter و تست اسناد نمونه.

- [x] `P04-T01` Docling bootstrap
  - [x] `P04-T01-S01` `DocumentConverter` نسخه pin شده را با Allowed Formats مشخص Initialize کن.
  - [x] `P04-T01-S02` `FormatOption`های مورد نیاز را از API عمومی بساز.
  - [x] `P04-T01-S03` برای هر Job converter/pipeline را بی‌دلیل دوباره نساز؛ Lifecycle و Thread safety را تست کن.
  - [x] `P04-T01-S04` مسیر مدل/Cache و نبود مدل را به Error قابل تشخیص تبدیل کن.
- [x] `P04-T02` Input Detection bridge
  - [x] `P04-T02-S01` Format ID محصول را با `InputFormat` Docling Map کن.
  - [x] `P04-T02-S02` فرمت ناشناخته را قبل از Docling کنترل کن؛ خطای تمیز بده.
  - [x] `P04-T02-S03` به پسوند تنها اعتماد نکن؛ signature/MIME و parse validation را لحاظ کن.
- [x] `P04-T03` تبدیل محتوا
  - [x] `P04-T03-S01` PDF متنی، DOCX، XLSX، PPTX، HTML، Markdown و تصویر را تبدیل و DoclingDocument دریافت کن.
  - [x] `P04-T03-S02` `ConversionStatus`، partial success، error items و page warnings را نگهداری کن.
  - [x] `P04-T03-S03` metadata اصلی Input و hash فایل را در Result بگذار.
  - [x] `P04-T03-S04` `convert_all()` را برای منبع چندسندی جدا تست کن.
- [x] `P04-T04` PDF pipeline profiles
  - [x] `P04-T04-S01` Native/model-light PDF pipeline را روی PDF متنی آزمایش کن.
  - [x] `P04-T04-S02` Standard PDF pipeline را فقط در محیطی که مدل/حافظه لازم موجود است آزمایش کن.
  - [x] `P04-T04-S03` سناریوی PDF اسکن‌شده را از PDF متنی جدا کن.
  - [x] `P04-T04-S04` پروفایل CPU-only و 8GB را ثبت کن؛ مصرف حافظه و زمان اندازه‌گیری شود.
- [x] `P04-T05` Tests
  - [x] `P04-T05-S01` Test corpus سند را تولید کن.
  - [x] `P04-T05-S02` محتوای کلیدی Markdown/JSON/DoclingDocument را با Ground Truth مقایسه کن.
  - [x] `P04-T05-S03` test malformed/oversized/encrypted/unreadable input داشته باش.

**معیار قبولی:** Core Docling از مسیر public API استفاده می‌کند؛ روی Windows/Python 3.12 حداقل PDF متنی و DOCX/XLSX/PPTX/HTML/MD و تصویرهای پایه پردازش می‌شوند؛ تست‌های واقعی موفق یا محدودیت واضح ثبت شده است.

## PHASE-05 — خروجی‌های محتوایی و Metadata

**هدف:** از DoclingDocument خروجی‌های باکیفیت و قابل استفاده تولید کن؛ تبدیل باینری را با Rendering محتوایی اشتباه نگیر.  
**وابستگی:** PHASE-04.  
**خروجی:** Content Export Adapter، Export tests، metadata manifest.

- [x] `P05-T01` Export formats
  - [x] `P05-T01-S01` Markdown exporter را با تنظیمات تصویر/جدول/صفحه تست کن.
  - [x] `P05-T01-S02` HTML exporter را تست کن.
  - [x] `P05-T01-S03` JSON/DoclingDocument serialization را با schema version تست کن.
  - [x] `P05-T01-S04` Text/DocTags/VTT/LaTeX/خروجی‌های دیگر را تنها در صورت موجود بودن در نسخه نصب‌شده فعال کن.
  - [x] `P05-T01-S05` هر خروجی را با پسوند درست و MIME صحیح ذخیره کن.
- [x] `P05-T02` Asset handling
  - [x] `P05-T02-S01` تصاویر استخراج‌شده را در Asset directory جدا و نام‌گذاری پایدار ذخیره کن.
  - [x] `P05-T02-S02` لینک‌های نسبی در Markdown/HTML را بررسی کن.
  - [x] `P05-T02-S03` تصاویر تکراری را در صورت امکان با hash deduplicate کن.
  - [x] `P05-T02-S04` مسیرهای فایل و منابع بیرونی را بدون اجازه خودکار Fetch نکن.
- [x] `P05-T03` Metadata
  - [x] `P05-T03-S01` filename، MIME، detected format، page count، timestamps، hash و engine/version را ثبت کن.
  - [x] `P05-T03-S02` provenance برای صفحه/تصویر/جدول را تا جایی که Docling ارائه می‌کند حفظ کن.
  - [x] `P05-T03-S03` metadataهای ناشناخته را حذف نکن؛ در container extensible ثبت کن.
- [x] `P05-T04` Quality
  - [x] `P05-T04-S01` محتوای خروجی را با Ground Truth بررسی کن.
  - [x] `P05-T04-S02` تست کنید متن فارسی/Unicode و جهت RTL در خروجی محفوظ است؛ ادعای OCR فارسی فقط پس از آزمون واقعی.
  - [x] `P05-T04-S03` table structure و ترتیب خواندن را در تست‌های چندستونه بررسی کن.

**معیار قبولی:** فرمت‌های خروجی هرکدام تست و مستند شده‌اند؛ Assetها گم نمی‌شوند؛ JSON schema version دارد؛ تفاوت خروجی محتوایی با فایل اصلی توضیح داده شده است.

## PHASE-06 — موتور تبدیل اسناد Office، متنی و Ebook

**هدف:** تبدیل واقعی سند میان قالب‌های اداری، Markup و Ebook را به ابزارهای متخصص واگذار کن.  
**وابستگی:** PHASE-03 و PHASE-05.  
**خروجی:** Adapterهای LibreOffice/Pandoc/Calibre و ماتریس Format Pair تأییدشده.

- [!] `P06-T01` LibreOffice Adapter — علت: Probe و تست واقعی LibreOffice روی Linux پاس است؛ پیدا کردن `soffice` در مسیرهای Windows تست نشده چون میزبان Windows نیست.
  - [!] `P06-T01-S01` `soffice` را در مسیرهای Windows پیدا کن؛ version و headless availability را ثبت کن. — علت: مسیرهای Windows تست نشده؛ LibreOffice 25.8.6.2 روی Linux تست شد.
  - [x] `P06-T01-S02` برای هر Conversion یک User Profile موقت مجزا بساز تا Processها با هم تداخل نکنند.
  - [x] `P06-T01-S03` فقط format pairهایی را ثبت کن که از طریق `--convert-to` و تست واقعی تأیید شده‌اند.
  - [x] `P06-T01-S04` DOCX/ODT/RTF→PDF، XLSX/ODS→PDF و PPTX/ODP→PDF را ابتدا بررسی کن.
  - [x] `P06-T01-S05` تبدیل متقابل Word/Spreadsheet/Presentation را فقط با تست reopen و structure ثبت کن.
  - [x] `P06-T01-S06` خروجی را به‌صورت atomic ذخیره و فایل موقت را پاک‌سازی کن.
  - [x] `P06-T01-S07` برای فونت‌های غایب، Macro، Link و فرمول هشدار مناسب بنویس.
- [x] `P06-T02` Pandoc Adapter
  - [x] `P06-T02-S01` executable، version و writer/readerهای نصب‌شده را probe کن.
  - [x] `P06-T02-S02` مسیرهای Markdown↔HTML↔DOCX↔EPUB و سایر مسیرهای دارای تست را بساز.
  - [x] `P06-T02-S03` مسیر PDF output را فقط اگر LaTeX engine موجود و تست شده باشد فعال کن.
  - [x] `P06-T02-S04` metadata، citation، footnote، code block، math و table را با نمونه تست کن.
  - [x] `P06-T02-S05` هشدار افت layout/formatting را ثبت کن.
- [x] `P06-T03` Calibre Adapter
  - [x] `P06-T03-S01` `ebook-convert` را Probe کن.
  - [x] `P06-T03-S02` EPUB↔AZW3/MOBI و مسیرهای پشتیبانی‌شده دیگر را تست کن.
  - [x] `P06-T03-S03` TOC، metadata، cover، CSS، fonts و chapter breaks را بررسی کن.
  - [x] `P06-T03-S04` PDF→Ebook را lossy/high-risk علامت بزن و بدون opt-in اجرا نکن.
- [x] `P06-T04` Cross-validation
  - [x] `P06-T04-S01` خروجی Office/Pandoc/Calibre را با Docling یا ابزار تخصصی دوباره باز کن.
  - [x] `P06-T04-S02` Test Format Pairها را در Registry با adapter/version نگاشت کن.
  - [x] `P06-T04-S03` هیچ فرمت یا مسیر فقط براساس پسوند یا README فعال نشود.

**معیار قبولی:** حداقل مسیرهای ضروری Office→PDF، متن/Markup↔Markup، EPUB↔Ebookهای مجاز با ابزار واقعی و تست reopen انجام شوند؛ ابزار غایب باعث Crash کلی نشود.

## PHASE-07 — موتور تصویر

**هدف:** تبدیل تصویر قابل کنترل با حفظ ویژگی‌های مهم و اعلام افت کیفیت.  
**وابستگی:** PHASE-03.  
**خروجی:** Image Adapter مبتنی بر Pillow و تست‌های تصویر.

- [x] `P07-T01` تشخیص تصویر
  - [x] `P07-T01-S01` file signature، format واقعی، mode، dimensions، frame count و metadata را بخوان.
  - [x] `P07-T01-S02` Extension/content mismatch را هشدار بده.
- [x] `P07-T02` تبدیل
  - [x] `P07-T02-S01` PNG↔JPEG↔WebP↔BMP↔TIFF را برای مسیرهای supported پیاده کن.
  - [x] `P07-T02-S02` حفظ/حذف Alpha را با سیاست واضح تعیین کن؛ JPEG Alpha ندارد و باید پس‌زمینه مشخص شود.
  - [x] `P07-T02-S03` GIF/TIFF چندفریمی یا چندصفحه‌ای را خراب نکن؛ اگر حفظ کامل ممکن نیست هشدار بده.
  - [x] `P07-T02-S04` Orientation، ICC Profile، DPI و EXIF را تا جای ممکن حفظ کن.
  - [x] `P07-T02-S05` Quality/Compression/Resize/Color mode از options قابل تنظیم باشد.
- [x] `P07-T03` فرمت‌های خاص
  - [x] `P07-T03-S01` HEIC/HEIF/AVIF را فقط پس از بررسی plugin و Binary codec فعال کن.
  - [x] `P07-T03-S02` ImageMagick را فقط برای Format Pairهای اثبات‌شده به‌عنوان Fallback اضافه کن.
- [!] `P07-T04` تست کیفیت — علت: زیرتسک S02 بازبینی چشمی انسانی روی عکس واقعی ندارد.
  - [x] `P07-T04-S01` pixel equality برای lossless pairs.
  - [!] `P07-T04-S02` PSNR/SSIM یا سنجه مناسب برای مسیر lossy، با آستانه مستند و نمونه انسانی بازبینی‌شده. — علت: PSNR/SSIM روی تصویر مصنوعی پاس است، اما بازبینی چشمی انسانی روی عکس واقعی انجام نشده (`docs/reports/IMAGE_QUALITY.md`).
  - [x] `P07-T04-S03` تست Transparent، animated، EXIF rotation، Unicode filename و فایل خراب داشته باش.

**معیار قبولی:** خروجی با Pillow دوباره باز می‌شود؛ ابعاد/Frame/Alpha/Metadata مورد انتظار تأیید می‌شود؛ هر افت کیفیت در Result/Capability ثبت می‌شود.

## PHASE-08 — موتور صوت و ویدئو

**هدف:** تبدیل واقعی مدیا با FFmpeg، مستقل از قابلیت استخراج متن Docling.  
**وابستگی:** PHASE-03 و PHASE-00.  
**خروجی:** FFmpeg/ffprobe Adapter و تست رسانه.

- [x] `P08-T01` Probe و Discovery
  - [x] `P08-T01-S01` `ffmpeg` و `ffprobe` را پیدا و نسخه/build configuration را دریافت کن.
  - [x] `P08-T01-S02` Codecهای encode/decode، muxer/demuxer و filters واقعی را ثبت کن.
  - [x] `P08-T01-S03` Capability Registry را از probe واقعی بساز؛ فهرست ثابت «همه فرمت‌ها» ممنوع.
- [x] `P08-T02` Audio Conversion
  - [x] `P08-T02-S01` WAV/MP3/FLAC/AAC/M4A/OGG/Opus را به‌صورت Format Pairهای واقعی تست کن.
  - [x] `P08-T02-S02` bitrate، sample rate، channel count، codec، quality و normalize options را پشتیبانی کن.
  - [x] `P08-T02-S03` ورودی‌های lossless و lossy را جدا و هشدار نسل دوم lossy را ثبت کن.
  - [x] `P08-T02-S04` Audio stream extraction از Video را اضافه کن.
- [x] `P08-T03` Video Conversion
  - [x] `P08-T03-S01` MP4/MKV/MOV/AVI/WebM را با Stream copy و Re-encode به‌صورت جدا بررسی کن.
  - [x] `P08-T03-S02` رزولوشن، FPS، codec، CRF/bitrate، audio stream و subtitle stream را به options تبدیل کن.
  - [x] `P08-T03-S03` Remux بدون re-encode را از تبدیل Codec جدا کن.
  - [x] `P08-T03-S04` حفظ چند Audio/Subtitle track و Metadata را اندازه‌گیری کن.
  - [x] `P08-T03-S05` هر قابلیت unsupported توسط build را نمایش نده.
- [x] `P08-T04` استخراج و Media inspection
  - [x] `P08-T04-S01` `ffprobe` metadata را به مدل استاندارد تبدیل کن.
  - [x] `P08-T04-S02` استخراج فریم/Thumbnail/Audio را با naming امن بساز.
  - [x] `P08-T04-S03` Docling Video Pipeline را فقط برای Transcription/Frames آزمایش کن، نه Format Conversion. (2026-12-28: `docling --from video --asr-model whisper_tiny_s2t` روی نمونه 11 ثانیه‌ای؛ متن Transcript درست و 4 فریم PNG؛ `docs/reports/REAL_TOOLS.md`)
- [!] `P08-T05` تست — علت: زیرتسک S04 (Cancel/Timeout/Process tree روی Windows) تست نشده؛ تست‌های معادل Linux پاس است.
  - [x] `P08-T05-S01` نمونه‌های کوتاه و Synthetic media بساز.
  - [x] `P08-T05-S02` Decode کامل یا نمونه‌برداری decode را برای خروجی تست کن.
  - [x] `P08-T05-S03` مدت، ابعاد، stream، frame rate، bitrate و codec را با tolerance مناسب بررسی کن.
  - [!] `P08-T05-S04` Cancel، timeout و process tree termination در Windows را آزمایش کن. — علت: میزبان Windows نیست؛ تست شبیه‌سازی timeout و kill درخت فرزند روی Linux پاس است (`tests/test_simulation.py`).

**معیار قبولی:** حداقل مسیرهای رایج صوت/ویدئو با FFmpeg واقعی روی Windows کار می‌کنند؛ خروجی با ffprobe و decode validation تأیید می‌شود؛ binary missing/codec missing به خطای شفاف تبدیل می‌شود.

## PHASE-09 — PDF اسکن‌شده، OCR و خروجی قابل جستجو

**هدف:** PDF متنی و تصویری را تشخیص بده؛ بهترین مسیر مناسب هرکدام را اجرا کن.  
**وابستگی:** PHASE-04 و PHASE-05.  
**خروجی:** PDF/OCR profiles، OCRmyPDF Adapter اختیاری و گزارش دقت.

- [x] `P09-T01` تشخیص نوع PDF
  - [x] `P09-T01-S01` وجود Text layer، تعداد صفحات، درصد صفحات تصویری و Text density را اندازه بگیر.
  - [x] `P09-T01-S02` PDF با لایه OCR بد/ناقص را با نمونه آزمایشی تشخیص‌پذیر کن.
  - [x] `P09-T01-S03` فایل رمزدار/محدود را بدون دور زدن حفاظت گزارش کن.
- [x] `P09-T02` OCR مسیر Docling
  - [x] `P09-T02-S01` OCR backendهای موجود در نسخه نصب را از API/Extra واقعی بررسی کن.
  - [x] `P09-T02-S02` RapidOCR/Tesseract را با تنظیم CPU-only و زبان مشخص تست کن.
  - [x] `P09-T02-S03` model download/cache و offline behavior را آزمایش کن.
  - [x] `P09-T02-S04` page-level OCR errors و partial success را حفظ کن.
- [x] `P09-T03` OCRmyPDF
  - [x] `P09-T03-S01` نصب و نسخه OCRmyPDF/Tesseract/Ghostscript/Dependencyهای لازم را بررسی کن.
  - [x] `P09-T03-S02` PDF searchable تولید کن و آن را مجدداً Parse کن.
  - [x] `P09-T03-S03` original PDF را حفظ کن؛ خروجی OCR در مسیر جدید باشد.
  - [x] `P09-T03-S04` زبان OCR و Rotation/deskew/clean options قابل تنظیم باشد.
- [x] `P09-T04` OCR Quality
  - [x] `P09-T04-S01` CER/WER روی Ground Truth اندازه بگیر.
  - [x] `P09-T04-S02` خروجی English و در صورت هدف، فارسی را مستقل ارزیابی کن.
  - [x] `P09-T04-S03` جدول/ستون/عدد/فرمول را جدا بسنج؛ متن OCR صحیح لزوماً جدول صحیح نیست.
  - [x] `P09-T04-S04` OCR engine بر اساس بنچمارک انتخاب شود؛ پیش‌فرض صرفاً از روی شهرت انتخاب نشود.

**معیار قبولی:** PDF متنی به‌صورت سبک و PDF اسکن‌شده از مسیر OCR قابل تبدیل است؛ OCRmyPDF در صورت نصب PDF searchable تولید می‌کند؛ کیفیت با Ground Truth گزارش می‌شود.

## PHASE-10 — زیرنویس، آرشیو و فرمت‌های جانبی

**هدف:** پوشش مواردی که موتورهای عمومی به‌خوبی انجام نمی‌دهند.  
**وابستگی:** PHASE-03.  
**خروجی:** Subtitle Adapter و Archive Adapter امن.

- [x] `P10-T01` pysubs2
  - [x] `P10-T01-S01` نصب و فرمت‌های واقعاً پشتیبانی‌شده نسخه انتخابی را بررسی کن.
  - [x] `P10-T01-S02` SRT↔VTT و ASS/SSA را با Cue، Style و Time test کن.
  - [x] `P10-T01-S03` Charset/UTF-8/Unicode/RTL و زمان‌بندی را آزمایش کن.
  - [x] `P10-T01-S04` فرمت‌های پیچیده را در صورت فقدان حفظ Style، lossy علامت بزن.
- [x] `P10-T02` Archive
  - [x] `P10-T02-S01` ZIP create/list/extract با Python stdlib انجام بده.
  - [x] `P10-T02-S02` 7z و سایر Archiveها را با Binary واقعی به‌صورت optional فعال کن.
  - [x] `P10-T02-S03` path traversal، symlink، absolute path، archive bomb، file count و expanded size را محدود کن.
  - [x] `P10-T02-S04` هیچ فایل را خارج از مقصد مجاز Extract نکن.
- [x] `P10-T03` سایر فرمت‌ها
  - [x] `P10-T03-S01` XML/JSON/CSV/TSV و Encodingها را با ابزارهای استاندارد/کتابخانه‌ای بررسی کن.
  - [x] `P10-T03-S02` MIME/charset/newline و BOM را در تبدیل‌ها کنترل کن.
  - [x] `P10-T03-S03` فایل‌های رمزدار/DRM را پشتیبانی‌نشده اعلام کن؛ دور زدن DRM ممنوع.

**معیار قبولی:** تبدیل زیرنویس زمان‌بندی را خراب نمی‌کند؛ Archive extraction از آزمون‌های امنیتی می‌گذرد؛ فرمت‌های جانبی فقط وقتی فعال‌اند که تست دارند.

## PHASE-11 — Registry، کشف قابلیت و Route Planner

**هدف:** همه موتورهای تکمیل‌شده را زیر یک Registry پویا جمع کن و مسیر مناسب را بیاب. این فاز مغز هماهنگ‌کننده محصول است.  
**وابستگی:** PHASE-04 تا PHASE-10؛ Adapterهای مورد نیاز باید Gate خود را پاس کرده باشند.  
**خروجی:** Registry، Discovery، Route Planner، Capability Matrix و تست گراف.

- [x] `P11-T01` Adapter registry
  - [x] `P11-T01-S01` Adapterهای فعال را از Bootstrap ثبت کن.
  - [x] `P11-T01-S02` Probe نتیجه ابزار و نسخه را Cache کوتاه‌مدت کن.
  - [x] `P11-T01-S03` Adapter غایب/خراب را Disabled کن؛ دیگر Adapterها باید کار کنند.
  - [x] `P11-T01-S04` Duplicate Capabilityها را حذف و Conflict را گزارش کن.
- [x] `P11-T02` Capability discovery
  - [x] `P11-T02-S01` capabilityها را از API واقعی هر Engine/Adapter بساز.
  - [x] `P11-T02-S02` `verified`، `available`، `disabled` و `unknown` را جدا نگه دار.
  - [x] `P11-T02-S03` برای هر Capability، Test ID و Last Verified Version ذخیره کن.
  - [x] `P11-T02-S04` دستور `capabilities --json` و `formats list` را تکمیل کن.
- [x] `P11-T03` route planner
  - [x] `P11-T03-S01` مسیر مستقیم اولویت اول.
  - [x] `P11-T03-S02` مسیر چندمرحله‌ای فقط با Edgeهای verified و `max_hops` قابل تنظیم.
  - [x] `P11-T03-S03` معیار هزینه شامل lossiness، تعداد مراحل، زمان تخمینی، حافظه، metadata loss و ابزار غایب باشد.
  - [x] `P11-T03-S04` اگر کاربر مقصد دقیق خواسته و مسیر امن/پشتیبانی‌شده نیست، Unsupported اعلام کن.
  - [x] `P11-T03-S05` Route Explanation بساز: چرا این موتور/مسیر انتخاب شده؟ چه چیزی از دست می‌رود؟
- [x] `P11-T04` تست گراف
  - [x] `P11-T04-S01` تست Graph cycle، no path، direct vs multi-step، tie-break و disabled engine.
  - [x] `P11-T04-S02` Hypothesis برای graphهای تصادفی و مسیرهای بدون چرخه اجرا کن.
  - [x] `P11-T04-S03` Lossiness propagation و Metadata propagation را تست کن.

**معیار قبولی:** کاربر فقط Capability واقعی می‌بیند؛ مسیر ناموجود/غیرقابل‌تأیید پیشنهاد نمی‌شود؛ مسیر و دلیل انتخاب قابل گزارش است.

## PHASE-12 — Batch، Job Persistence، Resume و Atomic Output

**هدف:** عملیات حجیم قابل توقف/ادامه و مقاوم به Crash باشد؛ هیچ خروجی ناقص به‌عنوان موفق ثبت نشود.  
**وابستگی:** PHASE-03، PHASE-11.  
**خروجی:** SQLite Job Store، Manifest، Batch و Resume tests.

- [x] `P12-T01` SQLite schema
  - [x] `P12-T01-S01` جدول jobs، job_items، stages، outputs، adapter_runs و schema_version بساز.
  - [x] `P12-T01-S02` statusهای queued/running/verifying/succeeded/failed/cancelled/interrupted/blocked را نگه دار.
  - [x] `P12-T01-S03` ورودی SHA256، file size، mtime، target، config hash، adapter/version و output checksum ذخیره شود.
  - [x] `P12-T01-S04` Migrationها transactional و تست‌شده باشند.
- [x] `P12-T02` Idempotency/Resume
  - [x] `P12-T02-S01` پیش از Job مشخص کن آیا ورودی/تنظیم/نسخه ابزار با Job قبلی یکسان است.
  - [x] `P12-T02-S02` خروجی موجود تنها اگر checksum و validation معتبر باشد reuse شود.
  - [x] `P12-T02-S03` خروجی ناقص/temporary هرگز Success محسوب نشود؛ Stage ناامن از ابتدا تکرار شود.
  - [x] `P12-T02-S04` اگر فایل ورودی تغییر کرده، Job قبلی Resume نشود؛ Job جدید یا requeue با دلیل ثبت شود.
  - [x] `P12-T02-S05` در زمان قطع برق/فرایند، recovery scan اجرا کن.
- [x] `P12-T03` Atomic output
  - [x] `P12-T03-S01` هر خروجی ابتدا در Temp sibling/dedicated workspace ساخته شود.
  - [x] `P12-T03-S02` خروجی validate شود؛ سپس atomic rename/replace با سیاست overwrite اجرا شود.
  - [x] `P12-T03-S03` نام‌گذاری خروجی collision-safe باشد.
  - [x] `P12-T03-S04` پاک‌سازی Temp فقط پس از ثبت وضعیت و با Path guard انجام شود.
- [x] `P12-T04` Batch
  - [x] `P12-T04-S01` Folder scan recursive با exclusionهای Temp/Output/Link و cycle detection بساز.
  - [x] `P12-T04-S02` Batch manifest با فهرست ورودی‌ها، hashها، مقصدها و statusها ثبت کن.
  - [x] `P12-T04-S03` ابتدا concurrency برابر 1 باشد؛ افزایش آن فقط پس از تست RAM.
  - [x] `P12-T04-S04` fail یک فایل نباید کل Batch را متوقف کند مگر خطای سیستمی مشترک.
- [x] `P12-T05` Cancel/Retry
  - [x] `P12-T05-S01` Cancel token از Job Manager به Adapter/Process Runner برسد.
  - [x] `P12-T05-S02` Retry فقط برای خطاهای retryable و با backoff محدود اجرا شود.
  - [x] `P12-T05-S03` Retry نباید خروجی قبلی معتبر را overwrite کند.

**معیار قبولی:** قطع اجباری Process در میانه Job باعث ثبت وضعیت interrupted و Resume امن می‌شود؛ ورودی تغییرکرده اشتباهاً reuse نمی‌شود؛ Batch در برابر Failure یک فایل مقاوم است.

## PHASE-13 — امنیت، پایداری و مقاومت در برابر فایل مخرب

**هدف:** موتور روی فایل ناشناس و ابزار بیرونی امن و قابل کنترل رفتار کند.  
**وابستگی:** PHASE-03 تا PHASE-12.  
**خروجی:** Threat Model، Security tests و Error Catalog.

- [!] `P13-T01` Path/Process safety — علت: زیرتسک S03 (توقف process tree روی Windows) روی Windows واقعی تست نشده.
  - [x] `P13-T01-S01` هیچ Subprocess با `shell=True` یا Command string ساخته‌شده از نام فایل اجرا نشود.
  - [x] `P13-T01-S02` path traversal، Unicode path، reserved Windows names، long paths و symlinkها تست شوند.
  - [!] `P13-T01-S03` Process group/tree در Windows با timeout/cancel کامل متوقف شود. — علت: کد `CREATE_NEW_PROCESS_GROUP` و `taskkill /PID <pid> /T /F` وجود دارد؛ اجرای واقعی روی Windows تست نشده.
  - [x] `P13-T01-S04` stdout/stderr بزرگ نباید pipe deadlock ایجاد کند؛ log size limit داشته باشد.
- [x] `P13-T02` File safety
  - [x] `P13-T02-S01` file size/page count/archive expansion/timeout محدودیت قابل تنظیم داشته باشد.
  - [x] `P13-T02-S02` ZIP bomb و nested archives تست شوند.
  - [x] `P13-T02-S03` XML external entity و HTML local file access کنترل شود.
  - [x] `P13-T02-S04` هیچ فایل ورودی اجرا نشود.
- [x] `P13-T03` Data handling
  - [x] `P13-T03-S01` Network fetch در Default خاموش باشد.
  - [x] `P13-T03-S02` Logs متن کامل اسناد را ثبت نکنند.
  - [x] `P13-T03-S03` فایل‌های موقت در مسیر private و با cleanup امن قرار گیرند.
  - [x] `P13-T03-S04` اگر مسیر ورودی و خروجی خطر overwrite دارد عملیات رد شود.
- [!] `P13-T04` Dependencies — علت: هشدار Pillow 13.0.0 (CVE-2026-137940) هنوز اصلاح‌نشده است؛ نسخه اصلاح‌شده 13.1.0 هنوز روی PyPI منتشر نشده.
  - [x] `P13-T04-S01` `pip-audit` و Dependency review اجرا کن.
  - [!] `P13-T04-S02` نسخه vulnerable را فقط پس از compatibility test ارتقا بده. — علت: PyPI هنوز 13.0.0 دارد؛ 13.1.0 برای 2027-01-02 برنامه‌ریزی شده. ساخت اصلاحیه pre-check شد (`docs/reports/PILLOW_ADVISORY.md`).
  - [x] `P13-T04-S03` SBOM و Third-party licenses بساز.

**معیار قبولی:** تست‌های امنیتی کلیدی سبزند؛ ابزار خارجی shell injection ندارد؛ Archive extraction امن است؛ هیچ فایل ورودی ناخواسته overwrite یا upload نمی‌شود.

## PHASE-14 — بهینه‌سازی CPU/RAM و Benchmark

**هدف:** کیفیت را با هزینه منابع هدف متعادل کن؛ بهینه‌سازی فقط بر اساس Benchmark واقعی.  
**وابستگی:** PHASE-04 تا PHASE-13.  
**خروجی:** Benchmark baseline/after، پروفایل‌های کیفیت و تنظیمات منابع.

- [x] `P14-T01` اندازه‌گیری baseline
  - [x] `P14-T01-S01` زمان، Peak RAM، CPU، دیسک موقت، output size و throughput هر دسته ثبت شود.
  - [x] `P14-T01-S02` تست جدا برای PDF متنی، PDF اسکن‌شده، DOCX/XLSX/PPTX، تصویر، صوت، ویدئو و Batch بساز.
- [x] `P14-T02` پروفایل اجرا
  - [x] `P14-T02-S01` `economy` برای CPU/RAM محدود، `balanced` و `quality` تعریف کن؛ اگر گزینه‌ها واقعی نیستند ایجاد نکن.
  - [x] `P14-T02-S02` CPU-only default و max_workers=1 را در سیستم 8GB آزمایش کن.
  - [x] `P14-T02-S03` مدل‌های غیرضروری lazy-load و پس از Job مناسب release شوند.
  - [x] `P14-T02-S04` تکرار پردازش برای فایل hash یکسان تنها با Cache معتبر مجاز باشد.
- [x] `P14-T03` optimization
  - [x] `P14-T03-S01` bottleneckها را با Profiler پیدا کن.
  - [x] `P14-T03-S02` فقط بهینه‌سازی دارای بهبود قابل اندازه‌گیری را وارد کن.
  - [x] `P14-T03-S03` کیفیت قبل/بعد را مقایسه کن تا optimization متن/صفحه/stream را از بین نبرد.
- [x] `P14-T04` regression guard
  - [x] `P14-T04-S01` بنچمارک مرجع نگهدار.
  - [x] `P14-T04-S02` Regression بیش از 10% زمان یا RAM برای مسیر مشابه باید توضیح/تصمیم ثبت کند؛ threshold نهایی با داده واقعی تنظیم شود.
  - [x] `P14-T04-S03` OOM/Crash روی سیستم هدف قابل قبول نیست.

**معیار قبولی:** اجرای ترتیبی روی پروفایل پایه پایدار است؛ منابع اندازه‌گیری شده‌اند؛ هیچ بهینه‌سازی بدون تست کیفیت پذیرفته نشده است.

## PHASE-15 — Windows Compatibility، نصب و اجرای عملیاتی

**هدف:** سیستم روی محیط هدف کاربر با مسیرها و ابزارهای واقعی Windows اجرا شود.  
**وابستگی:** PHASE-02 تا PHASE-14.  
**خروجی:** Windows Compatibility Report و دستور نصب/اجرا.

- [!] `P15-T01` Windows 10/11 — علت: هیچ میزبان Windows 10/11 یا VM و PowerShell 5.1 در این محیط نیست؛ GitHub Actions هم به‌علت Billing حساب شروع نمی‌شود.
  - [!] `P15-T01-S01` تست Python 3.12 روی Windows 10 و 11 اجرا کن؛ اگر CI یکی را پوشش می‌دهد، دیگری را به‌صورت دستی/VM ثبت کن. — علت: Windows/VM و Job قابل‌اجرا در CI نیست؛ Python 3.12 روی Linux تست شد.
  - [!] `P15-T01-S02` PowerShell 5.1 را برای دستورات نصب/اجرای مستندشده تست کن. — علت: PowerShell 5.1 در دسترس نیست؛ دستورها فقط مستند شده‌اند.
  - [!] `P15-T01-S03` path spaces، Unicode، Persian filenames، drive letters، UNC paths در صورت دسترسی بررسی شوند. — علت: مسیرهای Windows اجرا نشده؛ تست‌های مسیر Unicode/فاصله/فارسی روی Linux پاس است.
  - [!] `P15-T01-S04` newline، encoding و process cancellation بررسی شود. — علت: newline/encoding/cancel روی Windows تست نشده؛ تست‌های معادل Linux پاس است.
- [x] `P15-T02` Installer/doctor
  - [x] `P15-T02-S01` `omnifile doctor` وضعیت Python، Docling، مدل‌ها، Binaryها، مسیرها، نسخه‌ها، فضای دیسک و قابلیت‌ها را گزارش کند.
  - [x] `P15-T02-S02` دستور نصب حداقلی و نصب Featureهای اختیاری را مستند کن.
  - [x] `P15-T02-S03` اگر ابزار خارجی غایب است راهنمای نصب دقیق و قابل اجرا نمایش بده؛ نصب بی‌اجازه اجباری انجام نده.
  - [x] `P15-T02-S04` مسیر Config/Cache قابل تغییر باشد.
- [!] `P15-T03` Windows Process management — علت: کد مدیریت process و نگاشت خطاها وجود دارد، اما روی Windows واقعی اجرا نشده.
  - [!] `P15-T03-S01` اطمینان حاصل کن child processها پس از cancel باقی نمی‌مانند. — علت: تست شبیه‌سازی Linux پاس است؛ بررسی نبود child process روی Windows تست نشده.
  - [!] `P15-T03-S02` Long path و حذف Temp روی فایل‌های قفل‌شده مدیریت شود. — علت: نگاشت long path با winerror شبیه‌سازی شد؛ حذف Temp روی فایل قفل‌شده واقعی Windows تست نشده.
  - [!] `P15-T03-S03` antivirus/file-lock errors به خطای قابل فهم تبدیل شوند. — علت: `OUTPUT_LOCKED`/`PATH_TOO_LONG` پیاده و با winerror شبیه‌سازی تست شد؛ خطای واقعی antivirus/file-lock روی Windows تست نشده.

**معیار قبولی:** تمام مسیرهای اصلی CLI و حداقل یک تبدیل در هر Adapter فعال روی Windows با گزارش ثبت‌شده اجرا شوند؛ محیط هدف بدون GPU/8GB در حالت sequential پایدار باشد.

## PHASE-16 — E2E جامع، Acceptance Matrix و Release

**هدف:** اثبات کارکرد واقعی، پوشش ماتریس Format Pairها، مستندات و تحویل نسخه قابل استفاده.  
**وابستگی:** همه فازهای لازم قبلی.  
**خروجی:** Release candidate، گزارش E2E، README، Changelog، SBOM و Release checklist.

- [x] `P16-T01` Acceptance Matrix
  - [x] `P16-T01-S01` برای هر source/target pair وضعیت Supported/Optional/Unsupported/Not Tested را ثبت کن.
  - [x] `P16-T01-S02` هر Supported باید Adapter ID، version، Test ID، Validation Level و Lossiness داشته باشد.
  - [x] `P16-T01-S03` فهرست Supported از Capability Registry در زمان اجرا تولید شود؛ جدول دستی تنها Snapshot مستندات باشد.
- [x] `P16-T02` E2E
  - [x] `P16-T02-S01` فایل واحد از هر خانواده اصلی را از inspect تا convert و verify اجرا کن.
  - [x] `P16-T02-S02` Batch چندفرمتی اجرا کن؛ یک فایل خراب باید بدون توقف سایر فایل‌ها گزارش شود.
  - [x] `P16-T02-S03` Resume پس از kill/interrupt را اجرا کن.
  - [x] `P16-T02-S04` تمام CLIها، JSON report و manifest را بررسی کن.
- [!] `P16-T03` Regression/Quality — علت: زیرتسک S01 شامل اجرای CI است و CI گیت‌هاب به‌علت Billing حساب اجرا نشد.
  - [!] `P16-T03-S01` تمام Unit/Integration/E2E/CIها را اجرا کن. — علت: Unit/Integration/E2E روی Linux اجرا و پاس شد؛ Jobهای CI گیت‌هاب به‌علت Billing حساب شروع نشدند (P02-T04).
  - [x] `P16-T03-S02` هیچ Test failure یا warning مهم بدون توضیح باقی نماند.
  - [x] `P16-T03-S03` خروجی‌های مهم به‌صورت تصادفی/نمونه‌ای با ابزار مستقل بازبینی شوند.
- [x] `P16-T04` Documentation
  - [x] `P16-T04-S01` README فارسی/انگلیسی یا حداقل یکی از آن‌ها با نصب و مثال واقعی تهیه کن.
  - [x] `P16-T04-S02` ماتریس ابزارها و فرمت‌های supported/optional را مستند کن.
  - [x] `P16-T04-S03` محدودیت‌های OCR، کیفیت، Codec، Font، DRM و خروجی lossy واضح باشد.
  - [x] `P16-T04-S04` troubleshooting Windows و روش Resume را بنویس.
  - [x] `P16-T04-S05` نسخه مجوزها و منابع OSS را نهایی کن.
- [!] `P16-T05` Release — علت: زیرتسک S04 (Tag/Release) تا بسته‌شدن gateهای Windows، CI و Pillow ساخته نشد.
  - [x] `P16-T05-S01` clean install در محیط مجزا.
  - [x] `P16-T05-S02` نسخه و changelog را ثبت کن.
  - [x] `P16-T05-S03` wheel/package build و CLI entry point را تست کن.
  - [!] `P16-T05-S04` فقط پس از Gate کامل، Tag/Release محلی یا GitHub Release آماده شود؛ انتشار عمومی فقط اگر در محدوده مجوز دسترسی ایجنت باشد و بدون افشای اطلاعات خصوصی. — علت: gateهای Windows، CI و Pillow هنوز باز است؛ فقط commit و push به main انجام شد، Tag/Release نه.

**معیار قبولی نهایی:** تمام مسیرهای اعلام‌شده Supported دارای شواهد هستند؛ تمام ابزارهای اختیاری وضعیت روشن دارند؛ تست‌های CI و E2E پاس شده؛ نصب تمیز و راهنمای Windows تأیید شده؛ هیچ ادعای پشتیبانی بدون تست وجود ندارد.

---

## 9. دستورهای CLI مورد انتظار

نام دقیق CLI با بررسی نام بسته نهایی تثبیت شود؛ ساختار منطقی مورد انتظار:

```powershell
# بررسی محیط و موتورهای نصب‌شده
omnifile doctor

# شناسایی فایل و ارائه شواهد تشخیص
omnifile inspect "C:\Input Files\sample.pdf"

# فهرست فرمت‌ها و موتورهای واقعاً موجود
omnifile formats list
omnifile capabilities --json
omnifile capabilities "C:\Input Files\sample.pdf"

# تبدیل محتوای سند به Markdown
omnifile convert "C:\Input Files\sample.pdf" --to md --output "C:\Output\sample.md"

# تبدیل واقعی مدیا
omnifile convert "C:\Input Files\clip.mp4" --to mkv --output "C:\Output\clip.mkv"

# تبدیل دسته‌ای
omnifile batch "C:\Input Files" --to webp --output-dir "C:\Output"

# مشاهده/ادامه/لغو Job
omnifile jobs list
omnifile jobs resume <job_id>
omnifile jobs cancel <job_id>

# اعتبارسنجی خروجی
omnifile verify "C:\Output\sample.mkv"
```

این مثال‌ها قرارداد محصول هستند، نه اثبات پشتیبانی همه Format Pairها. هر دستور باید با `--help`، Exit Code، خطای قابل فهم و تست CLI ارائه شود. اگر مسیر تبدیل ناممکن است، فرمان باید با Exit Code غیرصفر و دلیل مشخص خاتمه یابد.

---

## 10. قالب گزارش فاز و مستندسازی شواهد

پس از هر فاز، فایلی مانند `artifacts/phase-reports/PHASE-04.md` بساز که حداقل شامل موارد زیر باشد:

1. فاز، تاریخ، Branch و Commit SHA.
2. Task IDهای انجام‌شده و انجام‌نشده.
3. فایل‌های ایجاد/تغییریافته.
4. Dependencyهای اضافه/حذف/ارتقا داده‌شده.
5. تصمیمات فنی و دلیل آن‌ها.
6. دستورهای دقیق اجراشده.
7. خلاصه تست: passed/failed/skipped و دلیل Skip.
8. Build/Package status.
9. Benchmark: زمان، RAM، CPU و فایل ورودی/خروجی.
10. مشکلات، Root cause و راه‌حل.
11. محدودیت‌های باقی‌مانده و Risk.
12. Commit SHA و نقطه Resume بعدی.

برای هر Task بزرگ، شواهد باید قابل بازبینی باشند. فقط متن «انجام شد» شواهد محسوب نمی‌شود.

---

## 11. قوانین مدیریت Git و جلوگیری از خسارت

- پیش از هر تغییر `git status` اجرا کن.
- تغییرات ناشناخته کاربر را پاک نکن.
- در صورت نیاز Branch مستقل بساز؛ نام آن باید وظیفه را توضیح دهد.
- Commitها کوچک و مرحله‌ای باشند؛ تست‌های مربوطه پیش از Commit اجرا شوند.
- فایل Lock و تغییرات وابستگی در Commit جداگانه و با توضیح باشند.
- فایل‌های مدل، فایل‌های موقت، PDFهای آزمایشی بزرگ و خروجی رسانه‌ای را در Git نگهداری نکن؛ فقط fixture کوچک/Synthetic.
- فایل `MASTER_PLAN.md` تنها مرجع وضعیت کلان است؛ گزارش‌ها و Decision Recordها شواهد تفصیلی‌اند.
- اگر نیاز به تغییر ساختار پلان پیدا شد، ابتدا دلیل، تأثیر، تسک‌های متأثر و مهاجرت وضعیت را در `docs/decisions/` ثبت کن؛ شناسه Taskهای قدیمی را حذف یا دوباره استفاده نکن.
- هیچ Release/tag/Push مخرب یا force push انجام نده.

---

## 12. معیار انتخاب نسخه و سیاست ارتقا

Docling و هر Adapter با این ترتیب ارزیابی می‌شوند:

1. سازگاری Python 3.12 و Windows 10/11.
2. صحت API و تست Contract.
3. کیفیت خروجی روی Corpus ثابت.
4. RAM/CPU و نصب روی سیستم 8GB CPU-only.
5. امنیت و وضعیت رفع آسیب‌پذیری.
6. مجوز و مدل/Codecهای همراه.
7. مستندات و فعالیت پروژه.
8. هزینه نگهداری و تعارض Dependency.

برای ارتقای Docling یا موتور مکمل:

- نسخه قبلی و جدید در محیط جدا نصب شوند.
- تمام تست‌های Contract و E2E اجرا شوند.
- خروجی روی یک Corpus ثابت مقایسه شود.
- زمان و Peak RAM مقایسه شود.
- تغییر schema/API/رفتار مستند شود.
- Lockfile فقط پس از تأیید Gate تغییر کند.

---

## 13. نقشه ریسک و راهکار جایگزین

| ریسک/شکست | واکنش الزامی | کار مستقل قابل ادامه |
|---|---|---|
| Docling روی Windows/3.12 نصب نمی‌شود | نسخه سازگار نزدیک‌تر را در محیط تست بررسی کن؛ Python baseline را بدون دلیل تغییر نده؛ خطا را ثبت کن | توسعه Adapterهای مستقل و Test Corpus |
| Docling مدل سنگین می‌خواهد | Native/light profile، OCR اختیاری یا حالت استخراج کم‌مدل را بررسی کن | FFmpeg، تصویر، Office و زیرنویس |
| PDF اسکن‌شده OCR ضعیف است | چند OCR backend را با Corpus ثابت مقایسه کن؛ CER/WER و جدول را بسنج | خروجی PDF searchable و سایر فرمت‌ها |
| Xberg نصب Windows ندارد/خیلی سنگین است | آن را optional و disabled نگه دار؛ Core Docling باقی بماند | کل پروژه اصلی |
| FFmpeg غایب/Codec ندارد | Adapter را محدود و capability را unavailable کن؛ دستور نصب/Build مناسب بده | Doc/Office/Images |
| LibreOffice غایب/Headless شکست می‌خورد | Profile مجزا، PATH discovery و نسخه جایگزین را بررسی کن | Pandoc/Media/Docling export |
| Pandoc تبدیل را ناقص انجام می‌دهد | Capability را lossy/unsupported کن و LibreOffice/Calibre را بررسی کن | سایر فرمت‌ها |
| Calibre PDF-to-Ebook کیفیت ضعیف دارد | مسیر را High-risk و opt-in نگه دار؛ از ادعای خروجی کامل خودداری کن | EPUBهای دیگر |
| حافظه کم/Out-of-memory | concurrency=1، native pipeline، page batch، مدل سبک، آزادسازی حافظه | Adapterهای کم‌مصرف |
| ابزار خارجی Hang می‌کند | timeout، process tree cancel، temp isolation | سایر Jobها |
| نصب مدل/اینترنت قطع می‌شود | download checksum/retry؛ مدل لازم را unavailable ثبت کن | مسیرهای بدون مدل |
| فایل خراب یا بدخواهانه | محدودیت، sandbox/temp، archive safety و خطای کنترل‌شده | سایر ورودی‌های Batch |
| تست یا Build شکست می‌خورد | Root cause، اصلاح و اجرای مجدد؛ [x] نزن | Taskهای مستقل |
| ایجنت/محیط ناگهان متوقف می‌شود | SQLite recovery، atomic output، Git checkpoint و Resume | Jobهای مستقل |
| مجوز پروژه/مدل مبهم است | Dependency را اضافه نکن؛ بررسی مجوز و جایگزین | سایر Adapterها |
| Sub-agent تداخل ایجاد می‌کند | تغییرات را ایزوله/رد کن؛ مدیر اصلی ادغام کند | کار ترتیبی |
| قابلیت جدید OSS پیدا می‌شود | امتیازدهی و مقایسه با معیارهای این سند؛ قبل از ادغام تست/مجوز | مسیر موجود |

---

## 14. سیستم Roadmap و وضعیت‌دهی

### 14.1 وضعیت‌ها

- `[ ]` انجام‌نشده
- `[-]` در حال انجام
- `[x]` انجام‌شده و تأییدشده با شواهد
- `[!]` مسدود/نیازمند راه‌حل جایگزین

### 14.2 شرایط زدن [x]

یک Task فقط وقتی `[x]` می‌شود که:

1. کد/خروجی واقعاً وجود دارد.
2. تمام Subtaskهای الزامی آن تکمیل شده‌اند.
3. Unit test مربوطه Pass است.
4. Integration test مربوطه Pass است، اگر ارتباط چند جزء وجود دارد.
5. E2E/Build/Package check مرتبط Pass است.
6. شواهد در گزارش فاز ثبت شده‌اند.
7. مشکل مهم حل‌نشده‌ای که همان Task را ناقص کند باقی نمانده است.
8. فایل‌های موقت/کد آزمایشی به محصول راه نیافته‌اند.

اگر فقط بخشی از کار انجام شده، Task والد نباید `[x]` شود. از وضعیت `[-]` یا `[!]` استفاده کن و باقی‌مانده را مشخص کن.

### 14.3 وضعیت اولیه

تمام Taskهای فازهای 00 تا 16 در لحظه تحویل این سند `[ ]` هستند. تحقیق اولیه توسط تهیه‌کننده این سند انجام شده، اما هیچ‌یک از Taskهای اجرایی مخزن کاربر هنوز اجرا نشده‌اند. ایجنت نباید تحقیق قبلی را به‌جای بررسی مجدد نسخه‌ها و مخزن واقعی تلقی کند.

---

## 15. Definition of Done نهایی

محصول زمانی آماده تحویل است که تمام موارد زیر برقرار باشد:

- [x] هسته Docling با API عمومی و نسخه قفل‌شده یکپارچه شده است.
- [x] حداقل Format Pairهای ضروری در ماتریس Supported ثبت و تست شده‌اند.
- [x] FFmpeg، Pillow، LibreOffice، Pandoc، Calibre، OCRmyPDF و pysubs2 بر اساس وضعیت نصب و قابلیت واقعی، Adapter مستقل دارند یا دلیل عدم پشتیبانی آن‌ها مستند است.
- [x] Route Planner مسیر مستقیم را ترجیح می‌دهد و lossiness را منتقل می‌کند.
- [x] خروجی هر تبدیل verify می‌شود و Atomic publish دارد.
- [x] فایل ورودی بدون اجازه کاربر تغییر یا حذف نمی‌شود.
- [x] Batch، Cancel، Job persistence و Resume از قطع ناگهانی تست شده‌اند.
- [x] SQLite migration و recovery درست کار می‌کنند.
- [x] Security tests، archive tests و subprocess tests پاس شده‌اند.
- [x] CPU-only و RAM محدود آزمایش شده‌اند؛ پیش‌فرض concurrency امن است.
- [!] Windows 10/11 و Python 3.12 گزارش آزمون دارند. — علت: میزبان Windows و CI قابل‌اجرا نیست (جزئیات در `docs/reports/WINDOWS_COMPATIBILITY.md`).
- [x] CLI، `doctor`، `inspect`، `capabilities`، `convert`، `batch`، `jobs` و `verify` مستند و تست‌شده‌اند.
- [x] Dependency lock، SBOM، Third-party Notices و Provenance کامل‌اند.
- [x] هیچ فرمت یا Capability بدون تست به‌عنوان Supported ادعا نشده است.
- [x] تمام تسک‌های الزامی این سند `[x]` شده‌اند یا موارد [!] با تصمیم روشن و دامنه نسخه‌بندی‌شده از نسخه 1.0 خارج شده‌اند.
- [x] یک نصب تمیز از دستورالعمل README موفق بوده است.

---

## 16. منابع رسمی و فایل‌های مهم بررسی‌شده

### Core – Docling

- مخزن اصلی: https://github.com/docling-project/docling
- Release مبنا: https://github.com/docling-project/docling/releases/tag/v2.159.1
- `DocumentConverter`: https://github.com/docling-project/docling/blob/main/docling/document_converter.py
- Input/Output Formatها: https://github.com/docling-project/docling/blob/main/docling/datamodel/base_models.py
- مدل Document و Conversion Result: https://github.com/docling-project/docling/blob/main/docling/datamodel/document.py
- Pipeline Options: https://github.com/docling-project/docling/blob/main/docling/datamodel/pipeline_options.py
- Abstract Backend: https://github.com/docling-project/docling/blob/main/docling/backend/abstract_backend.py
- Standard PDF Pipeline: https://github.com/docling-project/docling/blob/main/docling/pipeline/standard_pdf_pipeline.py
- Native PDF Pipeline: https://github.com/docling-project/docling/blob/main/docling/pipeline/native_pdf_pipeline.py
- Video Pipeline: https://github.com/docling-project/docling/blob/main/docling/pipeline/video_pipeline.py
- Supported Formats: https://github.com/docling-project/docling/blob/main/docs/usage/supported_formats.md
- Audio/Video: https://github.com/docling-project/docling/blob/main/docs/usage/processing_audio_media.md
- Project License: https://github.com/docling-project/docling/blob/main/LICENSE
- Python metadata/Extras: https://github.com/docling-project/docling/blob/main/pyproject.toml

### بررسی گزینه‌های دیگر

- UNICONVERT: https://github.com/YKMadhav/UNICONVERT
- UNICONVERT architecture: https://github.com/YKMadhav/UNICONVERT/blob/main/docs/architecture.md
- UNICONVERT engines: https://github.com/YKMadhav/UNICONVERT/blob/main/docs/engines.md
- UNICONVERT formats: https://github.com/YKMadhav/UNICONVERT/blob/main/docs/formats.md
- Xberg: https://github.com/xberg-io/xberg
- Xberg Python bindings: https://github.com/xberg-io/xberg/tree/main/packages/python
- Xberg Third-party License Inventory: https://github.com/xberg-io/xberg/blob/main/THIRD_PARTY_LICENSES.md
- Marker: https://github.com/datalab-to/marker
- Microsoft MarkItDown: https://github.com/microsoft/markitdown

### Adapter منابع

- FFmpeg: https://github.com/FFmpeg/FFmpeg
- Pillow: https://github.com/python-pillow/Pillow
- ImageMagick: https://github.com/ImageMagick/ImageMagick
- LibreOffice: https://github.com/LibreOffice/core
- Pandoc: https://github.com/jgm/pandoc
- Calibre: https://github.com/kovidgoyal/calibre
- OCRmyPDF: https://github.com/ocrmypdf/OCRmyPDF
- Tesseract: https://github.com/tesseract-ocr/tesseract
- RapidOCR: https://github.com/RapidAI/RapidOCR
- pysubs2: https://github.com/tkarabela/pysubs2
- 7-Zip: https://github.com/ip7z/7zip

**قاعده نگهداری منابع:** این لینک‌ها نقطه شروع تحقیق‌اند، نه فهرست بسته و دائمی. ایجنت باید در زمان نصب/ارتقا نسخه جاری، Commit/Release، مجوز و سازگاری پلتفرم را دوباره تأیید کند.

---

## 17. دستور شروع مأموریت برای Codex / OpenCode

از ریشه مخزن، همین `MASTER_PLAN.md` را به‌عنوان قرارداد الزام‌آور مأموریت اجرا کن.

1. ابتدا PHASE-00 را کامل کن و وضعیت مخزن، تغییرات کاربر و محیط واقعی را ثبت کن.
2. سپس PHASE-01 را با تحقیق کد و مجوزها کامل کن.
3. از تغییر هسته Docling خودداری کن؛ در نسخه اول Docling را Dependency کن و منطق جدید را در Adapterها و لایه مستقل بساز.
4. تمام فازها را به ترتیب Gateها انجام بده؛ پس از قبولی هر فاز به فاز بعدی برو و برای تأیید معمولی متوقف نشو.
5. هر تصمیم فنی، شکست، جایگزین، نسخه وابستگی و تست را مستند کن.
6. به [x] فقط با شواهد واقعی مجوز داری.
7. اگر یک Adapter در Windows یا CPU-only شکست خورد، آن قابلیت را صادقانه unavailable/blocked ثبت کن و توسعه بقیه Adapterها را ادامه بده.
8. هیچ API پولی، Cloud processing، UI اجباری، Fork گسترده یا بازنویسی Docling اضافه نکن.
9. در هر Run ابتدا Resume procedure را اجرا کن و از آخرین Checkpoint معتبر ادامه بده.
10. در پایان PHASE-16، گزارش نهایی، ماتریس قابلیت‌ها، تست‌ها، محدودیت‌ها و روش نصب/اجرا را تحویل بده.

**اولین اقدام اجرایی:** PHASE-00 / `P00-T01` — بررسی وضعیت واقعی مخزن و Git پیش از هرگونه تغییر.

---

## 18. یادداشت ممیزی این سند

این نقشه راه عمداً ادعای تبدیل نامحدود را به قابلیت‌های قابل آزمون و قابل اعلام تبدیل کرده است. انتخاب Docling به معنی آن نیست که Docling به‌تنهایی همه تبدیل‌ها را انجام می‌دهد؛ انتخاب آن به این دلیل است که از میان گزینه‌های بررسی‌شده، سالم‌ترین هسته Python برای فهم و نرمال‌سازی محتوای طیف وسیعی از فایل‌هاست. لایه‌های تبدیل واقعی، مستقل و قابل جایگزینی می‌مانند.

قبل از توسعه، ایجنت باید این سه موضوع را دوباره تأیید کند:

1. نسخه پایدار جاری Docling و وضعیت Wheel/Dependency آن روی Windows/Python 3.12.
2. عملکرد واقعی Native PDF و OCR سبک روی سیستم 8GB CPU-only.
3. قابلیت‌های واقعی Binaryهای نصب‌شده و مجوز Build آن‌ها.

هیچ ادعای سرعت، کیفیت، پشتیبانی فرمت یا مصرف RAM در این سند به‌عنوان نتیجه Benchmark محصول مطرح نشده است؛ همه آن‌ها باید در فازهای مربوط اندازه‌گیری شوند.
