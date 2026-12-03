@echo off
rem Build the web UI (web\out) with the portable Node in tools\node. app.py serves web\out at /.
set "PATH=%~dp0node;%PATH%"
cd /d "%~dp0..\web"
call npm run build
