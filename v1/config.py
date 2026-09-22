"""Settings for v1, all read from the environment.

Secrets live in the repo-root `.env` (git-ignored). A `v1/.env` is also read, for
v1-only overrides, but it never overrides a value already set at the root.
"""

from __future__ import annotations

import os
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

# --- Scheduler ---------------------------------------------------------------

SCHEDULER_INTERVAL_S = int(os.getenv("SCHEDULER_INTERVAL_S", "20"))
MAX_PUBLISH_ATTEMPTS = 3
