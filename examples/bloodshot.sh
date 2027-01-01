#!/bin/sh
# Build and run examples/bloodshot against liblore.dylib in an isolated scratch directory.
set -eu
cd "$(dirname "$0")/.."
export PATH="$HOME/.blood/bin:$PATH"
[ -f lore/vendor/lib/liblore.dylib ] || sh fetch-lore.sh
mkdir -p build/lib build/scratch
cp lore/vendor/lib/liblore.dylib build/lib/
blood build bloodshot.main "$@" -o build/bloodshot
scratch=$(mktemp -d "$PWD/build/scratch/bloodshot.XXXXXX")
mkdir "$scratch/home" "$scratch/work"
unset LORE_AUTH_PATH LORE_GLOBAL_PATH LORE_USE_SERVICE LORE_SERVICE_EXECUTABLE
export LORE_SERVICE_SOCKET="blood_lore_bloodshot_$$"
HOME="$scratch/home" LORE_AUTH_STORE=fallback build/bloodshot "$scratch/work"
