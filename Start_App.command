#!/bin/bash
# Start the planning app (macOS / Linux, D078). Opens http://127.0.0.1:8765 . Keep this window open while you work.
cd "$(dirname "$0")/97_App"
if [ ! -x ../.venv/bin/python ]; then echo "First run Setup.command once."; read -r; exit 1; fi
exec ../.venv/bin/python app.py
