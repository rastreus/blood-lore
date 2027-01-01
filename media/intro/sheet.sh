#!/bin/sh
# A contact sheet of the finished film: five moments of each drip, and every card with all of its type up.
# Writes build/intro/contact-sheet.png, and the same frames at full size in build/intro/frames.
set -eu
here="$(cd "$(dirname "$0")" && pwd)"
work="$here/../../build/intro"
rm -rf "$work/frames"
mkdir -p "$work/frames"
picks="$(python3 "$here/cut.py" --shots | awk '/drip/ { print $1, $1 + 50, $1 + 70, $1 + 100, $2; next } { print $2 }' | tr '\n' ' ')"
select="$(for f in $picks; do printf '+eq(n,%s)' "$f"; done)"
ffmpeg -v error -y -i "$here/blood-lore-intro.mp4" -vf "select='0$select'" -fps_mode passthrough "$work/frames/%02d.png"
for f in $picks; do echo "$f"; done | awk '{ printf "%02d f%04d\n", NR, $1 }' | while read -r n f; do mv "$work/frames/$n.png" "$work/frames/$f.png"; done
ffmpeg -v error -y -pattern_type glob -i "$work/frames/*.png" \
  -vf "scale=960:-1:flags=area,tile=4x6:padding=12:margin=12:color=0x555555" -frames:v 1 -update 1 "$work/contact-sheet.png"
echo "$work/contact-sheet.png"
