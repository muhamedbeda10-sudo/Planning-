@echo off
chcp 65001 >nul
title ATC Planner
cd /d "%~dp0\97_App"
if not exist "%~dp0.venv\Scripts\python.exe" (
  echo First run Setup.bat once.
  pause
  exit /b 1
)
"%~dp0.venv\Scripts\python.exe" app.py
pause
