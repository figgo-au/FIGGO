"""Listing requests: what the owner asked FIGGO to make for one product.

Chosen on the Add product steps (frontend: pages/products/NewListingPage.tsx): pictures for
the product's profile, Instagram and Facebook (each with optional templates, a note, and
whether to add the logo and business name), the offer for a sale post, and a product reel.
The server checks the choices first (ListingRequestIn, below: the page's PUT and the agent's
save_request tool both use it) and keeps them as they are.

A request is saved as 'waiting'. When the owner approves making it, it becomes 'making',
then 'made' (agent/making.py); saving new choices then starts a new waiting request. A product has at most one waiting request:
saving again replaces it, so an owner who changes their mind never queues two.

The only code that reads or writes figgo.listing_requests (migrations/010). Every query is
filtered by the business, so one business can never see or change another's requests.
Tests replace the two functions below with a fake table.
"""

from __future__ import annotations

from typing import Annotated, Literal

from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

import db
from agent import templates

WAITING = "waiting"          # saved, not started: the owner can still change it
MAKING = "making"            # approved: its pictures and reel are being made (agent/making.py)
MADE = "made"                # every piece finished (done or failed)


def _text(max_length: int, *, required: bool = False):
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=1 if required else 0,
                                            max_length=max_length)]


# A template's id, like "hero_poster". The templates are listed in agent/templates.json (the
# page reads them from /api/templates); each id is checked against it below, for its place.
TemplateId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]{1,40}$")]


class PictureChoice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    platform: Literal["profile", "instagram", "facebook"]
    same_as_instagram: bool = False      # Facebook only: use Instagram's (nothing extra made)
    templates: list[TemplateId] = Field(default_factory=list, max_length=3)  # none: FIGGO picks
    note: _text(500) = ""                # anything the owner wants in the picture
    logo: bool = False                   # add the logo and business name where it suits


class OfferIn(BaseModel):
    """The offer a sale post shows, exactly as the owner wrote it. Australian Consumer Law:
    only a real offer, and a "was" price only if the product really sold at that price."""
    model_config = ConfigDict(extra="forbid")
    text: _text(120, required=True)
    confirmed: Literal[True]             # the owner ticked "This is a real offer"


# The reel's lengths and shapes the owner can choose (each second uses a credit:
# agent/credits.py). The same lists as REEL_SECONDS and REEL_SHAPES in lib/listingChoices.ts.
REEL_SECONDS = (5, 6, 8, 10)
REEL_SHAPES = ("9:16", "1:1", "16:9")


class ReelChoice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    templates: list[TemplateId] = Field(default_factory=list, max_length=1)  # none: FIGGO picks
    note: _text(500) = ""
    logo: bool = False
    seconds: Literal[5, 6, 8, 10] = 6
    aspect_ratio: Literal["9:16", "1:1", "16:9"] = "9:16"


class ListingRequestIn(BaseModel):
    """What the owner wants made. The page checks the same rules first."""
    model_config = ConfigDict(extra="forbid")
    pictures: list[PictureChoice] = Field(default_factory=list, max_length=3)
    offer: OfferIn | None = None
    reel: ReelChoice | None = None       # None: no reel this time

    @model_validator(mode="after")
    def _makes_sense(self) -> ListingRequestIn:
        places = [p.platform for p in self.pictures]
        if not places and self.reel is None:
            raise ValueError("Choose at least one picture or a reel.")
        if len(set(places)) != len(places):
            raise ValueError("Each place can only be chosen once.")
        _check_templates("reel", self.reel.templates if self.reel else [])
        for p in self.pictures:
            _check_templates(p.platform, p.templates)
            if len(set(p.templates)) != len(p.templates):
                raise ValueError("A template can only be chosen once.")
            if p.platform == "profile" and len(p.templates) > 1:
                raise ValueError("The profile image has one template at most.")
            if p.same_as_instagram:
                if p.platform != "facebook" or "instagram" not in places:
                    raise ValueError("Only Facebook can reuse Instagram's pictures, and only "
                                     "when Instagram is chosen too.")
                # Nothing of its own is made, so nothing of its own is kept.
                p.templates, p.note, p.logo = [], "", False
        return self


def _check_templates(place: str, ids: list[str]) -> None:
    use = templates.use_of(place)
    for template_id in ids:
        t = templates.get(template_id)
        if t is None or t["use"] != use:
            raise ValueError(f"There's no {use} template called {template_id!r}.")


# What a request looks like to the rest of the app.
_COLUMNS = ("id::text AS id, product_id::text AS product_id, choices, status, created_at,"
            " updated_at")


def save(business_id: str, product_id: str, user_id: str, choices: dict) -> dict:
    """Save the owner's choices as the product's waiting request, replacing the one already
    waiting if there is one. The product must be the business's (the caller checks; the
    database refuses it otherwise)."""
    with db.connection() as conn:
        return conn.execute(
            "INSERT INTO figgo.listing_requests (business_id, product_id, choices, requested_by)"
            " VALUES (%(business_id)s, %(product_id)s, %(choices)s, %(user_id)s)"
            " ON CONFLICT (business_id, product_id) WHERE status = 'waiting'"
            " DO UPDATE SET choices = EXCLUDED.choices, requested_by = EXCLUDED.requested_by,"
            " updated_at = now()"
            f" RETURNING {_COLUMNS}",
            {"business_id": business_id, "product_id": product_id, "user_id": user_id,
             "choices": Jsonb(choices)}).fetchone()


def discard_waiting(business_id: str, product_id: str) -> bool:
    """Cancel the product's waiting request (the owner removed everything from it), with its
    unmade prompts. Requests already made, and what was made, stay. False if none waits."""
    with db.connection() as conn:
        return conn.execute(
            "DELETE FROM figgo.listing_requests"
            " WHERE business_id = %s AND product_id = %s AND status = 'waiting'",
            (business_id, product_id)).rowcount > 0


def list_for(business_id: str, product_id: str) -> list[dict]:
    """The product's requests, newest first."""
    with db.connection() as conn:
        return conn.execute(
            f"SELECT {_COLUMNS} FROM figgo.listing_requests"
            " WHERE business_id = %s AND product_id = %s ORDER BY created_at DESC LIMIT 20",
            (business_id, product_id)).fetchall()


def set_status(business_id: str, request_id: str, was: str, now: str) -> dict | None:
    """Move a request from one status to the next. None if it wasn't in `was` (another
    server, or a double click, got there first)."""
    with db.connection() as conn:
        return conn.execute(
            "UPDATE figgo.listing_requests SET status = %s, updated_at = now()"
            " WHERE business_id = %s AND id = %s AND status = %s"
            f" RETURNING {_COLUMNS}", (now, business_id, request_id, was)).fetchone()
