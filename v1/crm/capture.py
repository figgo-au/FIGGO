"""Lead capture from content: the reel's "Are you interested?" page, the link-in-bio hub,
and the enquiry form in the website widget.

Instagram doesn't let anyone put a form inside a native Reel, so the honest version of
"pop-up lead capture during reel viewing" is a hosted page: the reel (or post) plays, and a
few seconds in, an "Interested?" card asks for a name and a number. The link goes in the
bio, a story link sticker, or a DM -- the hub at /l/<business> lists every reel page.

Every enquiry becomes a contact (source reel_popup or link_hub) carrying which post and
which ad or UTM tags brought them, goes on the timeline, and rings the bell.
"""

from __future__ import annotations

import secrets

from crm import activity, contacts, routing, settings
from crm.repo import Repo
from crm.tables import CAPTURE_EVENTS, CAPTURE_PAGES

EVENT_KINDS = ("view", "popup", "submit", "chat_click", "call_click")
# What kind of page a lead came from, as a contact source, and how the timeline says it.
SOURCE_FOR_KIND = {"reel": "reel_popup", "link_hub": "link_hub", "site_widget": "website_widget"}
WHERE_FOR_SOURCE = {"link_hub": "the link-in-bio page", "website_widget": "your website"}


def _unique_slug(base: str) -> str:
    for _ in range(8):
        slug = f"{base}-{secrets.token_hex(2)}"
        if routing.page_for_slug(slug) is None:
            return slug
    return f"{base}-{secrets.token_hex(4)}"


def page_for_post(repo: Repo, post: dict) -> dict:
    """The reel page for a post (created on first ask)."""
    rows = repo.list(CAPTURE_PAGES, {"kind": "reel", "post_id": post["id"]}, limit=1)
    if rows:
        return rows[0]
    conf = settings.get(repo)
    return repo.insert(CAPTURE_PAGES, {
        "slug": _unique_slug(conf["public_slug"]), "kind": "reel", "post_id": post["id"],
        "title": (post.get("angle") or post.get("image_headline") or "")[:120],
        "question": conf["capture"]["popup_question"],
        "settings": {"delay_seconds": conf["capture"]["popup_delay_seconds"]},
    })


def hub(repo: Repo) -> dict:
    """The business's link-in-bio page (one per business, slug = its public slug)."""
    rows = repo.list(CAPTURE_PAGES, {"kind": "link_hub"}, limit=1)
    if rows:
        return rows[0]
    conf = settings.get(repo)
    slug = conf["public_slug"] if routing.page_for_slug(conf["public_slug"]) is None else _unique_slug(conf["public_slug"])
    return repo.insert(CAPTURE_PAGES, {"slug": slug, "kind": "link_hub", "title": None,
                                       "question": "Leave your details and we'll be in touch."})


def widget_page(repo: Repo, *, create: bool = True) -> dict | None:
    """The page behind the business's website widget (one per business): its opens and
    enquiries are counted here, and a lead from it is filed as from their website. Made the
    first time the widget is actually served, not when someone merely looks at settings."""
    rows = repo.list(CAPTURE_PAGES, {"kind": "site_widget"}, limit=1)
    if rows or not create:
        return rows[0] if rows else None
    conf = settings.get(repo)
    return repo.insert(CAPTURE_PAGES, {"slug": _unique_slug(f"{conf['public_slug']}-site"), "kind": "site_widget",
                                       "title": None, "question": "Leave your details and we'll be in touch."})


def record(repo: Repo, page: dict, kind: str, *, visitor: str | None = None, attribution: dict | None = None,
           contact_id: str | None = None) -> dict | None:
    if kind not in EVENT_KINDS:
        raise ValueError("unknown event")
    return repo.insert(CAPTURE_EVENTS, {"page_id": page["id"], "kind": kind, "visitor_key": (visitor or "")[:64] or None,
                                        "attribution": _clean_attr(attribution), "contact_id": contact_id})


def _clean_attr(attribution: dict | None) -> dict:
    return {k: str(v)[:200] for k, v in (attribution or {}).items()
            if isinstance(k, str) and (k.startswith("utm_") or k in ("gclid", "fbclid", "ref"))}


def capture_lead(repo: Repo, page: dict, *, name: str | None, phone: str | None, email: str | None,
                 message: str | None, consent: bool, visitor: str | None = None,
                 attribution: dict | None = None, post_title: str | None = None) -> dict:
    """An enquiry from a capture page: file the person, put it on their timeline, tell the team."""
    if not (contacts.to_e164(phone) if phone else None) and not contacts.clean_email(email):
        raise ValueError("Leave a phone number or an email so we can get back to you.")
    if phone and not contacts.to_e164(phone):
        raise ValueError("That phone number doesn't look right.")
    source = SOURCE_FOR_KIND.get(page["kind"], "link_hub")
    attr = _clean_attr(attribution)
    source_ref = {"page_id": page["id"], "post_id": page.get("post_id"), **attr}
    from business.profile import get_profile
    contact, created = contacts.find_or_create(repo, name=name, phone=phone, email=email, source=source,
                                               source_ref=source_ref, actor="customer",
                                               vertical=get_profile(repo.business_id).get("industry"))
    if not created:
        contacts.fill_gaps(repo, contact, name=name, phone=phone, email=email, actor="customer")
    if consent and not contact.get("marketing_consent"):
        contacts.update(repo, contact["id"], {"marketing_consent": True, "consent_source": source}, actor="customer")
    note = (message or "").strip()[:1000]
    where = (f"the reel “{post_title}”" if post_title else "a reel") if source == "reel_popup" else WHERE_FOR_SOURCE[source]
    activity.log(repo, kind="lead_captured", contact_id=contact["id"], actor="customer",
                 summary=f"Enquired from {where}" + (f": “{note[:200]}”" if note else ""),
                 ref_type="capture_page", ref_id=page["id"], payload={"message": note, **source_ref})
    who = (name or "").strip() or "Someone"
    activity.notify(repo, kind="lead_captured", title=f"New enquiry: {who}",
                    body=(note or f"Left their details on {where}.")[:300], contact_id=contact["id"],
                    ref_type="contact", ref_id=contact["id"])
    record(repo, page, "submit", visitor=visitor, attribution=attr, contact_id=contact["id"])
    return repo.get(contacts.CONTACTS, contact["id"])


def stats(repo: Repo, page_id: str) -> dict:
    out = {k: repo.count(CAPTURE_EVENTS, {"page_id": page_id, "kind": k}) for k in EVENT_KINDS}
    out["conversion"] = round(out["submit"] / out["view"], 3) if out["view"] else None
    return out


def pages(repo: Repo) -> list[dict]:
    return [{**p, "stats": stats(repo, p["id"])} for p in repo.list(CAPTURE_PAGES, order="-created_at", limit=100)]

