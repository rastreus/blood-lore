#!/bin/sh
# Build and run tests/integration against liblore.dylib in an isolated scratch directory.
set -eu
cd "$(dirname "$0")"
export PATH="$HOME/.blood/bin:$PATH"
[ -f lore/vendor/lib/liblore.dylib ] || sh fetch-lore.sh
mkdir -p build/lib build/scratch
cp lore/vendor/lib/liblore.dylib build/lib/
blood build integration.main "$@" -o build/integration
scratch=$(mktemp -d "$PWD/build/scratch/integration.XXXXXX")
mkdir "$scratch/home" "$scratch/work"
HOME="$scratch/home" build/integration "$scratch/work"
