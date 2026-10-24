# FIGGO

Everything, figured out. A platform for businesses in Australia that run on enquiries.

The `old` branch holds the earlier version of FIGGO with its full history. It comes back
into `main` piece by piece, one reviewed pull request per Jira ticket.

## What's in here

| Folder | What it is |
|---|---|
| `backend/` | The server, in Python with [FastAPI](https://fastapi.tiangolo.com/). It answers the API under `/api` and serves the built front end. |
| `frontend/` | The web app, in React and TypeScript, built with [Vite](https://vite.dev/) and styled with [Tailwind CSS](https://tailwindcss.com/). |

Accounts are held by [Supabase](https://supabase.com/): we never store passwords.

## What works today

| Ticket | What you can do | State |
|---|---|---|
| FIGG-2 | Set the project up and run it (this README) | On `main` |
| FIGG-3 | Create an account at `/signup`; Supabase emails a link to confirm the address | On `main` |
| FIGG-6 | Log in, reset a forgotten password, log out | Not built yet |
| FIGG-4, FIGG-5 | Link or create social media accounts | Not built yet |

Until FIGG-6 is built, two things lead to "Page not found", as expected: the "Log in"
links, and the link in the confirmation email. Clicking the email link still confirms the
address.

## What you need installed

| Tool | Version | Check with |
|---|---|---|
| Git | any recent | `git --version` |
| Python | **3.13** | Windows: `py -3.13 --version` · Mac: `python3.13 --version` |
| Node.js | **22.12 or newer** (includes npm) | `node --version` |

Python 3.13 is what the project is tested on. Get it from
[python.org/downloads](https://www.python.org/downloads/); on Windows, the installer adds
the `py` command that picks a version.

The Windows commands below have been checked in PowerShell and Git Bash. The Mac commands
have not been tried on a Mac yet: if one fails, tell us.

## First-time setup

```bash
git clone https://github.com/mohd-kalam121/FIGGO.git
cd FIGGO
```

Every block below starts in this `FIGGO` folder.

### Backend

**Windows** (PowerShell or Git Bash):

```bash
cd backend
py -3.13 -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt
cp .env.example .env
cd ..
```

**Mac or Linux:**

```bash
cd backend
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
cp .env.example .env
cd ..
```

`.venv` is a private Python environment for this project, so its libraries never mix with
anything else on your computer. Every command below runs Python from it directly
(`.venv/Scripts/python` on Windows, `.venv/bin/python` on Mac), so you never need to
"activate" it.

### Settings

The backend reads its settings from `backend/.env` (created above from
`backend/.env.example`). Git ignores it, so secrets never reach the repository.

`backend/.env.example` explains each setting. For accounts, fill in the **development**
Supabase project's address and its public (anon) key: ask Kalam. Never use the live
project's: its email links go to the live app. Until both are filled in, everything else
works and the sign-up page says accounts are not set up. Restart the backend after editing
the file.

### Front end

```bash
cd frontend
npm ci
cd ..
```

`npm ci` installs exactly the versions in `package-lock.json`. Use it rather than
`npm install`, which may pick newer versions and change the lockfile.

## Running it while you develop

You need two terminals, both opened in the `FIGGO` folder.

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
If it says it couldn't reach the server, terminal 1 isn't running. The sign-up page is at
**http://localhost:5173/signup**.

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

Open **http://localhost:8000**. If the front end hasn't been built, the server answers with
a short message saying to run `npm run build`.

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
missing, or its Supabase address or key is empty (see Settings above). Restart the backend
after editing it.

**The confirmation email never arrives, or the page says there have been too many
attempts.** Check spam first. Supabase's built-in email sender is for trying things out
only: on the development project it stopped after **two emails in an hour** (18 Oct), for
every address. Wait an hour, or ask Kalam whether a proper email sender has been set up.

**`npm install` fails with `Cannot read properties of null (reading 'edgesOut')`.** A bug
in npm 10 that shows up here when adding or upgrading a package. `npm ci` (used for setup)
is not affected. To add or upgrade a package, add `--legacy-peer-deps` to `npm install`.

**`py` is not recognised (Windows).** Install Python 3.13 from python.org; its installer
adds `py`.

**Port 8000 or 5173 is already in use.** Something else (often an earlier run of the app)
is using it. Close that terminal, or start the backend on another port with `--port 8001`
and change `API` in `frontend/vite.config.ts` to match.
