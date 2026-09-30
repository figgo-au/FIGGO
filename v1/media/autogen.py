"""Where a post's background comes from, and generating them for a whole campaign.

One decision, used by every path that puts a picture behind a post -- the automatic pass
after a campaign saves, the agent's generate_post_image tool, and the "Regenerate photo"
button -- so the three can never disagree about what a listing post is allowed to show:

- **Listing-type posts** (campaigns/playbooks.REQUIRES_REAL_PHOTO) show a photo the
  customer uploaded, cycling through them by day. With none uploaded, and
  config.AI_LIFESTYLE_FOR_PROPERTY_POSTS on, they get an AI neighbourhood shot of the
  suburb -- never the house, which would mislead a buyer. Otherwise they keep the card.
- **Everything else** gets an AI image from the post's own image_brief (or a brief the
  customer supplied when regenerating) -- except a brief about the business itself (its
  team, office, shopfront or contact details), which gets the neighbourhood shot too.

Automatic generation runs on background threads after the campaign is saved: saving never
waits on a dozen image calls, and the calendar fills in as each one lands (the dashboard
refreshes every 10 seconds). A post whose generation fails simply keeps its text card.

    python -m media.autogen <business_id>          # backfill open posts still on their card
    python -m media.autogen <business_id> --all    # regenerate every open post's image
"""

from __future__ import annotations

import contextvars
import logging
import re
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image, UnidentifiedImageError

import config
from campaigns.playbooks import REQUIRES_REAL_PHOTO
from media import compositor, generator, uploads

log = logging.getLogger(__name__)

OPEN_STATUSES = ("awaiting_approval", "scheduled", "expired")
PARALLEL = 4   # image calls in flight at once, per campaign

# Briefs about the business itself -- its team, office, shopfront, contact details. An image
# model asked for these draws them regardless of any "no people, no text" instruction (seen
# live: a posed, invented "team", and a sign with a made-up address and 1800 number), and
# either one presented as a real business's is misleading. They get the neighbourhood instead.
_ABOUT_THE_BUSINESS = re.compile(
    r"\b(team|staff|office|shop ?front|storefront|contact details|headshots?|portraits?)\b", re.I)


class NoBackground(Exception):
    """There's nothing allowed to put behind this post; the message says why, in words fit
    for the customer or the agent. `reason` is one of "needs_photo", "bad_photo",
    "not_configured" -- for callers that map it to a status code."""

    def __init__(self, message: str, reason: str):
        super().__init__(message)
        self.reason = reason


def background_for(post: dict, campaign: dict, profile: dict, brief: str | None = None) -> Image.Image:
    """The picture to put behind `post`. Raises NoBackground when there isn't one it's
    allowed to use, and generator.GenerationError when a provider is set but fails."""
    if campaign["campaign_type"] in REQUIRES_REAL_PHOTO:
        photos = uploads.list_photos(campaign["id"])
        if photos:
            chosen = photos[(post.get("day", 1) - 1) % len(photos)]
            try:
                return Image.open(chosen["path"])
            except (OSError, UnidentifiedImageError) as exc:
                raise NoBackground(f"couldn't open the uploaded photo: {exc}", "bad_photo") from exc
        if not config.AI_LIFESTYLE_FOR_PROPERTY_POSTS:
            raise NoBackground(
                f"a {campaign['campaign_type']} post has to use a real photo of the property, "
                "not an AI image -- upload one or two photos of it first.", "needs_photo")
        img = _neighbourhood(profile)
    else:
        wanted = brief or post.get("image_brief") or post.get("angle", "")
        img = _neighbourhood(profile) if _ABOUT_THE_BUSINESS.search(wanted) \
            else generator.generate_background(wanted)
    if img is None:
        raise NoBackground("image generation isn't turned on for this account yet.", "not_configured")
    return img


def _neighbourhood(profile: dict) -> Image.Image | None:
    return generator.generate_background(
        generator.lifestyle_prompt(profile.get("suburb", ""), profile.get("state", "")),
        raw_prompt=True)


def refresh_image(post: dict, campaign: dict, profile: dict, store, *,
                  background: Image.Image) -> dict:
    """Recompose `post` over `background` under a fresh file name, point the post at it, and
    remove the file it replaces. A new name means a new URL, so a browser that already
    showed the old picture shows the new one instead of its cached copy."""
    # Read before update_post: the JSON store hands out its own dicts, so `post` may be the
    # very object the update rewrites.
    old = post.get("media_path")
    local_dt = datetime.fromisoformat(post["scheduled_at"]).astimezone(ZoneInfo(profile["timezone"]))
    path = compositor.render(post=post, business_name=profile["name"],
                             total_days=len(campaign["posts"]), local_dt=local_dt,
                             background=background, name=f"{post['id']}-{uuid.uuid4().hex[:8]}")
    updated = store.update_post(post["id"], media_path=str(path))
    if old and Path(old) != path and Path(old).parent == Path(config.MEDIA_DIR):
        Path(old).unlink(missing_ok=True)
    return updated


def still_on_its_card(post: dict) -> bool:
    """Only a campaign save draws the plain text card, and it names the file after the post;
    every background since has a suffixed name (see refresh_image)."""
    return not post.get("media_path") or Path(post["media_path"]).stem == post["id"]


def generate_for_campaign(business_id: str, campaign_id: str, *, only_missing: bool = False) -> int:
    """Give every open post in the campaign a generated background -- or, with
    `only_missing`, just the ones still on their text card. Returns how many got one. One
    post failing never stops the others -- it keeps its text card."""
    from business.profile import get_profile
    from store import get_store

    if not generator.is_enabled():
        return 0
    store = get_store(business_id)
    campaign = store.get_campaign(campaign_id)
    if campaign is None:
        return 0
    profile = get_profile(business_id)

    def one(post: dict) -> bool:
        try:
            refresh_image(post, campaign, profile, store,
                          background=background_for(post, campaign, profile))
            return True
        except (NoBackground, generator.GenerationError) as exc:
            log.warning("no image for %s (day %s): %s", post["id"], post.get("day"), exc)
        except Exception:                        # never let one post take the batch down
            log.exception("image generation for %s crashed", post["id"])
        return False

    todo = [p for p in campaign["posts"] if p["status"] in OPEN_STATUSES
            and (still_on_its_card(p) or not only_missing)]
    with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
        done = sum(pool.map(one, todo))
    log.info("generated %d/%d images for campaign %s", done, len(todo), campaign_id)
    return done


def start(business_id: str, campaign_id: str) -> None:
    """Run generate_for_campaign on a background thread, carrying the caller's context --
    the request's identity travels in a ContextVar, and a bare thread would see none."""
    if not (config.AUTO_GENERATE_IMAGES and generator.is_enabled()):
        return
    context = contextvars.copy_context()
    threading.Thread(target=lambda: context.run(generate_for_campaign, business_id, campaign_id),
                     name=f"images-{campaign_id}", daemon=True).start()


if __name__ == "__main__":        # backfill; see the module docstring
    import sys

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    from store import get_store

    bid = sys.argv[1]
    redo_all = "--all" in sys.argv[2:]
    for c in get_store(bid).list_campaigns():
        n = generate_for_campaign(bid, c["id"], only_missing=not redo_all)
        print(c["title"], "->", n, "images")
