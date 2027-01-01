#!/bin/sh
# Fetch the pinned Lore C library and header into lore/vendor, where the lore package links it. Nothing here is committed.
# The digest is the one GitHub publishes for the release asset.
set -eu
cd "$(dirname "$0")"
version=0.16.0
asset="liblore-v$version-aarch64-apple-darwin.tar.gz"
url="https://github.com/EpicGames/lore/releases/download/v$version/$asset"
sha256=e9fed72e4d3fac85137971aabc8f3db59d1971633954ef63698f5479dc7790cf

[ "$(uname -sm)" = "Darwin arm64" ] || { echo "fetch-lore: only macOS arm64 is wired up so far" >&2; exit 1; }
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir "$work/out"
curl -fsSL "$url" -o "$work/$asset"
echo "$sha256  $work/$asset" | shasum -a 256 -c - >/dev/null
tar -xzf "$work/$asset" -C "$work/out"
rm -rf lore/vendor
mkdir -p lore/vendor/lib lore/vendor/include
mv "$work/out/liblore.dylib" lore/vendor/lib/
mv "$work/out/lore.h" lore/vendor/include/
mv "$work/out/LICENSE.txt" "$work/out/THIRD-PARTY-NOTICES.txt" lore/vendor/
echo "fetch-lore: Lore $version in lore/vendor"
