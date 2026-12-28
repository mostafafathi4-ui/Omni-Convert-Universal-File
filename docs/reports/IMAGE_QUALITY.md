# Image Quality Report (PHASE-07, P07-T04-S02)

Lossy image routes are measured with PSNR and global SSIM on a synthetic
high-frequency RGB pattern (96x96, three channels, 0-255 range). The sample is
generated in `omnifile/tests/test_image_adapter.py`; it contains no third-party
data.

## Method

- Source: PNG, RGB, 96x96 gradient with wrapping channel values.
- Output: JPEG quality 90 (route PNG -> JPG, `--allow-lossy`) and WebP quality
  80 (non-lossless, route PNG -> WEBP).
- PSNR is computed on all RGB samples: `10 * log10(255^2 / MSE)`.
- SSIM is the global luminance formula with `C1 = (0.01*255)^2` and
  `C2 = (0.03*255)^2`.
- The same metrics are asserted in `test_lossy_image_quality_psnr_ssim_thresholds`.

## Measured values (Pillow 13.0.0, Linux, 2026-12-26)

| Route | Options | PSNR (dB) | SSIM |
| --- | --- | --- | --- |
| PNG -> JPG | quality 90 | 22.22 | 0.9984 |
| PNG -> WEBP | quality 80, lossless=False | 21.95 | 0.9984 |

## Thresholds

| Route | PSNR threshold | SSIM threshold |
| --- | --- | --- |
| PNG -> JPG quality 90 | >= 21.0 dB | >= 0.99 |
| PNG -> WEBP quality 80 | >= 21.0 dB | >= 0.99 |

The thresholds are below the measured values by a small margin. A real
photograph usually has a higher PSNR at the same quality. The synthetic sample
is deliberately hard for block codecs, so it is a conservative guard against
quality regressions.

## Limit

The check runs on synthetic images only. No human visual review of a real
photo set was done in this environment. The thresholds guard against
regressions; they are not a claim about all images. Task `P07-T04-S02` stays
`[!]` until a person reviews a real photo sample and records the result.
