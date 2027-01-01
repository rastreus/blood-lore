#!/bin/sh
# Renders the film's sound, build/intro/score.wav, with blood-sound. See BUILD.md. BLOOD_SOUND names a checkout of it. Without one,
# the pinned commit is fetched into build/intro/vendor. score.blood is copied in as an example. Nothing here plays a sound.
set -eu
pin=1b735fed945adcb38fd58509201a0b61d150104e
here="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$here/../../build/intro"
work="$(cd "$here/../../build/intro" && pwd)"
sound="${BLOOD_SOUND:-$work/vendor/blood-sound}"
export BLOOD_BIN="${BLOOD_BIN:-$HOME/.blood/bin/blood}" BLOOD_SOUND_SILENT=1

if [ ! -d "$sound" ]; then
  git init -q "$sound"
  git -C "$sound" fetch -q --depth 1 https://github.com/anomalyco/blood-sound.git "$pin"
  git -C "$sound" checkout -q FETCH_HEAD
fi
[ "$(git -C "$sound" rev-parse HEAD)" = "$pin" ] || echo "score.sh: blood-sound is not at $pin, so the sound may differ" >&2

python3 "$here/score.py" > "$work/cues.json"
# Compiling takes two minutes, so it is done only when the source is not the one the program was built from.
program="$sound/target/bloodlore_score"
if [ ! -x "$program" ] || ! cmp -s "$here/score.blood" "$program.from"; then
  cp "$here/score.blood" "$sound/examples/scores/bloodlore_score.blood"
  "$sound/scripts/sounds" build bloodlore_score
  cp "$here/score.blood" "$program.from"
fi
mkdir -p "$work/stems"
"$program" "$work/cues.json" "$work/score.long.wav" "$work/stems"
# The sound runs past the end of the film, and what runs past is laid over the start: the last sample leads into the first.
set -- $(python3 "$here/score.py" --wrap)
ffmpeg -v error -y -i "$work/score.long.wav" -filter_complex \
  "[0]asplit[a][b];[a]atrim=start=$1,asetpts=PTS-STARTPTS[over];[b]atrim=end=$1,asetpts=PTS-STARTPTS[film];[over][film]acrossfade=d=$2:c1=qsin:c2=qsin" \
  -c:a pcm_s24le "$work/score.wav"
"$sound/scripts/sounds" loop-verify "$work/score.wav" --lufs -16 --dbtp -1
