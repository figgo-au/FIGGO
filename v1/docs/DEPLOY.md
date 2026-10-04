# Deploying v1

**Live trial:** https://caretide-app-production.up.railway.app — Railway project `caretide`,
service `caretide-app`, region Southeast Asia (Singapore, the closest to the Sydney database),
on Nikhil's Railway account (Hobby plan).

## How it runs

One container, built from the repo-root `Dockerfile`: the React front end (`v1/frontend`) is
built in the first stage and served by FastAPI, which also runs the publishing scheduler.
`railway.json` points Railway at that Dockerfile and health-checks `/api/health`.

- **Exactly one copy may publish.** The hosted service runs the scheduler. Any other copy
  pointed at the same database — a laptop running `uvicorn` — must set `SCHEDULER_ENABLED=0`
  in its `.env`, or two schedulers race for the same posts and the one that wins may not have
  the post's image on its disk. Nikhil's `.env` already has it.
- **Photos and images live on a volume** mounted at `/data` (`V1_DATA_DIR=/data`): uploads,
  rendered posts, brand kit. They survive redeploys. Posts created by a laptop copy keep their
  images on that laptop, so they show as missing pictures on the hosted app, and the reverse.
- **One replica, one region.** The Hobby plan allows one region; the volume and the in-process
  scheduler need one replica anyway.

## Redeploy

```bash
railway login                                  # once per machine
cd <repo root>
railway link                                   # pick project caretide, service caretide-app
railway up --service caretide-app --detach     # uploads the working tree (respects .gitignore)
railway logs --service caretide-app            # watch it start
```

`railway up` deploys the local working tree, committed or not: deploy from a clean `main`.

## Settings (Railway → caretide-app → Variables)

From the repo's `.env`: `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `ZERNIO_API_KEY`,
`DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`. Set for the host: `APP_URL` (the public
URL above), `COOKIE_SECURE=1`, `V1_DATA_DIR=/data`, `PORT=8000`, `SCHEDULER_ENABLED=1`,
`ZERNIO_INSTAGRAM_USERNAME=caretide123`.

Publishing is live: every business on this deployment posts to Instagram **@caretide123**
when a post is approved. Only Instagram is connected in Zernio.

## Supabase

Email confirmation is on. Supabase sends the confirmation link back to the Redirect URL
the app asks for (`<APP_URL>/login`) only if it is on the allow-list, and otherwise to the
project's Site URL — which defaults to `http://localhost:3000`, a blank page for anyone else.
So, under Authentication → URL Configuration:

- **Site URL:** `https://caretide-app-production.up.railway.app`
- **Redirect URLs:** `https://caretide-app-production.up.railway.app/**`

The app does the rest: a confirmation link signs the person in and opens onboarding
(`/api/auth/confirm`, `EmailLinkHandler`), a reset link opens `/reset-password`, and an
expired link says so on the login page.
