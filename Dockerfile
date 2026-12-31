# ATC Planner on the server (D083): the same app as on the PC, in one container behind the login proxy.
# Data that must survive a redeploy lives in volumes: 97_App/data (database, uploads, nest cache), 90_Plans, 98_Backup.
ARG BASE=python:3.13-slim-bookworm

# Nestbolt built from its source at the pinned tag (rule NR25) on the same Debian as the app: the release's Linux
# binary needs glibc 2.43, newer than this base has (server 04-12: "GLIBC_2.43 not found").
# The tag's commit is pinned too (audit DEBT-25): a tag moved on GitHub would change the nesting output, so the build stops
# instead. A new Nestbolt version changes both lines (git ls-remote https://github.com/skulitom/Nestbolt.git 'refs/tags/<tag>^{}').
FROM rust:1-bookworm AS nestbolt
ARG NESTBOLT_TAG=v0.2.0
ARG NESTBOLT_COMMIT=1c2a354ce6279005bf544276b306207e8ae1c18f
# without benchmarks/ (gigabytes of results; no part of the program reads them)
RUN git clone --depth 1 --branch ${NESTBOLT_TAG} --filter=blob:none --no-checkout https://github.com/skulitom/Nestbolt.git /src \
    && git -C /src sparse-checkout set --no-cone '/*' '!/benchmarks/' && git -C /src checkout -q HEAD \
    && if [ "$(git -C /src rev-parse HEAD)" != "${NESTBOLT_COMMIT}" ]; then \
         echo "Nestbolt ${NESTBOLT_TAG} is not commit ${NESTBOLT_COMMIT} any more: check the tag before building"; exit 1; fi
# the binary only: the build tree and cargo's downloads go in the same step, so the layer kept in the build cache
# (ADR 0091) is a few MB, not the gigabytes of target/ (#725)
WORKDIR /src
RUN (cargo build --release --locked --bin nestbolt || cargo build --release --locked) \
    && cp target/release/nestbolt /nestbolt && (/nestbolt --version || /nestbolt --help) >/dev/null \
    && cd / && rm -rf /src/target "${CARGO_HOME:-/usr/local/cargo}/registry" "${CARGO_HOME:-/usr/local/cargo}/git"

# dwg2dxf of GNU LibreDWG opens the project drawings that come as DWG (T013). A program of its own, called as one: its licence
# (GPL 3 or later) and the address of its source go into the image beside it. The release's own source archive, held to its
# checksum: another content stops the build. A new version changes both lines.
FROM debian:bookworm-slim AS libredwg-built
ARG LIBREDWG_VERSION=0.13.3
ARG LIBREDWG_SHA256=83f1f6e78a744777a481ff4520e4cef3f8ac4b2c1c25671077ca12fe81e8816e
RUN apt-get update && apt-get install -y --no-install-recommends build-essential ca-certificates curl python3 xz-utils && rm -rf /var/lib/apt/lists/*
WORKDIR /src
RUN url=https://github.com/LibreDWG/libredwg/releases/download/${LIBREDWG_VERSION}/libredwg-${LIBREDWG_VERSION}.tar.xz \
    && curl -sSfL --retry 3 -o a.tar.xz "$url" && echo "${LIBREDWG_SHA256}  a.tar.xz" | sha256sum -c - \
    && tar xf a.tar.xz --strip-components 1 && ./configure --disable-bindings --disable-shared --quiet \
    && make -s -C src -j"$(nproc)" && make -s -C programs -j"$(nproc)" dwg2dxf \
    && mkdir -p /out/libredwg && cp programs/dwg2dxf /out/ && strip /out/dwg2dxf && cp COPYING /out/libredwg/ \
    && printf 'GNU LibreDWG %s, GPL 3 or later (COPYING). Source, unchanged: %s\n' "${LIBREDWG_VERSION}" "$url" > /out/libredwg/SOURCE \
    && /out/dwg2dxf --version && cd / && rm -rf /src

FROM scratch AS libredwg
COPY --from=libredwg-built /out /out

# the binary alone: the image takes it from here, so a build that finds it in the cache fetches these few MB
# and not the layers it was built in
FROM scratch AS nestbolt-bin
COPY --from=nestbolt /nestbolt /nestbolt

FROM ${BASE}
# TZ (#258, #439 ADR 0045): the plant's clock, Riyadh. Every date the planner prints or stamps (a plan's issue day,
# today's backlog, run times) is the plant's time, not UTC: a build between midnight and 03:00 printed the day before.
# tzdata gives the zone
ENV PYTHONUNBUFFERED=1 PYTHONUTF8=1 PYTHONHASHSEED=0 ATC_HOST=0.0.0.0 ATC_PORT=8765 TZ=Asia/Riyadh \
    DEBIAN_FRONTEND=noninteractive
# LibreOffice (headless Calc) recalculates the plan Excel; fonts for the print layout
RUN apt-get update && apt-get install -y --no-install-recommends libreoffice-calc-nogui fonts-dejavu-core fonts-liberation ca-certificates tzdata \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
COPY --from=nestbolt-bin /nestbolt 97_App/engine/nestbolt/nestbolt
COPY --from=libredwg /out/dwg2dxf /usr/local/bin/dwg2dxf
COPY --from=libredwg /out/libredwg /usr/share/doc/libredwg
RUN chmod +x docker-entrypoint.sh
EXPOSE 8765
# Coolify's health check command: python /app/healthcheck.py
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 CMD ["python", "/app/healthcheck.py"]
VOLUME ["/app/97_App/data", "/app/90_Plans", "/app/98_Backup"]
# the commit this image is built from (planner-image.yml passes github.sha): /api/ping reports it as build (DEBT-23).
# Last, so a new commit does not rebuild the layers above
ARG ATC_BUILD=
ENV ATC_BUILD=${ATC_BUILD}
ENTRYPOINT ["./docker-entrypoint.sh"]
