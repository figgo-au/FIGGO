# Run one FIGGO branch on this laptop, to test it before it is merged (Windows).
#
#   Double-click test-branch.cmd and type the branch name, or double-click a
#   "Test <branch>.cmd" shortcut that this script made the first time.
#
# What it does, every time:
#   1. Checks Git, Python 3.13 and Node 22.12+ are installed.
#   2. Keeps its own copy of the repo in %USERPROFILE%\FIGGO-test (outside OneDrive, whose
#      syncing breaks installs), and one folder per branch, updated to the latest commit.
#   3. Copies that branch's settings from FIGGO-test\settings (see the README there).
#   4. Installs Python and Node libraries only when they changed, then builds the front end.
#   5. If the branch has database changes that haven't run, asks before applying them.
#   6. Starts the server on a free port and opens the browser. Close the window to stop it.
#
# It never commits, pushes or changes the branch on GitHub. Plain ASCII on purpose: Windows
# PowerShell 5.1 misreads other characters in a script file.

param(
    [string]$Branch = "",
    [int]$Port = 0,
    [string]$Open = "/",
    [string]$Root = (Join-Path $env:USERPROFILE "FIGGO-test"),
    [switch]$NoBrowser,     # for automated checks: don't open a browser
    [switch]$NoPause        # for automated checks: don't wait for Enter on an error
)

$ErrorActionPreference = "Stop"
$RepoUrl = "https://github.com/figgo-au/FIGGO.git"
# The page to open: an address on this site, like /insights. Anything else (some terminals
# turn "/insights" into a Windows path before it gets here) is refused, not guessed at.
$OpenOk = $Open -match "^/[A-Za-z0-9/_.?=&#-]*$"

function Say([string]$Text) { Write-Host "==> $Text" -ForegroundColor Green }
function Warn([string]$Text) { Write-Host "    $Text" -ForegroundColor Yellow }
function Fail([string]$Text) {
    Write-Host ""
    Write-Host "STOPPED: $Text" -ForegroundColor Red
    if (-not $NoPause) { [void](Read-Host "Press Enter to close") }
    exit 1
}
function Run([string]$What, [scriptblock]$Command) {
    & $Command
    if ($LASTEXITCODE -ne 0) { Fail "$What failed (see the messages above)." }
}
# Runs a program whose output we hide, and returns whether it worked. In Windows PowerShell
# 5.1, hiding a program's error output while "Stop" is on can turn a harmless warning into a
# crash, so "Stop" is off for just this call.
function Quietly([scriptblock]$Command) {
    $ErrorActionPreference = "Continue"
    & $Command *> $null
    return ($LASTEXITCODE -eq 0)
}

# --- 1. Tools -------------------------------------------------------------------------------

if (-not $OpenOk) { Fail "-Open must be a page on the site starting with /, like /insights (got '$Open')." }
Say "Checking Git, Python and Node"
if (-not (Get-Command git -ErrorAction SilentlyContinue)) { Fail "Git is not installed. Get it from https://git-scm.com" }
if (-not (Get-Command node -ErrorAction SilentlyContinue)) { Fail "Node.js is not installed. Get version 22 (LTS) from https://nodejs.org" }
$nodeVersion = [version]((node --version).TrimStart("v"))
if ($nodeVersion -lt [version]"22.12.0") { Fail "Node.js $nodeVersion is too old: install 22.12 or newer from https://nodejs.org" }
if (-not (Get-Command py -ErrorAction SilentlyContinue)) { Fail "Python is not installed. Get Python 3.13 from https://www.python.org/downloads/" }
if (-not (Quietly { py -3.13 --version })) { Fail "Python 3.13 is not installed. Get it from https://www.python.org/downloads/" }

# --- 2. The code ----------------------------------------------------------------------------

New-Item -ItemType Directory -Force -Path $Root | Out-Null
$Main = Join-Path $Root "repo"
if (-not (Test-Path (Join-Path $Main ".git"))) {
    Say "Downloading FIGGO (first time only)"
    Run "Downloading the repo" { git clone --quiet $RepoUrl $Main }
} else {
    Say "Getting the latest from GitHub"
    # The repo moved to the FIGGO organisation on 5 Nov 2026: point older copies at it.
    Run "Pointing at the FIGGO repo" { git -C $Main remote set-url origin $RepoUrl }
    Run "Fetching from GitHub" { git -C $Main fetch --quiet --prune origin }
}
# Our own copy of main, kept current, so the shortcuts below always run main's newest
# version of this script. Nobody edits files in it.
Run "Updating the copy of main" { git -C $Main checkout --quiet --detach origin/main }

# Until this script is on main, the shortcuts run this copy of it instead.
$Self = Join-Path $Root "figgo-test.ps1"
if ($PSCommandPath -and ((Resolve-Path $PSCommandPath).Path -ne $Self)) { Copy-Item $PSCommandPath $Self -Force }

function Write-Shortcut([string]$Path, [string]$Arguments) {
    # Prefer main's script; fall back to the copy above while main doesn't have one.
    # PSModulePath is cleared so Windows PowerShell finds its own commands even when this is
    # started from PowerShell 7 (see test-branch.cmd).
    $text = "@echo off`r`n" +
        "set PSModulePath=`r`n" +
        "set S=%~dp0repo\scripts\figgo-test.ps1`r`n" +
        "if not exist `"%S%`" set S=%~dp0figgo-test.ps1`r`n" +
        "powershell -NoProfile -ExecutionPolicy Bypass -File `"%S%`" $Arguments`r`n"
    if (-not (Test-Path $Path) -or (Get-Content $Path -Raw) -ne $text) { [System.IO.File]::WriteAllText($Path, $text) }
}
Write-Shortcut (Join-Path $Root "Test any branch.cmd") ""

if (-not $Branch) {
    Write-Host ""
    Write-Host "Branches on GitHub:"
    git -C $Main for-each-ref --sort=-committerdate --format="  %(refname:lstrip=3)" refs/remotes/origin | Where-Object { $_ -notmatch "HEAD" }
    Write-Host ""
    $Branch = (Read-Host "Which branch do you want to test").Trim()
    if (-not $Branch) { Fail "No branch given." }
}
if (-not (Quietly { git -C $Main rev-parse --verify --quiet "origin/$Branch" })) { Fail "There is no branch called '$Branch' on GitHub. Check the spelling (it is case-sensitive)." }

$Safe = $Branch -replace "[^A-Za-z0-9._-]", "-"
$Dir = Join-Path (Join-Path $Root "branches") $Safe
if (-not (Test-Path $Dir)) {
    Say "Making a folder for $Branch"
    Run "Making the branch folder" { git -C $Main worktree add --quiet --detach $Dir "origin/$Branch" }
} else {
    if (git -C $Dir status --porcelain --untracked-files=no) {
        Fail "Files in $Dir were changed by hand. Undo those changes (or delete that folder) and run this again."
    }
    Say "Updating $Branch to its latest commit"
    Run "Updating the branch folder" { git -C $Dir checkout --quiet --detach "origin/$Branch" }
}
$commit = git -C $Dir log -1 --format="%h %s"
Warn "Testing: $commit"

# --- 3. Settings ----------------------------------------------------------------------------

$SettingsDir = Join-Path $Root "settings"
New-Item -ItemType Directory -Force -Path $SettingsDir | Out-Null
$settingsNote = Join-Path $SettingsDir "README.txt"
if (-not (Test-Path $settingsNote)) {
    $note = "Settings for testing FIGGO branches (backend\.env for each branch).`r`n`r`n" +
        "default.env           used by every branch that has no file of its own`r`n" +
        "<branch>.env          for one branch: its name with / written as -,`r`n" +
        "                      e.g. kalam-insights-dashboard.env for kalam/insights-dashboard`r`n`r`n" +
        "Each run copies the right file into that branch's backend\.env, so change settings here,`r`n" +
        "not in the branch folder. These files hold secrets: never share or commit them.`r`n"
    [System.IO.File]::WriteAllText($settingsNote, $note)
}
$branchSettings = Join-Path $SettingsDir "$Safe.env"
$defaultSettings = Join-Path $SettingsDir "default.env"
$envFile = Join-Path $Dir "backend\.env"
if (Test-Path $branchSettings) {
    Say "Settings: settings\$Safe.env"
    Copy-Item $branchSettings $envFile -Force
} elseif (Test-Path $defaultSettings) {
    Say "Settings: settings\default.env (no settings\$Safe.env for this branch)"
    Copy-Item $defaultSettings $envFile -Force
} else {
    Warn "No settings found in $SettingsDir"
    Warn "The app will run, but sign-up, login and anything needing a key will say it isn't set up."
    if (Test-Path $envFile) { Remove-Item $envFile -Force }
}

# --- 4. Libraries and build -----------------------------------------------------------------

# A fingerprint of the files that list a branch's libraries: when it changes, reinstall.
# .NET's SHA-256 rather than Get-FileHash, which is missing when Windows PowerShell is started
# from PowerShell 7 (it inherits 7's module paths).
function Fingerprint([string[]]$Files) {
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        ($Files | Where-Object { Test-Path $_ } | ForEach-Object {
            [System.BitConverter]::ToString($sha.ComputeHash([System.IO.File]::ReadAllBytes($_))) -replace "-", ""
        }) -join ","
    } finally {
        $sha.Dispose()
    }
}

$Backend = Join-Path $Dir "backend"
$Python = Join-Path $Backend ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    Say "Making the Python environment (first time for this branch)"
    Run "Making the Python environment" { py -3.13 -m venv (Join-Path $Backend ".venv") }
}
$pyStamp = Join-Path $Backend ".venv\figgo-installed.txt"
$pyPrint = Fingerprint @((Join-Path $Backend "requirements.txt"), (Join-Path $Backend "requirements-dev.txt"))
if (-not (Test-Path $pyStamp) -or (Get-Content $pyStamp -Raw).Trim() -ne $pyPrint) {
    Say "Installing Python libraries"
    Run "Installing Python libraries" { & $Python -m pip install --quiet --disable-pip-version-check -r (Join-Path $Backend "requirements-dev.txt") }
    Set-Content -Path $pyStamp -Value $pyPrint
} else {
    Warn "Python libraries unchanged since last time"
}

$Frontend = Join-Path $Dir "frontend"
$nodeStamp = Join-Path $Frontend "node_modules\figgo-installed.txt"
$nodePrint = Fingerprint @((Join-Path $Frontend "package-lock.json"))
Push-Location $Frontend
try {
    if (-not (Test-Path $nodeStamp) -or (Get-Content $nodeStamp -Raw).Trim() -ne $nodePrint) {
        Say "Installing front-end libraries"
        Run "Installing front-end libraries" { npm ci --no-audit --no-fund --loglevel=error }
        Set-Content -Path $nodeStamp -Value $nodePrint
    } else {
        Warn "Front-end libraries unchanged since last time"
    }
    Say "Building the front end"
    Run "Building the front end" { npm run build --silent }
} finally {
    Pop-Location
}

# --- 5. Database changes --------------------------------------------------------------------

$dbModule = Join-Path $Backend "db.py"
$hasDatabase = (Test-Path $envFile) -and (Select-String -Path $envFile -Pattern "^\s*DATABASE_URL\s*=\s*\S" -Quiet)
if ((Test-Path $dbModule) -and (Select-String -Path $dbModule -Pattern "def migrate" -Quiet) -and $hasDatabase) {
    Say "Checking for database changes"
    # Read-only: lists the migration files this database hasn't run yet.
    $check = "import db`ntry:`n    with db.connection() as c:`n        try:`n            done = {r['name'] for r in c.execute('SELECT name FROM figgo.schema_migrations')}`n        except Exception:`n            done = set()`n    print('\n'.join(p.name for p in sorted(db.MIGRATIONS.glob('*.sql')) if p.name not in done))`nfinally:`n    db.close()"
    Push-Location $Backend
    try {
        $ErrorActionPreference = "Continue"      # see Quietly: its error output is hidden
        $pending = @(& $Python -c $check 2>$null | Where-Object { $_ })
        $checked = ($LASTEXITCODE -eq 0)
    } finally {
        $ErrorActionPreference = "Stop"
        Pop-Location
    }
    if (-not $checked) {
        Warn "Couldn't check the database (is DATABASE_URL right?). Continuing without database changes."
    } elseif ($pending.Count -eq 0) {
        Warn "The database is up to date"
    } else {
        Write-Host ""
        Write-Host "This branch has database changes that haven't run yet:" -ForegroundColor Yellow
        $pending | ForEach-Object { Write-Host "  $_" }
        Write-Host "They change the shared DEVELOPMENT database for everyone, before this branch is merged." -ForegroundColor Yellow
        $answer = Read-Host "Apply them now? Type Y to apply, anything else to skip"
        if ($answer -match "^[Yy]") {
            Push-Location $Backend
            try { Run "Applying the database changes" { & $Python -m db } } finally { Pop-Location }
        } else {
            Warn "Skipped. Pages that need the new tables may show errors."
        }
    }
}

# --- 6. Run it ------------------------------------------------------------------------------

function Test-PortFree([int]$Number) {
    try {
        $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $Number)
        $listener.Start(); $listener.Stop(); return $true
    } catch { return $false }
}
if ($Port -le 0) { $Port = 8000 }
$wanted = $Port
while (-not (Test-PortFree $Port)) { $Port++ }
if ($Port -ne $wanted) { Warn "Port $wanted is busy, using $Port" }

# A shortcut for next time: double-click it to test this branch again.
$shortcut = Join-Path $Root "Test $Safe.cmd"
Write-Shortcut $shortcut "-Branch `"$Branch`" -Port $wanted -Open `"$Open`""

$address = "http://localhost:$Port$Open"
Write-Host ""
Say "Starting $Branch at $address"
Warn "Leave this window open while you test. Close it (or press Ctrl+C) to stop."
Warn "Next time, double-click: $shortcut"
Write-Host ""

$server = Start-Process -FilePath $Python -ArgumentList @("-m", "uvicorn", "app:app", "--host", "127.0.0.1", "--port", "$Port") `
    -WorkingDirectory $Backend -NoNewWindow -PassThru
$up = $false
for ($i = 0; $i -lt 60 -and -not $server.HasExited; $i++) {
    try {
        Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 "http://127.0.0.1:$Port/api/health" | Out-Null
        $up = $true; break
    } catch { Start-Sleep -Milliseconds 500 }
}
if (-not $up) {
    if (-not $server.HasExited) { Stop-Process -Id $server.Id -Force }
    Fail "The server didn't start (see the messages above)."
}
Say "Ready: $address"
if (-not $NoBrowser) { Start-Process $address }
Wait-Process -Id $server.Id
