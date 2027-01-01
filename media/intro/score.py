#!/usr/bin/env python3
"""The sound. Reads the cut from cut.py and writes the cue sheet blood-sound renders, on the standard output.

    python3 score.py           the cue sheet, as JSON. Its loudness is asked for a little hot, as the limiter takes some back
    python3 score.py --wrap    the film's length and the length of the wrap, in seconds, for score.sh

Every voice is one of blood-sound's own, synthesized: no recordings. Everything is pitched on D, and there is no tune.
"""
import json, subprocess, sys
from pathlib import Path

cut = json.loads(subprocess.run([sys.executable, str(Path(__file__).resolve().parent / 'cut.py'), '--times'],
                                check=True, capture_output=True, text=True).stdout)
FPS, TOTAL = cut['fps'], cut['frames'] / cut['fps']
WRAP = 2.0                              # seconds rendered past the end and laid over the start; the first drop lands after it
LANDS = 63                              # the frame of the drip on which the drop lands
FLASHES = {'textures', 'meshes', 'levels', 'audio', 'provenance'}

D1, D2, A2, D3, EB3 = 26, 38, 45, 50, 51

if '--wrap' in sys.argv:
    sys.exit(print(TOTAL, WRAP))

cues = []


def note(voice, at, dur, midi, gain, bus, **more):
    cues.append({'kind': 'note', 'id': voice, 'at_s': round(at, 4), 'dur_s': round(dur, 4), 'midi': midi, 'gain_db': gain, 'bus': bus, **more})


def sfx(preset, frame, gain, bus, **more):
    cues.append({'kind': 'sfx', 'id': preset, 'at_s': round(frame / FPS, 4), 'gain_db': gain, 'bus': bus, **more})


# The bed: a bowed plate and a cello on a low D, a sub beneath them and a frozen choir far above. It stops for the flash words.
quiet, run = [], None
for c in cut['cards']:
    a, b = c['first'] / FPS, (c['first'] + c['frames']) / FPS
    if c['id'] in FLASHES:
        run = [run[0] if run else a, b]
    elif run:
        quiet.append(run)
        run = None
spans, start = [], 0.0
for a, b in quiet:
    spans.append((start, a - 0.3))      # gone just before the first word
    start = b + 0.3                     # and back in the black after the last
spans.append((start, TOTAL + WRAP))
for a, b in spans:
    edge = {'fade_in_s': 0.9 if a else 0.0, 'fade_out_s': 0.8 if b < TOTAL else 0.0}
    note('modal_bowed_plate', a, b - a, D2, 0, 'bed', vel=0.5, pan=-0.15, **edge)
    note('bowed_cello', a, b - a, D2, -3, 'bed', vel=0.4, pressure=0.45, bright=0.25, speed=0.3, place=0.0, pan=0.15, **edge)
    note('analog_sub', a, b - a, D1, -13, 'bed', vel=0.5, **edge)
    note('gran_frozen_choir', a, b - a, A2, -9, 'bed', vel=0.4, bright=0.2, **edge)

# Over the bed the choir leans: a half step sour where the card is Git's, and home where it is Lore's.
for name, midi in (('git-versions-code', EB3), ('lore-versions-assets', D3), ('from-inside-the-program', D3)):
    c = next(c for c in cut['cards'] if c['id'] == name)
    note('gran_frozen_choir', c['first'] / FPS, c['frames'] / FPS, midi, -13, 'bed', vel=0.35, bright=0.3, fade_in_s=1.2, fade_out_s=0.9)

# The drop lands: a low boom, the sub falling away under it, and the drop itself, small.
for first in cut['drips']:
    f = first + LANDS
    note('cinema_boom', f / FPS, 2.5, D1, -4, 'drop', vel=0.6)
    sfx('sub_drop', f, -10, 'drop', vel=0.6)
    sfx('single_drip', f, -16, 'drop', vel=0.5)

# A card changes on a soft low drum. What cuts in after it ticks. The large cards are drawn in by a swell.
for c in cut['cards']:
    f, flash = c['first'], c['id'] in FLASHES
    if flash:
        sfx('wood_light', f, -14, 'ticks', vel=0.3)
        continue
    note('taiko', f / FPS, 1.5, D1 + 5, -2, 'cuts', vel=0.5)
    if c['id'] in ('massive-binary-assets', 'lore-versions-assets', 'git-and-lore'):
        sfx('deep_sub_pass', f - 17, -9, 'cuts', vel=0.6)
    for n, at in enumerate(c['ins'][1:]):
        sfx('wood_light', f + at, 2, 'ticks', vel=0.45, pan=(-0.25, 0.25)[n % 2])

json.dump({
    'version': 1, 'title': 'blood-lore intro', 'fps': FPS, 'sample_rate': 48000, 'seed': 779,
    'duration_s': TOTAL + WRAP, 'target_lufs': -15.6, 'ceiling_dbtp': -2.0,
    'cues': cues,
    'buses': [
        {'name': 'bed', 'fx_chain': 'hall', 'fx_mix': 0.3},
        {'name': 'drop', 'fx_chain': 'hall', 'fx_mix': 0.3},
        {'name': 'cuts', 'fx_chain': 'hall', 'fx_mix': 0.25},
        {'name': 'ticks', 'fx_chain': 'hall', 'fx_mix': 0.2},
    ],
}, sys.stdout, indent=1)
