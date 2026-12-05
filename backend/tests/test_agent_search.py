"""The prompt search (agent/search.py), on a small made-up sheet: the right output only, other
industries allowed, the template, offer, people and real-estate rules, variety, the
product's own slot, and `why`.
"""

from __future__ import annotations

from agent.search import Index, Want, find_prompts, stem, terms
from agent.sheet import parse

SHEET = """test_id,industry,category,output,aspect_ratio,templates,style,prompt
SK-HERO,Skincare,Hero product,image,4:5,hero_poster,"warm, golden",The serum bottle on warm sandstone with golden light.
FR-HERO,Fragrance,Hero product,image,4:5,hero_poster,"dark, dramatic",A perfume bottle rising from a dark water splash.
FR-THUMB,Fragrance,Website thumbnail,image,1:1,clean_studio,"clean, white",A perfume bottle on a seamless white background.
SK-SALE,Skincare,Insta sale poster,image,4:5,sale_post,"festive, gold",A skincare sale poster with gold confetti and the offer as the headline.
CAF-LIFE,Café,Lifestyle,image,4:5,lifestyle,"cosy, morning",A latte on a wooden café table in morning light.
SK-REEL,Skincare,Reel - product reveal,video,9:16,slow_push_in,soft,Slow push-in on the serum bottle as light sweeps across.
RE-THUMB,Real estate,Listing photo,image,4:3,,bright,"Enhance the photo of the house: a brighter sky, nothing else changed."
HAND,Fragrance,Hero product,image,4:5,hero_poster,"dark, dramatic",A woman's hand sprays the perfume bottle into a dark water splash.
"""

INDEX = Index(parse(SHEET))


def ids(found) -> list[str]:
    return [f.row.id for f in found]


def want(**kw) -> Want:
    base = dict(output="image", job="instagram post poster social media feed",
                product="Rose Oud, Fragrance, Beauty & Wellness")
    return Want(**{**base, **kw})


# --- Words and ideas -----------------------------------------------------------------------------

def test_words_are_matched_as_words_and_as_ideas():
    found = terms("Perfumes & scents")
    assert "perfume" in found and "scent" in found and "~fragrance" in found and "~beauty" in found


def test_the_stemmer_only_takes_off_plurals():
    assert (stem("serums"), stem("accessories"), stem("dishes"), stem("shoes")) == ("serum", "accessory", "dish", "shoe")
    assert (stem("glass"), stem("christmas"), stem("luxurious")) == ("glass", "christmas", "luxurious")


def test_two_word_phrases_accents_and_negations():
    assert terms("flat lay") == ["~flatlay"]
    assert "~closeup" in terms("close-up") and "~pushin" in terms("slow push-in")
    assert "~property" in terms("Real Estate") and "~sale" not in terms("house for sale")
    assert "cafe" in terms("Café")
    assert "~people" not in terms("no people, no hands") and "~people" in terms("a woman's hand")
    assert "~people" not in terms("hand-made soap")
    assert "~skincare" not in terms("a cream background") and "~skincare" in terms("face cream")


# --- What it finds ------------------------------------------------------------------------------

def test_only_the_same_output():
    found = find_prompts(INDEX, want(output="video", job="reel short vertical product video"))
    assert ids(found) == ["SK-REEL"]
    assert all(f.row.output == "image" for f in find_prompts(INDEX, want()))


def test_the_same_industry_comes_first_when_the_job_is_the_same():
    found = find_prompts(INDEX, want(template="hero_poster", aspect_ratio="4:5"))
    assert ids(found)[0] == "FR-HERO"


def test_other_industries_are_used_too():
    # A perfume's hero poster can learn from the skincare one: the industry is no filter.
    found = find_prompts(INDEX, want(template="hero_poster", aspect_ratio="4:5"))
    assert "SK-HERO" in ids(found)


def test_the_template_the_owner_chose_counts():
    found = find_prompts(INDEX, want(job="profile image website thumbnail product listing catalogue",
                                     template="clean_studio", aspect_ratio="1:1"))
    assert ids(found)[0] == "FR-THUMB"
    assert found[0].parts["template"] > 0 and found[0].parts["shape"] > 0


def test_sale_prompts_only_rise_with_a_real_offer():
    skincare = "Hydrating Serum, Skincare, Beauty & Wellness"
    no_offer = find_prompts(INDEX, want(product=skincare, template="hero_poster"))
    assert "SK-SALE" not in ids(no_offer)[:2]
    with_offer = find_prompts(INDEX, want(product=skincare, job="instagram post sale offer poster",
                                          template="sale_post", offer=True))
    assert ids(with_offer)[0] == "SK-SALE"


def test_prompts_with_people_rank_lower():
    found = find_prompts(INDEX, want(template="hero_poster", aspect_ratio="4:5"))
    order = ids(found)
    assert order.index("FR-HERO") < order.index("HAND")
    assert next(f for f in found if f.row.id == "HAND").parts["people"] < 0


def test_real_estate_uses_only_prompts_about_property():
    found = find_prompts(INDEX, want(product="12 Example Street, House, Real Estate",
                                     job="profile image website thumbnail", require=("property",)))
    assert ids(found) == ["RE-THUMB"]


def test_k_and_nothing_when_nothing_fits():
    assert len(find_prompts(INDEX, want(template="hero_poster"), k=2)) == 2
    assert find_prompts(INDEX, want(job="zzz", product="qqq")) == []


def test_the_five_are_not_copies_of_one_idea():
    sheet = parse(
        "test_id,industry,category,templates,prompt\n"
        "A1,Fragrance,Hero product,hero_poster,A perfume bottle in a dark water splash with blue light.\n"
        "A2,Fragrance,Hero product,hero_poster,A perfume bottle in a dark water splash with blue light!\n"
        "B,Fragrance,Hero product,hero_poster,A perfume bottle on warm sandstone at golden hour.\n")
    found = find_prompts(Index(sheet), want(template="hero_poster"), k=2)
    assert sorted(ids(found)) in (["A1", "B"], ["A2", "B"])


def test_the_products_own_slot():
    # The owner chose "lifestyle": only the café row has it, so it leads. The best fit for
    # the product (a skincare row) still gets a place, even though its job is different.
    found = find_prompts(INDEX, want(product="Hydrating Serum, Skincare, Beauty & Wellness",
                                     job="instagram post poster social media feed lifestyle",
                                     template="lifestyle"), k=2)
    assert ids(found)[0] == "CAF-LIFE"
    assert found[1].row.industry == "Skincare"
    assert found[1].row.id != "SK-SALE"         # never a row pushed down on purpose


def test_why_says_what_matched():
    found = find_prompts(INDEX, want(template="hero_poster", aspect_ratio="4:5"))
    why = found[0].why()
    assert "≈fragrance" in why and "template" in why and "shape" in why


def test_the_teams_score_counts_a_little():
    sheet = parse("test_id,industry,category,templates,score,prompt\n"
                  "LOW,Fragrance,Hero product,hero_poster,1,A perfume bottle in a dark water splash.\n"
                  "HIGH,Fragrance,Hero product,hero_poster,5,A perfume bottle in a dark water splash.\n")
    found = find_prompts(Index(sheet), want(template="hero_poster"))
    assert ids(found) == ["HIGH", "LOW"]
