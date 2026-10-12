"""Per-business CRM settings: opening hours, booking rules, the AI front desk, languages,
the numbers the revenue report needs, and the public slug for hosted pages.

Stored as one jsonb document per business (business_settings), read merged over defaults,
so adding a setting never needs a migration and an old row always reads complete.
"""

from __future__ import annotations

import copy
import re
import uuid

from business.profile import get_profile
from crm.repo import Conflict, Repo
from crm.tables import SETTINGS

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")

# What a business can be booked for, by industry. Each kind: label, minutes, and whether a
# customer can book it themselves through the AI (a valuation visit needs a human to agree).
BOOKING_KINDS: dict[str, list[dict]] = {
    "real_estate": [
        {"id": "inspection", "label": "Private inspection", "minutes": 30, "self_book": True},
        {"id": "appraisal", "label": "Property appraisal", "minutes": 60, "self_book": True},
        {"id": "callback", "label": "Call back", "minutes": 15, "self_book": True},
    ],
    "trades": [
        {"id": "quote", "label": "On-site quote", "minutes": 60, "self_book": True},
        {"id": "callback", "label": "Call back", "minutes": 15, "self_book": True},
    ],
    "beauty": [
        {"id": "appointment", "label": "Appointment", "minutes": 60, "self_book": True},
        {"id": "consult", "label": "Consultation", "minutes": 20, "self_book": True},
    ],
    "fitness": [
        {"id": "trial", "label": "Trial session", "minutes": 45, "self_book": True},
        {"id": "consult", "label": "Intro chat", "minutes": 20, "self_book": True},
    ],
    "professional": [
        {"id": "consult", "label": "Consultation", "minutes": 30, "self_book": True},
        {"id": "callback", "label": "Call back", "minutes": 15, "self_book": True},
    ],
    "restaurant": [
        {"id": "table", "label": "Table booking", "minutes": 90, "self_book": True},
        {"id": "callback", "label": "Call back", "minutes": 15, "self_book": True},
    ],
    "cafe": [
        {"id": "table", "label": "Table booking", "minutes": 60, "self_book": True},
        {"id": "callback", "label": "Call back", "minutes": 15, "self_book": True},
    ],
}
_GENERIC_KINDS = [
    {"id": "appointment", "label": "Appointment", "minutes": 30, "self_book": True},
    {"id": "callback", "label": "Call back", "minutes": 15, "self_book": True},
]

LANGUAGES: dict[str, str] = {
    "en": "English", "hi": "Hindi", "pa": "Punjabi", "ur": "Urdu", "te": "Telugu",
    "ta": "Tamil", "si": "Sinhala", "bn": "Bengali",
}


def defaults_for(industry: str | None) -> dict:
    weekday = [["09:00", "17:00"]]
    hospitality = industry in ("cafe", "restaurant")
    return {
        "hours": {
            **{d: (copy.deepcopy(weekday) if not hospitality else [["07:00", "15:00"]]) for d in DAYS[:5]},
            "sat": [["09:00", "13:00"]] if not hospitality else [["08:00", "14:00"]],
            "sun": [] if not hospitality else [["08:00", "14:00"]],
        },
        "booking": {
            "kinds": copy.deepcopy(BOOKING_KINDS.get(industry or "", _GENERIC_KINDS)),
            "slot_step_minutes": 15,
            "buffer_minutes": 15,       # gap kept free after each booking
            "lead_minutes": 120,        # nothing bookable sooner than this from now
            "horizon_days": 21,         # nor further out than this
        },
        "assistant": {
            "enabled": True,            # the AI answers web chat, DMs and calls
            "name": "",                 # what it calls itself; blank = "the team at <business>"
            "handover_note": "",        # who picks up when it escalates
            "extra_instructions": "",   # owner's own rules, e.g. "never quote prices for colour"
        },
        "languages": {"content": ["en"], "publish": "en"},
        "recovery": {"avg_job_value": None, "close_rate": None, "receptionist_monthly_cost": None},
        "followups": {"enabled": True, "first_after_hours": 4, "second_after_hours": 20},
        "capture": {"popup_delay_seconds": 6, "popup_question": "Interested? Leave your details and we'll be in touch."},
        # Real estate: message (or make a call task for) people whose interest fits a new listing.
        "alerts": {"listing_matches": True},
        # The chat bubble on the business's own website (routers/public.py, web/widget.js).
        # Off until the owner lists the sites it may appear on.
        # "enabled" is the chat bubble; "feed" is the latest-posts section (content/site_feed.py).
        # Both use the same script and the same list of websites.
        "widget": {"enabled": False, "allowed_domains": [], "label": "Chat with us", "position": "right",
                   "feed": {"enabled": False, "count": 6, "title": "Latest from us"}},
    }


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in (over or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40]
    return slug or "business"


def _row(repo: Repo) -> dict:
    row = repo.get(SETTINGS, repo.business_id)
    if row is not None:
        return row
    profile = get_profile(repo.business_id)
    base = _slugify(profile.get("name") or repo.business_id)
    for attempt in range(5):
        slug = base if attempt == 0 else f"{base}-{uuid.uuid4().hex[:4]}"
        if _slug_taken(slug, repo.business_id):
            continue
        try:
            return repo.insert(SETTINGS, {"id": repo.business_id, "public_slug": slug, "settings": {}})
        except Conflict:
            existing = repo.get(SETTINGS, repo.business_id)
            if existing is not None:
                return existing
    raise RuntimeError("could not reserve a public link for this business")


def _slug_taken(slug: str, business_id: str) -> bool:
    from crm import routing
    owner = routing.business_for_slug(slug)
    return owner is not None and owner != business_id


def get(repo: Repo) -> dict:
    """Settings merged over the industry defaults, plus the public slug."""
    row = _row(repo)
    profile = get_profile(repo.business_id)
    merged = _merge(defaults_for(profile.get("industry")), row.get("settings") or {})
    merged["public_slug"] = row.get("public_slug")
    return merged


def update(repo: Repo, patch: dict) -> dict:
    """Deep-merge a partial update. Only known top-level sections are accepted."""
    row = _row(repo)
    allowed = set(defaults_for(None))
    unknown = set(patch) - allowed
    if unknown:
        raise ValueError(f"unknown settings: {', '.join(sorted(unknown))}")
    _validate(patch)
    stored = _merge(row.get("settings") or {}, patch)
    # Lists replace rather than merge (a new set of opening hours, the booking kinds).
    for section, value in patch.items():
        if isinstance(value, dict):
            for key, inner in value.items():
                if isinstance(inner, list):
                    stored[section][key] = copy.deepcopy(inner)
    repo.update(SETTINGS, repo.business_id, settings=stored)
    return get(repo)


_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def _validate(patch: dict) -> None:
    hours = patch.get("hours")
    if hours is not None:
        for day, spans in hours.items():
            if day not in DAYS:
                raise ValueError(f"unknown day {day!r}")
            for span in spans:
                if len(span) != 2 or not all(_HHMM.match(t) for t in span) or span[0] >= span[1]:
                    raise ValueError(f"{day}: opening hours must be HH:MM-HH:MM with the end after the start")
    booking = patch.get("booking") or {}
    for kind in booking.get("kinds", []):
        if not kind.get("id") or not kind.get("label") or not 5 <= int(kind.get("minutes", 0)) <= 480:
            raise ValueError("each booking type needs an id, a label and 5-480 minutes")
    for key, lo, hi in (("buffer_minutes", 0, 240), ("lead_minutes", 0, 10080),
                        ("horizon_days", 1, 120), ("slot_step_minutes", 5, 120)):
        if key in booking and not lo <= int(booking[key]) <= hi:
            raise ValueError(f"{key} must be between {lo} and {hi}")
    langs = (patch.get("languages") or {}).get("content")
    if langs is not None:
        bad = [code for code in langs if code not in LANGUAGES]
        if bad or "en" not in langs:
            raise ValueError("languages must be from the supported list and include English")
    rec = patch.get("recovery") or {}
    if rec.get("close_rate") is not None and not 0 < float(rec["close_rate"]) <= 1:
        raise ValueError("close rate is a fraction between 0 and 1 (e.g. 0.3 for 30%)")
    for key in ("avg_job_value", "receptionist_monthly_cost"):
        if rec.get(key) is not None and float(rec[key]) < 0:
            raise ValueError(f"{key} can't be negative")
    widget = patch.get("widget")
    if widget is not None:
        _check_widget(widget)


# --- the website widget ---------------------------------------------------------------------

MAX_WIDGET_DOMAINS = 10
_LABEL = re.compile(r"^[^<>\n]{1,40}$")
_HOST = re.compile(r"^(?=.{1,253}$)[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*$")


def clean_domain(raw: str) -> str:
    """'https://www.Example.com.au/contact' -> 'www.example.com.au'. Raises on anything that
    isn't a plain site address (no wildcards, no IP ranges, no paths that matter)."""
    text = str(raw or "").strip().lower()
    text = re.sub(r"^[a-z][a-z0-9+.-]*://", "", text)
    host = re.split(r"[/?#]", text, maxsplit=1)[0].rsplit("@", 1)[-1].split(":", 1)[0].rstrip(".")
    if not host or not _HOST.match(host) or ("." not in host and host != "localhost"):
        raise ValueError(f"'{raw}' isn't a website address. Use something like example.com.au.")
    return host


def _check_widget(widget: dict) -> None:
    """Validate the widget section, normalising the domain list in place."""
    unknown = set(widget) - {"enabled", "allowed_domains", "label", "position", "feed"}
    if unknown:
        raise ValueError(f"unknown widget settings: {', '.join(sorted(unknown))}")
    if "allowed_domains" in widget:
        domains = widget["allowed_domains"]
        if not isinstance(domains, list):
            raise ValueError("allowed_domains is a list of website addresses")
        cleaned = list(dict.fromkeys(clean_domain(d) for d in domains if str(d or "").strip()))
        if len(cleaned) > MAX_WIDGET_DOMAINS:
            raise ValueError(f"list at most {MAX_WIDGET_DOMAINS} websites")
        widget["allowed_domains"] = cleaned
    if "label" in widget and not _LABEL.match(str(widget["label"] or "").strip()):
        raise ValueError("the button text is 1-40 characters, on one line")
    if "label" in widget:
        widget["label"] = str(widget["label"]).strip()
    if "position" in widget and widget["position"] not in ("right", "left"):
        raise ValueError("position is 'right' or 'left'")
    if "enabled" in widget and not isinstance(widget["enabled"], bool):
        raise ValueError("enabled is true or false")
    if "feed" in widget:
        _check_feed(widget["feed"])


def _check_feed(feed: dict) -> None:
    if not isinstance(feed, dict):
        raise ValueError("feed settings are an object")
    unknown = set(feed) - {"enabled", "count", "title"}
    if unknown:
        raise ValueError(f"unknown feed settings: {', '.join(sorted(unknown))}")
    if "enabled" in feed and not isinstance(feed["enabled"], bool):
        raise ValueError("feed enabled is true or false")
    if "count" in feed and (isinstance(feed["count"], bool) or not isinstance(feed["count"], int) or not 1 <= feed["count"] <= 12):
        raise ValueError("show between 1 and 12 posts")
    if "title" in feed:
        title = str(feed["title"] or "").strip()
        if len(title) > 60 or "<" in title or ">" in title or "\n" in title:
            raise ValueError("the heading is up to 60 characters, on one line")
        feed["title"] = title          # empty is allowed: no heading


def widget_hosts(conf: dict) -> list[str]:
    """Every site the widget may appear on: each listed domain, with and without 'www.'."""
    hosts: list[str] = []
    for d in (conf.get("widget") or {}).get("allowed_domains") or []:
        twin = d[4:] if d.startswith("www.") else (None if d == "localhost" else f"www.{d}")
        for h in (d, twin):
            if h and h not in hosts:
                hosts.append(h)
    return hosts


def widget_live(conf: dict) -> bool:
    """The chat bubble is on, and there is at least one site it is allowed on."""
    w = conf.get("widget") or {}
    return bool(w.get("enabled")) and bool(w.get("allowed_domains"))


def feed_live(conf: dict) -> bool:
    """The latest-posts section is on, and there is at least one site it is allowed on."""
    w = conf.get("widget") or {}
    return bool((w.get("feed") or {}).get("enabled")) and bool(w.get("allowed_domains"))
