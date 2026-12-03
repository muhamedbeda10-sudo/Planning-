#!/bin/sh
# First start on an empty data volume: the library database from the seed copy (library only, no plans / backlog).
set -e
D=/app/97_App/data
if [ ! -f "$D/atc.db" ]; then
  mkdir -p "$D" && cp /app/deploy/seed_atc.db "$D/atc.db"
  echo "atc.db created from the seed copy"
fi
cd /app/97_App
exec python app.py --no-browser
