#!/bin/sh
# Builds media/intro/blood-lore-intro.mp4. See BUILD.md. BLOODSHOT names the checkout, ~/bloodshot unless it is set.
set -eu
here="$(cd "$(dirname "$0")" && pwd)"
bloodshot="${BLOODSHOT:-$HOME/bloodshot}"
work="$here/../../build/intro"
mkdir -p "$work" "$bloodshot/src/examples/flagship/bloodlore"
work="$(cd "$work" && pwd)"

python3 "$here/cut.py" --check
cp "$here"/cut.blood "$here"/drip.blood "$here"/main.blood "$bloodshot/src/examples/flagship/bloodlore/"

cd "$bloodshot"
./scripts/bloodshot verify bloodlore
sh "$here/score.sh"
# At twice the size and without loss, then averaged down: the serifs are thin, and four samples a pixel keep them clean.
./scripts/bloodshot render bloodlore "$work/master.rgb.mov" --size 3840x2160 --shutter-samples 1 --shutter-deg 0 --no-audio
# A constant quantiser and a keyframe at each end: the same picture coded the same way, so the loop meets itself to the bit.
last="$(python3 "$here/cut.py" --shots | awk 'END { print $2 }')"
ffmpeg -v error -y -i "$work/master.rgb.mov" -i "$work/score.wav" -map 0:v -map 1:a \
  -vf "scale=1920:1080:flags=area:out_color_matrix=bt709:out_range=tv,format=yuv420p,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv" \
  -c:v libx264 -preset slow -qp 12 -profile:v high -level 4.1 -g 60 -force_key_frames "expr:eq(n,$last)" \
  -c:a aac -b:a 320k -movflags +faststart "$work/film.mp4"
./scripts/bloodshot qa --video "$work/film.mp4" --strict-small-patch --seam --json > "$work/qa.json" || {
  echo "build.sh: bloodshot qa refused the film, see $work/qa.json" >&2
  exit 1
}
mv "$work/film.mp4" "$here/blood-lore-intro.mp4"
echo "$here/blood-lore-intro.mp4"
