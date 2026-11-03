# How to test any FIGGO branch on your laptop (Windows)

This branch holds only the testing tool and these instructions. It isn't part of the app and
is never merged.

**`test-branch.cmd`** runs any FIGGO branch on your own laptop, so you can test it before it
is merged into `main`. Double-click it and type the branch name. It checks your tools,
downloads the code, installs what that branch needs, builds it, starts it and opens your
browser. Close its window to stop it.

It only ever **reads** from GitHub: it never commits, pushes or changes a branch.

Tested on Windows 11 with Windows PowerShell 5.1 (4 Nov 2026). Not yet tried on a Mac.

| File | What it is |
|---|---|
| `README.md` | These instructions |
| `test-branch.cmd` | What you double-click |
| `figgo-test.ps1` | What it runs (keep it next to `test-branch.cmd`) |

---

## 1. Once: install three tools

| Tool | Where | Check it worked (in a terminal) |
|---|---|---|
| Git | https://git-scm.com | `git --version` |
| Python **3.13** | https://www.python.org/downloads/ | `py -3.13 --version` |
| Node.js **22.12 or newer** (the LTS) | https://nodejs.org | `node --version` |

If one is missing, the tool tells you which.

## 2. Once: get the tool

Open a terminal (PowerShell) and run:

```
cd $HOME
git clone --branch kalam/testing-guide --single-branch https://github.com/mohd-kalam121/FIGGO.git FIGGO-tool
```

That makes **`C:\Users\<you>\FIGGO-tool`** with just this branch's three files. GitHub may ask
you to sign in the first time.

**Don't switch your existing FIGGO folder to this branch.** This branch has only these three
files, so all the app's files would disappear from that folder until you switched back. Keep
the tool in its own `FIGGO-tool` folder.

**Without Git commands:** on GitHub, on this branch, click **Code > Download ZIP**. Right-click
the ZIP, choose **Properties**, tick **Unblock**, click **OK**, then unzip it into any folder.
(Windows marks downloaded files and would otherwise warn each time; if it still shows
"Windows protected your PC", choose **More info > Run anyway**.)

## 3. First run

In `FIGGO-tool`, double-click **`test-branch.cmd`**. It lists the branches on GitHub and asks which one to test.
Type the name exactly, for example `kalam/landing-page`, and press Enter.

The first time it:
- makes a folder **`C:\Users\<you>\FIGGO-test`**. It's outside OneDrive on purpose: OneDrive's
  syncing breaks installs;
- downloads FIGGO into it (GitHub may ask you to sign in once);
- installs that branch's libraries, which takes a few minutes the first time.

Then your browser opens the branch. **Leave the black window open while you test**; close it to
stop the app.

Without settings (step 4) the app still runs, but sign-up, login and anything needing a key
says it "isn't set up".

## 4. Once: settings

Open `C:\Users\<you>\FIGGO-test\settings` (made by the first run) and add these files.
**Kalam sends you the values; the secrets come separately and securely.** Never share these
files, email them or put them on GitHub.

| File | Used for | What goes in it |
|---|---|---|
| `default.env` | every branch without a file of its own | `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `APP_URL` (development Supabase project) |
| `kalam-insights-dashboard.env` | `kalam/insights-dashboard` | the three above, plus `ZERNIO_API_KEY` (**secret**) and `INSIGHTS_DEMO_ACCOUNTS` |
| `business-setup.env` | `business-setup` | the three above, plus `DATABASE_URL` (**secret**). Leave `ZERNIO_API_KEY`, `ANTHROPIC_API_KEY` and `SUPABASE_SERVICE_ROLE_KEY` **empty** unless the builder says otherwise |

**The name of a branch's file** is the branch name with `/` written as `-`, plus `.env`.
For a new branch that needs its own settings, its builder tells you what goes in it (they
write it in the pull request).

Every run copies the right file into the branch, so **change settings here**, never inside
the branch's folder.

## 5. Every time after that

Everything is in `C:\Users\<you>\FIGGO-test`:

| To test | Double-click |
|---|---|
| A branch you've tested before | **`Test <branch>.cmd`**, e.g. `Test kalam-landing-page.cmd` |
| Any branch, new or old | **`Test any branch.cmd`**, then type its name |

It always updates to the branch's **latest commit**, and the window shows which one
("Testing: e11ebc0 ..."). Libraries are only reinstalled when they changed, so a repeat run
takes seconds.

**Several branches at once** is fine: each gets its own folder and its own port, and the
window says which ("Port 8000 is busy, using 8001").

## 6. Database changes

Some branches change the database (they bring "migrations"). If one has changes that haven't
run yet, the tool **lists them and asks before applying them**:

> Apply them now? Type Y to apply, anything else to skip

They change the shared **development** database for everyone, before the branch is merged.
Say **Y** only for the branch you are testing, and tell its builder you did.

## 7. Reporting what you find

Use the branch's **pull request on GitHub**:
- write what you tried, what you expected and what happened, and copy the
  "Testing: <commit>" line from the window, so the builder knows which version you tested;
- then **Approve**, or **Request changes**.

## What's in FIGGO-test

| Folder or file | What it is |
|---|---|
| `repo\` | The tool's own copy of `main`. Don't edit it. |
| `branches\<branch>\` | One folder per branch you've tested, with its own libraries. |
| `settings\` | Your settings (step 4). |
| `Test <branch>.cmd` | Shortcuts, made the first time you test a branch. |
| `figgo-test.ps1` | A copy of the tool, used by the shortcuts. |

**Saving space:** a merged or closed branch's folder can go: delete
`branches\<branch>` and its `Test <branch>.cmd`. Each takes several hundred MB.
Deleting all of `FIGGO-test` is also fine: the next run starts afresh (keep `settings\` first).

## If something goes wrong

| The window says | What to do |
|---|---|
| "Git / Python 3.13 / Node.js ... is not installed" | Install it (step 1), then run again |
| "There is no branch called ..." | Check the spelling: names are case-sensitive and usually start with `kalam/` or similar. The list at the start shows them |
| "Files in ... were changed by hand" | Something edited that branch's folder. Delete `FIGGO-test\branches\<branch>` and run again |
| "... failed (see the messages above)" | Copy the window's text into the pull request, or send it to the builder |
| "The server didn't start" | Usually missing or wrong settings: check that branch's file in `settings\` |
| The page says sign-up / insights / photos "isn't set up" | That branch's settings file is missing a value (step 4) |
| A page says it can't reach the server | The black window was closed: run the shortcut again |

## Getting a newer version of this tool

When Kalam says the tool has changed:

```
cd $HOME\FIGGO-tool
git pull
```

Then double-click `test-branch.cmd` once: that also updates the copy the shortcuts use. Your
settings and shortcuts in `FIGGO-test` stay as they are. (If you used the ZIP instead,
download it again and replace the two files.)
