#!/bin/sh
# Build and run examples/quickstart against liblore.dylib in an isolated scratch directory.
set -eu
cd "$(dirname "$0")/.."
export PATH="$HOME/.blood/bin:$PATH"
[ -f lore/vendor/lib/liblore.dylib ] || sh fetch-lore.sh
mkdir -p build/lib build/scratch
cp lore/vendor/lib/liblore.dylib build/lib/
blood build quickstart.main "$@" -o build/quickstart
scratch=$(mktemp -d "$PWD/build/scratch/quickstart.XXXXXX")
mkdir "$scratch/home"
HOME="$scratch/home" build/quickstart "$scratch/repo"
