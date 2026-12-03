# ATC Planner on the server (D083): the same app as on the PC, in one container behind the login proxy.
# Data that must survive a redeploy lives in volumes: 97_App/data (database, uploads, nest cache), 90_Plans, 98_Backup.
ARG BASE=python:3.13-slim-bookworm
FROM ${BASE}
ENV PYTHONUNBUFFERED=1 PYTHONUTF8=1 PYTHONHASHSEED=0 ATC_HOST=0.0.0.0 ATC_PORT=8765 \
    DEBIAN_FRONTEND=noninteractive
# LibreOffice (headless Calc) recalculates the plan Excel; fonts for the print layout
RUN apt-get update && apt-get install -y --no-install-recommends libreoffice-calc-nogui fonts-dejavu-core fonts-liberation ca-certificates \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# the Nestbolt engine of this machine (Linux x64), checked by its sha256
ARG NESTBOLT=1
RUN if [ "$NESTBOLT" = "1" ]; then python 97_App/tools/get_nestbolt.py; fi
RUN chmod +x docker-entrypoint.sh
EXPOSE 8765
VOLUME ["/app/97_App/data", "/app/90_Plans", "/app/98_Backup"]
ENTRYPOINT ["./docker-entrypoint.sh"]
