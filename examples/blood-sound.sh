#!/bin/sh
# Build and run examples/blood-sound against liblore.dylib in an isolated scratch directory.
set -eu
cd "$(dirname "$0")/.."
export PATH="$HOME/.blood/bin:$PATH"
[ -f lore/vendor/lib/liblore.dylib ] || sh fetch-lore.sh
mkdir -p build/lib build/scratch
cp lore/vendor/lib/liblore.dylib build/lib/
blood build blood_sound.main "$@" -o build/blood-sound
scratch=$(mktemp -d "$PWD/build/scratch/blood-sound.XXXXXX")
mkdir "$scratch/home" "$scratch/work"
unset LORE_AUTH_PATH LORE_GLOBAL_PATH LORE_USE_SERVICE LORE_SERVICE_EXECUTABLE
export LORE_SERVICE_SOCKET="blood_lore_blood_sound_$$"
HOME="$scratch/home" LORE_AUTH_STORE=fallback build/blood-sound "$scratch/work"
