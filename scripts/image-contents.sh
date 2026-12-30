#!/usr/bin/env bash
# What an image is made of beside our own files (Python, the system's packages, the libraries, Nestbolt), as one number.
# image.yml: a pull request writes it on its check ("Image contents: ..."); after a merge the image that was built again
# may skip the tests only when it has the number of the image that was tested. No answer = not the same = everything runs.
#   image-contents.sh <image>                 prints the number
#   image-contents.sh <image> "<check name>"  and writes same=yes|no to $GITHUB_OUTPUT
set -euo pipefail
list=$(docker run --rm --entrypoint sh "$1" -c \
  'set -e; python -V; pip freeze --all; dpkg-query -W; sha256sum /app/97_App/engine/nestbolt/nestbolt')
have=$(printf '%s' "$list" | sha256sum | cut -d' ' -f1)
echo "Image contents: $have"
[ $# -gt 1 ] || exit 0

same=no
api="repos/$GITHUB_REPOSITORY"
if head=$(gh api "$api/commits/$GITHUB_SHA/pulls" --jq ".[] | select(.merge_commit_sha == \"$GITHUB_SHA\") | .head.sha") && [ -n "$head" ] &&
   ids=$(NAME="$2" gh api "$api/commits/$head/check-runs?per_page=100" --jq '.check_runs[]
     | select(.name == env.NAME and .app.slug == "github-actions" and .conclusion == "success") | .id'); then
  for id in $ids; do
    said=$(gh api "$api/check-runs/$id/annotations?per_page=100" --jq '.[].message') || continue
    if grep -qxF "Image contents: $have" <<< "$said"; then same=yes; fi
  done
fi
[ "$same" = yes ] && echo "The image holds what was tested." || echo "Everything runs: the image is not known to hold what was tested."
echo "same=$same" >> "$GITHUB_OUTPUT"
