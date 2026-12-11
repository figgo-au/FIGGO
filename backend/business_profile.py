"""About your business: what the owner tells FIGGO beyond the business's name and kind.

Asked straight after set-up (/setup, step 2) and editable in Settings (/settings/about).
The campaign planner reads it (agent/campaign/tools.py), so its posts can say where the
business is, how to book, and sound like the owner.

    about     what the business does, in the owner's words
    website, phone, address
    audience  who they sell to
    tone      how they like to sound (TONES)
    colours   up to 3 brand colours, #rrggbb
    logo      a PNG in figgo-files: <business>/brand/logo-<id>.png

The only code that reads or writes figgo.business_profiles (migrations/014). Every query
names the business. Tests replace `get`, `save` and `set_logo` with a fake.
"""

from __future__ import annotations

import io
import re
from typing import Annotated, Literal

from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

import db

# How the owner likes to sound. The keys are stored; the words are what the planner reads.
TONES = {
    "friendly": "friendly and warm",
    "premium": "premium and elegant",
    "playful": "fun and playful",
    "professional": "professional and trustworthy",
    "bold": "bold and energetic",
}

LOGO_MAX_BYTES = 5 * 1024 * 1024
LOGO_MAX_SIDE = 1024
LOGO_FORMATS = {"PNG", "JPEG", "MPO", "WEBP", "AVIF"}
NOT_A_LOGO = "That file isn't a picture we can use. Try a PNG or JPEG."
LOGO_TOO_BIG = "That logo is over 5 MB. Try a smaller file."

_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
_URL = re.compile(r"^(https?://)?[\w-]+(\.[\w-]+)+(/\S*)?$", re.I)


class LogoRefused(Exception):
    """The upload isn't a picture we can use. The message is safe to show."""


def _text(max_length: int):
    return Annotated[str, StringConstraints(strip_whitespace=True, max_length=max_length)]


def _website(value: str) -> str:
    if value and not _URL.match(value):
        raise ValueError("Enter a web address, like yourbusiness.com.au.")
    return value


def _colour(value: str) -> str:
    if not _HEX.match(value):
        raise ValueError("A colour is written like #0e4d3c.")
    return value.lower()


class ProfileIn(BaseModel):
    """The About section, as the page saves it. Every field may be empty."""
    model_config = ConfigDict(extra="forbid")
    about: _text(1000) = ""
    website: Annotated[_text(200), AfterValidator(_website)] = ""
    phone: _text(40) = ""
    address: _text(200) = ""
    audience: _text(300) = ""
    tone: Literal["", "friendly", "premium", "playful", "professional", "bold"] = ""
    colours: list[Annotated[str, AfterValidator(_colour)]] = Field(default_factory=list, max_length=3)


EMPTY = {"about": "", "website": "", "phone": "", "address": "", "audience": "", "tone": "",
         "colours": [], "logo_path": None}

_COLUMNS = "about, website, phone, address, audience, tone, colours, logo_path"


def get(business_id: str) -> dict:
    """The business's About section; every field empty before the owner saves it."""
    with db.connection() as conn:
        row = conn.execute(f"SELECT {_COLUMNS} FROM figgo.business_profiles WHERE business_id = %s",
                           (business_id,)).fetchone()
    return dict(row) if row else dict(EMPTY)


def save(business_id: str, fields: dict) -> dict:
    """Save the About section (not the logo, which has its own call). Returns it."""
    with db.connection() as conn:
        return dict(conn.execute(
            "INSERT INTO figgo.business_profiles (business_id, about, website, phone, address,"
            " audience, tone, colours)"
            " VALUES (%(business_id)s, %(about)s, %(website)s, %(phone)s, %(address)s,"
            " %(audience)s, %(tone)s, %(colours)s)"
            " ON CONFLICT (business_id) DO UPDATE SET about = EXCLUDED.about,"
            " website = EXCLUDED.website, phone = EXCLUDED.phone, address = EXCLUDED.address,"
            " audience = EXCLUDED.audience, tone = EXCLUDED.tone, colours = EXCLUDED.colours,"
            " updated_at = now()"
            f" RETURNING {_COLUMNS}",
            {"business_id": business_id, **fields}).fetchone())


def set_logo(business_id: str, path: str | None) -> str | None:
    """Keep `path` as the business's logo (None: no logo). Returns the logo it replaced, so
    the caller can remove that file."""
    with db.connection() as conn, conn.transaction():
        old = conn.execute("SELECT logo_path FROM figgo.business_profiles WHERE business_id = %s"
                           " FOR UPDATE", (business_id,)).fetchone()
        conn.execute(
            "INSERT INTO figgo.business_profiles (business_id, logo_path) VALUES (%s, %s)"
            " ON CONFLICT (business_id) DO UPDATE SET logo_path = EXCLUDED.logo_path,"
            " updated_at = now()", (business_id, path))
    return old["logo_path"] if old else None


def prepare_logo(data: bytes) -> tuple[bytes, int, int]:
    """The logo, ready to store: (PNG bytes, width, height). PNG keeps a see-through
    background; nothing hidden (location, camera) is copied. Raises LogoRefused."""
    if len(data) > LOGO_MAX_BYTES:
        raise LogoRefused(LOGO_TOO_BIG)
    try:
        with Image.open(io.BytesIO(data)) as original:
            if original.format not in LOGO_FORMATS:
                raise LogoRefused(NOT_A_LOGO)
            if original.width * original.height > 40_000_000:
                raise LogoRefused(NOT_A_LOGO)
            picture = ImageOps.exif_transpose(original)
            picture = picture.convert("RGBA")
            picture.thumbnail((LOGO_MAX_SIDE, LOGO_MAX_SIDE))
            out = io.BytesIO()
            picture.save(out, "PNG", optimize=True)
    except LogoRefused:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise LogoRefused(NOT_A_LOGO) from exc
    return out.getvalue(), picture.width, picture.height


def for_planner(profile: dict) -> dict:
    """The About section as the campaign planner reads it: only what the owner filled in."""
    shown = {k: profile.get(k) for k in ("about", "website", "phone", "address", "audience")
             if profile.get(k)}
    if profile.get("tone"):
        shown["tone"] = TONES.get(profile["tone"], profile["tone"])
    if profile.get("colours"):
        shown["brand_colours"] = list(profile["colours"])
    shown["has_logo"] = bool(profile.get("logo_path"))
    return shown
