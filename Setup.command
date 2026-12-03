#!/bin/bash
# One time (macOS / Linux, D078): makes .venv here, installs the Python packages and downloads the Nestbolt engine.
# Needs Python 3.13 (python.org or Homebrew) and, for the plan Excel recalculation, LibreOffice (libreoffice.org).
cd "$(dirname "$0")"
PY=$(command -v python3.13 || command -v python3)
if [ -z "$PY" ]; then echo "Python 3.13 not found. Install it from python.org, then run Setup again."; read -r; exit 1; fi
"$PY" -m venv .venv || { echo "Could not make .venv"; read -r; exit 1; }
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt || { echo "pip install failed"; read -r; exit 1; }
.venv/bin/python 97_App/tools/get_nestbolt.py
if [ ! -x /Applications/LibreOffice.app/Contents/MacOS/soffice ] && ! command -v soffice >/dev/null; then
  echo "NOTE: LibreOffice is not installed. Plans need it to recalculate the Excel (libreoffice.org)."
fi
echo; echo "Done. Start the app with Start_App.command"
