@echo off
rem Double-click to test any FIGGO branch on this laptop: it asks which one.
rem Or from a terminal: test-branch.cmd kalam/landing-page
rem What it does: README.md next to this file. Windows only.
rem PSModulePath is cleared so Windows PowerShell finds its own commands: started from
rem PowerShell 7, it would otherwise inherit 7's and miss some (found 4 Nov 2026).
set PSModulePath=
if "%~1"=="" (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0figgo-test.ps1"
) else (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0figgo-test.ps1" -Branch "%~1"
)
