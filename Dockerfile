# ATC Planner on the server (D083): the same app as on the PC, in one container behind the login proxy.
# Data that must survive a redeploy lives in volumes: 97_App/data (database, uploads, nest cache), 90_Plans, 98_Backup.
ARG BASE=python:3.13-slim-bookworm

# Nestbolt built from its source at the pinned tag (rule NR25) on the same Debian as the app: the release's Linux
# binary needs glibc 2.43, newer than this base has (server 04-12: "GLIBC_2.43 not found").
FROM rust:1-bookworm AS nestbolt
ARG NESTBOLT_TAG=v0.2.0
RUN git clone --depth 1 --branch ${NESTBOLT_TAG} https://github.com/skulitom/Nestbolt.git /src
WORKDIR /src
RUN (cargo build --release --locked --bin nestbolt || cargo build --release --locked) \
    && cp target/release/nestbolt /nestbolt && (/nestbolt --version || /nestbolt --help) >/dev/null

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
COPY --from=nestbolt /nestbolt 97_App/engine/nestbolt/nestbolt
RUN chmod +x docker-entrypoint.sh
EXPOSE 8765
# Coolify's health check command: python /app/healthcheck.py
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 CMD ["python", "/app/healthcheck.py"]
VOLUME ["/app/97_App/data", "/app/90_Plans", "/app/98_Backup"]
ENTRYPOINT ["./docker-entrypoint.sh"]
