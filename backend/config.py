"""Settings, all read from the environment.

They live in `backend/.env` (git-ignored; `backend/.env.example` lists every one). A
variable already set in the environment wins over the file, so a test or a deploy can set
its own values.

Why backend/.env and not a .env at the repo root: on a machine that also has the old
branch's code, the root .env holds the live app's credentials. The new code must never
pick those up by accident.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

# --- Accounts (Supabase) ----------------------------------------------------------------
# Supabase holds accounts and passwords. Use the development project while developing;
# the live project's settings only send email links back to the live app.

SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
# The project's public "anon" (or "publishable") key. It identifies the project; it is not
# a secret that grants access. Never put the service-role key here.
SUPABASE_ANON_KEY = os.getenv("SUPABASE_ANON_KEY", "")

# --- Database ---------------------------------------------------------------------------
# Postgres at Supabase (db.py). Use the DEVELOPMENT project's (figgo-dev), never the live
# one's. A secret: it holds the database password. Unset: features that store things say
# they aren't set up.
DATABASE_URL = os.getenv("DATABASE_URL", "")

# --- Who is signed in (stand-in until login, FIGG-6) -----------------------------------
# There is no login yet. On a developer's laptop, this names the one business every
# request belongs to, so features that need "whose is this" can be tried. NEVER set it on
# a server anyone else can reach: everyone would be that business. Unset: every request
# is "not logged in". Login (FIGG-6) removes this setting.
DEV_BUSINESS_ID = os.getenv("DEV_BUSINESS_ID", "")

# --- Linking social accounts (Zernio) ---------------------------------------------------
# Zernio holds customers' Instagram sign-ins (zernio.py). The key is a SECRET: it can post
# to every account linked anywhere in that Zernio account. Use a development Zernio
# account's key, never the live prototype's. Unset: linking says it isn't set up.
ZERNIO_API_KEY = os.getenv("ZERNIO_API_KEY", "")

# --- The app ----------------------------------------------------------------------------

# The address people open FIGGO at, e.g. http://localhost:5173 while developing. Links in
# emails (confirm your address) send people back here. Taken from this setting, never from
# the request, because a request can claim any address it likes. When unset, Supabase
# falls back to its own Site URL setting.
APP_URL = os.getenv("APP_URL", "").rstrip("/")
