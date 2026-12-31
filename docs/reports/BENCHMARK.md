# Benchmark Baseline (PHASE-14)

## Current status (2026-12-31)

The latest guarded run is `artifacts/bench/after-2026-12-29b.json` compared with
`baseline.json`; two sub-second FFmpeg startup cases (`wav_to_mp3`,
`mp4_to_mkv`) exceeded the 10% time threshold on the shared VM while direct
FFmpeg startup itself took 0.45 s, and `pdf_text_to_md` keeps the known one-time
Docling import (4.75 s of 5.04 s total). No source change in this pass targets
speed; no speedup is claimed. The 2026-12-26 baseline text below is kept as
history.

- Date: 2026-12-26
- Environment: Linux container (gvisor), Python 3.12.3, CPU only, single worker.
- Script: `artifacts/bench/run_benchmark.py` (sequential, one conversion per
  case, wall time with `time.perf_counter`, peak RSS from `getrusage`).
- Raw data: `artifacts/bench/baseline.json`.
- Inputs: synthetic corpus from `tests/generate_corpus.py` (small files), plus
  a 1-second 160x120 H.264/AAC test clip made with FFmpeg.

| Case | Status | Time (s) | Output bytes | Engine |
| --- | --- | --- | --- | --- |
| pdf_text_to_md (2 pages, text) | succeeded | 0.249 | 204 | Docling 2.159.2 (native) |
| docx_to_md | succeeded | 0.092 | 132 | Docling |
| xlsx_to_md | succeeded | 0.065 | 161 | Docling |
| pptx_to_md | succeeded | 0.097 | 113 | Docling |
| html_to_md | succeeded | 0.052 | 156 | Docling |
| png_to_webp (quality 80) | succeeded | 0.036 | 82 | Pillow 13.0.0 |
| wav_to_mp3 (0.4 s tone) | succeeded | 0.097 | 11,328 | FFmpeg 7.0.2 |
| mp4_to_mkv (1 s clip) | succeeded | 0.189 | 20,905 | FFmpeg 7.0.2 |
| batch_png_to_bmp_8 (8 files) | succeeded | 0.217 (8/8) | - | Pillow |

## Notes

- Peak RSS of the whole Python process reached about 312 MB because importing
  Docling loads its Python stack. Image-only runs in a fresh process without
  Docling loading are expected to be lower; that was not measured separately.
- These are small synthetic files. They show startup overhead, not throughput
  on large documents, scans or long videos.
- Not measured: scanned PDF / OCR, standard (model) PDF pipeline, multi-page
  large PDFs, subtitle/archive/text-data timings, CPU time, temp disk usage,
  concurrency above 1.

## Second pass (2026-12-26)

- `economy` / `balanced` / `quality` profiles now map to real encoder defaults
  (image quality, audio bitrate, video CRF and preset).
- Profiler run found the Docling import in probe and deep capability copies in
  the planner. Lazy Docling probe and shallow capability copies were added.
- "After" run: `artifacts/bench/after.json`. Batch PNG->BMP 0.217 -> 0.12 s;
  image and media cases 15-45% faster; first PDF conversion 3.06 s (one-time
  Docling import moved from probe; explained decision). Peak RSS 312.5 ->
  312.1 MB (-0.13%).
- Regression guard: `artifacts/bench/compare_benchmark.py` with 10% time/RAM
  threshold and recorded decisions in `artifacts/bench/known_regressions.json`.
  Details: `docs/reports/REGRESSION_GUARD.md`.
- `max_workers=1`, CPU-only remain the tested mode. An 8 GB Windows machine was
  not available.
