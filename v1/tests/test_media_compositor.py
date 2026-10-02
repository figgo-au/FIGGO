"""media.compositor: the deterministic layer -- layouts, type, brand, disclosure."""

from __future__ import annotations

from PIL import Image, ImageDraw

from campaigns import creative
from media import compositor, rules

W, H = rules.TARGET_W, rules.TARGET_H
BRIGHT = (240, 240, 240)


def _post(day=1, headline="Balmain, close to home", micro="Local knowledge", points=(), **extra):
    return {"id": f"pst_{day}", "day": day, "image_headline": headline,
            "creative": {"micro_label": micro, "key_points": list(points), **extra}}


def _bright():
    return Image.new("RGB", (1600, 1600), BRIGHT)


def _mean(img, box):
    region = img.crop(box).convert("L")
    return sum(region.getdata()) / (region.width * region.height)


def test_every_layout_renders_at_the_one_platform_shape(isolated):
    for layout in compositor.LAYOUTS:
        photo = layout.startswith("photo")
        img = compositor.compose(post=_post(points=["One", "Two"]), style=None,
                                 background=_bright() if photo else None, layout=layout)
        assert img.size == (W, H), layout


def test_render_saves_under_the_given_name(isolated):
    path = compositor.render(post=_post(), style=None, name="pst_1-abc")
    assert path.name == "pst_1-abc.jpg" and path.exists()
    assert Image.open(path).size == (W, H)


def test_text_over_a_bright_photo_sits_on_a_darkened_area(isolated):
    """Low and high text layouts darken exactly where their type sits, so a white headline
    stays readable over a white kitchen."""
    low = compositor.compose(post=_post(), style=None, background=_bright(), layout="photo_lower")
    assert _mean(low, (W - 200, H - 300, W - 100, H - 200)) < 110        # under the headline
    assert _mean(low, (W - 200, int(H * 0.30), W - 100, int(H * 0.35))) > 200   # photo left alone

    high = compositor.compose(post=_post(), style=None, background=_bright(), layout="photo_upper")
    assert _mean(high, (W - 200, 120, W - 100, 200)) < 110
    assert _mean(high, (W - 200, int(H * 0.70), W - 100, int(H * 0.75))) > 180


def test_band_and_frame_layouts_leave_the_photo_itself_untouched(isolated):
    band = compositor.compose(post=_post(), style=None, background=_bright(), layout="photo_band")
    assert band.getpixel((W // 2, 300)) == BRIGHT
    frame = compositor.compose(post=_post(), style=None, background=_bright(), layout="photo_frame")
    assert frame.getpixel((W // 2, 300)) == BRIGHT


def test_graphics_are_drawn_in_the_brand_colour(isolated):
    img = compositor.compose(post=_post(day=1), style={"primary": "#123456"}, layout="graphic_statement")
    assert img.getpixel((10, H // 2)) == (0x12, 0x34, 0x56)


def test_a_light_brand_colour_is_darkened_until_white_type_reads_on_it(isolated):
    s = compositor.resolve_style({"primary": "#F7E36B"})          # a pale yellow
    assert compositor.luminance(s["primary"]) <= 0.28
    assert compositor.luminance(compositor.resolve_style({"primary": "#123456"})["primary"]) \
        == compositor.luminance("#123456")                          # a dark one is left alone


def test_a_transparent_logo_is_reversed_to_white_on_a_dark_layout(isolated, tmp_path):
    logo = Image.new("RGBA", (200, 60), (0, 0, 0, 0))
    ImageDraw.Draw(logo).rectangle([20, 10, 180, 50], fill=(20, 20, 20, 255))   # black mark
    path = tmp_path / "logo.png"
    logo.save(path)
    img = compositor.compose(post=_post(), style={"logo_path": str(path)}, layout="graphic_statement")
    # graphic_statement sets the mark bottom-left (baseline H-92, logo 60px tall); a black
    # logo there would vanish into the dark brand colour.
    r, g, b = img.getpixel((compositor.M + 60, H - 92 - 26))
    assert min(r, g, b) > 230


def test_an_opaque_logo_sits_on_a_light_chip(isolated, tmp_path):
    path = tmp_path / "logo.jpg"
    Image.new("RGB", (200, 60), (20, 20, 20)).save(path)
    img = compositor.compose(post=_post(), style={"logo_path": str(path)}, layout="graphic_statement")
    r, g, b = img.getpixel((compositor.M + 4, H - 92 - 40))   # the chip's padding
    assert min(r, g, b) > 200


def test_a_disclosure_label_is_drawn_when_asked_for(isolated):
    plain = compositor.compose(post=_post(), style=None, background=_bright(), layout="photo_lower")
    labelled = compositor.compose(post=_post(), style=None, background=_bright(), layout="photo_lower",
                                  labels=[creative.AI_LABEL])
    box = (W - 400, H - 80, W - compositor.M, H - 40)
    assert plain.crop(box).tobytes() != labelled.crop(box).tobytes()


def test_the_points_layout_needs_points(isolated):
    with_points = compositor.compose(post=_post(points=["Book the inspection early"]), style=None,
                                     layout="graphic_points")
    without = compositor.compose(post=_post(), style=None, layout="graphic_points")
    statement = compositor.compose(post=_post(), style=None, layout="graphic_statement")
    assert without.tobytes() == statement.tobytes()
    assert with_points.tobytes() != statement.tobytes()


def test_consecutive_days_never_share_a_layout():
    for photo in (True, False):
        layouts = [creative.layout_for(_post(day=d), photo=photo) for d in range(1, 15)]
        assert all(a != b for a, b in zip(layouts, layouts[1:]))


def test_headlines_are_balanced_rather_than_leaving_one_word_behind():
    font, lines = compositor._fit("The streets and the people we know by name", "serif", "Bold",
                                  W - 2 * compositor.M, 2, 80, 50)
    assert len(lines) == 2
    widths = [font.getlength(x) for x in lines]
    assert min(widths) / max(widths) > 0.6


def test_a_headline_too_long_for_its_lines_is_cut_at_a_word(isolated):
    font, lines = compositor._fit("word " * 40, "sans", "ExtraBold", 600, 2, 80, 60)
    assert len(lines) == 2 and lines[-1].endswith("…")


def test_layouts_vary_when_photos_and_graphics_alternate_days():
    """A campaign often runs photo, graphic, photo, graphic -- a plain day-modulo rotation
    gave every photo the same two layouts and every graphic the same one."""
    assert len({creative.layout_for(_post(day=d), photo=True) for d in (1, 3, 5, 7)}) == 4
    assert len({creative.layout_for(_post(day=d), photo=True) for d in (2, 4, 6, 8)}) == 4
    assert len({creative.layout_for(_post(day=d), photo=False) for d in (2, 4, 6)}) == 3


def test_two_lines_beat_three_while_the_type_stays_large():
    font, lines = compositor._fit("YOUR SATURDAY, SORTED", "sans", "ExtraBold",
                                  W - 2 * compositor.M, 3, 100, 60)
    assert len(lines) == 2 and font.size >= 80


def test_with_the_campaign_layouts_rotate_through_each_kind_whatever_the_days():
    """Graphics on days 2, 8, 11 and 14 all landed on the same layout under a day-based
    rotation; by position among the campaign's graphics they can't."""
    plan = {1: "advice", 2: "insight", 3: "advice", 8: "insight", 9: "advice",
            11: "people", 13: "local", 14: "people"}
    siblings = [{"day": d, "creative": {"family": f, "visual": "photo", "key_points": []}}
                for d, f in plan.items()]
    graphics = [creative.layout_for(s, photo=False, siblings=siblings, campaign_type="general")
                for s in siblings if s["creative"]["family"] in ("insight", "people")]
    photos = [creative.layout_for(s, photo=True, siblings=siblings, campaign_type="general")
              for s in siblings if s["creative"]["family"] in ("advice", "local")]
    assert all(a != b for a, b in zip(graphics, graphics[1:]))
    assert len(set(graphics[:3])) == 3
    assert len(set(photos)) == 4
