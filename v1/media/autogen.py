"""Where every post's picture comes from, and rendering it -- one decision used by every path
that touches a post's image: the automatic pass after a campaign saves, the agent's
generate_post_image tool, the "Regenerate photo" button, and a re-render after the owner
edits a headline or adds photos.

The pipeline (playbook section 21), per post:

1. **Creative spec** -- the post's family, headline, micro label and machine-facing scene
   (campaigns/creative.py; posts saved before the spec existed get a safe inferred one).
2. **Asset resolver** -- the best permitted source, in order: the campaign's own uploaded
   photos (offer, proof), the business's own photos (people, local), an AI illustration
   (local, advice -- never in a campaign about an actual property), else a designed brand
   graphic. Real always beats generated.
3. **Generation + visual QA** -- an AI image is checked by a vision model (media/qa.py);
   a failure is retried once with the reason as feedback, then the post becomes a graphic.
4. **Deterministic render** -- media/compositor.py sets every word, the logo and any
   disclosure ("AI-generated illustration", "Location shot").
5. **Provenance** -- what was used, from where, by which model, with the QA verdict, stored
   on the post (`creative.provenance`), and the normalised background kept on disk so a
   headline edit or a new logo re-renders for free.

Automatic generation runs on background threads after the campaign is saved: saving never
waits on image calls, and the calendar fills in as each lands. Until then -- and for good if
a post's family allows no picture -- the post is its brand graphic.

    python -m media.autogen <business_id>          # fill open posts still on a graphic
    python -m media.autogen <business_id> --all    # re-resolve every open post's picture
"""

from __future__ import annotations

import contextvars
import logging
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, UnidentifiedImageError

import brand
import config
from campaigns import creative as policy
from media import compositor, enhance, generator, qa, rules, uploads

log = logging.getLogger(__name__)

OPEN_STATUSES = ("awaiting_approval", "scheduled", "expired")
PARALLEL = 4   # image calls in flight at once, per campaign


class NoBackground(Exception):
    """There's nothing allowed to put behind this post; the message says why, in words fit
    for the customer or the agent. `reason` is one of "needs_photo", "bad_photo",
    "not_configured", "qa_failed" -- for callers that map it to a status code."""

    def __init__(self, message: str, reason: str):
        super().__init__(message)
        self.reason = reason


@dataclass
class Picture:
    """A resolved background: the image, where it came from, and its paper trail."""
    image: Image.Image | None
    source: str                      # customer_photo | business_photo | ai_generated | graphic
    provenance: dict = field(default_factory=dict)


# --- resolving the picture ------------------------------------------------------------------


def _open(path: str) -> Image.Image:
    try:
        img = Image.open(path)
        img.load()
        return img
    except (OSError, UnidentifiedImageError) as exc:
        raise NoBackground(f"couldn't open the uploaded photo: {exc}", "bad_photo") from exc


def _photo_set(post: dict, campaign: dict, profile: dict, family: str) -> tuple[list[dict], str]:
    """The real photos this post may draw from, and what kind of source they are. A photo
    uploaded in answer to this post's own request comes first, whatever the family; then
    the family's own sources (creative.REAL_SOURCES)."""
    campaign_photos = uploads.list_photos(campaign["id"]) if campaign.get("id") else []
    mine = [x for x in campaign_photos if x.get("post_id") == post.get("id")]
    if mine:
        return mine, "customer_photo" if family in ("offer", "proof") else "business_photo"
    kinds = policy.REAL_SOURCES.get(family, ())
    if "campaign" in kinds:
        return [x for x in campaign_photos if not x.get("post_id")], "customer_photo"
    if kinds:
        return brand.photos_of(campaign.get("business_id") or profile.get("id", ""), tuple(kinds),
                               suburb=profile.get("suburb", "")), "business_photo"
    return [], ""


def _open_real(asset: dict) -> Image.Image:
    """A real photo, with the lighting-only correction applied (media/enhance.py)."""
    img = _open(asset["path"])
    return enhance.lighting(img) if config.PHOTO_ENHANCE else img


def _real_photo(post: dict, campaign: dict, profile: dict, family: str, *,
                rotate: bool = False) -> Picture | None:
    """The real photo this post may use, cycling through the set by day so consecutive
    posts don't repeat one. `rotate` (an explicit regenerate) moves past the photo the post
    already shows, so the button visibly does something when there's more than one."""
    photos, source = _photo_set(post, campaign, profile, family)
    if not photos:
        return None
    ids = [x["id"] for x in photos]
    index = (int(post.get("day") or 1) - 1) % len(photos)
    current = ((post.get("creative") or {}).get("provenance") or {}).get("asset_id")
    if rotate and len(photos) > 1 and current in ids:
        index = (ids.index(current) + 1) % len(photos)
    chosen = photos[index]
    return Picture(_open_real(chosen), source,
                   {"source": source, "asset_id": chosen["id"],
                    "asset_kind": chosen.get("kind", "campaign"),
                    "suburb": chosen.get("suburb", ""),
                    "enhanced": "lighting only" if config.PHOTO_ENHANCE else None})


def _ai_picture(post: dict, spec: dict, profile: dict, layout: str, brief: str | None) -> Picture:
    scene = (brief or spec.get("image_prompt") or post.get("angle") or "").strip()
    if not scene:
        raise NoBackground("this post has no scene to illustrate.", "needs_photo")
    industry = profile.get("industry") or "real_estate"
    composition = policy.COMPOSITION_HINTS.get(layout, "")
    attempts, feedback = [], ""
    for _ in range(2):                    # one retry, with what was wrong as feedback
        prompt = generator.build_prompt(scene, industry=industry, composition=composition,
                                        feedback=feedback)
        made = generator.generate(prompt)
        if made is None:
            raise NoBackground("image generation isn't turned on for this account yet.",
                               "not_configured")
        verdict = qa.check(made.image, layout=layout, industry=industry)
        attempts.append({"model": made.model, "seconds": made.seconds, "usage": made.usage,
                         "qa": verdict.as_dict()})
        if verdict.passed:
            return Picture(made.image, "ai_generated", {
                "source": "ai_generated", "provider": made.provider, "model": made.model,
                "prompt": prompt, "scene": scene, "attempts": attempts,
                "qa": verdict.as_dict()})
        feedback = verdict.reason
        log.info("image for %s failed its check (%s); %s", post.get("id"), verdict.reason,
                 "retrying" if len(attempts) < 2 else "using a graphic")
    raise NoBackground(f"the generated image didn't pass its check twice ({feedback}).",
                       "qa_failed")


def resolve(post: dict, campaign: dict, profile: dict, *, brief: str | None = None,
            allow_ai: bool = True, rotate: bool = False) -> tuple[Picture, str]:
    """The picture this post should use and the layout to set it in. Real photos first; an
    AI illustration only where policy allows it; otherwise a brand graphic (image None).

    A `brief` is an explicit request for a particular picture (the owner's or the agent's):
    where an illustration is allowed it's honoured over the real photos, and where it isn't
    it's ignored. Raises NoBackground only for a failure worth telling someone about (a
    broken upload, a failed generation) -- "no picture is allowed here" is a graphic, not an
    error."""
    spec = policy.creative_of(post, campaign["campaign_type"])
    family = spec.get("family", "advice")
    ai_family = allow_ai and policy.ai_allowed(family, campaign["campaign_type"])
    may_ai = ai_family and generator.is_enabled()
    if brief and ai_family and not may_ai:
        raise NoBackground("image generation isn't turned on for this account yet.",
                           "not_configured")
    if brief and may_ai:
        layout = _layout(post, campaign, photo=True)
        return _ai_picture(post, spec, profile, layout, brief), layout
    if spec.get("visual") != "graphic" or brief:
        real = _real_photo(post, campaign, profile, family, rotate=rotate)
        if real is not None:
            return real, _layout(post, campaign, photo=True)
        if may_ai:
            layout = _layout(post, campaign, photo=True)
            return _ai_picture(post, spec, profile, layout, None), layout
    return Picture(None, "graphic", {"source": "graphic"}), _layout(post, campaign, photo=False)


def _layout(post: dict, campaign: dict, *, photo: bool) -> str:
    return policy.layout_for(post, photo=photo, siblings=campaign.get("posts"),
                             campaign_type=campaign["campaign_type"])


def why_no_picture(post: dict, campaign: dict) -> str:
    """For a post that resolved to a graphic: what would give it a photo, in the owner's
    terms -- shown in the UI and told to the agent."""
    spec = policy.creative_of(post, campaign["campaign_type"])
    family = spec.get("family")
    if spec.get("visual") == "graphic":
        return "This post is designed as a graphic."
    if policy.ai_allowed(family or "", campaign["campaign_type"]) and not generator.is_enabled():
        return "Image generation isn't turned on for this account yet."
    if family in ("offer", "proof"):
        return "Add photos of the property to this campaign and this post will use them."
    if family == "people":
        return "Add photos of your office or team in Brand & style and this post will use them."
    if family == "local":
        return "Add photos of your area in Brand & style and this post will use them."
    return "This post is designed as a graphic."


# --- rendering ---------------------------------------------------------------------------------


def _save_background(post: dict, img: Image.Image) -> str:
    """The normalised picture, kept so later re-renders never need it fetched or paid for
    again."""
    bg, _ = rules.normalize(img)
    folder = Path(config.MEDIA_DIR) / "backgrounds"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{post['id']}-{uuid.uuid4().hex[:8]}.jpg"
    bg.save(path, "JPEG", quality=92)
    return str(path)


def _replace_file(old: str | None, new: str, folder: Path) -> None:
    if old and Path(old) != Path(new) and Path(old).parent == folder:
        Path(old).unlink(missing_ok=True)


def _render(post: dict, campaign: dict, profile: dict, picture: Picture,
            layout: str) -> tuple[dict, Path]:
    """Render `post` with `picture` in `layout` -- and, for a carousel, its slides: the
    creative to store and the new cover file."""
    spec = dict(policy.creative_of(post, campaign["campaign_type"]))
    family = spec.get("family", "")
    labels = policy.labels_for(source=picture.source, family=family,
                               campaign_type=campaign["campaign_type"])
    if not config.AI_IMAGE_LABEL:
        labels = [x for x in labels if x != policy.AI_LABEL]
    style = brand.style_for(campaign.get("business_id") or profile.get("id", ""), profile)

    spec.update(layout=layout, source=picture.source, labels=labels,
                provenance={**picture.provenance,
                            "rendered_at": datetime.now(timezone.utc).isoformat()})
    spec["background_path"] = (_save_background(post, picture.image)
                               if picture.image is not None else None)
    spec["why_no_picture"] = why_no_picture(post, campaign) if picture.image is None else None
    if spec.get("photo_request_status") == "open" and picture.source in ("customer_photo",
                                                                          "business_photo"):
        spec["photo_request_status"] = "fulfilled"
    path = compositor.render(post={**post, "creative": spec}, style=style,
                             background=picture.image, layout=layout, labels=labels,
                             name=f"{post['id']}-{uuid.uuid4().hex[:8]}")
    spec["slide_media"] = _render_slides(post, spec, campaign, profile, style, picture)
    return spec, path


def _render_slides(post: dict, spec: dict, campaign: dict, profile: dict, style: dict,
                   cover: Picture) -> list[dict]:
    """A carousel's slides after the cover. A slide that asks for a photo gets the next real
    photo the cover isn't already showing -- never an illustration, and never the same photo
    twice; with none left, it's a designed text slide."""
    slides = spec.get("slides") or []
    if spec.get("format") != "carousel" or not slides:
        return []
    family = spec.get("family", "")
    photos, source = _photo_set(post, campaign, profile, family)
    available = [x for x in photos if x["id"] != cover.provenance.get("asset_id")]
    total, out, k = 1 + len(slides), [], 0
    for index, slide in enumerate(slides, start=2):
        asset = None
        if slide.get("picture") == "photo" and k < len(available):
            asset, k = available[k], k + 1
        bg = _open_real(asset) if asset else None
        slide_labels = (policy.labels_for(source=source, family=family,
                                          campaign_type=campaign["campaign_type"]) if bg else [])
        path = compositor.render_slide(slide=slide, index=index, total=total, style=style,
                                       background=bg, labels=slide_labels,
                                       name=f"{post['id']}-s{index}-{uuid.uuid4().hex[:8]}")
        out.append({"path": str(path), "source": source if bg else "graphic",
                    "asset_id": asset["id"] if asset else None})
    return out


def first_render(post: dict, campaign: dict, profile: dict) -> dict:
    """A brand-new post's first image, before it has ever been saved: its brand graphic,
    shown until (and unless) a picture is resolved for it. Returns the fields to store."""
    spec, path = _render(post, campaign, profile, Picture(None, "graphic", {"source": "graphic"}),
                         _layout(post, campaign, photo=False))
    return {"media_path": str(path), "creative": spec}


def apply(post: dict, campaign: dict, profile: dict, store, picture: Picture, layout: str) -> dict:
    """Render `post` with `picture` in `layout`, record the creative and its provenance on
    the post, and remove the files it replaces. A fresh file name each time means a fresh
    URL, so a browser that already showed the old picture shows the new one."""
    old_media = post.get("media_path")
    old_spec = post.get("creative") or {}
    old_bg = old_spec.get("background_path")
    spec, path = _render(post, campaign, profile, picture, layout)
    updated = store.update_post(post["id"], media_path=str(path), creative=spec)
    _replace_file(old_media, str(path), Path(config.MEDIA_DIR))
    _replace_file(old_bg, spec["background_path"] or "", Path(config.MEDIA_DIR) / "backgrounds")
    new_slides = {x["path"] for x in spec.get("slide_media") or []}
    for old in old_spec.get("slide_media") or []:
        if old.get("path") not in new_slides:
            _replace_file(old.get("path"), "", Path(config.MEDIA_DIR))
    return updated


def rerender(post: dict, campaign: dict, profile: dict, store) -> dict:
    """Recompose with the picture the post already has -- after a headline edit, a new logo
    or new brand colours. Free and instant: nothing is fetched or generated."""
    spec = policy.creative_of(post, campaign["campaign_type"])
    bg_path = spec.get("background_path")
    image = None
    if bg_path and Path(bg_path).exists():
        image = _open(bg_path)
    source = spec.get("source") if image is not None else "graphic"
    layout = spec.get("layout") or _layout(post, campaign, photo=image is not None)
    picture = Picture(image, source or "graphic", spec.get("provenance") or {"source": "graphic"})
    return apply(post, campaign, profile, store, picture, layout)


def refresh(post: dict, campaign: dict, profile: dict, store, *, brief: str | None = None,
            allow_ai: bool = True, rotate: bool = False) -> dict:
    """Resolve the picture afresh and render it. Raises NoBackground for a real failure."""
    picture, layout = resolve(post, campaign, profile, brief=brief, allow_ai=allow_ai,
                              rotate=rotate)
    return apply(post, campaign, profile, store, picture, layout)


# --- whole campaigns -------------------------------------------------------------------------------


def on_graphic(post: dict) -> bool:
    """Still showing a brand graphic (or never rendered with a creative at all)."""
    spec = post.get("creative") or {}
    return spec.get("source", "graphic") == "graphic"


def generate_for_campaign(business_id: str, campaign_id: str, *, only_missing: bool = False,
                          families: tuple[str, ...] | None = None) -> int:
    """Give every open post in the campaign the best picture it's allowed -- or, with
    `only_missing`, just the ones still on a graphic, and with `families`, just those
    families (after the owner adds office photos, say). Returns how many now have a
    picture. One post failing never stops the others -- it stays a graphic."""
    from business.profile import get_profile
    from store import get_store

    store = get_store(business_id)
    campaign = store.get_campaign(campaign_id)
    if campaign is None:
        return 0
    profile = get_profile(business_id)

    def wanted(p: dict) -> bool:
        if p["status"] not in OPEN_STATUSES:
            return False
        if only_missing and not on_graphic(p):
            return False
        fam = policy.creative_of(p, campaign["campaign_type"]).get("family")
        return families is None or fam in families

    def one(post: dict) -> bool:
        try:
            picture, layout = resolve(post, campaign, profile)
            if picture.image is None and on_graphic(post) and post.get("creative"):
                return False                     # already the graphic it would become
            updated = apply(post, campaign, profile, store, picture, layout)
            return (updated.get("creative") or {}).get("source") != "graphic"
        except (NoBackground, generator.GenerationError) as exc:
            log.warning("no picture for %s (day %s): %s", post["id"], post.get("day"), exc)
        except Exception:                        # never let one post take the batch down
            log.exception("picture for %s crashed", post["id"])
        return False

    todo = [p for p in campaign["posts"] if wanted(p)]
    with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
        done = sum(pool.map(one, todo))
    log.info("pictures for %d/%d posts in campaign %s", done, len(todo), campaign_id)
    return done


def generate_for_business(business_id: str, *, families: tuple[str, ...]) -> int:
    """After the owner adds brand photos: fill every campaign's open posts of those
    families that are still on a graphic. Uses only what's now available -- this is about
    real photos arriving, so it never starts new AI generations."""
    from store import get_store

    total = 0
    for c in get_store(business_id).list_campaigns():
        total += generate_for_campaign(business_id, c["id"], only_missing=True, families=families)
    return total


def start(business_id: str, campaign_id: str) -> None:
    """Run generate_for_campaign on a background thread, carrying the caller's context --
    the request's identity travels in a ContextVar, and a bare thread would see none."""
    if not config.AUTO_GENERATE_IMAGES:
        return
    _background(generate_for_campaign, business_id, campaign_id, name=f"images-{campaign_id}")


def rerender_business(business_id: str) -> int:
    """Redraw every open post that was rendered under the creative system -- after a new
    logo or new brand colours. Free: each keeps its own picture. Posts from before the
    creative system kept no separate background, so they're left exactly as they are rather
    than lose a picture that can't be recovered."""
    from business.profile import get_profile
    from store import get_store

    store = get_store(business_id)
    profile = get_profile(business_id)
    done = 0
    for campaign in store.list_campaigns():
        for post in campaign["posts"]:
            spec = post.get("creative") or {}
            if post["status"] not in OPEN_STATUSES or not spec.get("layout"):
                continue
            try:
                rerender(post, campaign, profile, store)
                done += 1
            except Exception:
                log.exception("re-render of %s failed", post["id"])
    return done


def refresh_post(business_id: str, post_id: str) -> dict | None:
    """Re-resolve one post's picture from scratch -- after the agent reworks a day (a new
    family, scene or visual can change what it may show). A failure leaves it as it was."""
    from business.profile import get_profile
    from store import get_store

    store = get_store(business_id)
    post = store.get_post(post_id)
    if post is None or post["status"] not in OPEN_STATUSES:
        return None
    campaign = store.get_campaign(post["campaign_id"])
    try:
        return refresh(post, campaign, get_profile(business_id), store)
    except (NoBackground, generator.GenerationError) as exc:
        log.warning("refresh of %s failed: %s", post_id, exc)
        return None


def start_post_refresh(business_id: str, post_id: str) -> None:
    _background(refresh_post, business_id, post_id, name=f"post-refresh-{post_id}")


def start_business_fill(business_id: str, families: tuple[str, ...]) -> None:
    _background(generate_for_business, business_id, families=families,
                name=f"brand-fill-{business_id}")


def start_business_rerender(business_id: str) -> None:
    _background(rerender_business, business_id, name=f"brand-rerender-{business_id}")


def start_campaign_fill(business_id: str, campaign_id: str, families: tuple[str, ...]) -> None:
    """After new photos arrive for one campaign: its posts of these families re-pick from
    the full set, so consecutive days show different photos."""
    _background(generate_for_campaign, business_id, campaign_id, families=families,
                name=f"photo-fill-{campaign_id}")


def _background(fn, *args, name: str, **kwargs) -> None:
    context = contextvars.copy_context()
    threading.Thread(target=lambda: context.run(fn, *args, **kwargs), name=name,
                     daemon=True).start()


if __name__ == "__main__":        # backfill; see the module docstring
    import sys

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    from store import get_store

    bid = sys.argv[1]
    redo_all = "--all" in sys.argv[2:]
    for c in get_store(bid).list_campaigns():
        n = generate_for_campaign(bid, c["id"], only_missing=not redo_all)
        print(c["title"], "->", n, "with pictures")
