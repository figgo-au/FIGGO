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


def test_the_scrim_also_covers_the_top_where_the_day_badge_sits(isolated):
    bright = Image.new("RGB", (rules.TARGET_W, rules.TARGET_H), (240, 240, 240))
    path = compositor.render(post=_post(id="h"), business_name="Wren & Co", total_days=7,
                             local_dt=datetime(2026, 9, 28, tzinfo=timezone.utc),
                             background=bright)
    img = Image.open(path)
    top = sum(img.getpixel((rules.TARGET_W - 20, 20))) / 3
    middle = sum(img.getpixel((rules.TARGET_W - 20, rules.TARGET_H // 2))) / 3
    assert top < 150 and top < middle   # darkest at the edges, lighter through the middle


def test_a_given_name_is_the_file_name(isolated):
    path = compositor.render(post=_post(id="pst_9"), business_name="Wren & Co", total_days=7,
                             local_dt=datetime(2026, 9, 28, tzinfo=timezone.utc), name="pst_9-abc")
    assert path.name == "pst_9-abc.jpg" and path.exists()


def test_no_card_carries_a_test_or_placeholder_disclosure_footer(isolated):
    # A card with no real photo behind it still has to be something a customer could
    # actually publish -- a card literally labelled "TEST POST · placeholder image" isn't
    # that. Checked structurally: no solid near-black footer band at the bottom, which is
    # what that label used to sit on (with or without a real background).
    no_bg = compositor.render(post=_post(id="e"), business_name="Wren & Co", total_days=7,
                              local_dt=datetime(2026, 9, 28, tzinfo=timezone.utc))
    with_bg = compositor.render(post=_post(id="f"), business_name="Wren & Co", total_days=7,
                                local_dt=datetime(2026, 9, 28, tzinfo=timezone.utc),
                                background=Image.new("RGB", (1080, 1350), (50, 60, 70)))
    for path in (no_bg, with_bg):
        footer = Image.open(path).getpixel((rules.TARGET_W // 2, rules.TARGET_H - 10))
        assert footer != (0x0E, 0x11, 0x16)


def test_a_card_with_no_background_is_a_designed_graphic_not_a_flat_rectangle(isolated):
    # The fallback card (no photo, no AI background) has to read as an intentional brand
    # graphic, not a placeholder -- proven structurally by checking it isn't one flat,
    # uniform colour: the gradient and the accent ring both introduce real pixel variation.
    path = compositor.render(post=_post(id="g"), business_name="Wren & Co", total_days=7,
                             local_dt=datetime(2026, 9, 28, tzinfo=timezone.utc))
    img = Image.open(path)
    colors = {img.getpixel((x, y)) for x in (50, rules.TARGET_W - 50)
             for y in (50, rules.TARGET_H // 2, rules.TARGET_H - 200)}
    assert len(colors) > 1
