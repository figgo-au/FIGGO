# v1 front end

React + TypeScript + Vite, styled with Tailwind and shadcn/ui components. It replaces the
single-file `v1/web/index.html` ("the classic app"), which stays reachable at `/classic`
while the new one beds in.

## How it is served

FastAPI serves it, from `v1/frontend/dist/`, once that has been built:

| Path | What |
|---|---|
| `/`, `/about`, `/login`, `/signup`, `/onboarding`, `/app`, `/app/...` | the new app's page (it routes in the browser) |
| `/assets/...` | its scripts and styles; file names are content-hashed, cached for a year |
| `/classic` | the classic app, unchanged |
| `/api/...`, `/media/...` | unchanged, and still behind a session |

**No build, no change.** If `dist/` does not exist (a checkout without Node, or anyone
who only runs the Python side), `/` serves the classic app exactly as before and the new
app's paths redirect to it. The Python tests need no Node either way.

The pages and assets are public (`auth.PUBLIC_PAGES`, `auth.PUBLIC_PREFIXES`) because the
app has to load before anyone can sign in. They contain no customer data; everything comes
from `/api`, which is not public by prefix, so a new API route is still protected by default.
`tests/test_frontend_serving.py` covers all of this.

## Develop

```bash
# 1. the API, as usual (port 8000)
cd v1 && ../.venv/Scripts/python.exe -m uvicorn app:app --port 8000

# 2. this app with hot reload (port 5173), which proxies /api and /media to port 8000
cd v1/frontend && npm install && npm run dev
```

Open http://127.0.0.1:5173. Cookies stay same-origin through the proxy, so sign-in works
as it does in production.

## Build and deploy

```bash
cd v1/frontend && npm ci && npm run build      # type-checks, then writes dist/
```

Then run the API as usual and the new app is at `/`. A deploy therefore needs Node 20+
for the build step; the running server does not. `dist/` is not committed.

**Rolling back** is deleting `dist/` (or not building it): `/` is the classic app again
on the next page load, no restart needed.

## Where things are

| Path | What |
|---|---|
| `src/config/brand.ts` | Product name, tagline, logo, contact email, colour scheme. **Rebrand here.** |
| `src/index.css` | Every colour, as tokens, light and dark, and the palettes. |
| `src/lib/api.ts`, `sse.ts`, `uploads.ts` | The only code that talks to the backend. |
| `src/lib/types.ts` | Hand-kept mirror of `v1/contracts.py`. |
| `src/lib/posts.ts` | Platform limits (must match `campaigns/rules.py`), dates in the business's timezone. |
| `src/pages/marketing/` | Landing and About. Fixed look, not themed. |
| `src/pages/app/` | The signed-in app: dashboard, calendar, posts, campaign chat, analytics, business. |
| `src/components/ui/` | shadcn/ui components (generated, then owned by us). |

## Rules worth keeping

- No number on the marketing site that is not either something the product does or an
  estimate labelled as one, with its working shown. Same reason `rules.py` exists.
- No number in the app shows 0 when there is nothing behind it: it shows "—".
- Dates show in the business's timezone (`profile.timezone`), never the viewer's.
- Character limits in the post editor must match `campaigns/rules.py` exactly.
- Every animation respects the OS "reduce motion" setting.
