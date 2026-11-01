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

# --- Zernio (linked social accounts and their insights) ---------------------------------
# Zernio holds customers' social sign-ins and reports how their posts perform
# (insights/zernio_analytics.py reads it, GET only). The key is a SECRET: it can post to
# every account linked anywhere in that Zernio account. Use a development Zernio account's
# key, never the live prototype's. Unset: insights say they aren't set up.
# (Same setting as FIGG-4's zernio.py, so the two merge as one.)
ZERNIO_API_KEY = os.getenv("ZERNIO_API_KEY", "")

# DEMO ONLY, until business set-up is on main (insights/demo.py): the Zernio account ids the
# insights dashboard shows, as "instagram:<id>,facebook:<id>". Unset: no insights. Removed
# once the dashboard takes the accounts from the signed-in person's business.
INSIGHTS_DEMO_ACCOUNTS = os.getenv("INSIGHTS_DEMO_ACCOUNTS", "")

# --- The app ----------------------------------------------------------------------------

# The address people open FIGGO at, e.g. http://localhost:5173 while developing. Links in
# emails (confirm your address) send people back here. Taken from this setting, never from
# the request, because a request can claim any address it likes. When unset, Supabase
# falls back to its own Site URL setting.
APP_URL = os.getenv("APP_URL", "").rstrip("/")
