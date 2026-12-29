#!/bin/sh
# Publish main: build the exact commit from a clean copy, push it, wait until the site serves it.
# A commit that does not build never reaches main; one the host did not deploy is reported.
# Usage: sh tools/publish.sh
set -eu
SITE=${SITE:-https://juanancid.pages.dev}
WAIT=${WAIT:-600}  # seconds
cd "$(dirname "$0")/.."

fail() { echo "publish: $*" >&2; exit 1; }

[ "$(git symbolic-ref -q --short HEAD)" = main ] || fail "not on main; nothing pushed"
[ -z "$(git status --porcelain)" ] || fail "uncommitted changes; nothing pushed"
git fetch -q origin main
git merge-base --is-ancestor FETCH_HEAD HEAD || fail "origin/main has commits missing here; nothing pushed"
sha=$(git rev-parse HEAD)

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
git clone -q --no-hardlinks . "$tmp/site"
[ ! -x bin/hugo ] || { mkdir "$tmp/site/bin"; cp bin/hugo "$tmp/site/bin/"; }
sh "$tmp/site/tools/build.sh" >"$tmp/log" 2>&1 || { cat "$tmp/log" >&2; fail "the build failed; nothing pushed"; }

git push -q origin "$sha:refs/heads/main"
echo "pushed $sha, waiting for $SITE"
end=$(($(date +%s) + WAIT))
until [ "$(curl -fsS -m 20 "$SITE/version.txt?$(date +%s)" 2>/dev/null)" = "$sha" ]; do
  [ "$(date +%s)" -lt "$end" ] || fail "pushed, but $SITE does not serve $sha after ${WAIT}s: main and the site differ. Look at the host's build log; retry it or revert the commit"
  sleep 10
done
echo "live: $SITE serves $sha"
