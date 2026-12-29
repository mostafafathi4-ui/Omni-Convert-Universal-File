# OmniFile Engine — Master Production Readiness & Cross-Platform Execution Plan

مخاطب: عامل اجرایی کدنویس (Codex / OpenCode / سایر Coding Agentها) روی سرور لینوکس
مخزن: https://github.com/mostafafathi4-ui/Omni-Convert-Universal-File
نام فایل در ریشه مخزن: MASTER_PRODUCTION_READINESS_PLAN.md
نوع سند: برنامه اجرایی مرحله دوم؛ مکمل MASTER_PLAN.md، نه جایگزین یا بازنویسی آن
مبنای بررسی: فایل‌های خوانده‌شده از شاخه main و گزارش 2026-12-28؛ کامیت 2b758006 گزارش کاربر است و باید با Git مستقلاً تطبیق داده شود.
وضعیت اولیه: همه تسک‌های این سند PENDING هستند؛ نتایج پیشین فقط baseline محسوب می‌شوند.
هدف: محصول محلی، امن، قابل نصب و قابل استفاده روی Windows 10/11 و Linux با شواهد واقعی، نه صرفاً گزارش یا تست صوری.

> Readiness pass status (2026-12-29T01:25:23Z, commit 5edb76d1): see
> [TASK_LEDGER.jsonl](docs/reports/readiness/TASK_LEDGER.jsonl), [RESUME.md](docs/reports/readiness/RESUME.md) and
> [FINAL_PRODUCTION_READINESS_REPORT.md](FINAL_PRODUCTION_READINESS_REPORT.md).

## 0. دستور اجرای عامل و قرارداد کار

تو مسئول اجرای این سند هستی، در نقش مهندس معماری، توسعه، QA، امنیت، Windows/Linux، DevOps، performance، reliability، packaging و release. فقط برنامه‌ریزی یا گزارش نکن. هر تسک را با چرخه Discover → Reproduce → Diagnose → Fix → Test → Verify → Retest → Document اجرا کن. با مشاهده اولین خطا متوقف نشو؛ علت اصلی را رفع و تست بازگشتی بنویس. کارهای مستقل را هنگام وجود مانع ادامه بده. هیچ تستی را برای سبز شدن حذف، ضعیف، بی‌دلیل mock یا skip نکن. قابلیت سالم موجود را حذف نکن و بدون ضرورت بازنویسی نکن. برای اقدامات معمول در محدوده مجوز توقف نکن؛ برای هزینه، لایسنس غیرمجاز، تغییر حساس سرور، انتشار عمومی یا دسترسی جدید خارج از مجوز اقدام خودسرانه نکن.

این سرور ممکن است VPS یا کانتینر باشد. نصب ابزارها در محیط پروژه، user-local، venv، container یا VM ایزوله اولویت دارد. قبل از تغییرات، منابع و سرویس‌ها را ثبت کن. به SSH، فایروال، شبکه، boot، سیستم‌عامل میزبان، سایر پروژه‌ها و سرویس‌ها دست نزن؛ ارتقای عمومی سیستم یا reboot ممنوع است مگر مجوز مستقل. هیچ secret، PAT، داده خصوصی، مدل حجیم یا دیسک VM را commit نکن. از مسیرهای موقت منحصربه‌فرد و quota استفاده کن. داده تست مصنوعی یا دارای مجوز باشد؛ بدافزار واقعی اجرا نشود.

### 0.1. ترتیب اجرا، ادامه پس از قطع و Gate

فازهای H00 تا H19 شماره مستقل دارند تا با P00 تا P16 در نقشه راه قبلی تداخل نکنند. H00 سپس H01 الزامی است؛ H02 و H03/H04 را زود شروع کن؛ provisioning ویندوز می‌تواند هم‌زمان با اصلاحات مستقل پیش برود. فاز وابسته را در صورت Gate قرمز کامل اعلام نکن؛ تسک‌های مستقل را اجرا کن. هر تغییر بعدی که شواهد قبلی را نامعتبر می‌کند باید وضعیت تسک را دوباره PENDING کند. اجرای کامل پایان کار الزامی است.

`[ ] PENDING`؛ `[~] IN_PROGRESS`؛ `[x] PASSED`؛ `[!] BLOCKED`؛ `[F] FAILED`؛ `[-] NOT_APPLICABLE`. فقط پس از اثبات معیار پذیرش `[x]` بزن. BLOCKED نیاز به شاهد و مسیرهای جایگزین آزموده‌شده دارد؛ NOT_APPLICABLE نیاز به دلیل فنی و محدوده دارد. وضعیت والد فقط در صورت تکمیل تمام فرزندان لازم PASSED است.

برای هر ID در `docs/reports/readiness/TASK_LEDGER.jsonl` یک رکورد نگه دار: `id, title, priority, dependencies, status, source_paths, defect/reproducer, changes, test_commands, exit_codes, evidence_paths, commit, environment, acceptance, result, blocker, next_action, updated_at`. در این سند هم وضعیت را به‌روز کن. از رکورد تکمیل‌شده بدون شواهد معتبر استفاده نکن.

فایل `docs/reports/readiness/RESUME.md` را پس از هر تسک به‌روز کن: آخرین commit، working tree، فاز، تسک‌های باز، دستور ادامه و محل شواهد. در ابتدای هر نشست آن را بخوان؛ مانع موقت را دوباره بررسی کن.

برای هر فاز گزارش `docs/reports/readiness/Hxx.md` بساز: هدف، تست قبل/بعد، خطاها، diff summary، وضعیت Gate و ارجاع به تسک‌های قدیمی. تغییرات مرتبط را commit کوچک و قابل revert کن. اگر کاربر تغییرات محلی دارد، آن‌ها را حفظ کن و از worktree/branch جداگانه استفاده کن.

شواهد خام در `artifacts/test-reports/<commit>/<platform>/<lane>/<run-id>/` با JUnit XML، coverage JSON/XML، stdout/stderr پالایش‌شده، metadata، exit code و SHA256 ذخیره شوند؛ فقط گزارش‌های سبک و بدون secret در Git. run-id یکتا و زمان UTC باشد؛ report summary از داده واقعی ساخته شود.

اگر جلسه یا بودجه اجرای عامل پایان می‌یابد، checkpoint ثبت کن؛ ادعای اجرای پس‌زمینه یا موفقیت آینده نکن. در فراخوانی بعد از اولین تسک قابل اجرا ادامه بده.

### 0.2. واقعیت‌های معماری که نباید نادیده گرفته شوند

| موضوع | شاهد مخزن و تصمیم |
| --- | --- |
| Docling upstream | ریشه README.md، pyproject.toml و docling/ متعلق به upstream هستند. محصول در omnifile/ جداست. تغییر upstream فقط با ADR، تست و ضرورت اثبات‌شده؛ از fork-wide refactor پرهیز کن. |
| محصول | omnifile/pyproject.toml: omnifile-engine 0.1.0، Python >=3.12,<3.13، hatchling، entrypoint omnifile.cli:main، Docling slim پین 2.159.2 با extras مشخص و pysubs2. README فعلاً «3.12 یا جدیدتر» می‌گوید؛ اصلاح ادعا یا گیت مستقل نسخه‌های جدید لازم است. |
| ساخت | omnifile/uv.lock مستقل است؛ دستورهای محصول از omnifile/، نه ریشه Docling. uv sync --frozen، Ruff، ty و pytest موجودند. |
| CLI/API | cli.py با argparse؛ doctor, formats list, capabilities, inspect, convert, batch, jobs list/show/cancel/resume, report, verify؛ API واقعی را از models/runner استخراج کن. UI وب وجود ندارد. |
| job | runner.py کلاس JobManager، store.py کلاس JobStore، SQLite WAL، migrations و owner_pid/owner_host؛ planner.py، registry.py، config.py و verify.py. |
| adapter | adapters/{base,archive,calibre,content,image,imagemagick,media,ocr,office,pandoc,subtitle,textdata}.py؛ base مشترک، 11 adapter در registry. |
| baseline | گزارش 199 passed / 8 skipped، 87% line coverage، 242 supported / 128 optional / 54 unavailable در یک محیط مشخص؛ README هنوز 177 را ثبت کرده است. اعداد ثابت هدف نیستند؛ inventory زنده و شواهد اجرای هر مسیر ملاک هستند. |
| محدوده | local-first، network_fetch=false، allow_lossy=false، max_workers=1، DRM/password bypass ممنوع؛ transcription/diarization محصول و concurrency بالاتر از 1 فعلاً خارج از قابلیت اعلام‌شده. توسعه قابلیت جدید فقط در محدوده MASTER_PLAN.md، نه برای بزرگ‌کردن دامنه. |
| CI | .github/workflows/omnifile-ci.yml موجود: ubuntu/windows پایه و tools-linux با ffmpeg/pandoc؛ گزارش billing سه run با صفر step دارد. تغییر visibility برای دورزدن billing ممنوع. |

### 0.3. یافته‌های مستقیم از کد و فرضیه‌های لازم برای بازتولید

adapters/archive.py::_extract_7z مستقیماً 7z x را اجرا می‌کند؛ preflight member limits ندارد. ArchiveAdapter.validate خروجی 7z را فقط از نظر size بررسی می‌کند. verify.py برای 7z magic-only را با سطح REOPEN گزارش می‌کند. این‌ها شکاف واقعی پیاده‌سازی/ادعای اعتبارسنجی‌اند (H04).

runner.py::resume_job ابتدا مالکیت را می‌خواند، سپس _resume_single/_resume_batch مالک را در عملیات جدا به‌روزرسانی می‌کند؛ احتمال check-then-act race بین دو resume باید بازتولید شود. store.py::recover stale rows را قبل از transaction می‌خواند؛ احتمال تغییر مالک بین خواندن و update بررسی شود. _pid_alive روی Windows در عدم دسترسی OpenProcess مقدار false می‌دهد؛ PID reuse، خطای دسترسی، قرارداد ctypes در x64 و owner_host دیگر نیازمند تست واقعی‌اند (H05).

runner.py::_run_item با tempfile.mkdtemp(prefix='.omnifile-') workspace می‌سازد؛ recovery cleanup پس از hard kill در گزارش باز است. حفاظت در برابر حذف workspace فعال و symlink/junction ضروری است (H06).

adapters/base.py::_terminate_process_tree اگر parent قبلاً exit کند برمی‌گردد؛ بررسی احتمال باقی‌ماندن grandchild و pipe reader؛ در Windows مسیر taskkill /T /F و CREATE_NEW_PROCESS_GROUP هنوز واقعی تست نشده است (H05/H07).

registry.py::_finalize وضعیت supported را با probe + flag verified + test_id/validation تعیین می‌کند و در نبود last_verified_at می‌تواند زمان جاری درج کند؛ این تضمین اجرای واقعی تست روی همین OS و نسخه ابزار نیست. تغییر معنای status بدون قرارداد سازگاری ممنوع؛ شواهد و سطح پشتیبانی را تفکیک کن (H10).

tests/test_optional_adapters.py کل ماژول را روی Windows skip می‌کند چون fixtureها POSIX shell script هستند. از fixture بومی Windows برای subprocess واقعی استفاده کن؛ این تعداد skip علاوه بر 8 skip لینوکس است (H07).

tests/test_real_tools.py::_ocr_ready به OMNIFILE_REAL_OCR=1، tesseract و torch/docling_ibm_models/rapidocr وابسته است؛ نصب صرف Tesseract کافی نیست (H09).

گزارش قبلی WINDOWS_COMPATIBILITY.md محیط 4 CPU/8GB RAM/17GB آزاد، بدون KVM و Docker، بدون ISO را توصیف می‌کند؛ این وضعیت را برای سرور فعلی فرض قطعی نکن. QEMU TCG احتمالاً به فضای بیشتر و زمان قابل توجه نیاز دارد؛ feasibility را واقعی آزمایش کن (H02/H03).

## H00 — تثبیت مخزن و تطبیق نقشه راه (P0)

پیش‌نیاز: هیچ. Gate: snapshot معتبر، تمام تسک‌های باز قبلی mapping و محیط کاری بدون خسارت.

- [x] H00-T01 هویت remote و شاخه و وضعیت را با git status --short --branch، git remote -v (پاک‌سازی secret)، git rev-parse HEAD، git log -15 --oneline و git ls-files ثبت کن. با git fetch مجاز، main و 2b758006 را تطبیق بده؛ SHA ثابت برای baseline. پذیرش: commit واقعی و فهرست تغییرات کاربر محفوظ است.
- [x] H00-T02 تمام MASTER_PLAN.md و گزارش‌های فاز P00..P16، omnifile/README.md، omnifile/CHANGELOG.md، docs/reports/{AUDIT_2026-12-28,TEST_EXECUTION,RELEASE_CHECKLIST,E2E_REPORT,REAL_TOOLS,WINDOWS_COMPATIBILITY,PILLOW_ADVISORY,ACCEPTANCE_MATRIX,BENCHMARK,REGRESSION_GUARD,OCR_QUALITY,IMAGE_QUALITY}.md، docs/security/THREAT_MODEL.md و docs/ERROR_CATALOG.md را بخوان. مسیرهای تغییرکرده را از Git بیاب. پذیرش: OPEN_TASK_CROSSWALK.md شامل همه [!] و [ ] قدیمی و تسک H متناظر.
- [x] H00-T03 inventory واقعی تمام فایل‌های omnifile/src/omnifile، omnifile/tests، lock، helpers/corpus، workflow، benchmark، docs و وابستگی upstream بساز؛ source→test→capability graph و خطاهای TODO/FIXME. پذیرش: هیچ ماژول محصول بدون مسئولیت و تست هدف نماند.
- [x] H00-T04 branch کاری مانند hardening/cross-platform-readiness بدون reset/force-push بساز؛ فایل‌های tracking و resume را راه‌اندازی کن. اگر branch موجود است آن را سالم ادامه بده. پذیرش: امکان resume از ID و commit بدون اطلاعات چت.

## H01 — baseline قابل بازتولید Linux و تست‌های رگرسیون (P0)

پیش‌نیاز: H00. Gate: نتایج اولیه قابل بازتولید و اختلاف با گزارش قبلی توضیح داده شده.

- [x] H01-T01 محیط ایزوله از Python 3.12 و uv موجود بساز؛ از omnifile/ اجرا کن: uv lock --check، uv sync --frozen، uv run --no-sync python --version، uv run --no-sync omnifile doctor --json، uv run --no-sync omnifile capabilities --json. env/cache/storage تست را از داده عملیاتی جدا کن. پذیرش: lock بدون تغییر و doctor واقعی، مسیرها و versions ثبت.
- [x] H01-T02 اجرای baseline کامل: uv run --no-sync pytest -ra --cov=omnifile --cov-branch --cov-report=term-missing --cov-report=xml --cov-report=json --junitxml=<path>؛ برای مسیرها پوشه evidence بساز. جداگانه ruff check src tests، ruff format --check src tests و ty check src از uv اجرا کن. پذیرش: logs/exit codes، خط/شاخه، count و تمام reasonهای skip.
- [x] H01-T03 A1/A2/A3 را مستقل بازتولید یا رگرسیون: nested path و single output path، حفظ quality/pdf_profile، live owner resume refusal؛ A4/A6 پارسر bool/int/float و خطای CONVERSION_FAILED؛ A5 prefixهای BM/ID3/BZh؛ A7 CMYK/LA/16-bit؛ A8 mapping filesystem؛ A9 همه cancelled؛ A10 پوشه خالی؛ A11 pdf_profile نامعتبر؛ A12 CLI traceback؛ A13 مسیرهای leading dash/absolute. نام تست‌ها در گزارش Audit موجود است. پذیرش: 13 رکورد با test node ID و شواهد؛ رفع مورد برگشت‌خورده.
- [x] H01-T04 هر skip را به دسته tool/model/platform/test defect/intentional تقسیم کن؛ pytest --collect-only -q و -rs؛ platform-specificها را به lane مناسب منتقل کن، skip ضروری را حذف نکن. پذیرش: فهرست دقیق 8 skip گزارش‌شده در صورت انطباق و تمام skipهای فعلی؛ plan رفع هر مورد.
- [x] H01-T05 baseline dependency audit، SBOM و benchmark موجود را ثبت کن؛ قبل از بهینه‌سازی خروجی‌ها را مقایسه کن. پذیرش: raw baseline در Linux و artifact مسیر مشخص؛ تغییر گزارش گذشته ممنوع.

## H02 — بررسی منابع و ساخت harness اجرای تست چندسکویی (P0)

پیش‌نیاز: H01. Gate: feasibility مستند، کنترل منابع و فرمان اجرایی محلی. هم‌زمان با H03 و H04 ادامه یابد.

- [x] H02-T01 uname -a، /etc/os-release، lscpu، free -h، df -h، quota/cgroups، systemd-detect-virt، وجود/دسترسی /dev/kvm، qemu/docker/podman، قابلیت nested virtualization و مجوز provider را بررسی کن؛ داخل container بودن را با VPS واقعی اشتباه نگیر. پذیرش: HOST_CAPACITY.md شامل ظرفیت واقعی و بودجه CPU/RAM/disk/زمان با فضای رزرو سرویس‌ها.
- [x] H02-T02 از runner محلی با Python یا shell/PowerShell موجود استفاده کن؛ نام‌های پیشنهادی omnifile/scripts/bootstrap-test-linux.sh, bootstrap-test-windows.ps1, test-linux.sh, test-windows.ps1, test-windows-vm.sh, test-wine.sh, test-all.sh؛ ساختار موجود اولویت دارد. حالت dry-run، timeout، cleanup و log جدا؛ هیچ مسیر production به‌عنوان fixture استفاده نشود. پذیرش: اجرای smoke واقعی Linux از یک فرمان.
- [x] H02-T03 ماتریس environment را تعریف کن: Linux میزبان، Ubuntu LTS/Debian/Fedora/RHEL-compatible در container یا VM در صورت امکان؛ Windows 10 و Windows 11 x64، PowerShell 5.1/7 و CMD؛ Windows Server CI جدا؛ Wine جدا؛ ARM64 و Python جدیدتر فقط exploratory و با دلیل. Windows 10 را به‌عنوان پلتفرم legacy با وضعیت پشتیبانی امنیتی OS مشخص کن. پذیرش: هر cell دارای required/optional، نسخه و method.
- [x] H02-T04 fixture snapshot و مکان ذخیره VM را خارج از Git، شبکه NAT/loopback یا private، no host shares پیش‌فرض، transfer امن و SHA بررسی‌شده طراحی کن. پذیرش: عدم تغییر SSH/firewall و قابلیت rollback؛ فایل‌های موقت و منابع آزمایشی محدود.

## H03 — Windows واقعی تحت مدیریت همین Linux (P0، مسیر بحرانی)

پیش‌نیاز: H02. Gate: Windows 10 و 11 واقعی با Python 3.12، یا هر نسخه جداگانه UNVERIFIED/BLOCKED با شواهد تمام مسیرهای ممکن. Wine و mock معادل Windows نیستند. این فاز دو بخش دارد: فراهم‌سازی زودهنگام و اجرای نهایی بعد از اصلاحات.

- [!] H03-T01 QEMU+KVM: اگر /dev/kvm و nested virtualization واقعاً مجاز و usable است، guest قانونی Windows از منبع رسمی و با لایسنس مناسب فراهم کن. VM ایزوله، UEFI و TPM مجازی در صورت نیاز Windows 11، disk image محدود و snapshot؛ دور زدن الزامات OS/activation ممنوع. پذیرش: boot و گزارش OS edition/build، معماری و runner connectivity یا error واقعی.
- [!] H03-T02 اگر KVM نشد، QEMU TCG را بررسی و در صورت ظرفیت امن اجرا کن. اول minimum requirements، فضای image/installer و بار روی host را بسنج؛ 17GB گزارش قبلی ممکن است کافی نباشد. اگر مجاز و ظرفیت کافی است تست boot با timeout و log انجام بده؛ اگر نیست دلیل محاسبه‌شده ثبت کن. پذیرش: boot واقعی یا مانع قابل راستی‌آزمایی، نه صرف نبود /dev/kvm.
- [x] H03-T03 مسیرهای جایگزین: VM موجود مجاز، libvirt، Packer/Vagrant یا wrapper QEMU با همان محدودیت‌های virtualization؛ Windows PC/runner مجاز از Linux با SSH یا PowerShell امن؛ GitHub Actions موجود فقط پس از رفع Billing، Windows self-hosted runner اختصاصی یا سرویس دیگر دارای حساب و مجوز. قبل از ارسال source خصوصی/هزینه مجوز لازم است. GitHub-hosted Windows Server جایگزین دقیق Win10/11 desktop نیست. پذیرش: اتصال به محیط واقعی یا گزارش هر مسیر و blocker.
- [x] H03-T04 Windows VM/runner واقعی: Python 3.12 x64، uv نسخه سازگار، toolهای مورد نیاز، clone/transfer همان commit، uv sync --frozen، doctor --json، pytest کامل، lint/type، build/install، اجرای omnifile از CMD و PowerShell 5.1/7 با user عادی. script باید return code native process را درست propagate کند ($LASTEXITCODE و خطاها). پذیرش: OS/build، interpreter، commit، JUnit، coverage و logs بازیابی‌شده روی Linux.
- [F] H03-T05 Wine fallback: prefix اختصاصی و Windows Python 3.12 واقعی داخل Wine (نه Linux Python)، wheel/lock مناسب، subprocess و toolهای قابل اجرا؛ در صورت نیاز headless display ایزوله. پذیرش: گزارش با برچسب WINE_ONLY و محدودیت‌های WinAPI/NTFS/PowerShell؛ عدم ادعای Win10/11 pass.
- [x] H03-T06 تست منطق Windows از Linux با PureWindowsPath/ntpath، mocked winerror و WinAPI boundary، command construction، wheel resolution برای target Windows؛ جدا از اجرای واقعی ثبت کن. پذیرش: lane SIMULATED_WINDOWS، هیچ merge خودکار با نتایج native.
- [~] H03-T07 provision هر OS را تکرارپذیر کن؛ export safe logs، snapshot پاک و cleanup. اگر Windows unavailable است سایر فازها ادامه یابد؛ در پایان فاز H19 وضعیت مستقل هر Windows باقی بماند. پذیرش: فرمان orchestration از Linux و evidence native یا مانع مشخص.

## H04 — اصلاح فوری امنیت و اعتبارسنجی آرشیو 7z و dependency (P0)

پیش‌نیاز: H01؛ مستقل از provision Windows. Gate: هیچ مسیر 7z ناامن یا validation دروغین، advisory تعیین تکلیف مستند.

- [x] H04-T01 در adapters/archive.py و verify.py با fixture بی‌خطر شکاف 7z را بازتولید کن: header-only/truncated archive نباید REOPEN pass شود؛ _extract_7z قبل از member policy اجرا می‌شود. پذیرش: failing regression قبل از fix و تست بعد از fix.
- [x] H04-T02 preflight قابل اعتماد برای 7z طراحی کن (مثلاً structured listing واقعی CLI، با parser سخت‌گیر و fail-closed در داده مبهم یا metadata ناقص؛ یا reader معتبر با بررسی license). safe_member_path و سیاست ZIP/TAR را reuse کن؛ مسیر absolute/UNC/drive، ..، reserved/ADS، case-fold/Unicode collision، duplicate، symlink/hardlink/reparse/junction، special files، encrypted/unsupported header، limit تعداد، اندازه عضو و total و ratio را اعمال کن. پذیرش: ورودی ردشده هرگز به extraction ناامن نرسد.
- [~] H04-T03 استخراج را با محدودیت واقعی runtime CPU/RAM/time/disk/file count، workspace خصوصی و filesystem boundary اجرا کن؛ metadata غیرقابل اعتماد و solid archive را در نظر بگیر؛ preflight به‌تنهایی کافی نیست. postwalk بدون follow link و publish atomic، عدم overwrite خارج destination، بررسی تطابق member set و اندازه‌ها. پذیرش: هیچ فایل sentinel بیرونی تغییر نکند؛ output ناقص publish نشود. اگر enforcement مطمئن نیست route را fail-closed و صریحاً unavailable کن تا ایمن شود، نه حذف دائمی قابلیت.
- [x] H04-T04 اعتبارسنجی خروجی 7z با 7z t یا verifier معتبر محدودشده و hash/member roundtrip؛ خرابی، truncate و signature-only منفی؛ نبود ابزار نباید REOPEN گزارش شود. ZIP/TAR و verify_file را برای decompression limits و سطح ادعا بررسی کن. پذیرش: validation level مطابق واقعیت، roundtrip محتوا و تست امنیت Linux/Windows.
- [~] H04-T05 CVE-2026-137940/GHSA-rr9w-vmjp-9cg9 را از advisory رسمی، PyPI و ابزار audit زنده بررسی کن. گزارش 12-28 می‌گوید upstream fix commit f1d7ae17507a9131ee5f7599dd045a6ef4d40e08 قبلاً روی dev wheel با 35 تست پاس شده و lock به 13.0.0 برگشته است؛ این گزارش را مستقلاً اعتبارسنجی کن. اگر نسخه امن رسمی موجود است در محیط آزمایشی uv lock --upgrade-package pillow، diff lock و full regression؛ بدون upgrade گسترده Docling. در نبود نسخه امن، reachability و mitigation ایزوله/patch قابل بازتولید را ارزیابی کن، ریسک باز را پنهان نکن و قبل از انتشار waiver معتبر یا gate closure لازم است. پذیرش: audit و SBOM تازه، تست regression، شواهد نسخه نصب‌شده روی هر OS.
- [x] H04-T06 archive test corpus را با fixtures محدود و غیرمخرب تکمیل کن؛ test_archive_adapter.py, test_real_tools.py::test_real_7z_archive_roundtrip, test_properties.py و تست‌های جدید. پذیرش: آزمون واقعی 7z روی هر OS در lane ابزار، fake فقط برای قرارداد.

## H05 — مالکیت Job، Resume هم‌زمان و Process Tree (P0)

پیش‌نیاز: H01. Gate: مالکیت اتمیک، بدون اجرای دوباره یک job و بدون child رهاشده در سناریوهای پوشش‌داده‌شده.

- [x] H05-T01 store.py::recover, job_owner_alive, _pid_alive و runner.py::resume_job/_resume_single/_resume_batch را با دو process دارای barrier تست کن؛ check-then-act race، recovery stale snapshot، PID reuse و foreign host را بازتولید کن. پذیرش: یک reproducer deterministic برای هر نقص تأییدشده؛ فرضیه ردشده نیز سند داشته باشد.
- [x] H05-T02 atomic claim/conditional UPDATE در transaction SQLite با مالک/نسل عملیات، process identity معتبر (PID + start time یا معادل) و migration backward-compatible در صورت نیاز؛ claim و cancel/recover را با state machine هماهنگ کن. وضعیت permission denied یا remote host ناشناخته را مرده فرض نکن؛ policy محافظه‌کارانه برای shared DB/host boundary. پذیرش: یک winner، مالک فعال overwrite نشود، migration داده قدیمی را حفظ کند، retry/recovery قابل اجرا باشد.
- [x] H05-T03 ctypes Windows API prototype و handle width، خطای OpenProcess/GetExitCodeProcess، access-denied/unknown، Windows process start time، POSIX zombies و PID reuse را بررسی کن. پذیرش: tests native + simulated، عدم takeover عملیات فعال.
- [~] H05-T04 adapters/base.py::run_tool/_terminate_process_tree/_read_bounded: parent exit زودهنگام، grandchild، pipe flooding، timeout، cancel، Ctrl+C، spawn failure. Windows Job Objects یا روش معتبر با ownership اختصاصی و جلوگیری از kill پردازش نامرتبط؛ Linux process groups/session و lifecycle صحیح. اگر Job Object به‌کار رفت nesting و assignment race را تست کن. پذیرش: parent/children/grandchildren تست‌شده terminate شوند، pipe/thread/handle نماند و نتیجه timeout/cancel مشخص باشد.
- [~] H05-T05 test_runner.py, store tests, test_e2e.py, test_simulation.py و tests جدید چندپردازشی را اجرا کن؛ دو job مستقل هم‌زمان با max_workers=1 داخلی تعارض ندارد، اما parallel worker >1 را بدون نیاز نقشه راه اضافه نکن. پذیرش: 20+ تکرار race حساس یا نمونه کافی مستند، zero double publish و clean state.

## H06 — workspace crash recovery و atomic publish (P0)

پیش‌نیاز: H05 (قرارداد مالکیت)، H04 (سیاست مسیر). Gate: پاک‌سازی ایمن پس از hard kill و حفظ داده کاربر.

- [~] H06-T01 runner.py::_run_item و خروجی auxiliary/assets را بررسی کن؛ crash points قبل/بعد validation و publish اصلی و aux و commit SQLite. با SIGKILL روی Linux و termination اجباری guest Windows بازتولید کن. پذیرش: جدول حالت‌ها و test شاهد .omnifile-* orphan.
- [x] H06-T02 workspace metadata/marker با job/attempt، مالک معتبر، زمان، path واقعی و نسخه schema؛ safe startup recovery و TTL/lock؛ مسیرها فقط از records متعلق به OmniFile و root مجاز، نه scan/delete عمومی. symlink/junction و forged marker و stale/reused PID را رد کن. keep_temp را طبق قرارداد محترم بشمار. پذیرش: workspace فعال/غیرمرتبط و sentinel محفوظ؛ orphan قابل بازیابی یا پاک‌سازی ایمن.
- [x] H06-T03 atomic publish و rename policy در race، existing output، same-as-input، cross-volume، disk full، locked file، permission و auxiliary partial commit را بررسی و اصلاح کن. اگر atomicity چند فایل مطلق ممکن نیست transactional staging/rollback و قرارداد روشن. پذیرش: داده اصلی و خروجی سالم قبلی محفوظ؛ نتیجه ناقص به‌عنوان success ثبت نشود.
- [~] H06-T04 migration/recovery SQLite برای crash وسط manifest/report، integrity check روی DB آزمایشی، config/tool version mismatch، input/output SHA، retry و cancel. پذیرش: resume idempotent، manifest/report سازگار، کد خطا طبق catalog، عدم حذف فایل نامرتبط.

## H07 — سازگاری Windows/Linux و harness واقعی تست‌ها (P0)

پیش‌نیاز: H02، H05/H06 برای بخش lifecycle؛ H03 برای پذیرش native. Gate: parity قرارداد CLI/filesystem/process روی هر OS یا gap شفاف.

- [x] H07-T01 config.py::default_paths/load_settings/env_overrides و adapters/base.py::resolve_executable: APPDATA/LOCALAPPDATA، XDG، TEMP/TMP، USERPROFILE/HOME، PATH/PATHEXT، .exe/.com و path override. تست user عادی و env isolated. پذیرش: مسیرها و tools واقعی طبق doctor، no writes به profile واقعی تست‌نشده.
- [~] H07-T02 runner.py::_translate_fs_error/_resolve_output, archive.py::safe_member_path, textdata.py و CLI: drive letters، UNC (share آزمایشی مجاز)، relative/absolute، spaces، Persian/Arabic/Chinese/emoji، combining chars، long path، case collision، reserved names/ADS/trailing dot/space، symlink/junction، read-only/lock، CRLF/LF، console encoding. پذیرش: تست native هر مورد و mapping error دقیق؛ UNC unavailable را مشخص کن.
- [x] H07-T03 tests/test_optional_adapters.py را از global Windows skip خارج کن با fixture cross-platform حقیقی (مثلاً helper Python + launcher بومی Windows معتبر، یا fake executable کوچک با build قابل تکرار؛ shell=False و quoting واقعی حفظ شود). fixtureهای POSIX-only سایر فایل‌ها را inventory و به lane مناسب منتقل کن. پذیرش: همه تست‌های قرارداد adapter روی Windows اجرا شوند؛ real tool tests مستقل بمانند.
- [~] H07-T04 تست مستندات CLI با PowerShell 5.1/7، CMD، Bash/Zsh در صورت ارتباط؛ python -m omnifile و console script، stdout/stderr UTF-8/JSON، exit code 0/2/3/4/5/6/7/8 در سناریوهای catalog، help، invalid args و --config/env precedence. پذیرش: subprocess native واقعی و JSON قابل parse بدون traceback یا secret.
- [!] H07-T05 ماتریس Linux container/VM توزیع‌های هدف و Windows 10/11 را تکمیل کن؛ Windows Server را جدا ثبت کن. اجرای نصب بدون administrator/root و مسیر دارای فاصله/فارسی. پذیرش: هر سلول supported دارای evidence و نسخه ابزار؛ مسیر ناممکن BLOCKED نه پاس.

## H08 — نصب و تست واقعی تمام ابزارهای اختیاری و رفع skipها (P1؛ P0 برای ادعای supported)

پیش‌نیاز: H01/H02؛ H04 برای 7z و H07 برای fixtureها. Gate: تمام skipهای مرتبط تعیین تکلیف و ابزارهای مورد ادعا روی OS هدف واقعاً اجرا شده‌اند.

- [x] H08-T01 از config.py::ToolsSettings و adapter probes inventory بساز: LibreOffice/soffice، Pandoc، Calibre/ebook-convert، OCRmyPDF، Tesseract، FFmpeg/ffprobe، 7z، ImageMagick/magick، optional pillow-heif؛ Ghostscript/Poppler فقط اگر backend یا verifier نیاز دارد. نسخه، منبع رسمی/hash در صورت وجود، license و قابلیت نصب بدون تغییر سرویس‌های دیگر را ثبت کن. پذیرش: lock/provision manifest هر OS.
- [~] H08-T02 Linux real tool lane ایزوله: ابزارهای لازم را با package manager مجاز، binary رسمی یا env مستقل نصب کن. doctor --json با probe cache تازه، pytest -ra tests/test_real_tools.py و تست‌های media/optional؛ -m requires_tool را تنها معیار قرار نده چون همه real tests الزاماً marker ندارند. پذیرش: تمامی test nodeهای real tool جمع‌آوری و اجرا/skip علت‌دار.
- [~] H08-T03 Windows واقعی: مسیرهایی مثل Program Files و configured exe/com، headless LibreOffice با profile جدا، Pandoc، Calibre، FFmpeg/ffprobe، 7z، ImageMagick، HEIC/AVIF delegates، OCR backend native در صورت پشتیبانی. از WSL به‌عنوان Windows-native نام نبر؛ اگر ابزار فقط در WSL است lane جدا. پذیرش: version/probe و actual conversions و output validation.
- [~] H08-T04 همه adapters: missing executable، wrong version، invalid binary، timeout، nonzero exit، malformed stdout، PATH override، Unicode/leading dash/space، optional dependencies absence، cleanup. پذیرش: tool-specific errors و عدم شکست سایر routeها.
- [~] H08-T05 HEIC و AVIF با و بدون pillow-heif/delegate؛ priority Pillow و ImageMagick؛ 7z پس از gate امنیت؛ policy allow_unverified_direct و absence fallback. پذیرش: واقعی بودن support به installed feature و evidence وابسته باشد، نه صرف نام کتابخانه.

## H09 — Docling، PDF، OCR و فارسی (P1؛ مسیرهای ادعاشده P0)

پیش‌نیاز: H08 برای ابزارها و H01. Gate: native/standard/OCR مستقل و کیفیت قابل سنجش.

- [x] H09-T01 adapters/content.py, pdfinfo.py, adapters/ocr.py و config را بررسی کن؛ Docling slim پین 2.159.2 حفظ شود. native PDF فقط text layer؛ standard و OCR با dependencies/model جدا. برای مدل CPU-first و optional group قابل تکرار تعریف کن؛ model ID/revision، hash، license، cache، opt-in download و offline behavior ثبت کن. پذیرش: نصب پایه بدون Torch/model لازم برای مسیر native؛ نصب lane OCR مستقل.
- [x] H09-T02 tests/test_real_tools.py::_ocr_ready را با OMNIFILE_REAL_OCR=1 و torch، docling_ibm_models، rapidocr و tesseract واقعی برآورده کن؛ دو backend Tesseract CLI/RapidOCR در صورت پشتیبانی. زبان داده eng, fas, ara و ترکیب؛ engine-specific naming مثل en/eng را مطابق قرارداد بررسی کن. پذیرش: مدل واقعاً load و inference انجام شود؛ unavailable model خطای واضح و شبکه پیش‌فرض بسته.
- [x] H09-T03 corpus فارسی/انگلیسی/عربی: PDF متنی/اسکن/mixed/rotated، چندستونه، جدول، اعداد، نیم‌فاصله، bidi، multi-page و کیفیت پایین با مجوز؛ ground truth UTF-8 و معیار CER/WER، reading order، table cell fidelity، page count و text layer alignment. آستانه‌ها را قبل از run برای سطح کیفیت تعیین و گزارش raw/normalized را جدا کن. پذیرش: سنجه واقعی هر دسته، عدم ادعای OCR کامل برای دست‌خط/نمونه تست‌نشده.
- [x] H09-T04 خروجی searchable PDF با OCRmyPDF روی فایل مستقل، ورودی دست‌نخورده، متن/صفحه و تصاویر معتبر؛ force_ocr, deskew, rotate_pages, clean, output_type و options validation. PDF encrypted بدون bypass → PROTECTED_FILE. پذیرش: real parser و text extraction، کیفیت و loss warnings.
- [x] H09-T05 Docling content extraction برای DOCX/XLSX/PPTX/HTML/MD/TXT/CSV/VTT و سایر مسیرهای ثبت‌شده؛ MD/HTML/TXT/JSON/DocTags/DocLang، assets dedup + relative links، metadata و جداول. پذیرش: fixture مستقل و حفظ محتوای لازم؛ Docling video/ASR experiment به‌عنوان محصول پشتیبانی‌شده معرفی نشود مگر نقشه راه آن را الزام کند.

## H10 — Registry، detection، route planner و شواهد واقعی capability (P0)

پیش‌نیاز: H01؛ H08/H09 برای acceptance نهایی. Gate: تمام routeهای supported evidence واقعی و قرارداد planner صحیح دارند.

- [~] H10-T01 از formats.py, models.py, detection.py, registry.py, planner.py و تمام adapters فهرست machine-readable بساز: format ID/aliases، source/target، operation_kind، capability_id، engine/version، options، lossiness، metadata، validation level، test_id، status و OS. capabilities --json خروجی زنده را با ACCEPTANCE_MATRIX.md تطبیق بده. پذیرش: تمام routes مستقیم و خانواده multi-step بدون گم‌شدن گزینه‌ها.
- [~] H10-T02 registry.py::_finalize/probe_all را برای stale cache، configured path تغییرکرده، version، conflicting adapters، verified flag و last_verified_at بررسی کن. زمان probe را از زمان test واقعی تفکیک کن؛ support declared/test evidence/current availability را با حفظ قرارداد عمومی یا versioned schema جدا کن. پذیرش: probe مثبت و test_id صرفاً ادعای تست اجراشده نسازد؛ evidence قابل ردیابی به commit/OS/version.
- [~] H10-T03 plan_route: direct vs multi-step، max_hops، cycles، rank، optional/unverified، lossiness aggregate، metadata warnings، --allow-lossy explicit، unsupported routes و estimates. differential/property tests با گراف کوچک مرجع. پذیرش: هیچ lossy/unknown بدون opt-in و هیچ route unavailable بدون policy اجرا نشود؛ SRT→VTT→MD واقعی.
- [~] H10-T04 content-first detection: magic/extension mismatch، malformed/empty/truncated، polyglot/ambiguous headers، text/BOM/Unicode، archives/OOXML/container formats، PDF protected. bounded read و محدودیت resource. پذیرش: نتایج deterministic، خطای درست، fuzz بدون crash/hang.
- [x] H10-T05 test generator route-driven بساز تا هر capability_id ادعاشده به fixture و test execution واقعی متصل شود؛ missing test node، xfail، skip و validation weak گزارش شوند. پذیرش: صفر supported route بدون evidence معتبر در OS هدف؛ status optional/unavailable با دلیل.

## H11 — ماتریس کامل تبدیل، اعتبارسنجی مستقل و کیفیت (P1)

پیش‌نیاز: H08/H09/H10. Gate: تمام routes پشتیبانی‌شده با فایل واقعی، داده مرجع و verifier متناسب.

- [~] H11-T01 تولید corpus از omnifile/tests/helpers.py و python -m tests.generate_corpus ../artifacts/corpus؛ corpus version/seed/hash. برای هر route معتبر، empty/corrupt/truncated، misextension، small/large bounded، metadata، Unicode، protected در صورت کاربرد، output exists/locked، timeout/cancel/batch/resume، economy/balanced/quality و lossless/lossy را پوشش بده؛ ترکیب‌های مستقل با pairwise و امنیت/route اصلی exhaustive. پذیرش: matrix هر pair با نتیجه و موارد N/A علت‌دار.
- [~] H11-T02 تصویر adapters/image.py/imagemagick: PNG/JPG/WEBP/BMP/TIFF/GIF/AVIF و HEIC مشروط؛ CMYK/LA/16-bit، alpha، orientation، ICC/EXIF، animation/multi-frame، quality profiles. independent reopen/pixel equality برای lossless، PSNR/SSIM برای lossy، ابعاد/metadata/loss warning. پذیرش: مسیرهای supported واقعاً valid؛ real-photo visual review جداگانه task owner P07-T04-S02، ماشین به‌عنوان انسان امضا نکند.
- [~] H11-T03 audio/video adapters/media.py: WAV/MP3/FLAC/AAC/M4A/OGG/OPUS و MP4/MKV/MOV/AVI/WEBM، extraction audio/frame JPG/PNG، maps/subtitles/stream_copy، bitrate/rate/channels/fps/scale/crf، timeout. ffprobe + decode نمونه یا کامل bounded؛ duration، codec، streams، frame count، tolerances و loss warning. پذیرش: همه routeهای supported از registry، نه فقط extension و size.
- [~] H11-T04 Office/Pandoc/Calibre: DOCX/XLSX/PPTX/ODF/PDF و markup/ebook فقط مسیرهای واقعی؛ text/table/formulas/slides/page/font/metadata طبق promise؛ macros/external links/DRM بدون اجرای خطرناک یا bypass. پذیرش: real tools و verifier مستقل برای output؛ تفاوت conversion و extraction روشن.
- [~] H11-T05 subtitles SRT/VTT/ASS/SSA: cue times، text/styles، encoding؛ textdata CSV/TSV/JSON/TXT: quoting، newline، delimiter، nested/invalid records، BOM، Persian. archive ZIP/TAR variants/7z با member/hash roundtrip و policy H04. پذیرش: semantic equality یا loss مستند، فایل اصلی ثابت.
- [~] H11-T06 verify.py::verify_file و validators adapters: PDF parser/page count، media ffprobe در صورت ابزار، archive integrity، OOXML/ODF/EPUB structure، JSON/schema و subtitle parse؛ fallback magic را صریحاً MAGIC اعلام کن، نه REOPEN. محدودیت خواندن و decompression را رعایت کن. پذیرش: فایل ناقص با magic درست fail یا سطح محدود گزارش شود؛ verify CLI/API با قرارداد کد خطا.

## H12 — تست API/CLI و سناریوهای کامل کاربر (P1)

پیش‌نیاز: H05..H11. Gate: همه public operations و codeهای خطا شواهد functional و E2E دارند.

- [~] H12-T01 CLI تمامی commands/options از cli.py::build_parser؛ doctor/formats/capabilities/inspect/convert/batch/jobs/report/verify، human/json، invalid flags، options typed، config precedence، input/output relative، explicit allow-lossy، profile و pdf-profile. پذیرش: real subprocess exit codes، stdout/stderr/schema.
- [~] H12-T02 API contracts از models و JobManager: validation، return types، context manager، batch summary، manifest، stage/adapter runs، errors/warnings و serialization. unit/integration/component/contract؛ test public imports و backwards compatibility. پذیرش: CLI و API برای request هم‌ارز نتیجه سازگار.
- [~] H12-T03 E2E: workflow inspect→capabilities→convert→verify→report؛ nested batch mixed success→cancel→resume→report؛ config/tool version change و input/output hash mismatch؛ overwrite/error/rename؛ retry non-retryable vs retryable. پذیرش: روی نصب واقعی wheel و repo dev، هر OS جدا؛ هیچ fake برای acceptance real route.
- [~] H12-T03 E2E: workflow inspect→capabilities→convert→verify→report؛ nested batch mixed success→cancel→resume→report؛ config/tool version change و input/output hash mismatch؛ overwrite/error/rename؛ retry non-retryable vs retryable. پذیرش: روی نصب واقعی wheel و repo dev، هر OS جدا؛ هیچ fake برای acceptance real route.
- [~] H12-T04 همه خطاهای docs/ERROR_CATALOG.md و exit code 0/2/3/4/5/6/7/8 را از public entrypoint و API cross-check کن. positive/negative/boundary/equivalence/decision table/state transition. پذیرش: همه errors دارای node ID و contract، traceback فقط حالت debug مجاز و secret redacted.

## H13 — ممیزی امنیت جامع و supply chain (P0)

پیش‌نیاز: H04/H05/H06، H08 برای ابزار. Gate: صفر ریسک critical/high حل‌نشده برای release و همه ریسک‌های باقیمانده صریح.

- [~] H13-T01 THREAT_MODEL.md را با trust boundaryهای CLI/API، config، filesystem، SQLite، probe/cache، adapter/tool، model/download، logging و package به‌روز کن؛ local-first/no network default را با منع egress محیط تست بررسی کن؛ ورودی حساس به remote ارسال نشود. پذیرش: هر threat با mitigation و test ID.
- [~] H13-T02 بررسی subprocess shell=False و argv/leading dash، binary path hijacking، cwd/env، PATH/PATHEXT، untrusted filenames، XML DTD/XXE، HTML links، unsafe deserialization در صورت وجود، archive/decompression، symlink/TOCTOU، arbitrary read/write/delete، macro/DRM. از داده بی‌خطر و sentinel، sandbox محدود استفاده کن. پذیرش: no out-of-root side effects، expected error، no executable content invoked inadvertently.
- [~] H13-T03 ابزارهای audit متناسب: Ruff security، Bandit یا Semgrep، pip-audit و OSV-Scanner، Gitleaks/secret scan، SBOM CycloneDX/SPDX؛ Trivy فقط برای image/container واقعی. false positive مستند، suppression با دلیل و scope؛ وابستگی‌های optional/native/model و مجوزها را نیز inventory کن. پذیرش: گزارش تازه با severity و fix plan، zero critical/high unresolved.
- [~] H13-T04 اصلاح مشکلات قابل‌رفع، dependency pin/lock Gate با حداقل تغییر، upstream provenance و hash؛ THIRD_PARTY_NOTICES.md, docs/oss/{SBOM,PROVENANCE}.md, artifacts/sbom/packages.json. پذیرش: audit retest و reproducible install هر OS، no leaked secrets. Pillow mapping H04 حفظ شود.

## H14 — Advanced QA: property، fuzz، mutation و coverage (P1؛ P0 برای مسیر حیاتی)

پیش‌نیاز: H04..H13. Gate: coverage هدف و کیفیت assertions، بدون حذف مصنوعی شاخه‌ها.

- [x] H14-T01 Hypothesis موجود test_properties.py را توسعه بده: detection arbitrary bytes، path normalization، archive policy، typed options، planner graph و Job state machine. seeds و failing examples ذخیره و regression بساز. پذیرش: invariants و no unexpected exception/hang در بودجه تعیین‌شده.
- [x] H14-T02 coverage-guided fuzz با Atheris در صورت سازگاری Python 3.12/Linux یا ابزار معتبر جایگزین؛ harness parserهای کوچک، seed corpus، resource/time limit، crash minimization، regression. در صورت ناسازگاری ثبت کن و راه جایگزین واقعی را امتحان کن؛ fuzz property-only را coverage-guided نام نبر. پذیرش: executions/duration/crashes/coverage و تمام crashها triage.
- [x] H14-T03 mutation testing هدفمند روی path policy، detection، option parsers، loss guard، error mapping، claim/recovery و verify؛ Mutmut/Cosmic Ray یا روش معتبر با isolated subprocess. score پایه و بهبود، surviving/equivalent mutants تحلیل شوند. پذیرش: هدف پیشنهادی 80% non-equivalent برای محدوده حیاتی با دلیل در صورت عدم تحقق؛ تست جدید برای mutant مهم.
- [~] H14-T04 coverage line>=95% و branch>=90% محصول به‌عنوان هدف Gate؛ coverage شاخه‌های حیاتی امنیت/خطا نزدیک 100% عملی؛ audit pragma: no cover Windows در base/store و exclusions. Linux و Windows coverage جدا، combined از raw data با source mapping صحیح؛ Wine جدا. پذیرش: گزارش missing branches و دلیل؛ تغییر exclude یا mock برای عددسازی ممنوع. هر هدف محقق‌نشده محدودیت release محسوب شود و ثبت گردد.
- [x] H14-T05 differential/metamorphic/round-trip/golden/stateful/pairwise/random order tests؛ fixtures deterministic و assertions مستقل؛ snapshot فقط برای schema پایدار، نه timestamp. پذیرش: coverage map همه categoryها و N/A مستدل برای موارد غیرمرتبط.

## H15 — Reliability، fault injection، stress و soak (P1؛ P0 برای حفظ داده)

پیش‌نیاز: H05/H06/H12. Gate: هیچ داده اصلی از بین نرود، هیچ output invalid به‌عنوان success، هیچ job double claim.

- [~] H15-T01 fault injection در stageها: SIGTERM/SIGKILL و Windows forced termination، Ctrl+C، cancel، tool child exit/hang، DB lock/corrupt state آزمایشی، manifest/report failure، input change/delete، output locked، permission، disk quota full. پذیرش: status/exit/error درست، recover/resume، no leaked resource.
- [x] H15-T02 تست resource exhaustion محدود با tmp filesystem/quota/cgroup/VM، حافظه و descriptor/file handle/thread/process leaks، long-running child/grandchild، bounded stdout/stderr. سرور اصلی را پر نکن. پذیرش: budget/timeout رعایت و سرویس‌های میزبان تحت تاثیر نامعقول نباشند.
- [x] H15-T03 load/stress/spike/soak روی corpus محدود؛ چند batch مستقل، تکرار sequential، same-output collision، race/deadlock و retry backoff. max_workers>1 را اگر unsupported است صریح رد یا مستند کن؛ concurrency process-level را تست کن. پذیرش: معیارهای قبل/بعد، stable state، no leak trend قابل توجه؛ گزارش مدت واقعی تست.
- [~] H15-T04 recovery drill از نصب wheel در محیط پاک هر OS، crash در چند checkpoint و resume بعد reboot فقط guest، no reboot میزبان؛ verify hashes و manifest. پذیرش: همه سناریوهای ضروری end-to-end و تکرارپذیر.

## H16 — Performance و کاهش overhead (P1)

پیش‌نیاز: H01 baseline و H11/H15. Gate: هیچ regression اثبات‌شده غیرموجه و کیفیت/امنیت ثابت.

- [x] H16-T01 از artifacts/bench/run_benchmark.py و compare_benchmark.py و docs/reports/{BENCHMARK,REGRESSION_GUARD}.md استفاده کن؛ baseline قبلی را حفظ، dataset/tool version/commit/CPU/load ثابت. cold/warm، چند تکرار interleaved A/B، median/P95 در نمونه کافی، RSS/CPU/I/O. پذیرش: raw results و dispersion، noisy cases جدا نه پنهان.
- [x] H16-T02 pdf_text_to_md Docling import، mp4_to_mkv و موارد flagged را profile کن: import time، subprocess startup، probe cache، repeated hashes/reads، memory streaming و temp I/O. پذیرش: root cause یا uncertainty مستند با evidence؛ اصلاح فقط در صورت benefit.
- [x] H16-T03 memory leak/profile با psutil/tracemalloc/cProfile/pyperf و ابزار مناسب OS؛ Memray/strace فقط سازگار. throughput/latency batch، file descriptors/handles، resources. پذیرش: benchmark پس از fix و full regression quality/security؛ آستانه 10% موجود را بدون توجیه تغییر نده.

## H17 — بسته‌بندی، نصب، توزیع و سازگاری نسخه‌ها (P0)

پیش‌نیاز: H03/H07/H11..H16 برای gate نهایی. Gate: wheel/sdist قابل نصب و CLI واقعی خارج از source در Linux/Windows.

- [x] H17-T01 cd omnifile; uv lock --check; uv build؛ wheel و sdist را با metadata/contents/hash و twine check یا معادل بررسی کن؛ upstream wheel را اشتباهاً جای محصول نساز. پذیرش: omnifile_engine-0.1.0-...whl یا نسخه واقعی و sdist معتبر، dependency metadata سازگار.
- [x] H17-T02 venv جدید خارج repo با Python 3.12 هر OS؛ wheel و sdist را جدا نصب، cwd غیر repo، module location و console script بررسی، doctor, inspect, convert, batch, jobs/resume, verify و report واقعی. پذیرش: no accidental source imports، no administrator، isolated config/artifacts و logs.
- [x] H17-T03 نصب/upgrade/uninstall/reinstall، dependency conflict، optional tool absent/present، path فارسی و space، offline install از wheelhouse معتبر در صورت پشتیبانی؛ Python 3.11/3.13 باید طبق metadata رد یا در فاز مستقل با lock/gate رسمی افزوده شوند. پذیرش: رفتار قابل پیش‌بینی، عدم حذف state کاربر و README دقیق.
- [-] H17-T04 native executable/installer فقط اگر در scope محصول است؛ build روی OS هدف و اجرای واقعی. license و SBOM همراه؛ هیچ ادعای cross-compile معادل اجرا نیست. پذیرش: artifact واقعی یا N/A مستند (محصول فعلاً wheel/sdist است).

## H18 — زیرساخت تست دائمی و CI مستقل از Billing (P0)

پیش‌نیاز: H02/H03 و تکمیل lanes. Gate: یک فرمان Linux همه laneهای مجاز را orchestration کند؛ CI بومی یا جایگزین معتبر مستند.

- [~] H18-T01 .github/workflows/omnifile-ci.yml را حفظ و اصلاح کن: base Linux/Windows Python 3.12، real tools لینوکس و Windows در صورت پشتیبانی، optional OCR/model lane، security/build، artifact always، timeouts، fail-fast false، permissions حداقلی. workflow lint و dry-run؛ اجرای واقعی اگر Billing حل شده و مجاز است. پذیرش: logs واقعی، نه check صفر step. GitHub Server Windows جدا از desktop.
- [x] H18-T02 تکمیل local orchestrator (Python/nox/tox یا اسکریپت موجود، ابزار تکراری نصب نکن): lanes linux-base, linux-tools, linux-ocr, windows-native, wine, simulated-windows, security, fuzz, mutation, benchmark, packaging؛ گزینه --all, --resume, --lane, --dry-run یا معادل. مسیرهای پیشنهادی security-audit/run-benchmarks/build-and-verify/release-check در ساختار scripts. پذیرش: Linux یک فرمان را اجرا و هر lane نتیجه مستقل و exit code درست می‌دهد؛ failed/blocked به success جمع نشود.
- [x] H18-T03 اگر runner self-hosted مجاز است VM اختصاصی با credentials کم‌اختیار و کنترل workflowهای trusted؛ کد private فقط در محیط مجاز. در صورت نبود GitHub Actions، اجرای local/remote از همان commit و reports معتبر؛ Billing failure با run IDs ثبت؛ visibility تغییر نکند. پذیرش: evidence equivalent برای تست، وضعیت GitHub CI همچنان مستقل و صحیح.
- [~] H18-T04 گزارش جمعی، JUnit XML/JSON/XML coverage، platform/OS build/Python/tool versions، date/commit/command/exit/skip reason؛ artifact manifest و hashes و redaction؛ docs اجرای دوباره. پذیرش: عامل جدید با repo و scripts بدون چت بتواند نتیجه را بازتولید کند.

## H19 — Final acceptance، همگام‌سازی مدارک و تحویل Git (P0)

پیش‌نیاز: تمام فازهای لازم؛ مانع مستقل را ثبت کن. Gate: release فقط براساس شواهد نهایی همان commit.

- [~] H19-T01 در candidate نهایی clean checkout، Linux و Win10/Win11 native lanes را دوباره اجرا کن؛ all real tools/model lanes، API/CLI/E2E، security/fuzz/mutation، benchmark و packaging. regression جدید بدون fix نماند؛ نتایج commitهای قدیمی را جایگزین candidate نکن. پذیرش: zero failing/error در suiteهای required، zero unjustified skip، تمام supported routes evidence.
- [~] H19-T02 MASTER_PLAN.md را فقط در taskهای اثبات‌شده به‌روز کن: crosswalk پایین، parent statuses درست. README product را از 177→عدد واقعی و Python 3.12 constraint هماهنگ کن، نه عدد ثابت 199؛ وضعیت OCR/tools/ASR experiments و supported/unavailable matrix را هماهنگ کن. پذیرش: docs generated یا validated از evidence.
- [~] H19-T03 docs/reports/{RELEASE_CHECKLIST,TEST_EXECUTION,E2E_REPORT,REAL_TOOLS,WINDOWS_COMPATIBILITY,ACCEPTANCE_MATRIX,OCR_QUALITY,IMAGE_QUALITY,BENCHMARK,REGRESSION_GUARD,PILLOW_ADVISORY}.md و docs/ERROR_CATALOG.md, threat model, changelog و SBOM را به‌روز کن. پذیرش: تناقض status/coverage/version برطرف و هر ادعا citation محلی دارد.
- [~] H19-T04 FINAL_PRODUCTION_READINESS_REPORT.md در ریشه و docs/reports/readiness/COMPATIBILITY_MATRIX.md، RELEASE_GATE.json و OPEN_TASK_CROSSWALK.md نهایی؛ تمام محدودیت‌ها، human review، CI Billing، advisory، Windows واقعی و skipها مستقل. پذیرش: Gate قابل بررسی توسط ابزار و انسان؛ وضعیت هر OS مستقل.
- [x] H19-T05 git diff --check، بررسی secret و generated artifacts، commitهای منطقی، status clean به‌جز فایل‌های قبلی کاربر، push branch مجاز و ثبت remote SHA. طبق سیاست مخزن PR/merge فقط در صورت مجوز و gate پاس؛ force-push ممنوع. Release/tag عمومی فقط با مجوز و readiness کامل. پذیرش: لینک branch/PR و SHA، نه ادعای push بدون verify.

## 2. Crosswalk نقشه راه قبلی — موارد باز مشاهده‌شده در MASTER_PLAN.md

| تسک قبلی | فاز جدید |
| --- | --- |
| P00-T02-S02 | H02/H03/H07: Windows PowerShell 5.1 |
| P01-T02-S02 | H03/H17: بررسی نصب Xberg و نیاز Rust روی Windows در محیط آزمایشی جدا؛ فقط اگر هنوز در دامنه ممیزی OSS لازم است، به dependency محصول تبدیل نشود |
| P02-T04-S01/S02 | H18: CI Windows/Linux و اجرای واقعی یا blocker |
| P06-T01-S01 | H08: soffice discovery واقعی Windows |
| P07-T04-S02 | H11: کیفیت تصویر و بازبینی انسانی واقعی؛ اگر انسان حاضر نیست باز بماند |
| P08-T05-S04، P13-T01-S03 | H05/H07/H15: terminate درخت پردازش و cancellation Windows |
| P13-T04-S02 | H04/H13: Pillow advisory و lock/audit |
| P15-T01-S01..S04 | H03/H07: Windows 10/11، PowerShell، مسیر، encoding |
| P15-T03-S01..S03 | H05/H06/H07: child cleanup، long path، lock/antivirus error |
| P16-T03-S01 | H14/H18/H19: regression کامل و CI |
| P16-T05-S04 | H19: release/tag فقط در صورت مجوز و gate |

این فهرست فقط موارد مشاهده‌شده است؛ H00-T02 باید همه موارد باز و تغییرات بعدی را از HEAD استخراج کند. بازبینی انسانی و تصمیم مالک قابل جعل/جایگزینی با خودعامل نیست.

## 3. معیار نهایی Release Gate (Definition of Done)

| Gate | شرط |
| --- | --- |
| G1 Architecture | OmniFile مستقل؛ Docling pinned و upstream بدون تغییر بی‌دلیل؛ lock قابل بازتولید |
| G2 Linux | نصب و اجرای candidate واقعی روی میزبان و پلتفرم‌های Linux ادعاشده؛ هر supported lane پاس |
| G3 Windows 10 | نصب/اجرای native guest یا PC واقعی، تمام تست‌های required با Python 3.12، PowerShell/CMD و ابزارهای ادعاشده |
| G4 Windows 11 | مستقل از G3، همان معیارها؛ Windows Server/Wine/mock به جای آن محسوب نشود |
| G5 Correctness | zero fail/error و skip غیرموجه؛ همه 13 regression، public contracts و capability routes دارای شواهد معتبر |
| G6 Safety | zero critical/high unresolved، 7z preflight/runtime/validation امن، no data loss، ownership و cleanup تأییدشده |
| G7 Quality | line>=95% و branch>=90% هدف، critical-path coverage عملی، fuzz/mutation واقعی، کیفیت فرمت و OCR مستند |
| G8 Reliability | fault/recovery/cancel/timeout، process tree و output atomic، benchmark guard معتبر |
| G9 Packaging | wheel/sdist نصب از clean environment، verify خارج repo، docs دقیق |
| G10 CI & evidence | local orchestrator و artifacts قابل بازتولید؛ CI واقعی یا جایگزین پذیرفته‌شده با گزارش جداگانه billing |
| G11 Governance | licenses/SBOM، manual review موردنیاز، Git/PR مجاز، هیچ unresolved release blocker پنهان نباشد |

برای هر gate مقدار PASS / FAIL / BLOCKED / N/A (با دلیل) و evidence ثبت کن. وضعیت هر سیستم‌عامل: PRODUCTION_READY فقط در صورت تمام gateهای ضروری پاس؛ READY_WITH_LIMITATIONS فقط برای محدوده محدود دقیق و بدون خطر غیرقابل قبول؛ NOT_READY برای نقص ضروری؛ BLOCKED برای مانع مستند؛ UNVERIFIED برای محیط native اجرا نشده. اگر Windows واقعی unavailable است، ادعای آماده بودن Windows ممنوع؛ اگر یک نسخه Windows پاس و دیگری blocked است مستقل گزارش کن. صفر باگ مطلق قابل تضمین نیست؛ readiness فقط برای scope و environment مشخص معنا دارد. عدم تحقق هدف coverage، advisory یا human review را به‌عنوان استثنا بدون مجوز مالک پاس نکن.

## 4. قالب گزارش نهایی و تحویل

گزارش باید شامل commit و URL، تعداد اشکالات تأییدشده/رفع‌شده/باز، تست‌های جدید و موجود، تعداد pass/fail/error/skip برحسب platform و lane، نتایج native Windows 10/11 جدا از Wine/mock/Server، Linux distro matrix، تمام routeها و validators، OCR و فارسی/CER/WER، security/SBOM/advisory، fuzz executions/crashes، mutation score، coverage line/branch، benchmark و uncertainty، packaging، CI/billing، manual review، موارد blocked و راه‌حل‌های آزموده، evidence index و وضعیت نهایی هر OS باشد.

## 5. منابع مخزن که هنگام تدوین بررسی شدند

MASTER_PLAN.md
omnifile/pyproject.toml, omnifile/README.md
runner.py, store.py, registry.py, verify.py
archive.py, base.py
test_optional_adapters.py, test_real_tools.py, CI
Audit, Windows report, Pillow report, Release checklist

محدودیت تدوین: بررسی مستقیم فایل‌های کلیدی و بخش‌های حساس انجام شد، نه clone کامل و اجرای تست روی سرور کاربر. فرضیه‌های کد باید بازتولید شوند. تمام نتایج baseline نقل گزارش مخزن هستند، نه اجرای جدید. ظرفیت میزبان، وضعیت فعلی advisory و CI و HEAD دقیق باید توسط عامل در H00/H01/H02/H04 تأیید شوند.

## 6. دستور شروع

اکنون از H00-T01 شروع کن. خود سند را به checklist زنده تبدیل کن. بدون توقف غیرضروری فازهای قابل اجرا را به ترتیب وابستگی اجرا کن. در صورت failure ریشه را پیدا کن، اصلاح کن، تست کن، evidence و checkpoint بنویس و ادامه بده. Provision Windows را در اولین فرصت امن دنبال کن و در کنار آن روی اصلاحات مستقل کار کن. صرفاً به اجرای 199 تست موجود، Wine، mock، success ظاهری CI یا ساخت فایل خروجی اکتفا نکن. در پایان فقط ادعاهای مستند به نتیجه واقعی را اعلام کن.

DO NOT JUST PLAN. EXECUTE THE PLAN. FIX, TEST, VERIFY, DOCUMENT, CHECK OFF, AND RESUME. NEVER CLAIM NATIVE WINDOWS SUCCESS WITHOUT NATIVE WINDOWS EVIDENCE.
