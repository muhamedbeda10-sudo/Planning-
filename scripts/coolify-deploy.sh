#!/usr/bin/env bash
# Redeploys one Coolify app after its image was pushed (.github/workflows/image.yml; Production-Control ADR 0040).
# atc-planner is a prebuilt-image app in Coolify: nothing tells Coolify a new image
# exists, so the workflow calls its deploy endpoint, the same as the Redeploy button.
#
#   scripts/coolify-deploy.sh <app-uuid>
#
# env: COOLIFY_URL (the panel), COOLIFY_TOKEN (an API token with the deploy
# permission only).
# No token, URL or uuid: it fails and says so. It runs only after a push to :latest, so a green run would hide that the
# server still has the old version.
set -euo pipefail
summary() { if [[ -n "${GITHUB_STEP_SUMMARY:-}" ]]; then echo "$1" >> "$GITHUB_STEP_SUMMARY"; fi; }

uuid="${1:-}"

if [[ -z "${COOLIFY_TOKEN:-}" || -z "${COOLIFY_URL:-}" || -z "$uuid" ]]; then
  msg="The image is pushed but NOT redeployed: COOLIFY_TOKEN, COOLIFY_URL or the app's uuid is missing (docs/deploy.md). Set it and run again, or Redeploy by hand in Coolify."
  echo "::error::$msg"
  summary "$msg"
  exit 1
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
