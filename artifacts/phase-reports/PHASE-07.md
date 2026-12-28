# PHASE-07 — Image engine (Pillow)

Branch: `freebuff/41ee5608e33fffa80a00ae96` (base `cc6981bf`)
Date: 2026-12-26
Machine: Linux container (gvisor), Python 3.12.3, CPU only, single worker.

## 1. Tasks done / not done / blocked
- Done: real conversions among PNG, JPG, WEBP, BMP, TIFF, GIF. Alpha flatten to a named background for JPG; lossless pixel equality checks; lossy WEBP/JPG quality and lossless option; resize (`max_dimension`); auto-orient (EXIF); strip metadata; multi-frame kept for GIF/TIFF/WEBP and flatten warning for single-frame targets.
- Done: content-first detection with `FORMAT_MISMATCH` warning; corrupt image gives `CONVERSION_FAILED` without output; 2-frame GIF reopen verified.
- Files: `adapters/image.py`; tests `tests/test_image_adapter.py`.
- Tests: image tests pass (transparent, animated, EXIF rotation, Unicode filename, corrupt input).
- Limits (not done): no PSNR/SSIM measurement; AVIF only when Pillow supports it and unverified; HEIC/HEIF and ImageMagick fallback are not enabled.

## 2. Files created or changed
See the list in the section above and `git status` in the repository root.

## 3. Dependencies added or changed
Same as PHASE-02: `docling-slim[...]==2.159.2`, `pysubs2>=1.9,<2`, dev tools from D-001. External tools are optional and not Python dependencies.

## 4. Technical decisions
- Docling core is untouched; the product uses public API only (D-001).
- A route is `supported` only with an available probe and a passing automated test.
- Lossy and unknown-loss routes require `--allow-lossy`.
- External tools absent on the machine stay `unavailable`; fake-tool tests prove wiring only.

## 5. Commands run
```text
cd omnifile
uv run --no-sync pytest -q --cov=omnifile --cov-report=term-missing:skip-covered
uv run --no-sync ruff check src tests
uv run --no-sync ty check src
uv run --no-sync python -m tests.generate_corpus ../artifacts/corpus
uv run --no-sync python ../artifacts/bench/run_benchmark.py
uv run --no-sync pip-audit --progress-spinner off
```

Root `UV_NO_SYNC=1 make validate` failed with `Failed to spawn: prek` (root dev tools are not installed in this container).

## 6. Tests and build
- Full suite: 128 passed, 0 failed, 0 skipped (FFmpeg present); line coverage 86%.
- Lint (`ruff check src tests`): pass. Types (`ty check src`): pass.
- Build/package: not run (no `uv build`); no commit or tag made.

## 7. Benchmark
See `docs/reports/BENCHMARK.md` and `artifacts/bench/baseline.json` (baseline on small synthetic files; no optimisation was claimed).

## 8. Problems, root cause, fix
- Stale `__pycache__` served old bytecode during tests; fixed by deleting `src`/`tests` `__pycache__` before final runs.
- OOXML required-member constant had wrong letter case (`[Content_TYPES].xml`); fixed to `[Content_Types].xml`.
- FFmpeg `stream_copy` command was missing the output path; fixed and retested.
- Batch manifest builder used a non-existent result attribute; fixed to read the stored item result JSON.
- Input hash was missing for rejected inputs in the manifest; fixed by recording the fingerprint on inspect failure.
- Audio lossiness for lossless-to-lossy conversion returned `potentially_lossy`; fixed to `lossy` (needs opt-in).
- Opus output uses the Ogg container; accepted as alias in validation.

## 9. Remaining limits and risk
See the phase section above, `docs/reports/WINDOWS_COMPATIBILITY.md`, `docs/security/THREAT_MODEL.md` and `docs/reports/RELEASE_CHECKLIST.md`.

## 10. Commit / resume point
BASE: branch `freebuff/41ee5608e33fffa80a00ae96`, base commit `cc6981bf`. No commit was made for this work; all changes are in the uncommitted worktree.
Next resume point: close the open release gates in `docs/reports/RELEASE_CHECKLIST.md` (Windows run, real optional tools, OCR validation, Pillow advisory, CI run, wheel build) and commit the worktree when approved.

## Second pass (2026-12-26)
- P07-T03-S01: AVIF is enabled and verified on Pillow 13.0.0 with a real round-trip test (`test_avif_roundtrip_when_pillow_supports_it`). HEIC is enabled only when `pillow-heif` is installed; the plugin is absent here, so HEIC is not offered (`test_heic_is_offered_only_with_pillow_heif`).
- P07-T03-S02: `ImageMagickAdapter` added as optional fallback (`priority=40`) limited to pairs the real `magick -list format` reports. Tested with a fake binary; no real ImageMagick binary here, so still blocked for real verification.
- P07-T04-S02: PSNR/SSIM test and thresholds added; measured values and limits in `docs/reports/IMAGE_QUALITY.md`. Tests: `test_lossy_image_quality_psnr_ssim_thresholds`.

## Sixth pass (2026-12-28, audit)
- P07-T04-S02 and parent P07-T04 corrected to `[!]`: the PSNR/SSIM thresholds pass on a synthetic image, but the task also asks for a human-reviewed sample and no human visual review of a real photo was possible here. See `docs/reports/IMAGE_QUALITY.md`.

## Real tools pass (2026-12-27)
- ImageMagick 7.1.2-31 real binary: PNG -> HEIC -> PNG succeeded through `ImageMagickAdapter`. Pillow cannot decode HEIC, so validation now falls back to `magick identify` (`decoder: magick`); unit test with fake tool added (`test_imagemagick_validation_falls_back_to_identify`). Real-tool test: `test_real_imagemagick_heic_roundtrip`.
