# Regression Guard and Optimization Report (PHASE-14)

## Current status (2026-12-31)

Guard status is unchanged from the 2026-12-29 re-check: `compare_benchmark.py`
against `baseline.json` flags two sub-second FFmpeg startup cases and the known
first-call Docling import on this noisy shared VM; no conversion source changed
in the 2026-12-31 pass, and the regression threshold/known-regression file is
unchanged. Earlier passes below are kept as history.

- Date: 2026-12-26 (second pass)
- Environment: Linux container (gvisor), Python 3.12.3, CPU only, one worker.
- Baseline: `artifacts/bench/baseline.json` (first pass).
- After: `artifacts/bench/after.json`.
- Compare tool: `artifacts/bench/compare_benchmark.py` (exit 0 = no
  unexplained regression, exit 1 = regression above threshold).
- Known, explained regressions: `artifacts/bench/known_regressions.json`.
- Profiler output: `artifacts/bench/profile.txt` (script
  `artifacts/bench/profile_hotspots.py`).

## Threshold

- Time: a case fails when the new time is more than 10% above the baseline.
- Peak RSS: a case fails when the new peak is more than 10% above the baseline.
- A failure needs a written decision in `known_regressions.json`; the guard
  then lists it as `explained` and does not fail. The row stays visible.

## Profiler findings (before optimization)

- `pdf_text_to_md`: 3.46 s of 3.75 s was inside `DoclingAdapter._get_converter`.
  Almost all of it was importing Docling (`docling.document_converter`,
  `docling_core`, OCR factory modules). This import also ran in every
  `CapabilityRegistry.probe_all()`, which `doctor`, `formats list`,
  `capabilities`, `inspect` and every `JobManager` call pay.
- `png_to_bmp`: 0.094 s of 0.138 s was in `plan_route` ->
  `CapabilityRegistry.all_capabilities()`: 424 deep copies of capability
  models for each plan call; 0.052 s was registry finalization.

## Changes and measured effect

1. Lazy Docling probe: `probe()` uses `importlib.util.find_spec` and the
   package version instead of importing `DocumentConverter`. The real import is
   delayed to the first conversion.
   - `probe_all()` measured 0.258 s (all 11 adapters probed).
   - Direct import measurement: `import docling.document_converter` 3.215 s vs
     `find_spec` 0.000 s in the same environment.
2. Shallow public capability copies in the registry (fresh lists, no recursive
   deep copy). `_finalize()` output is unchanged and quality tests still pass.
   - `png_to_bmp` profile total: 0.138 s -> 0.091 s.
   - `plan_route` part: 0.094 s -> 0.059 s.
3. Adapter release on `JobManager.close()` clears cached Docling converters;
   the cache is still reused for all jobs of one manager.

## Compare table (baseline -> after)

| Case | Baseline s | New s | Time % | RAM % | Result |
| --- | --- | --- | --- | --- | --- |
| batch_png_to_bmp_8 | 0.217 | 0.12 | -44.70 | -0.13 | no regression |
| docx_to_md | 0.092 | 0.085 | -7.61 | -0.84 | no regression |
| html_to_md | 0.052 | 0.031 | -40.38 | -0.36 | no regression |
| mp4_to_mkv | 0.189 | 0.177 | -6.35 | -0.13 | no regression |
| pdf_text_to_md | 0.249 | 3.056 | +1127.31 | -0.61 | explained |
| png_to_webp | 0.036 | 0.025 | -30.56 | -0.36 | no regression |
| pptx_to_md | 0.097 | 0.056 | -42.27 | -0.36 | no regression |
| wav_to_mp3 | 0.097 | 0.076 | -21.65 | -0.13 | no regression |
| xlsx_to_md | 0.065 | 0.043 | -33.85 | -0.36 | no regression |

Process peak RSS delta: -0.13%.

## Decision for the one regression

`pdf_text_to_md` first-call time rises from 0.249 s to about 3.1 s. Cause: the
one-time Docling import (about 3.2 s) moved from registry probe into the first
document conversion. Before this change, the probe paid that import before the
benchmark timer started. Non-conversion commands now start about 3 s faster,
and total probe + first conversion time is unchanged. The baseline finished
twice without a regression on the other cases; a separate run showed
`pptx_to_md` +23.7% once (0.097 -> 0.120 s), which did not repeat (0.058 s and
0.056 s in the next two runs) and is treated as noise on a 0.1 s case.

## Quality comparison

- Unit tests pass after the optimization (163 passed), including pixel equality
  for lossless image routes, PSNR/SSIM thresholds for lossy routes, content
  ground-truth checks for PDF/DOCX/XLSX/PPTX/HTML/MD, and FFmpeg stream checks.
- No text, page, frame or stream was removed by the two changes; the changes
  only affect how registry copies are made and when Docling is imported.

## Memory / crash check

- Whole-process peak RSS in the benchmark run: about 313 MB (baseline 312.5
  MB; delta -0.13%), on a CPU-only container. The 8 GB Windows target was not
  available; the peak is well below 8 GB and jobs run sequentially
  (`max_workers=1`). Input file size, page count, archive expansion and tool
  output limits guard against oversized inputs.

## Re-check (2026-12-28)

- `artifacts/bench/after-2026-12-28.json` vs `baseline.json`: 0 unexplained
  regressions; process peak RSS +2.0%. `pdf_text_to_md` was 3.568 s vs 0.249 s
  (same known one-time Docling import decision above).
- A first run during package installation showed 7 false time regressions
  (fast cases 0.04-0.25 s became 0.09-0.25 s); a rerun on the idle machine was
  faster than baseline for 8 of 9 cases. The guard is sensitive to container CPU
  load on sub-second cases.
