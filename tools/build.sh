#!/bin/sh
# The one build, local and on the host: the pinned Hugo, verified against its checksum, then the checks.
# Usage: sh tools/build.sh
set -eu
HUGO_VERSION=0.170.1
HUGO_SHA256=841a5462853aefc9942e4de1e8a5d75584b6a5181941e6ad3f1d745190e03cd8  # hugo_0.170.1_linux-amd64.tar.gz
cd "$(dirname "$0")/.."

if ! bin/hugo version 2>/dev/null | grep -q "v$HUGO_VERSION-"; then
  tmp=$(mktemp -d)
  curl -fsSL -o "$tmp/hugo.tar.gz" "https://github.com/gohugoio/hugo/releases/download/v$HUGO_VERSION/hugo_${HUGO_VERSION}_linux-amd64.tar.gz"
  echo "$HUGO_SHA256  $tmp/hugo.tar.gz" | sha256sum -c -
  mkdir -p bin
  tar -xzf "$tmp/hugo.tar.gz" -C bin hugo
  rm -rf "$tmp"
fi

bin/hugo --cleanDestinationDir --minify ${HUGO_BASEURL:+--baseURL "$HUGO_BASEURL"}
# The commit this build comes from, so that anyone can tell what the site is serving.
echo "${CF_PAGES_COMMIT_SHA:-$(git rev-parse HEAD)}" > public/version.txt
python3 -I tools/check_site.py
