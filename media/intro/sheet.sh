#!/bin/sh
# A contact sheet of the finished film: the whole of the opening drip up to the first card, every card with all
# of its type up, and six moments of the closing drip.
# Writes build/intro/contact-sheet.png, and the same frames at full size in build/intro/frames.
set -eu
here="$(cd "$(dirname "$0")" && pwd)"
work="$here/../../build/intro"
rm -rf "$work/frames"
mkdir -p "$work/frames"
picks="$(python3 "$here/cut.py" --shots | awk '
  /drip-in/ { print $1, $1 + 12, $1 + 29, $1 + 40, $1 + 55, $1 + 63, $1 + 67, $1 + 75, $1 + 87, $1 + 99, $2, $2 + 1; next }
  /drip-out/ { print $1, $1 + 29, $1 + 55, $1 + 63, $1 + 75, $2; next }
  { print $2 }' | tr '\n' ' ')"
select="$(for f in $picks; do printf '+eq(n,%s)' "$f"; done)"
ffmpeg -v error -y -i "$here/blood-lore-intro.mp4" -vf "select='0$select'" -fps_mode passthrough "$work/frames/%02d.png"
for f in $picks; do echo "$f"; done | awk '{ printf "%02d f%04d\n", NR, $1 }' | while read -r n f; do mv "$work/frames/$n.png" "$work/frames/$f.png"; done
ffmpeg -v error -y -pattern_type glob -i "$work/frames/*.png" \
  -vf "scale=960:-1:flags=area,tile=4x8:padding=12:margin=12:color=0x555555" -frames:v 1 -update 1 "$work/contact-sheet.png"
echo "$work/contact-sheet.png"
