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
# Without the fallback Lore would put the token store's key in the login keychain
unset LORE_AUTH_PATH LORE_GLOBAL_PATH LORE_USE_SERVICE LORE_SERVICE_EXECUTABLE
export LORE_SERVICE_SOCKET="blood_lore_${scratch##*.}_$$"
HOME="$scratch/home" LORE_AUTH_STORE=fallback build/integration "$scratch/work"
