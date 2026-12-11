@echo off
rem Run by Windows Task Scheduler (see register_task.ps1).
rem Runs gvoice-cleanup without the DELETE prompt and appends output to logs\scheduled.txt.
rem Extra arguments are passed through, for example:  --config "C:\path\gvoice-cleanup.toml"
setlocal
cd /d "%~dp0.."
if not exist logs mkdir logs
echo ==== %DATE% %TIME% ==== >> "logs\scheduled.txt"
".venv\Scripts\gvoice-cleanup.exe" run --yes %* >> "logs\scheduled.txt" 2>&1
exit /b %ERRORLEVEL%
