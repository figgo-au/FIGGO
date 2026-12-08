# FIGGO

Everything, figured out. A platform for businesses in Australia.

This repository is being set up. The `old` branch holds the earlier code with its full
history; it comes back into `main` piece by piece, one reviewed pull request at a time.

## What's in here

| Folder | What it is |
|---|---|
| `backend/` | The server, in Python with [FastAPI](https://fastapi.tiangolo.com/). It answers the API under `/api` and serves the built front end. |
| `frontend/` | The web app, in React and TypeScript, built with [Vite](https://vite.dev/) and styled with [Tailwind CSS](https://tailwindcss.com/). |
| `docs/` | How the bigger pieces work, and handovers. The agent's prompt search: [docs/PROMPT_SEARCH.md](docs/PROMPT_SEARCH.md) (code in `backend/agent/`). Open tasks: [docs/TASKS.md](docs/TASKS.md). |

Today the app has a home page (which checks that the server is up), sign-up, log in and
out, business set-up (after the first login, name the business and say what kind it is:
`/setup`), a Connections page for linking the business's Instagram
(`/settings/connections`), and the Listings tab (`/listings`, called Products until 8 Dec
2026): add a listing with photos,
and let the AI write its write-up, which the owner reviews and saves. Accounts are held by
[Supabase](https://supabase.com/): we never store passwords. Features
are added through pull requests, each tied to a Jira ticket.

## What you need installed

| Tool | Version | Check with |
|---|---|---|
| Git | any recent | `git --version` |
| Python | **3.13** | Windows: `py -3.13 --version` · Mac: `python3.13 --version` |
| Node.js | **22.12 or newer** (includes npm) | `node --version` |

Python 3.13 is what the project is tested on. Get it from
[python.org/downloads](https://www.python.org/downloads/); on Windows, the installer adds
the `py` command that picks a version.

## First-time setup

```bash
git clone https://github.com/mohd-kalam121/FIGGO.git
cd FIGGO
```

### Backend

**Windows** (PowerShell or Git Bash):

```bash
cd backend
py -3.13 -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt
```

**Mac or Linux:**

```bash
cd backend
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
```

`.venv` is a private Python environment for this project, so its libraries never mix with
anything else on your computer. Every command below runs Python from it directly
(`.venv/Scripts/python` on Windows, `.venv/bin/python` on Mac), so you never need to
"activate" it.

### Settings

The backend reads its settings from `backend/.env`, which git ignores, so secrets never
reach the repository. Copy the example and fill it in:

```bash
cd backend
cp .env.example .env
```

`backend/.env.example` explains each setting. For accounts you need the **development**
Supabase project's address and its public (anon) key: ask Kalam. Never use the live
project's: its email links go to the live app. Without these settings everything else
works, and the sign-up page says accounts are not set up.

### Database

We have one Supabase project, shared with the live prototype (CareTide, on the `old`
branch), so `DATABASE_URL` is its database. The prototype's tables are in the `public`
schema; **every FIGGO table is in the `figgo` schema** and is always written with it
(`figgo.businesses`). Never touch `public`: it is live data. A test
(`tests/test_migrations.py`) fails if our SQL names a table outside `figgo`. The files in
`backend/migrations/` make the tables; run any that are new with:

```bash
cd backend
.venv/Scripts/python -m db                            # Mac: .venv/bin/python
```

It runs each file once and remembers which it has run, so it is safe to run again after
pulling. Run it whenever a pull brings a new file into `backend/migrations/`. Without
`DATABASE_URL`, business set-up says it isn't available on this server.

### Files (product photos)

Photos go in FIGGO's own private bucket in the same Supabase project, `figgo-files` (the
prototype's buckets are never touched). The server needs the project's secret key,
`SUPABASE_SERVICE_ROLE_KEY` in `backend/.env`. Create the bucket once (safe to run again):

```bash
cd backend
.venv/Scripts/python -m storage                       # Mac: .venv/bin/python
```

Without the key, the product page says photos aren't set up.

### Trying Instagram linking

Log in and set up your business first: linked accounts belong to the business. Linking
also needs `DATABASE_URL` (above) and `ZERNIO_API_KEY` from a **development** Zernio
account, never the live prototype's. Then open http://localhost:5173/settings/connections
and press **Link Instagram**. Use a test Instagram account switched to Professional
(Business or Creator), never @caretide123.

### Front end

```bash
cd frontend
npm ci
```

`npm ci` installs exactly the versions in `package-lock.json`. Use it rather than
`npm install`, which may pick newer versions and change the lockfile.

## Running it while you develop

You need two terminals.

**Terminal 1, the backend**, on port 8000:

```bash
cd backend
.venv/Scripts/python -m uvicorn app:app --reload      # Mac: .venv/bin/python
```

**Terminal 2, the front end**, on port 5173:

```bash
cd frontend
npm run dev
```

Open **http://localhost:5173**. You should see the FIGGO page saying **"Server connected."**
If it says it couldn't reach the server, terminal 1 isn't running.

Vite's dev server shows your front-end changes instantly, and passes every `/api` request
through to the backend on port 8000 (set in `frontend/vite.config.ts`). `--reload` restarts
the backend whenever you save a Python file.

## Running it the way it runs in production

In production there is no Vite server: the backend serves the built front end itself.

```bash
cd frontend
npm run build                                         # writes frontend/dist
cd ../backend
.venv/Scripts/python -m uvicorn app:app               # Mac: .venv/bin/python
```

Open **http://localhost:8000**. If you haven't built the front end, the page tells you to.

## Checks to run before every pull request

```bash
cd backend
.venv/Scripts/python -m pytest -q                     # Mac: .venv/bin/python

cd ../frontend
npm test                                              # the front end's tests (Vitest)
npm run lint                                          # must show no warnings
npm run build                                         # must finish without errors
```

Tests never contact the real Supabase: the backend's tests use a fake one, whatever is in
your `backend/.env`.

## How we work

- `main` only changes through pull requests. Make a branch, open a pull request, and get it
  reviewed before merging.
- Name the Jira ticket (for example `FIGG-2`) in your commit messages and pull request.
- `old` is the earlier code, kept for reference. Nobody builds on it: when a ticket needs
  something from it, copy the files across on your branch (for example
  `git restore --source old -- <path>`), adapt them to this layout, and test them.
- Settings and secrets go in `backend/.env`, which git ignores. A new setting is added to
  `backend/.env.example` (with an explanation, never a real value) in the same pull request
  that starts using it.

## Troubleshooting

**`Cannot find native binding` when you run `npm run dev`, `build` or `lint`.** npm
sometimes skips downloading the part of a tool that is built for your operating system.
Delete `frontend/node_modules` and run `npm ci` again.

**The sign-up page says "Accounts are not set up on this server yet."** `backend/.env` is
missing or has no Supabase settings (see Settings above). Restart the backend after
editing it.

**The Connections page says "Log in first." or "Set up your business first."** Log in
at `/login`, then name your business at `/setup`. Linked accounts belong to the business.

**The Connections page says "Linking Instagram isn't set up on this server yet."** A
setting is missing. The backend's terminal names which (`ZERNIO_API_KEY`, `DATABASE_URL`
or `APP_URL`).

**The confirmation email never arrives, or the page says there have been too many
attempts.** Check spam first. Supabase's built-in email sender is for trying things out
only: on the development project it stopped after **two emails in an hour** (18 Oct), for
every address. Wait an hour, or ask Kalam whether a proper email sender has been set up.

**`npm install` fails with `Cannot read properties of null (reading 'edgesOut')`.** A bug
in npm 10 when adding Vitest. Use `npm ci` to install (it reads the lockfile and is not
affected). To add or upgrade a package, add `--legacy-peer-deps` to `npm install`.

**`py` is not recognised (Windows).** Install Python 3.13 from python.org; its installer
adds `py`.

**Port 8000 or 5173 is already in use.** Something else (often an earlier run of the app)
is using it. Close that terminal, or start the backend on another port with `--port 8001`
and change `API` in `frontend/vite.config.ts` to match.
