"""FIGGO web server.

    cd backend && .venv/Scripts/python.exe -m uvicorn app:app --reload     (Windows)
    cd backend && .venv/bin/python -m uvicorn app:app --reload             (Mac, Linux)

It answers the API under /api, and serves the built front end (frontend/dist) for every
other page. While developing the front end, Vite's own server (port 5173) serves the
pages and passes /api requests through to this one (frontend/vite.config.ts).
"""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

# Where `npm run build` puts the front end. A module-level name so tests can point it at a
# temporary folder.
FRONTEND = Path(__file__).resolve().parent.parent / "frontend" / "dist"

app = FastAPI(title="FIGGO")


# --- API --------------------------------------------------------------------------------

@app.get("/api/health")
def health() -> dict:
    """Is the server up. The front end shows this, and a deploy's health check will call it."""
    return {"status": "ok", "app": "FIGGO"}


# --- Pages ------------------------------------------------------------------------------

def _app_built() -> bool:
    # Checked per request, not at import: building the front end while the server runs
    # takes effect on the next page load, with no restart.
    return (FRONTEND / "index.html").is_file()


# Pages are listed rather than caught by a catch-all route, so a mistyped /api address is
# still a 404 and not a web page. Each page the front end gains is added here.
@app.get("/")
def index():
    if not _app_built():
        raise HTTPException(503, "The front end has not been built yet: run `npm run build` "
                                 "in frontend/, or use the Vite dev server (see README).")
    # no-cache: the page is tiny and names the current hashed bundles, so a new build is
    # picked up on the next load rather than whenever a browser's cache expires.
    return FileResponse(FRONTEND / "index.html", headers={"Cache-Control": "no-cache"})


@app.get("/assets/{name:path}")
def app_asset(name: str):
    base = (FRONTEND / "assets").resolve()
    target = (base / name).resolve()
    # Never serve anything outside dist/assets, however the path is spelled.
    if not target.is_relative_to(base) or not target.is_file():
        raise HTTPException(404, "not found")
    # File names carry a content hash, so a given name never changes: cache for a year.
    return FileResponse(target, headers={"Cache-Control": "public, max-age=31536000, immutable"})
