"""The post-image compositor: text/branding drawn deterministically, over either the old
flat-colour placeholder (unchanged behaviour) or a real background image (new)."""

from __future__ import annotations

from datetime import datetime, timezone

from PIL import Image

from media import compositor, rules


def _post(**overrides) -> dict:
    p = {"id": "pst_1", "day": 3, "angle": "Just listed", "image_headline": "Open Saturday 10am"}
    p.update(overrides)
    return p


def test_with_no_background_it_behaves_exactly_as_the_old_placeholder_did(isolated):
    path = compositor.render(post=_post(), business_name="Wren & Co", total_days=7,
                             local_dt=datetime(2026, 9, 28, tzinfo=timezone.utc))
    assert path.exists()
    img = Image.open(path)
    assert img.size == (rules.TARGET_W, rules.TARGET_H)


def test_consecutive_days_get_different_flat_backgrounds(isolated):
    p1 = compositor.render(post=_post(day=1, id="a"), business_name="Wren & Co", total_days=7,
                           local_dt=datetime(2026, 9, 28, tzinfo=timezone.utc))
    p2 = compositor.render(post=_post(day=2, id="b"), business_name="Wren & Co", total_days=7,
                           local_dt=datetime(2026, 9, 28, tzinfo=timezone.utc))
    # Sample the top-left corner, clear of any text -- different palette entries per day.
    c1 = Image.open(p1).getpixel((10, 10))
    c2 = Image.open(p2).getpixel((10, 10))
    assert c1 != c2


def test_a_real_background_photo_is_normalized_to_the_platform_shape(isolated):
    photo = Image.new("RGB", (2000, 2000), (200, 150, 100))   # square -- must be cropped
    path = compositor.render(post=_post(id="c"), business_name="Wren & Co", total_days=7,
                             local_dt=datetime(2026, 9, 28, tzinfo=timezone.utc),
                             background=photo)
    img = Image.open(path)
    assert img.size == (rules.TARGET_W, rules.TARGET_H)


def test_a_real_background_gets_a_legibility_scrim_the_flat_placeholder_never_needed(isolated):
    # A bright photo, sampled where the footer text sits -- with a scrim, that area should
    # be darkened well below the original brightness so light text stays readable.
    bright = Image.new("RGB", (rules.TARGET_W, rules.TARGET_H), (240, 240, 240))
    path = compositor.render(post=_post(id="d"), business_name="Wren & Co", total_days=7,
                             local_dt=datetime(2026, 9, 28, tzinfo=timezone.utc),
                             background=bright)
    r, g, b = Image.open(path).getpixel((rules.TARGET_W - 20, rules.TARGET_H - 20))
    assert (r + g + b) / 3 < 150   # meaningfully darker than the original 240


def test_the_placeholder_disclosure_footer_is_only_drawn_without_a_real_background(isolated):
    # "TEST POST · placeholder image" is only honest to say when there is no real image --
    # a real photo or a generated background must not carry that label.
    no_bg = compositor.render(post=_post(id="e"), business_name="Wren & Co", total_days=7,
                              local_dt=datetime(2026, 9, 28, tzinfo=timezone.utc))
    with_bg = compositor.render(post=_post(id="f"), business_name="Wren & Co", total_days=7,
                                local_dt=datetime(2026, 9, 28, tzinfo=timezone.utc),
                                background=Image.new("RGB", (1080, 1350), (50, 60, 70)))
    # The footer band is a solid near-black rectangle only in the no-background case.
    footer_no_bg = Image.open(no_bg).getpixel((rules.TARGET_W // 2, rules.TARGET_H - 10))
    footer_with_bg = Image.open(with_bg).getpixel((rules.TARGET_W // 2, rules.TARGET_H - 10))
    assert footer_no_bg == (0x0E, 0x11, 0x16)
    assert footer_with_bg != (0x0E, 0x11, 0x16)
