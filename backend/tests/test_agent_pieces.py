"""From a saved listing request to the pieces to make (agent/pieces.py), and what the search
looks for for each. The choices are checked against the real ListingRequestIn first, so
these tests use exactly what the Add product steps save.
"""

from __future__ import annotations

from app import ListingRequestIn
from agent.pieces import REEL_SECONDS, pieces_from, product_words, want_for

PRODUCT = {"id": "p1", "name": "Hydrating Serum", "category": "Skincare",
           "description": "A light daily serum in an amber dropper bottle. " + "More words. " * 80,
           "features": ["Fragrance free"], "price_text": "$42"}
BUSINESS = {"id": "b1", "name": "Saltbush Skin Co", "category": "beauty_wellness"}


def saved(**choices) -> dict:
    """The choices as the server saves them (checked, with every default filled in)."""
    return ListingRequestIn(**choices).model_dump()


def test_every_place_and_the_reel():
    choices = saved(
        pictures=[{"platform": "profile", "templates": ["clean_studio"]},
                  {"platform": "instagram", "templates": ["hero_poster", "sale_post"], "note": "warm light", "logo": True},
                  {"platform": "facebook", "same_as_instagram": True}],
        offer={"text": "20% off until Sunday", "confirmed": True},
        reel={"templates": ["slow_push_in"], "logo": True})
    pieces = pieces_from(choices)
    assert [p.id for p in pieces] == ["profile", "instagram-1", "instagram-2", "reel"]
    profile, hero, sale, reel = pieces
    assert (profile.output, profile.aspect_ratio, profile.template) == ("image", "1:1", "clean_studio")
    assert (hero.aspect_ratio, hero.template, hero.note, hero.logo) == ("4:5", "hero_poster", "warm light", True)
    # Facebook reuses Instagram's: nothing extra is made.
    assert hero.also_for == ("facebook",) and sale.also_for == ("facebook",)
    # The offer goes only on the sale post.
    assert hero.offer is None and sale.offer == "20% off until Sunday"
    assert (reel.output, reel.aspect_ratio, reel.template, reel.seconds, reel.logo) == (
        "video", "9:16", "slow_push_in", REEL_SECONDS, True)


def test_figgo_chooses_makes_one_piece_without_a_template():
    pieces = pieces_from(saved(pictures=[{"platform": "instagram"}], reel={}))
    assert [(p.id, p.template) for p in pieces] == [("instagram-1", None), ("reel", None)]


def test_facebook_with_its_own_templates():
    pieces = pieces_from(saved(pictures=[{"platform": "instagram", "templates": ["lifestyle"]},
                                         {"platform": "facebook", "templates": ["hero_poster"]}]))
    assert [(p.id, p.template, p.aspect_ratio, p.also_for) for p in pieces] == [
        ("instagram-1", "lifestyle", "4:5", ()), ("facebook-1", "hero_poster", "4:5", ())]


def test_no_reel_and_no_pictures_of_a_place_not_chosen():
    assert [p.id for p in pieces_from(saved(pictures=[{"platform": "profile"}]))] == ["profile"]
    assert [p.id for p in pieces_from(saved(reel={"note": "slow"}))] == ["reel"]


def test_what_the_search_looks_for():
    pieces = pieces_from(saved(pictures=[{"platform": "instagram", "templates": ["sale_post"], "note": "gold"}],
                               offer={"text": "20% off", "confirmed": True}))
    w = want_for(pieces[0], PRODUCT, BUSINESS)
    assert "instagram" in w.job and "sale post" in w.job and "offer" in w.job
    assert (w.output, w.template, w.aspect_ratio, w.look, w.offer, w.require) == (
        "image", "sale_post", "4:5", "gold", True, ())
    assert "Hydrating Serum" in w.product and "Skincare" in w.product and "Beauty & Wellness" in w.product
    assert "$42" not in w.product                                # never the price


def test_only_the_start_of_a_long_description_is_searched():
    words = product_words(PRODUCT, BUSINESS)
    assert words.count("More words.") < 40


def test_real_estate_searches_only_property_prompts():
    piece = pieces_from(saved(pictures=[{"platform": "profile"}]))[0]
    w = want_for(piece, {"name": "12 Example Street", "category": "House"},
                 {"name": "Example Realty", "category": "real_estate"})
    assert w.require == ("property",) and "Real Estate" in w.product
