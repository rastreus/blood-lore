# blood-lore introduction

60.8 seconds at 1080p30, with sound: 1,824 frames. It opens and closes on the same fall of the same drop, played once through: the
drop forms, falls, lands and settles, and the finished mark stands still for 0.9 seconds before the cut. Looped, the film cuts from
that mark back to the empty orbit it opens on, and the end of its sound leads into the start. The film here is build output and is not
in git. The copy the site plays is: `docs/blood-lore-intro.mp4`, with its settled mark as the poster, `docs/blood-lore-intro.png`.
After a new cut, replace both.

Bloodshot draws all of it and blood-sound plays all of it. There are no stills, no footage and no recordings.

- `SCRIPT.md`: the words, verbatim.
- `manifest.json`: the cut. Every shot's frames, the black after it, and every block of type, rule, box and bar with its place.
- `cut.py`: holds the manifest to the script and to the brief's lengths, and writes `cut.blood`.
- `cut.blood`: the manifest as the film's tables. Generated.
- `drip.blood`: the drip, from its generator, `make_anim.py`, as vectors, without the seam that looped it. Geometry is `docs/logo.svg`'s.
- `main.blood`: sets each line of type, squeezes it to its block, and draws the shot.
- `score.py`: reads the cut and writes the cue sheet. Move a card and its sound moves with it.
- `score.blood`: renders the cue sheet with blood-sound, and makes the drop of water.
- `score.sh`: the sound. `type.swift`: the faces side by side. `build.sh`, `sheet.sh`: the film and its contact sheet.

Cream is Git and everyone else; red is Lore, and what Lore keeps. The bars on the telemetry card share one scale, and the widest is
375 MiB.

## Type

Statements are in Hiragino Mincho ProN W6 and readouts in Helvetica Neue Condensed Bold, both from macOS. The Mincho stands in for
NIS-JTC-Win-M9, the licensed face of Evangelion's English title cards, which is not on this Mac. Like it, this is a Japanese Mincho
with Latin letters drawn to match: upright stress, flat serifs, terminals cut as if by a brush, and a straight leg on the R.

Lines are squeezed to between 60 and 76 percent of their width, as the show does it. That thins the stems and leaves the hairlines,
and M9 is heavier than W6 to begin with, so each line is drawn seven times across 1.8 percent of its height to put weight back.

## Sound

Everything is blood-sound's own synthesis, on a low D, with no tune. Under the cards lie `modal_bowed_plate`, `bowed_cello`,
`analog_sub` and `gran_frozen_choir`. Cards change on `taiko`, the
three big ones behind a `deep_sub_pass`, and what cuts in after that ticks on `wood_light`. The bed stops for the flash words.
It is rendered two seconds long, and the two seconds are laid over the start.

The drop is water, and has no voice in the catalogue: `single_drip` rises in pitch and cannot be told to fall. `score.blood` makes it
of sines. The plip slides from 1,760 Hz to 1,175 in about 40 ms and is gone in 120. Ten reflections follow, the first after 85 ms,
each softer, a little later and further to the side than the last, and gone in just over a second, as the drawn ripples are.
Nothing in it is below 1,100 Hz.

## Build

Needs Bloodshot at `~/bloodshot`, pinned at 3b4d35c and patched as the Strata film's `BUILD.md` says, with its own Blood 0.0.23.
These files are not a package of this repository's workspace and do not compile under Blood 0.0.30. `build.sh` copies them into
Bloodshot as `src/examples/flagship/bloodlore`. It also needs Python 3.9 and FFmpeg. blood-sound, pinned at 1b735fe, runs on Blood
0.0.30: `score.sh` fetches it into `build/intro/vendor` the first time and builds it, which takes about three minutes. A change to `score.blood` takes two.

```sh
python3 media/intro/cut.py
sh media/intro/build.sh
sh media/intro/sheet.sh
swift media/intro/type.swift build/intro
```

Expect `CLEAN` over 1,824 frames and `SEAMLESS` from the sound. The film lands at `media/intro/blood-lore-intro.mp4`. The lossless 4K
master, `qa.json`, `score.wav` and its stems, and the sheets are in `build/intro/`. The build takes about a minute.

## Worth knowing

- Bloodshot takes 4,096 triangles an upload and full-size type overruns it, so every coat of every line has a layer of its own.
- It mixes alpha in linear light. The drip was made in sRGB, so its ripples are mixed first and laid with `Lighten` and `Darken`.
- The render is twice the size and averaged down. At 1080 the serifs come out rough.
- `verify` reads type against what is under it. The extra coats are ink on the same ink, so they go down after the line, as bare outlines.
- `cut.py` refuses a cut that leaves anything up for less than 0.4 seconds, or brings two things in closer together than that.
- The four flash words take turns in the top and bottom halves. `build.sh` stops if `qa` finds a flash, a small one included.
