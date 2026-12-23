# ENVIRONMENT — گزارش محیط اجرا

- تاریخ: 2026-12-23
- فاز: PHASE-00 / `P00-T02`

## 1. سیستم

| مورد | مقدار |
|---|---|
| Kernel | `Linux 4.19.0-gvisor x86_64` |
| توزیع | Ubuntu 24.04.5 LTS |
| مجازی‌سازی | gVisor (Sandbox) |
| CPU | 2 vCPU (`model name: unknown` در gVisor) |
| RAM | 4 GB |
| دیسک در دسترس | 8.1 GB (7.7 GB آزاد) |
| GPU | ندارد (`nvidia-smi` موجود نیست) |
| Python | 3.12.3 (`/usr/bin/python3`) |
| pip | 24.0 |
| uv | نصب نیست |
| Git | `/usr/bin/git` |
| PowerShell / pwsh | نصب نیست |

## 2. ابزارهای خارجی (P00-T02-S03)

| ابزار | وضعیت |
|---|---|
| `ffmpeg` | غایب |
| `ffprobe` | غایب |
| `soffice` / `libreoffice` | غایب |
| `pandoc` | غایب |
| `ebook-convert` / `calibre` | غایب |
| `ocrmypdf` | غایب |
| `tesseract` | غایب |
| `7z` / `7za` | غایب |

نبود این ابزارها خطا نیست. طبق پلن، هر Adapter باید در زمان اجرا وجود ابزار را تشخیص دهد و Capability را `unavailable` اعلام کند.

## 3. تفاوت با محیط هدف

| مورد | این VM | محیط هدف کاربر |
|---|---|---|
| سیستم عامل | Linux (gVisor) | Windows 10/11 |
| Shell | bash | PowerShell 5.1 |
| GPU | ندارد | ندارد (CPU-only) |
| RAM | 4 GB | حدود 8 GB |
| ابزارهای رسانه/آفیس | هیچ‌کدام | باید نصب شود |

## 4. موارد باز

- `P00-T02-S02` (آزمون PowerShell 5.1 و اجرای subprocess) در این VM ممکن نیست. باید روی ماشین Windows کاربر اجرا شود.
- نصب Dependencyهای پروژه (`uv sync`) انجام نشده است. حجم و زمان آن با 8 GB دیسک باید سنجیده شود.
- مدل‌های Docling چند صد مگابایت تا چند گیگابایت‌اند. دانلود آن‌ها در PHASE-02 فقط پس از بررسی فضای دیسک تصمیم‌گیری می‌شود.
