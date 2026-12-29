# OPEN_TASK_CROSSWALK (H00-T02)

Source: `MASTER_PLAN.md` at commit 2b758006. Every open `[!]` item maps to a readiness phase. No old `[ ]` items exist.

| Old task | Readiness phase | Old status | Reason / note |
| --- | --- | --- | --- |
| P00-T02 | H02/H03/H07 | [!] | شناسایی سیستم — — علت: میزبان Windows و PowerShell 5.1 در این محیط نیست؛ شواهد لینوکس در `docs/reports/WINDOWS_COMPATIBILITY.md` است. |
| P00-T02-S02 | H02/H03/H07 | [!] | در PowerShell 5.1 مسیرها و اجرای subprocess را تست کن. — — علت: PowerShell 5.1 و Windows در دسترس نیست؛ اجرای روی Windows به اقدام مالک نیاز دارد. |
| P01-T02 | H03/H17 | [!] | ممیزی Xberg — — علت: زیرتسک S02 به نصب واقعی روی Windows نیاز دارد و میزبان Windows نیست. |
| P01-T02-S02 | H03/H17 | [!] | نیازمند بودن Rust build در نصب Windows/Python را با نصب واقعی بررسی کن. — — علت: نصب واقعی Xberg روی Windows/Rust build تست نشده؛ میزبان Windows نیست. |
| P02-T04 | H18 | [!] | CI پایه — — علت: Workflow نوشته و بررسی شد، اما GitHub Actions به‌علت محدودیت Billing/Spending حساب شروع نمی‌شود (run 52274352153 با صفر step). |
| P02-T04-S01 | H18 | [!] | GitHub Actions Windows + Python 3.12 برای Lint/Unit Test راه‌اندازی کن. — — علت: Job `windows-latest` در workflow هست، اما هیچ Jobی به‌علت Billing حساب شروع نشد. |
| P02-T04-S02 | H18 | [!] | CI Linux را برای تشخیص تفاوت‌های cross-platform اضافه کن. — — علت: Job `ubuntu-latest` در workflow هست، اما هیچ Jobی به‌علت Billing حساب شروع نشد. |
| P06-T01 | H08 | [!] | LibreOffice Adapter — — علت: Probe و تست واقعی LibreOffice روی Linux پاس است؛ پیدا کردن `soffice` در مسیرهای Windows تست نشده چون میزبان Windows نیست. |
| P06-T01-S01 | H08 | [!] | `soffice` را در مسیرهای Windows پیدا کن؛ version و headless availability را ثبت کن. — — علت: مسیرهای Windows تست نشده؛ LibreOffice 25.8.6.2 روی Linux تست شد. |
| P07-T04 | H11 | [!] | تست کیفیت — — علت: زیرتسک S02 بازبینی چشمی انسانی روی عکس واقعی ندارد. |
| P07-T04-S02 | H11 | [!] | PSNR/SSIM یا سنجه مناسب برای مسیر lossy، با آستانه مستند و نمونه انسانی بازبینی‌شده. — — علت: PSNR/SSIM روی تصویر مصنوعی پاس است، اما بازبینی چشمی انسانی روی عکس واقعی انجام نشده (`docs/reports/IMAGE_QUALITY.md`). |
| P08-T05 | H05/H07/H15 | [!] | تست — — علت: زیرتسک S04 (Cancel/Timeout/Process tree روی Windows) تست نشده؛ تست‌های معادل Linux پاس است. |
| P08-T05-S04 | H05/H07/H15 | [!] | Cancel، timeout و process tree termination در Windows را آزمایش کن. — — علت: میزبان Windows نیست؛ تست شبیه‌سازی timeout و kill درخت فرزند روی Linux پاس است (`tests/test_simulation.py`). |
| P13-T01 | H05/H07/H15 | [!] | Path/Process safety — — علت: زیرتسک S03 (توقف process tree روی Windows) روی Windows واقعی تست نشده. |
| P13-T01-S03 | H05/H07/H15 | [!] | Process group/tree در Windows با timeout/cancel کامل متوقف شود. — — علت: کد `CREATE_NEW_PROCESS_GROUP` و `taskkill /PID <pid> /T /F` وجود دارد؛ اجرای واقعی روی Windows تست نشده. |
| P13-T04 | H04/H13 | [!] | Dependencies — — علت: هشدار Pillow 13.0.0 (CVE-2026-137940) هنوز اصلاح‌نشده است؛ نسخه اصلاح‌شده 13.1.0 هنوز روی PyPI منتشر نشده. |
| P13-T04-S02 | H04/H13 | [!] | نسخه vulnerable را فقط پس از compatibility test ارتقا بده. — — علت: PyPI هنوز 13.0.0 دارد؛ 13.1.0 برای 2027-01-02 برنامه‌ریزی شده. ساخت اصلاحیه pre-check شد (`docs/reports/PILLOW_ADVISORY.md`). |
| P15-T01 | H03/H07 | [!] | Windows 10/11 — — علت: هیچ میزبان Windows 10/11 یا VM و PowerShell 5.1 در این محیط نیست؛ GitHub Actions هم به‌علت Billing حساب شروع نمی‌شود. |
| P15-T01-S01 | H03/H07 | [!] | تست Python 3.12 روی Windows 10 و 11 اجرا کن؛ اگر CI یکی را پوشش می‌دهد، دیگری را به‌صورت دستی/VM ثبت کن. — — علت: Windows/VM و Job قابل‌اجرا در CI نیست؛ Python 3.12 روی Linux تست شد. |
| P15-T01-S02 | H03/H07 | [!] | PowerShell 5.1 را برای دستورات نصب/اجرای مستندشده تست کن. — — علت: PowerShell 5.1 در دسترس نیست؛ دستورها فقط مستند شده‌اند. |
| P15-T01-S03 | H03/H07 | [!] | path spaces، Unicode، Persian filenames، drive letters، UNC paths در صورت دسترسی بررسی شوند. — — علت: مسیرهای Windows اجرا نشده؛ تست‌های مسیر Unicode/فاصله/فارسی روی Linux پاس است. |
| P15-T01-S04 | H03/H07 | [!] | newline، encoding و process cancellation بررسی شود. — — علت: newline/encoding/cancel روی Windows تست نشده؛ تست‌های معادل Linux پاس است. |
| P15-T03 | H05/H06/H07 | [!] | Windows Process management — — علت: کد مدیریت process و نگاشت خطاها وجود دارد، اما روی Windows واقعی اجرا نشده. |
| P15-T03-S01 | H05/H06/H07 | [!] | اطمینان حاصل کن child processها پس از cancel باقی نمی‌مانند. — — علت: تست شبیه‌سازی Linux پاس است؛ بررسی نبود child process روی Windows تست نشده. |
| P15-T03-S02 | H05/H06/H07 | [!] | Long path و حذف Temp روی فایل‌های قفل‌شده مدیریت شود. — — علت: نگاشت long path با winerror شبیه‌سازی شد؛ حذف Temp روی فایل قفل‌شده واقعی Windows تست نشده. |
| P15-T03-S03 | H05/H06/H07 | [!] | antivirus/file-lock errors به خطای قابل فهم تبدیل شوند. — — علت: `OUTPUT_LOCKED`/`PATH_TOO_LONG` پیاده و با winerror شبیه‌سازی تست شد؛ خطای واقعی antivirus/file-lock روی Windows تست نشده. |
| P16-T03 | H14/H18/H19 | [!] | Regression/Quality — — علت: زیرتسک S01 شامل اجرای CI است و CI گیت‌هاب به‌علت Billing حساب اجرا نشد. |
| P16-T03-S01 | H14/H18/H19 | [!] | تمام Unit/Integration/E2E/CIها را اجرا کن. — — علت: Unit/Integration/E2E روی Linux اجرا و پاس شد؛ Jobهای CI گیت‌هاب به‌علت Billing حساب شروع نشدند (P02-T04). |
| P16-T05 | H19 | [!] | Release — — علت: زیرتسک S04 (Tag/Release) تا بسته‌شدن gateهای Windows، CI و Pillow ساخته نشد. |
| P16-T05-S04 | H19 | [!] | فقط پس از Gate کامل، Tag/Release محلی یا GitHub Release آماده شود؛ انتشار عمومی فقط اگر در محدوده مجوز دسترسی ایجنت باشد و بدون افشای اطلاعات خصوصی. — — علت: gateهای Windows، CI و Pillow هنوز باز است؛ فقط commit و push به main انجام شد، Tag/Release نه. |
