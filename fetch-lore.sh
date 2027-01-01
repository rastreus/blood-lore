#!/bin/sh
# Fetch the pinned Lore C library and header into lore/vendor, for the generator and for running programs built here.
# Linking uses the published archive pinned in lore/package.blood. Nothing here is committed.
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
# Rebuild the archive that ffi.archives in lore/package.blood pins, and install from it.
package="blood-$asset"
python3 tools/repack.py "$work/out" "$work/$package"
mkdir -p build "$work/vendor"
tar -xzf "$work/$package" -C "$work/vendor"
mv "$work/$package" "build/$package"
rm -rf lore/vendor
mv "$work/vendor" lore/vendor
echo "fetch-lore: Lore $version in lore/vendor"
shasum -a 256 "build/$package"
# Another zlib could compress the same files differently, so a different digest is worth a look but isn't an error
grep -q "$(shasum -a 256 "build/$package" | cut -d" " -f1)" lore/package.blood ||
    echo "fetch-lore: that digest isn't the one pinned in lore/package.blood" >&2
