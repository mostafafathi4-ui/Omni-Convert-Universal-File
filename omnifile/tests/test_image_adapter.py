from __future__ import annotations

from pathlib import Path

from PIL import Image

from omnifile.models import JobStatus, OverwritePolicy
from omnifile.runner import exit_code_for_result
from tests.helpers import (
    make_gif,
    make_png,
    make_png_alpha,
    make_tiff_multipage,
    request,
)


def test_lossy_png_to_jpg_needs_opt_in_and_flattens_alpha(
    manager, tmp_path: Path
) -> None:
    source = make_png_alpha(tmp_path / "alpha.png", size=(12, 8), color=(255, 0, 0, 0))
    out = tmp_path / "alpha.jpg"
    blocked = manager.run_file(request(source, "jpg", out))
    assert blocked.status == JobStatus.BLOCKED
    assert blocked.errors[0].code == "UNSUPPORTED_ROUTE"
    assert exit_code_for_result(blocked) == 3
    assert not out.exists()

    result = manager.run_file(request(source, "jpg", out, allow_lossy=True))
    assert result.status == JobStatus.SUCCEEDED
    assert result.lossiness.value == "lossy"
    with Image.open(out) as image:
        assert image.format == "JPEG"
        assert image.size == (12, 8)
        assert image.mode == "RGB"
        # Fully transparent pixels become the white background.
        pixel = image.getpixel((0, 0))
        assert all(channel > 245 for channel in pixel)


def test_lossless_chain_keeps_pixels(manager, tmp_path: Path) -> None:
    source = make_png(tmp_path / "source.png", size=(18, 10), color=(10, 200, 30))
    bmp = tmp_path / "step1.bmp"
    tiff = tmp_path / "step2.tiff"
    back = tmp_path / "back.png"
    assert manager.run_file(request(source, "bmp", bmp)).status == JobStatus.SUCCEEDED
    assert manager.run_file(request(bmp, "tiff", tiff)).status == JobStatus.SUCCEEDED
    assert manager.run_file(request(tiff, "png", back)).status == JobStatus.SUCCEEDED
    with Image.open(source) as original, Image.open(back) as final:
        assert original.tobytes() == final.tobytes()
        assert original.size == final.size


def test_webp_lossless_option_keeps_pixels(manager, tmp_path: Path) -> None:
    source = make_png(tmp_path / "source.png", size=(18, 10), color=(12, 34, 56))
    out = tmp_path / "out.webp"
    result = manager.run_file(request(source, "webp", out, options={"lossless": True}))
    assert result.status == JobStatus.SUCCEEDED
    assert result.validation_level.value == "reopen"
    with Image.open(source) as original, Image.open(out) as final:
        assert final.format == "WEBP"
        assert original.tobytes() == final.tobytes()


def test_multiframe_gif_and_tiff(manager, tmp_path: Path) -> None:
    gif = make_gif(tmp_path / "anim.gif", frames=3)
    webp = tmp_path / "anim.webp"
    result = manager.run_file(request(gif, "webp", webp))
    assert result.status == JobStatus.SUCCEEDED
    assert result.engine_metadata["frames"] == 3
    with Image.open(webp) as image:
        assert getattr(image, "n_frames", 1) == 3

    png = tmp_path / "flat.png"
    result = manager.run_file(request(gif, "png", png))
    assert result.status == JobStatus.SUCCEEDED
    assert any(w.code == "MULTIFRAME_FLATTENED" for w in result.warnings)
    with Image.open(png) as image:
        assert getattr(image, "n_frames", 1) == 1

    tiff = make_tiff_multipage(tmp_path / "pages.tiff", frames=2)
    out_gif = tmp_path / "pages.gif"
    result = manager.run_file(request(tiff, "gif", out_gif, allow_lossy=True))
    assert result.status == JobStatus.SUCCEEDED
    with Image.open(out_gif) as image:
        assert getattr(image, "n_frames", 1) == 2


def test_resize_and_exif_orientation(manager, tmp_path: Path) -> None:
    source = make_png(tmp_path / "wide.png", size=(40, 20))
    out = tmp_path / "small.bmp"
    result = manager.run_file(
        request(source, "bmp", out, options={"max_dimension": 10})
    )
    assert result.status == JobStatus.SUCCEEDED
    with Image.open(out) as image:
        assert image.size == (10, 5)

    # Build a JPEG with EXIF orientation 6 (rotate 90 degrees).
    rotated = tmp_path / "rotated.jpg"
    base = Image.new("RGB", (40, 20), (5, 90, 200))
    exif = Image.Exif()
    exif[274] = 6
    base.save(rotated, format="JPEG", exif=exif, quality=95)

    plain = tmp_path / "plain.png"
    assert (
        manager.run_file(request(rotated, "png", plain)).status == JobStatus.SUCCEEDED
    )
    with Image.open(plain) as image:
        assert image.size == (40, 20)

    oriented = tmp_path / "oriented.png"
    result = manager.run_file(
        request(rotated, "png", oriented, options={"auto_orient": True})
    )
    assert result.status == JobStatus.SUCCEEDED
    with Image.open(oriented) as image:
        assert image.size == (20, 40)


def test_unicode_filename_and_overwrite_policies(manager, tmp_path: Path) -> None:
    source = make_png(tmp_path / "تصویر تست.png")
    out = tmp_path / "existing.bmp"
    out.write_bytes(b"old")
    failed = manager.run_file(request(source, "bmp", out))
    assert failed.status == JobStatus.FAILED
    assert failed.errors[0].code == "OUTPUT_EXISTS"
    assert exit_code_for_result(failed) == 6
    assert out.read_bytes() == b"old"

    renamed = manager.run_file(
        request(source, "bmp", out, overwrite=OverwritePolicy.RENAME)
    )
    assert renamed.status == JobStatus.SUCCEEDED
    assert renamed.outputs[0].path == str(tmp_path / "existing (1).bmp")

    replaced = manager.run_file(
        request(source, "bmp", out, overwrite=OverwritePolicy.OVERWRITE)
    )
    assert replaced.status == JobStatus.SUCCEEDED
    assert replaced.outputs[0].path == str(out)
    with Image.open(out) as image:
        assert image.format == "BMP"


def test_corrupt_image_fails_cleanly_and_leaves_no_temp(
    manager, tmp_path: Path
) -> None:
    source = tmp_path / "broken.png"
    source.write_bytes(b"this is not an image at all")
    out = tmp_path / "out.bmp"
    result = manager.run_file(request(source, "bmp", out))
    assert result.status == JobStatus.FAILED
    assert result.errors[0].code == "CONVERSION_FAILED"
    assert not out.exists()
    leftovers = [p.name for p in tmp_path.iterdir() if p.name.startswith(".omnifile-")]
    assert leftovers == []


def test_same_format_has_no_route(manager, tmp_path: Path) -> None:
    source = make_png(tmp_path / "a.png")
    result = manager.run_file(request(source, "png", allow_lossy=True))
    assert result.status == JobStatus.BLOCKED
    assert result.errors[0].code == "UNSUPPORTED_ROUTE"


def _psnr_and_ssim(first: Path, second: Path) -> tuple[float, float]:
    import math

    import numpy as np

    with Image.open(first) as left, Image.open(second) as right:
        a = np.asarray(left.convert("RGB"), dtype=np.float64)
        b = np.asarray(right.convert("RGB"), dtype=np.float64)
    mse = float(np.mean((a - b) ** 2))
    psnr = math.inf if mse == 0 else 10 * math.log10(255.0**2 / mse)
    la = np.asarray(Image.open(first).convert("L"), dtype=np.float64)
    lb = np.asarray(Image.open(second).convert("L"), dtype=np.float64)
    c1 = (0.01 * 255) ** 2
    c2 = (0.03 * 255) ** 2
    mu_a, mu_b = la.mean(), lb.mean()
    var_a, var_b = la.var(), lb.var()
    cov = float(np.mean((la - mu_a) * (lb - mu_b)))
    ssim = ((2 * mu_a * mu_b + c1) * (2 * cov + c2)) / (
        (mu_a**2 + mu_b**2 + c1) * (var_a + var_b + c2)
    )
    return psnr, float(ssim)


def _gradient_png(path: Path, *, size: int = 96) -> Path:
    import numpy as np

    x = np.arange(size, dtype=np.int32) * 2 % 256
    grid = (np.add.outer(x, x) % 256).astype(np.uint8)
    wide = grid.astype(np.int32)
    rgb = np.stack([wide, (wide * 3) % 256, (wide * 7) % 256], axis=-1).astype("uint8")
    Image.fromarray(rgb, "RGB").save(path, format="PNG")
    return path


def test_lossy_image_quality_psnr_ssim_thresholds(manager, tmp_path: Path) -> None:
    # Documented thresholds (docs/reports/IMAGE_QUALITY.md), set from measured
    # values on this high-frequency synthetic sample with a small margin:
    # JPEG quality 90 -> measured ~22.2 dB / SSIM 0.998 -> require 21 dB / 0.99
    # WEBP quality 80 -> measured ~22.0 dB / SSIM 0.998 -> require 21 dB / 0.99
    source = _gradient_png(tmp_path / "gradient.png")
    jpg = tmp_path / "gradient.jpg"
    result = manager.run_file(
        request(source, "jpg", jpg, allow_lossy=True, options={"quality": 90})
    )
    assert result.status == JobStatus.SUCCEEDED, result.errors
    psnr, ssim = _psnr_and_ssim(source, jpg)
    assert psnr >= 21.0, psnr
    assert ssim >= 0.99, ssim

    webp = tmp_path / "gradient.webp"
    result = manager.run_file(
        request(source, "webp", webp, options={"quality": 80, "lossless": False})
    )
    assert result.status == JobStatus.SUCCEEDED, result.errors
    psnr, ssim = _psnr_and_ssim(source, webp)
    assert psnr >= 21.0, psnr
    assert ssim >= 0.99, ssim


def test_avif_roundtrip_when_pillow_supports_it(
    manager, registry, tmp_path: Path
) -> None:
    if "avif" not in registry.probes()["pillow"].details["formats"]:
        return
    source = make_png(tmp_path / "source.png", size=(32, 24), color=(20, 120, 220))
    avif = tmp_path / "out.avif"
    result = manager.run_file(request(source, "avif", avif))
    assert result.status == JobStatus.SUCCEEDED, result.errors
    assert result.validation_level.value == "reopen"
    with Image.open(avif) as image:
        assert image.format == "AVIF"
        assert image.size == (32, 24)
    back = tmp_path / "back.png"
    result = manager.run_file(request(avif, "png", back))
    assert result.status == JobStatus.SUCCEEDED, result.errors
    assert result.engine_metadata["target_pil_format"] == "PNG"


def test_heic_is_offered_only_with_pillow_heif(registry) -> None:
    probe = registry.probes()["pillow"]
    caps = [
        c
        for c in registry.all_capabilities()
        if c.adapter_id == "pillow" and c.source_format.value == "heic"
    ]
    if probe.details.get("heif_plugin"):
        assert caps
    else:
        assert "heic" not in probe.details["formats"]
        assert not caps


def test_unusual_image_modes_convert_to_bmp_and_gif(manager, tmp_path: Path) -> None:
    # TIFF can hold CMYK; BMP and GIF cannot store that mode directly.
    cmyk = tmp_path / "cmyk.tiff"
    Image.new("CMYK", (8, 6), (10, 20, 30, 0)).save(cmyk, format="TIFF")
    bmp = tmp_path / "cmyk.bmp"
    result = manager.run_file(request(cmyk, "bmp", bmp))
    assert result.status == JobStatus.SUCCEEDED, result.errors
    with Image.open(bmp) as image:
        assert image.format == "BMP" and image.size == (8, 6)

    gif = tmp_path / "cmyk.gif"
    result = manager.run_file(request(cmyk, "gif", gif, allow_lossy=True))
    assert result.status == JobStatus.SUCCEEDED, result.errors
    with Image.open(gif) as image:
        assert image.format == "GIF" and image.size == (8, 6)

    # LA (grayscale + alpha) PNG converts to BMP without failing.
    la = tmp_path / "gray_alpha.png"
    Image.new("LA", (8, 6), (255, 128)).save(la, format="PNG")
    la_bmp = tmp_path / "gray_alpha.bmp"
    result = manager.run_file(request(la, "bmp", la_bmp))
    assert result.status == JobStatus.SUCCEEDED, result.errors
    with Image.open(la_bmp) as image:
        assert image.format == "BMP" and image.size == (8, 6)

    # 16-bit grayscale PNG converts to BMP without failing.
    deep = tmp_path / "deep.png"
    Image.new("I;16", (8, 6), 1000).save(deep, format="PNG")
    deep_bmp = tmp_path / "deep.bmp"
    result = manager.run_file(request(deep, "bmp", deep_bmp))
    assert result.status == JobStatus.SUCCEEDED, result.errors


def test_string_image_options_are_parsed_and_reported(manager, tmp_path: Path) -> None:
    source = make_png(tmp_path / "source.png", size=(18, 10), color=(12, 34, 56))
    out = tmp_path / "out.webp"
    result = manager.run_file(
        request(source, "webp", out, options={"lossless": "true"})
    )
    assert result.status == JobStatus.SUCCEEDED, result.errors
    with Image.open(source) as original, Image.open(out) as final:
        assert original.tobytes() == final.tobytes()

    for bad_options, option_name in (
        ({"quality": "high"}, "quality"),
        ({"quality": 101}, "quality"),
        ({"max_dimension": "0"}, "max_dimension"),
        ({"auto_orient": "maybe"}, "auto_orient"),
    ):
        bad = manager.run_file(
            request(
                source,
                "bmp",
                tmp_path / f"bad-{option_name}-{bad_options[option_name]}.bmp",
                options=bad_options,
            )
        )
        assert bad.status == JobStatus.FAILED
        assert bad.errors[0].code == "CONVERSION_FAILED"
        assert option_name in bad.errors[0].message
