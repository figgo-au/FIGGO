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

# --- Supabase: accounts, database, file storage -----------------------------------------
# One Supabase project, shared with the live prototype (README, "Database"). Accounts and
# passwords live there; so do FIGGO's tables (figgo schema) and its files (its own bucket).

SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
# The project's public "anon" (or "publishable") key. It identifies the project; it is not
# a secret that grants access. Never put the service-role key here.
SUPABASE_ANON_KEY = os.getenv("SUPABASE_ANON_KEY", "")
# The project's SECRET ("service role") key: full access to the project's file storage,
# used only by the server, only for FIGGO's own bucket (storage.py). Never sent to a page.
# Unset: product photos say they aren't set up.
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")

# --- The campaign agent's chat model (agent/llm.py) ---------------------------------------
# Any service that speaks OpenAI's Chat Completions API. We use OpenAI (since 6 Dec 2026):
# leave the address empty, the OpenAI key, AGENT_LLM_MODEL=gpt-5.4-mini. Gemini still works
# as a free stand-in (its free tier may train on what's sent):
#   AGENT_LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
# Switching is these three settings, nothing else. The key is a SECRET. Unset
# key or model: the agent says it isn't set up.
AGENT_LLM_BASE_URL = os.getenv("AGENT_LLM_BASE_URL", "").strip()
AGENT_LLM_API_KEY = os.getenv("AGENT_LLM_API_KEY", "").strip()
AGENT_LLM_MODEL = os.getenv("AGENT_LLM_MODEL", "").strip()

# --- Database ---------------------------------------------------------------------------
# Postgres at Supabase (db.py), shared with the live prototype: FIGGO's tables are in the
# figgo schema, never public. A secret: it holds the database password. Unset: features
# that store things say they aren't set up.
DATABASE_URL = os.getenv("DATABASE_URL", "")

# --- Zernio (linked social accounts and their insights) ---------------------------------
# Zernio holds customers' Instagram and Facebook sign-ins (zernio.py) and reports how their
# posts perform (insights/zernio_analytics.py reads it, GET only). The key is a SECRET: it
# can post to every account linked anywhere in that Zernio account. Use a development Zernio
# account's key, never the live prototype's. Unset: linking and insights say they aren't
# set up.
ZERNIO_API_KEY = os.getenv("ZERNIO_API_KEY", "")
# Linking a business's first account CREATES a profile at Zernio: a real change in a shared
# Zernio account. Local servers and tests only ever read from Zernio, so creating profiles
# needs this switched on (1) where linking is meant to work for real: the hosted prototype,
# or a developer's deliberate test with a test Instagram account (prototype plan M3).
ZERNIO_ALLOW_PROFILE_CREATE = os.getenv("ZERNIO_ALLOW_PROFILE_CREATE", "") == "1"
# Who publishes approved posts (publishing/, prototype M6): "dryrun" (the default) posts
# NOTHING and records what it would have sent; "zernio" posts for real to the business's
# linked Instagram and Facebook Page. Set "zernio" only where real posting is meant: the
# hosted prototype, or one approved live test. Tests always run with dryrun.
PUBLISHER = os.getenv("PUBLISHER", "dryrun").strip().lower()

# --- The image and video tools (agent/makers.py) -------------------------------------------
# Which tool makes pictures and which makes the product reel. "dryrun" (the default) makes
# NOTHING and spends nothing; "openai" (pictures) and "runware" (video) call the real
# models and every call costs money. Set them only for a deliberate live try or where real
# generation is meant. Tests always run with dryrun.
AGENT_IMAGE_TOOL = (os.getenv("AGENT_IMAGE_TOOL") or "dryrun").strip().lower()
AGENT_VIDEO_TOOL = (os.getenv("AGENT_VIDEO_TOOL") or "dryrun").strip().lower()
# OpenAI, for pictures (agent/maker_openai.py). A SECRET: it spends money.
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
# The picture model: gpt-image-2.5-flare, or gpt-image-2.6-flare. Quality is always medium.
# (`or`: an empty line copied from .env.example still means the default.)
OPENAI_IMAGE_MODEL = (os.getenv("OPENAI_IMAGE_MODEL") or "gpt-image-2.5-flare").strip()
# Runware, for the product reel with Seedance 2.5 Flash at 720p (agent/maker_runware.py). A
# SECRET: it spends money (about $0.15 a second of video).
RUNWARE_API_KEY = os.getenv("RUNWARE_API_KEY", "").strip()
# Unsplash (free stock photos) and Pixabay (free stock videos), only for finding the
# templates' examples once, by hand: python -m agent template-examples
# (agent/template_examples.py). Free; not secrets that spend money, but keep them out of the
# repo. The app itself never calls either.
UNSPLASH_ACCESS_KEY = os.getenv("UNSPLASH_ACCESS_KEY", "").strip()
PIXABAY_API_KEY = os.getenv("PIXABAY_API_KEY", "").strip()
# Each business's monthly credits for making (agent/credits.py): pictures, and seconds of
# product reel. They start again on the 1st, Sydney time. They also bound the spending: about
# US$0.06 a picture and US$0.15 a second of reel.
MONTHLY_PICTURES = int(os.getenv("MONTHLY_PICTURES") or 20)
MONTHLY_REEL_SECONDS = int(os.getenv("MONTHLY_REEL_SECONDS") or 40)

# --- The app ----------------------------------------------------------------------------

# The address people open FIGGO at, e.g. http://localhost:5173 while developing. Links in
# emails (confirm your address) send people back here. Taken from this setting, never from
# the request, because a request can claim any address it likes. When unset, Supabase
# falls back to its own Site URL setting.
APP_URL = os.getenv("APP_URL", "").rstrip("/")
