# v1 front end (rebuild)

React + TypeScript + Vite, styled with Tailwind and shadcn/ui components. Replaces
`v1/web/index.html` screen by screen. Until every screen is rebuilt, the classic app keeps
working unchanged, and the backend does not know this exists.

## Run it

```bash
# 1. the API, as usual (port 8000)
cd v1 && ../.venv/Scripts/python.exe -m uvicorn app:app --port 8000

# 2. this app (port 5173), which proxies /api and /media to port 8000
cd v1/frontend && npm install && npm run dev
```

Open http://127.0.0.1:5173. Cookies stay same-origin through the proxy, so sign-in works
exactly as it will in production.

`npm run build` type-checks and builds into `dist/`. `npm run lint` runs oxlint.

## Where things are

| Path | What |
|---|---|
| `src/config/brand.ts` | Product name, tagline, logo, contact email. **Rebrand here, nowhere else.** |
| `src/index.css` | Every colour, as tokens, light and dark. `--brand` is the one accent. |
| `src/lib/api.ts`, `sse.ts` | The only code that talks to the backend. |
| `src/lib/types.ts` | Hand-kept mirror of `v1/contracts.py`. |
| `src/pages/marketing/` | Landing and About. Fixed look, not themed. |
| `src/pages/app/` | The signed-in app. Light by default, dark as a choice. |
| `src/components/ui/` | shadcn/ui components (generated, then owned by us). |

## Rules worth keeping

- No number on the marketing site that is not either something the product does or an
  estimate labelled as one, with its working shown. Same reason `rules.py` exists.
- Dates show in the business's timezone (`profile.timezone`), never the viewer's.
- A screen that is not rebuilt yet links to the classic app rather than dead-ending.
