#!/bin/sh
# Build the spike and run it on a new repository under build/scratch. Any arguments go to `blood build`.
set -eu
cd "$(dirname "$0")"
export PATH="$HOME/.blood/bin:$PATH"
[ -f lore/vendor/lib/liblore.dylib ] || sh fetch-lore.sh
mkdir -p build/lib build/scratch
# The binary looks for the library in lib/ beside itself
cp lore/vendor/lib/liblore.dylib build/lib/
blood build spike.main "$@" -o build/spike
scratch=$(mktemp -d "$PWD/build/scratch/run.XXXXXX")
mkdir "$scratch/home"
# Lore makes a directory for the user under HOME, so it gets a HOME of its own
HOME="$scratch/home" build/spike "$scratch/repo"
