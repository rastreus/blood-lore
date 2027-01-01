#!/usr/bin/env python3
"""The cut. Reads manifest.json, holds it to SCRIPT.md, and writes cut.blood, the tables the film is drawn from.

    python3 cut.py            write cut.blood
    python3 cut.py --check    fail if cut.blood is not what the manifest says
    python3 cut.py --shots    first frame, last frame and name of every shot, for the contact sheet

Distances are points of a 960 by 540 frame: two pixels each. `cap` is the height of the capitals and `y` their top. `w` is the
width of the ink, and the film squeezes the line until it fits it. `at` is the frame of the shot on which a thing cuts in.
"""
import json, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
INKS = {'cream': 0, 'red': 1}
FACES = {'serif': 0, 'sans': 1}
ALIGN = {'l': 0, 'c': 1, 'r': 2}
LENGTH = (45, 55)
STATEMENT = (2.5, 4.0)                  # seconds a statement card is up; the telemetry is longer and the flashes 3 to 4 frames

man = json.loads((HERE / 'manifest.json').read_text())
script = {int(n): t for n, t in re.findall(r'^(\d+)\. (.+)$', (HERE / 'SCRIPT.md').read_text(), re.M)}


def refuse(why):
    sys.exit(f'cut.py: {why}')


def words(t):
    return ' '.join(re.sub(r' [/·] ', ' ', t).split())


shots, type_, boxes, marks, said, f = [], [], [], [], {}, 0
for s in man['shots']:
    n = man['drip'] if s.get('drip') else s['frames']
    i = len(shots)
    shots.append((s['id'], f, f + n, bool(s.get('drip'))))
    f += n + s['black']
    if s.get('drip'):
        continue
    said.setdefault(s['script'], []).extend(t['t'] for t in s['type'])
    flash = s['script'] in (3, 7)
    if flash and not 3 <= n <= 4:
        refuse(f"{s['id']}: a flash is 3 or 4 frames")
    if not flash and s['script'] != 5 and not STATEMENT[0] <= n / man['fps'] <= STATEMENT[1]:
        refuse(f"{s['id']}: {n / man['fps']:.2f} s is not a readable hold")
    for t in s['type']:
        type_.append((i, t['t'], FACES[t.get('face', 'serif')], ALIGN[t.get('align', 'l')], t['x'], t['y'], t.get('w', 0), t['cap'],
                      INKS[t.get('ink', 'cream')], t.get('at', 0)))
    for b in s.get('boxes', []):
        boxes.append((i, b['x'], b['y'], b['w'], b['h'], b.get('border', 0), INKS[b.get('ink', 'cream')], b.get('at', 0), 0))
    for b in s.get('bars', []):         # one scale for all of them: the widest is the whole measure
        k = s['scale']
        boxes.append((i, k['x'], b['y'], round(k['pt'] * b['mib'] / k['mib'], 3), k['h'], 0, INKS[b.get('ink', 'cream')], b['at'], b.get('grow', 0)))
    for m in s.get('marks', []):
        marks.append((i, m['x'], m['y'], m['k'], *m['arms'], m['drop']))

if list(said) != sorted(script):
    refuse(f'the script has {sorted(script)} and the manifest {list(said)}')
for n, t in script.items():
    if words(t) != ' '.join(said[n]):
        refuse(f"{n}: the script says {words(t)!r} and the manifest {' '.join(said[n])!r}")
if not LENGTH[0] <= f / man['fps'] <= LENGTH[1]:
    refuse(f"{f / man['fps']:.2f} s is outside {LENGTH}")


def row(kind, names, r):
    out = []
    for n, v in zip(names, r):
        out.append(f'{n}: ' + (json.dumps(v, ensure_ascii=False) if isinstance(v, str) else str(v).lower() if isinstance(v, bool)
                               else f'{float(v)}' if n in FLOATS else str(v)))
    return f"    {kind} {{ {', '.join(out)} }},\n"


FLOATS = {'x', 'y', 'w', 'h', 'cap', 'border', 'k'}
TABLES = [
    ('Shot', 'SHOTS', ('name', 'first', 'last', 'drip'), ('str', 'u64', 'u64', 'bool'), shots),
    ('Block', 'BLOCKS', ('shot', 'text', 'face', 'align', 'x', 'y', 'w', 'cap', 'ink', 'at'),
     ('u64', 'str', 'u64', 'u64', 'f32', 'f32', 'f32', 'f32', 'u64', 'u64'), type_),
    ('Box', 'BOXES', ('shot', 'x', 'y', 'w', 'h', 'border', 'ink', 'at', 'grow'),
     ('u64', 'f32', 'f32', 'f32', 'f32', 'f32', 'u64', 'u64', 'u64'), boxes),
    ('Mark', 'MARKS', ('shot', 'x', 'y', 'k', 'arm0', 'arm1', 'arm2', 'drop'),
     ('u64', 'f32', 'f32', 'f32', 'u64', 'u64', 'u64', 'u64'), marks),
]
out = ['/// Written by cut.py from manifest.json. Change the cut there.\nnamespace bloodshot.bloodlore\n\n',
       f"priv const FPS: u64 = {man['fps']}\npriv const FRAMES: u64 = {f}\n"]
for kind, name, names, types, rows in TABLES:
    copies = '' if 'str' in types else '@derive(Copy)\n'
    out.append(f'\n{copies}priv struct {kind} {{\n' + ''.join(f'    priv {n}: {t}\n' for n, t in zip(names, types)) + '}\n')
    out.append(f'priv const {name}: [{kind}; {len(rows)}] = [\n' + ''.join(row(kind, names, r) for r in rows) + ']\n')
out = ''.join(out)

if '--shots' in sys.argv:
    for name, a, b, _ in shots:
        print(a, b - 1, name)
elif '--check' in sys.argv:
    if (HERE / 'cut.blood').read_text() != out:
        refuse('cut.blood is stale: run cut.py')
    print(f'cut.blood is current: {len(shots)} shots, {f} frames, {f / man["fps"]:.2f} s, and the type is the script')
else:
    (HERE / 'cut.blood').write_text(out)
    print(f'{len(shots)} shots, {f} frames, {f / man["fps"]:.2f} s')
