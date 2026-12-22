#!/usr/bin/env bash
# Redeploys one Coolify app after its image was pushed (.github/workflows/image.yml; Production-Control ADR 0040).
# atc-planner is a prebuilt-image app in Coolify: nothing tells Coolify a new image
# exists, so the workflow calls its deploy endpoint, the same as the Redeploy button.
#
#   scripts/coolify-deploy.sh <app-uuid> [version-url expected-version]
#
# env: COOLIFY_URL (the panel), COOLIFY_TOKEN (an API token with the deploy
# permission only). With a version URL, it then waits until that URL answers the expected
# version (the new container is healthy and serving) and fails if it never does.
# No token, URL or uuid: it says so and exits 0, so a fork or an unset repository still builds
# (the server then waits for a Redeploy by hand, as before).
set -euo pipefail
summary() { if [[ -n "${GITHUB_STEP_SUMMARY:-}" ]]; then echo "$1" >> "$GITHUB_STEP_SUMMARY"; fi; }

uuid="${1:-}"
version_url="${2:-}"
expected="${3:-}"

if [[ -z "${COOLIFY_TOKEN:-}" || -z "${COOLIFY_URL:-}" || -z "$uuid" ]]; then
  msg="Coolify auto deploy is not set up (COOLIFY_TOKEN, COOLIFY_URL or the app's uuid missing): Redeploy by hand in Coolify (docs/deploy.md)."
  echo "::warning::$msg"
  summary "$msg"
  exit 0
fi

endpoint="${COOLIFY_URL%/}/api/v1/deploy?uuid=${uuid}&force=false"
call() {
  curl -sS --max-time 60 --retry 3 --retry-all-errors --retry-delay 10 -o /tmp/coolify-deploy.json -w '%{http_code}' \
    -X "$1" -H "Authorization: Bearer ${COOLIFY_TOKEN}" -H "Accept: application/json" "$endpoint"
}
code=$(call POST)
# older Coolify versions take the deploy webhook as GET only
[[ "$code" == "405" ]] && code=$(call GET)
if [[ "$code" != 2* ]]; then
  echo "::error::Coolify refused the deploy (HTTP $code): $(head -c 500 /tmp/coolify-deploy.json)"
  exit 1
fi
echo "Coolify queued the deploy: $(head -c 500 /tmp/coolify-deploy.json)"

[[ -z "$version_url" ]] && exit 0

# a pull and a rolling update take ~2.5 min on the server (migrations can add more): first look after 1 min, then every 15 s up to 15 min
sleep 60
for _ in $(seq 1 56); do
  got=$(curl -sS --max-time 15 "$version_url" 2>/dev/null \
    | sed -n 's/.*"version" *: *"\([^"]*\)".*/\1/p' || true)
  if [[ "$got" == "$expected" ]]; then
    echo "Live: $version_url answers $expected"
    summary "Live on the server: ${expected::7}"
    exit 0
  fi
  sleep 15
done
echo "::error::After 15 minutes $version_url still answers '${got:-nothing}', not $expected: see Coolify → the app → Deployments / Logs."
exit 1
