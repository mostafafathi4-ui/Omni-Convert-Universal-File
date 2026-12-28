# PHASE-00 — گزارش فاز

## 1. شناسه فاز

- فاز: PHASE-00 — تثبیت مخزن، شناخت محیط و خط مبنا
- تاریخ: 2026-12-23
- Branch: `main`
- Commit پایه: `3b9cef5e34f5eb047fd3cd35070214860361229f`

## 2. Taskها

| Task | وضعیت | توضیح |
|---|---|---|
| `P00-T01` بررسی مخزن و Git | `[x]` | Branch، Remote، Commit، تعداد Branch/Tag و وضعیت تمیز ثبت شد |
| `P00-T02` شناسایی سیستم | `[-]` | S01 و S03 کامل؛ S02 (PowerShell 5.1) در Linux ممکن نیست |
| `P00-T03` بررسی نسخه Core | `[x]` | نسخه `2.159.2` = آخرین Release بالادست؛ MIT؛ Windows classifier موجود |
| `P00-T04` خط مبنای تست | `[-]` | `compileall` موفق؛ اجرای pytest به‌دلیل نبود Dependency ممکن نشد |
| `P00-T05` ثبت تصمیم اولیه | `[x]` | Baseline و Risk Register ساخته شد |

## 3. فایل‌های ایجادشده

- `docs/research/BASELINE.md`
- `docs/research/ENVIRONMENT.md`
- `docs/research/RISK_REGISTER.md`
- `artifacts/phase-reports/PHASE-00.md` (همین فایل)
- `MASTER_PLAN.md` (به‌روزرسانی وضعیت Taskها)

## 4. Dependency

- Dependency جدیدی اضافه نشد. Lockfile تغییر نکرد.

## 5. تصمیم‌های فنی

1. Docling به‌عنوان Dependency با نسخه قفل‌شده `2.159.2` مصرف می‌شود؛ هسته بازنویسی نمی‌شود.
2. توسعه در لایه مستقل و Adapterها انجام می‌شود.
3. محیط فعلی Linux است؛ آزمون Windows به ماشین کاربر موکول شد.

## 6. دستورهای اجراشده

```bash
git rev-parse --abbrev-ref HEAD
git log -1 --format='%H|%ad|%s' --date=iso
git remote -v
git status --porcelain
uname -srm && cat /etc/os-release
nproc && free -g && df -h /workspace
python3 --version && pip3 --version
for t in ffmpeg ffprobe soffice pandoc ebook-convert ocrmypdf tesseract 7z; do command -v $t; done
python3 -m compileall -q docling
python3 -m pytest --collect-only -q
```

## 7. خلاصه تست

| تست | نتیجه |
|---|---|
| `compileall` روی `docling/` | Pass |
| `pytest --collect-only` | Fail — `ModuleNotFoundError: docling_core` (محیط، نه کد) |

هیچ تستی Skip نشد.

## 8. Build / Package

انجام نشد. نصب Dependency در PHASE-02.

## 9. Benchmark

انجام نشد. در این فاز بنچمارکی لازم نبود.

## 10. مشکلات و Root cause

| مشکل | Root cause | راه‌حل |
|---|---|---|
| pytest import error | Dependencyهای پروژه نصب نیستند | نصب محیط در PHASE-02 |
| PowerShell 5.1 موجود نیست | محیط Linux است | اجرا روی ماشین Windows کاربر |
| ابزارهای خارجی غایب‌اند | VM بدون این بسته‌ها ساخته شده | Adapter باید `unavailable` اعلام کند |

## 11. محدودیت‌ها و ریسک‌های باقی‌مانده

- R-01، R-02، R-03، R-04، R-05، R-06 در `docs/research/RISK_REGISTER.md` باز هستند.
- Clone محلی Shallow است؛ Tagها فقط در Remote هستند.

## 12. نقطه Resume بعدی

- فاز بعدی: PHASE-01 — ممیزی OSS، API و مجوزها
- کار باز PHASE-00: `P00-T02-S02` (Windows/PowerShell) و `P00-T04-S01` (اجرای واقعی تست‌ها) — هر دو به محیط Windows و نصب Dependency نیاز دارند.

## Later pass (2026-12-28): root core test baseline (`P00-T04-S01`)

Root dev environment was installed outside the repository
(`UV_PROJECT_ENVIRONMENT=/tmp/root-venv`) from the frozen lockfile.
The first sync with `--all-extras` failed because `resemblyzer` -> `webrtcvad`
needs `Python.h`; the sync without `--all-extras` succeeded.

Command (mirrors the core job of `.github/workflows/checks.yml`):

```bash
mapfile -t ML_IGNORE_ARGS < <(/tmp/root-venv/bin/python .github/scripts/pytest_marker_selection.py core-ignore-args)
/tmp/root-venv/bin/python -m pytest -p no:tach -n 4 --dist loadfile -q --no-header -o addopts="" "${ML_IGNORE_ARGS[@]}"
```

Result:
- 6295 tests collected (ML-marked files ignored by the project script).
- Run stopped by SIGINT at 99% after 15 minutes: **6173 passed, 11 failed,
  14 errors, 48 skipped, 5 xfailed**. About 44 collected tests did not run
  because of the stop.
- Root cause of the 11 failures and 14 errors: missing optional modules from
  `--all-extras` (`arelle-release` for XBRL, `easyocr`, `qwen-vl-utils`) and
  one xdist worker crash (`gw3`) under memory pressure (4 workers in 16 GB).
- After installing `arelle-release`, `easyocr` and `qwen-vl-utils` into
  `/tmp/root-venv`, the failed/error test files were rerun: **63 passed,
  0 failed** (`tests/test_backend_xbrl*.py`, the easyocr CLI test and
  `tests/test_extraction.py::test_extraction_with_string_template`).
- No root repository file was changed. This is a partial Linux run, not the
  full CI run. Windows and GitHub Actions runs are still open.
