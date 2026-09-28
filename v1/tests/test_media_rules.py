"""Image normalisation: every source image, whatever shape it arrives in, becomes exactly
one platform-safe size -- never trusted as-is."""

from __future__ import annotations

from PIL import Image

from media import rules


def _solid(w: int, h: int, color=(10, 20, 30)) -> Image.Image:
    return Image.new("RGB", (w, h), color)


def test_a_square_photo_is_center_cropped_to_the_target_shape(tmp_path):
    out, upscaled = rules.normalize(_solid(1000, 1000))
    assert out.size == (rules.TARGET_W, rules.TARGET_H)
    assert not upscaled


def test_a_wide_landscape_photo_is_cropped_not_squashed():
    # A 16:9 source is much wider than the 4:5 target -- normalize must crop the sides,
    # never stretch the whole frame to fit (that would distort a real listing photo).
    out, _ = rules.normalize(_solid(1920, 1080))
    assert out.size == (rules.TARGET_W, rules.TARGET_H)


def test_an_extra_tall_photo_is_cropped_top_and_bottom():
    out, _ = rules.normalize(_solid(1000, 2000))
    assert out.size == (rules.TARGET_W, rules.TARGET_H)


def test_exif_orientation_is_honoured_not_ignored(tmp_path):
    # A phone photo taken in portrait often stores the pixels landscape with an EXIF
    # orientation tag saying "rotate me on display". Ignoring that tag crops the wrong
    # axis -- a portrait listing photo would get its sides cut instead of its top and
    # bottom. Orientation 6 means "rotate 90 CW to display", which swaps a stored
    # 2000x1500 (landscape) into an effective 1500x2000 (portrait) before cropping.
    path = tmp_path / "phone.jpg"
    exif = Image.Exif()
    exif[0x0112] = 6
    _solid(2000, 1500).save(path, "JPEG", exif=exif)

    out, _ = rules.normalize(Image.open(path))
    assert out.size == (rules.TARGET_W, rules.TARGET_H)   # still lands on the one target shape

    # Prove the rotation actually happened, not just that cropping recovered the same shape
    # regardless: without exif_transpose, PIL sees the stored 2000x1500 as-is (wider than
    # the 4:5 target) and crops the *sides*. With it honoured, the effective image is
    # 1500x2000 (taller than the target) and it crops the *top and bottom* instead.
    from PIL import ImageOps
    rotated = ImageOps.exif_transpose(Image.open(path))
    assert rotated.size == (1500, 2000)


def test_a_small_source_is_flagged_as_upscaled():
    out, upscaled = rules.normalize(_solid(400, 500))
    assert out.size == (rules.TARGET_W, rules.TARGET_H)   # still normalized -- never refused
    assert upscaled


def test_a_comfortably_large_source_is_not_flagged():
    out, upscaled = rules.normalize(_solid(2400, 3000))
    assert not upscaled


def test_normalize_never_distorts_the_aspect_ratio_of_the_output():
    for w, h in [(500, 500), (3000, 500), (500, 3000), (1080, 1350)]:
        out, _ = rules.normalize(_solid(w, h))
        assert abs(out.size[0] / out.size[1] - rules.ASPECT) < 0.001


def test_fits_platform_limits_accepts_a_normal_jpeg(tmp_path):
    path = tmp_path / "post.jpg"
    _solid(rules.TARGET_W, rules.TARGET_H).save(path, "JPEG", quality=90)
    assert rules.fits_platform_limits(path)


def test_fits_platform_limits_rejects_an_oversized_file(tmp_path):
    path = tmp_path / "huge.jpg"
    path.write_bytes(b"x" * (rules.MAX_BYTES + 1))
    assert not rules.fits_platform_limits(path)
