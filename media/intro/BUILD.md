# blood-lore introduction

47.6 seconds at 1080p30, silent: 1,429 frames. It opens and closes on the same fall of the same drop, and its first and last
frames are the same picture to the bit, so it loops. The film is build output and is not in git.

Bloodshot draws all of it. There are no stills and no footage.

- `SCRIPT.md`: the words, verbatim.
- `manifest.json`: the cut. Every shot's frames, the black after it, and every block of type, rule, box and bar with its place.
- `cut.py`: holds the manifest to the script and to the brief's lengths, and writes `cut.blood`.
- `cut.blood`: the manifest as the film's tables. Generated.
- `drip.blood`: the drip, constant for constant from its generator, `make_anim.py`, as vectors. Geometry is `docs/logo.svg`'s.
- `main.blood`: sets each line of type, squeezes it to its block, and draws the shot.
- `build.sh`, `sheet.sh`: the film and its contact sheet.

Type is Bodoni 72 Bold for statements and Helvetica Neue Condensed Bold for readouts, both from macOS. Cream is Git and everyone
else; red is Lore, and what Lore keeps. The bars on the telemetry card share one scale, and the widest is 375 MiB.

## Build

Needs Bloodshot at `~/bloodshot`, pinned at 3b4d35c and patched as the Strata film's `BUILD.md` says, with its own Blood 0.0.23.
These files are not a package of this repository's workspace and do not compile under Blood 0.0.30. `build.sh` copies them into
Bloodshot as `src/examples/flagship/bloodlore`. It also needs Python 3.9 and FFmpeg.

```sh
python3 media/intro/cut.py
sh media/intro/build.sh
sh media/intro/sheet.sh
```

Expect `CLEAN` over 1,429 frames. The film lands at `media/intro/blood-lore-intro.mp4`. The lossless 4K master, `qa.json` and the
contact sheet are in `build/intro/`. The build takes about a minute.

## Worth knowing

- Bloodshot takes 4,096 triangles an upload and full-size Bodoni overruns it, so every line has a layer of its own.
- It mixes alpha in linear light. The drip was made in sRGB, so its ripples are mixed first and laid with `Lighten` and `Darken`.
- The render is twice the size and averaged down. At 1080 the serifs, which are hairlines, come out rough.
- The four flash words take turns in the top and bottom halves. Full height, each would flash the same cells four times in half
  a second, over the limit of three. `build.sh` stops if `qa` finds a flash, a small one included.
