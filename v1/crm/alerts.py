"""Listing alerts: when a listing goes up (or comes back on the market), tell the people who
said they were looking for exactly that.

Who gets one:
- they told us what they want (contact.interest, written by the AI's register_interest or by
  staff): buying or renting, and optionally suburbs, bedrooms and a budget, matched with the
  same rules as the AI's search (crm/listings.passes);
- they agreed to hear about new listings (marketing_consent) and haven't said STOP;
- they're still looking (not marked won or lost).

How it reaches them: Instagram, Facebook and WhatsApp only let a business message someone
within 24 hours of their last message. Inside that window the alert is sent in the same
thread; outside it, nothing automated is allowed, so the alert becomes a task for a person
to ring or text them. Web chat can't be messaged later at all. Either way the contact's
timeline says what happened.

Idempotent by construction: one alert per listing per person, enforced by a unique key, so
editing a listing or pressing "Notify matches" twice never sends anything twice.

Sample data is kept apart: a sample listing only matches sample contacts and a real listing
only real ones (except in the open-mode demo agency, which has nothing but samples), and a
sample contact is never messaged through a live channel.
"""

from __future__ import annotations

import logging

from crm import activity, conversations, settings
from crm.listings import Filters, passes
from crm.repo import Conflict, Repo
from crm.tables import CONNECTIONS, CONTACTS, CONVERSATIONS, LISTING_ALERTS, LISTINGS

log = logging.getLogger(__name__)

DM_CHANNELS = ("instagram_dm", "facebook_dm", "whatsapp")
TRIGGERS = ("new_listing", "back_on_market", "manual")
STATUSES = {"sent": "Sent", "task": "To call", "done": "Done", "skipped": "Skipped", "failed": "Not sent"}
MAX_PER_RUN = 100


def wants(contact: dict) -> Filters | None:
    """What this person is looking for, as search filters (None if they haven't said)."""
    interest = contact.get("interest") or {}
    kind = interest.get("listing_type")
    if kind not in ("for_sale", "for_rent"):
        return None

    def num(key):
        try:
            return int(interest[key]) if interest.get(key) not in (None, "") else None
        except (TypeError, ValueError):
            return None

    suburbs = interest.get("suburbs") or []
    if isinstance(suburbs, str):
        suburbs = [s for s in suburbs.split(",") if s.strip()]
    return Filters(listing_type=kind, suburbs=[str(s) for s in suburbs][:20], min_beds=num("beds_min"),
                   max_price=num("budget_max") if kind == "for_sale" else num("rent_max_pw"))


def consent_problem(contact: dict) -> str | None:
    if contact.get("opted_out_at"):
        return "Asked not to be messaged"
    if not contact.get("marketing_consent"):
        return "Hasn't agreed to hear about new listings"
    if contact.get("stage") in ("won", "lost"):
        return "No longer looking"
    return None


def matches(repo: Repo, listing: dict) -> list[dict]:
    """Everyone whose stated interest fits this listing, consent or not (the UI shows both:
    who'll be told, and who would be if they'd agreed)."""
    from business.profile import DEMO_BUSINESS
    out = []
    probe = {**listing, "status": "available"}          # match on what it is, whatever its status now
    if listing.get("is_sample"):
        where = {"is_sample": True}
    else:
        where = {} if repo.business_id == DEMO_BUSINESS["id"] else {"is_sample": False}
    for contact in repo.list(CONTACTS, where or None, order="-last_activity_at", limit=5000):
        f = wants(contact)
        if f is None or not passes(probe, f):
            continue
        out.append({"contact": contact, "problem": consent_problem(contact)})
    return out


def _open_thread(repo: Repo, contact_id: str) -> dict | None:
    """The most recent DM thread with this person that can still be messaged for free."""
    threads = repo.list(CONVERSATIONS, {"contact_id": contact_id, "channel__in": list(DM_CHANNELS)},
                        order="-last_inbound_at", limit=10)
    for conv in threads:
        if not conv.get("is_test") and conversations.can_reply_free(conv):
            return conv
    return None


def message_for(listing: dict, contact: dict) -> str:
    first = (contact.get("name") or "").split(" ")[0]
    hi = f"Hi {first}, " if first and first not in ("Unknown", "Website", "Test") else "Hi, "
    what = "for sale" if listing["type"] == "for_sale" else "for rent"
    rooms = f"{listing['beds']} bed, {listing['baths']} bath" + (f", {listing['parking']} car" if listing["parking"] else "")
    lines = [f"{hi}a new listing {what} that matches what you're after: {listing['address']}. {rooms}."]
    if listing.get("headline"):
        lines.append(listing["headline"].rstrip(".") + ".")
    if listing.get("price_text"):
        lines.append(("Rent: " if listing["type"] == "for_rent" else "Price guide: ") + listing["price_text"] + ".")
    if listing.get("open_home"):
        lines.append(f"Inspection: {listing['open_home']}.")
    lines.append("Would you like to book a time to see it? (Reply STOP and we won't send these.)")
    return " ".join(lines)


def _live_channel_ok(contact: dict) -> bool:
    from channels import get_messenger
    return not contact.get("is_sample") or get_messenger().name == "dryrun"


def run(repo: Repo, listing_id: str, *, trigger: str = "manual") -> dict:
    """Alert everyone who should hear about this listing and hasn't yet. Returns counts."""
    listing = repo.get(LISTINGS, listing_id)
    if listing is None:
        raise KeyError(listing_id)
    counts = {"matched": 0, "sent": 0, "tasks": 0, "already": 0, "no_consent": 0, "disabled": False}
    if listing["status"] != "available":
        return counts
    if not settings.get(repo).get("alerts", {}).get("listing_matches", True):
        counts["disabled"] = True
        return counts
    from channels import ingest
    tasks: list[str] = []
    for m in matches(repo, listing)[:MAX_PER_RUN]:
        contact = m["contact"]
        counts["matched"] += 1
        if m["problem"]:
            counts["no_consent"] += 1
            continue
        try:
            alert = repo.insert(LISTING_ALERTS, {"listing_id": listing_id, "contact_id": contact["id"],
                                                 "trigger": trigger if trigger in TRIGGERS else "manual",
                                                 "status": "task",
                                                 "is_sample": bool(listing.get("is_sample") or contact.get("is_sample"))})
        except Conflict:
            counts["already"] += 1
            continue
        text = message_for(listing, contact)
        thread = _open_thread(repo, contact["id"]) if _live_channel_ok(contact) else None
        if thread is not None:
            connection = repo.get(CONNECTIONS, thread["connection_id"]) if thread.get("connection_id") else None
            msg = ingest.deliver(repo, thread, text, author="ai", connection=connection,
                                 meta={"kind": "listing_alert", "listing_id": listing_id})
            if msg["delivery"] in ("sent", "dryrun"):
                repo.update(LISTING_ALERTS, alert["id"], status="sent", channel=thread["channel"],
                            conversation_id=thread["id"], message=text, sent_at=msg["at"])
                activity.log(repo, kind="alert", contact_id=contact["id"], actor="ai", ref_type="listing",
                             ref_id=listing_id, summary=f"Told about {listing['address']} "
                             f"({thread['channel'].replace('_dm', '').replace('_', ' ').title()})",
                             is_sample=bool(contact.get("is_sample")))
                counts["sent"] += 1
                continue
            reason = msg.get("error") or "The message couldn't be sent"
        else:
            reason = ("No chat that can be messaged right now (Instagram, Facebook and WhatsApp only allow "
                      "it within 24 hours of their last message)")
        repo.update(LISTING_ALERTS, alert["id"], status="task", reason=reason[:300], message=text,
                    channel="phone" if contact.get("phone_e164") else ("email" if contact.get("email") else None))
        activity.log(repo, kind="alert", contact_id=contact["id"], actor="system", ref_type="listing",
                     ref_id=listing_id, summary=f"To do: let them know about {listing['address']}",
                     is_sample=bool(contact.get("is_sample")))
        counts["tasks"] += 1
        tasks.append(contact.get("name") or "a contact")
    if counts["sent"] or tasks:
        bits = []
        if counts["sent"]:
            bits.append(f"{counts['sent']} told by message")
        if tasks:
            bits.append(f"{len(tasks)} to call: {', '.join(tasks[:4])}{'…' if len(tasks) > 4 else ''}")
        activity.notify(repo, kind="alert", title=f"{listing['address']}: {counts['sent'] + len(tasks)} interested "
                        f"{'person' if counts['sent'] + len(tasks) == 1 else 'people'}",
                        body="; ".join(bits), ref_type="listing", ref_id=listing_id,
                        is_sample=bool(listing.get("is_sample")))
    log.info("listing alerts for %s: %s", listing_id, counts)
    return counts


def mark(repo: Repo, alert_id: str, status: str) -> dict:
    """Staff close the loop on a task: done (they called) or skipped."""
    if status not in ("done", "skipped", "task"):
        raise ValueError("status must be done, skipped or task")
    alert = repo.get(LISTING_ALERTS, alert_id)
    if alert is None:
        raise KeyError(alert_id)
    row = repo.update(LISTING_ALERTS, alert_id, status=status)
    if status == "done":
        listing = repo.get(LISTINGS, alert["listing_id"]) or {}
        activity.log(repo, kind="alert", contact_id=alert["contact_id"], actor="staff", ref_type="listing",
                     ref_id=alert["listing_id"], summary=f"Told about {listing.get('address', 'a listing')}")
    return row


def trigger_for(previous_status: str | None) -> str | None:
    """Which status changes are news worth an alert."""
    if previous_status is None:
        return "new_listing"
    if previous_status in ("draft",):
        return "new_listing"
    if previous_status in ("under_offer", "withdrawn", "sold", "leased"):
        return "back_on_market"
    return None
