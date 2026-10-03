"""Settings for v1, all read from the environment.

Secrets live in the repo-root `.env` (git-ignored). A `v1/.env` is also read, for
v1-only overrides, but it never overrides a value already set at the root.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT.parent / ".env")
load_dotenv(ROOT / ".env")

# --- Claude ------------------------------------------------------------------

MODEL = os.getenv("CAMPAIGN_MODEL", "claude-opus-5")
EFFORT = os.getenv("CAMPAIGN_EFFORT", "high")              # low | medium | high | xhigh | max
MAX_TOKENS = int(os.getenv("CAMPAIGN_MAX_TOKENS", "32000"))
# "default" re-runs a request that trips a safety classifier on Anthropic's recommended
# fallback model instead of returning a refusal. "off" disables it.
FALLBACKS = os.getenv("CLAUDE_FALLBACKS", "default")

# --- Storage -----------------------------------------------------------------

DATA_DIR = Path(os.getenv("V1_DATA_DIR", str(ROOT / "data")))
MEDIA_DIR = DATA_DIR / "media"
STORE_PATH = DATA_DIR / "store.json"

# --- Publishing --------------------------------------------------------------

ZERNIO_API_KEY = os.getenv("ZERNIO_API_KEY", "")
ZERNIO_BASE_URL = os.getenv("ZERNIO_BASE_URL", "https://zernio.com/api")
# Which connected Instagram account to post to. Looked up by username through the
# Zernio accounts API unless an explicit account id is given.
ZERNIO_INSTAGRAM_USERNAME = os.getenv("ZERNIO_INSTAGRAM_USERNAME", "caretide123")
ZERNIO_INSTAGRAM_ACCOUNT_ID = os.getenv("ZERNIO_INSTAGRAM_ACCOUNT_ID", "")

# Live posting as soon as a Zernio key exists; dry run otherwise. PUBLISHER overrides.
PUBLISHER = os.getenv("PUBLISHER", "zernio" if ZERNIO_API_KEY else "dryrun")

# --- Image generation ---------------------------------------------------------

# A real background photo/graphic per post, once a key is set -- see media/generator.py.
# Without one, posts keep the designed text card: same graceful-degrades-to-off pattern
# as ZERNIO_API_KEY above. Either provider works; OpenAI wins if both keys are set, and
# IMAGE_PROVIDER ("gemini" | "openai") overrides.
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_IMAGE_MODEL = os.getenv("GEMINI_IMAGE_MODEL", "gemini-3.1-flash-image")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
# gpt-image-2.5-flare: OpenAI's fast everyday image model, the playbook's primary pick --
# confirmed on this account's model list. It takes custom sizes, so posts are generated at
# native 4:5 rather than cropped out of a 2:3 frame.
OPENAI_IMAGE_MODEL = os.getenv("OPENAI_IMAGE_MODEL", "gpt-image-2.5-flare")
OPENAI_IMAGE_QUALITY = os.getenv("OPENAI_IMAGE_QUALITY", "medium")
IMAGE_PROVIDER = os.getenv("IMAGE_PROVIDER", "")
# Posts whose creative family allows an illustration get one the moment their campaign
# saves. Which posts may have one at all is policy, not configuration: see
# campaigns/creative.py. "0" goes back to generating only on request.
AUTO_GENERATE_IMAGES = os.getenv("AUTO_GENERATE_IMAGES", "1") == "1"
# Every AI image is checked by a vision model before it's used (media/qa.py): no invented
# text or signage, no identifiable people, room left for the headline. "0" skips the check.
IMAGE_QA = os.getenv("IMAGE_QA", "1") == "1"
IMAGE_QA_MODEL = os.getenv("IMAGE_QA_MODEL", "claude-sonnet-5-5")
# AI backgrounds carry a small "AI-generated illustration" line on the image itself -- the
# composite we publish loses the generator's own provenance metadata. "0" turns it off.
AI_IMAGE_LABEL = os.getenv("AI_IMAGE_LABEL", "1") == "1"
# Real uploaded photos get a lighting-only correction before they're used (media/enhance.py):
# brightness, contrast and colour cast, nothing added or removed. "0" uses them untouched.
PHOTO_ENHANCE = os.getenv("PHOTO_ENHANCE", "1") == "1"

# --- Scheduler ---------------------------------------------------------------

SCHEDULER_INTERVAL_S = int(os.getenv("SCHEDULER_INTERVAL_S", "20"))
# Exactly one running copy of the app may publish. The hosted server does; a laptop pointed
# at the same database sets SCHEDULER_ENABLED=0, or two schedulers race for the same posts
# -- and the one that wins may not have the post's image on its own disk.
SCHEDULER_ENABLED = os.getenv("SCHEDULER_ENABLED", "1") == "1"
MAX_PUBLISH_ATTEMPTS = 3

# --- Usage guard ---------------------------------------------------------------

# A 7-day campaign measured $0.23-0.25 at Opus 5. $5/business/day is roughly 20 of those --
# generous for a small business owner's real usage, a real backstop against a runaway
# client or deliberate abuse. Tune per business needs Rahman/Nikhil actually see.
DAILY_SPEND_CAP_USD = float(os.getenv("DAILY_SPEND_CAP_USD", "5.00"))
# How long an "in progress" turn is trusted before it's treated as abandoned (a crashed
# worker never clears it otherwise) -- well above the ~90-100s a real campaign takes.
USAGE_STALE_S = int(os.getenv("USAGE_STALE_S", "300"))

# --- Auth --------------------------------------------------------------------


def _project_url_from_database_url() -> str:
    """Supabase puts the project ref in the pooler username: `postgres.<ref>`.

    Derived rather than configured twice, because two settings that must agree are two
    settings that will eventually disagree. SUPABASE_URL overrides it.
    """
    match = re.search(r"postgres\.([a-z0-9]{16,})", os.getenv("DATABASE_URL", ""))
    return f"https://{match.group(1)}.supabase.co" if match else ""


SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/") or _project_url_from_database_url()
# The publishable key, sent as the `apikey` header when we call signup and login for a
# user. Never the service_role key: that one bypasses every restriction in the project,
# so it has no business being in an app that serves requests.
SUPABASE_ANON_KEY = os.getenv("SUPABASE_ANON_KEY", "")
# This project signs tokens with ES256 and publishes the public half as a JWKS, so there
# is no shared signing secret in this app to leak. Only a legacy HS256 project needs one.
SUPABASE_JWT_SECRET = os.getenv("SUPABASE_JWT_SECRET", "")

SESSION_COOKIE = "ct_session"
REFRESH_COOKIE = "ct_refresh"
# Off for local http, on in production. A Secure cookie is simply not sent over http,
# so defaulting this to 1 would silently break every local login.
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "0") == "1"

# Auth switches itself on once it is configured, the same way the database does. Serving
# real tenant data with no auth has to be asked for out loud -- see auth.check_startup.
ALLOW_OPEN_API = os.getenv("ALLOW_OPEN_API", "") == "1"

# The address customers reach the app at, e.g. https://app.example.com.au. Used to build
# links that leave the app and come back (the password-reset email). Unset, it is worked
# out from each request, which is right locally but can be wrong behind a proxy.
APP_URL = os.getenv("APP_URL", "").rstrip("/")
