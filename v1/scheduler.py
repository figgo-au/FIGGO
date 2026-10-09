"""The worker that publishes approved posts when their time comes.

⚠ DEMO WORKER. Kalam's Phase 1 plan gives him the production scheduler. This is the
minimum needed to test end to end, written to the same rules so it can be swapped out:
- we hold the calendar and call publishNow when a post is due (never scheduledFor)
- a post is claimed atomically before publishing, so it can't go out twice
- retryable failures go back to "scheduled" and are tried again, up to MAX_PUBLISH_ATTEMPTS

Because it runs inside the dev server, a post only goes out if the server is running at
its time. If the server was down, overdue posts publish as soon as it comes back.
Status is polled, not pushed: Zernio's webhooks need a public URL, which a laptop
doesn't have.
"""

from __future__ import annotations

import logging
import threading
from pathlib import Path

import config
from campaigns.rules import instagram_text
from content import translate
from media import reels
from publishing import get_publisher, get_publisher_for
from store import worker_store

log = logging.getLogger(__name__)


def _english_for(post: dict, platform: str) -> str:
    if platform == "instagram":
        return instagram_text(post)
    if platform == "facebook":
        return post["facebook_post"]
    return post["google_business_post"]


def _text_for(post: dict, platform: str) -> str:
    """What to publish: the English, or the translation the owner chose (content/translate.py)."""
    return translate.text_for(post, platform, _english_for(post, platform))


def _overall(results: dict) -> tuple[str, str | None]:
    statuses = [r["status"] for r in results.values()]
    if any(s == "processing" for s in statuses):
        return "publishing", None
    if any(s == "published" for s in statuses):
        return "published", None
    if statuses and all(s == "skipped" for s in statuses):
        return "failed", "None of this post's platforms has a connected account."
    errors = "; ".join(f"{p}: {r['error']}" for p, r in results.items() if r.get("error"))
    return "failed", errors or "Publishing failed."


def _carousel_slides(post: dict) -> tuple[Path, ...]:
    """A carousel's slides after the cover, in order -- Instagram only; Facebook and Google
    get the cover alone. A slide file that's gone missing is dropped rather than failing the
    whole post."""
    spec = post.get("creative") or {}
    if spec.get("format") != "carousel":
        return ()
    return tuple(Path(x["path"]) for x in spec.get("slide_media") or []
                 if x.get("path") and Path(x["path"]).exists())


def publish_post(post_id: str, from_statuses: tuple[str, ...] = ("scheduled",)) -> dict | None:
    """Publish one post now. Returns the updated post, or None if another worker has it."""
    store = worker_store()
    post = store.claim_for_publishing(post_id, from_statuses)
    if post is None:
        return None
    publisher = get_publisher_for(post.get("business_id"))
    log.info("publishing %s (day %s, attempt %s) via %s", post_id, post["day"], post["attempts"], publisher.name)

    results = dict(post.get("results") or {})
    retry = False
    for platform in post["platforms"]:
        if results.get(platform, {}).get("status") in ("published", "processing"):
            continue                       # already done on an earlier attempt
        if not publisher.supports(platform):
            results[platform] = {"status": "skipped", "external_id": None, "url": None,
                                 "error": f"No {platform} account connected."}
            continue
        # A ready video (a reel made from photos, or the owner's own) goes to Instagram and
        # Facebook instead of the picture; Google Business keeps the picture.
        clip = reels.ready_video(post) if platform in ("instagram", "facebook") else None
        r = publisher.publish(platform=platform, text=_text_for(post, platform),
                              media_path=post["media_path"], idempotency_key=f"{post_id}-{platform}",
                              extra_media=_carousel_slides(post) if platform == "instagram" and not clip else (),
                              **({"video": clip} if clip else {}))
        results[platform] = r.as_dict()
        retry = retry or (r.status == "failed" and r.retryable)

    status, error = _overall(results)
    if status == "failed" and retry and post["attempts"] < config.MAX_PUBLISH_ATTEMPTS:
        # Back in the queue for the next tick. Platforms that succeeded are kept.
        return store.update_post(post_id, status="scheduled", results=results,
                                 error=f"Attempt {post['attempts']} failed, will retry: {error}")
    return store.update_post(post_id, status=status, results=results, error=error)


def refresh_in_flight() -> None:
    """Ask the publisher about posts it accepted but hadn't confirmed live."""
    store = worker_store()
    publisher = get_publisher()
    for post in store.posts_with_status("publishing"):
        results = dict(post.get("results") or {})
        changed = False
        for platform, r in results.items():
            if r.get("status") == "processing" and r.get("external_id"):
                fresh = publisher.refresh(platform=platform, external_id=r["external_id"])
                if fresh.status != "processing" or fresh.url:
                    results[platform] = {**r, **{k: v for k, v in fresh.as_dict().items() if v}}
                    changed = True
        if changed:
            status, error = _overall(results)
            store.update_post(post["id"], status=status, results=results, error=error)


def expire_overdue() -> None:
    """Move posts nobody approved in time to 'expired'.

    A post here failed no check of its own -- the owner simply never looked at it before
    its time came -- so it isn't 'failed', and it never publishes: the scheduler only
    picks up 'scheduled' posts. Without this it sat in 'awaiting_approval' forever, which
    is how real data showed four posts silently stuck with the dashboard still counting
    them as something the customer could act on.
    """
    store = worker_store()
    for post in store.overdue_unapproved():
        try:
            store.update_post(post["id"], status="expired")
        except Exception:
            log.exception("expiring %s crashed", post["id"])


def tick() -> None:
    for post in worker_store().due_posts():
        try:
            publish_post(post["id"])
        except Exception:
            log.exception("publishing %s crashed", post["id"])
    try:
        refresh_in_flight()
    except Exception:
        log.exception("refresh crashed")
    try:
        expire_overdue()
    except Exception:
        log.exception("expiring overdue posts crashed")


class Scheduler:
    def __init__(self, interval_s: int = config.SCHEDULER_INTERVAL_S) -> None:
        self.interval_s = interval_s
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="scheduler", daemon=True)
        self._thread.start()
        log.info("scheduler running every %ss", self.interval_s)

    def _run(self) -> None:
        while not self._stop.is_set():
            tick()
            self._stop.wait(self.interval_s)

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)
