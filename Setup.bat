@echo off
rem One time: makes .venv next to this file and installs the Python packages.
cd /d "%~dp0"
where py >nul 2>nul && (py -3.13 -m venv .venv) || (python -m venv .venv)
if not exist ".venv\Scripts\python.exe" (
  echo Python 3.13 not found. Install it from python.org, then run Setup.bat again.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt
".venv\Scripts\python.exe" 97_App\tools\get_nestbolt.py
echo.
echo Done. Start the app with Start_App.bat
pause
