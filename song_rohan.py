# "Rohan" (Howard Shore) - Eowyn's Theme + The King of the Golden Hall, piano book pp. 32-33.
# Hand transcription from photos (approximate, inner voices least certain) plus an
# interpretive performance layer: rubato tempo map, phrase breathing, dynamics/hairpins,
# melody voicing, accents, legato/detached articulation, rolled chords, harmonic pedalling.
import bpy, sys, os, re, math, random, importlib
HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.path.dirname(bpy.data.filepath)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import piano_engine as E
importlib.reload(E)

# bar: (beats, RH, LH)   event = "beat dur [R] [>] notes"   (durations may tie over barlines)
BARS = {
    # ---------------- Eowyn's Theme  (Moderately, q = 76)
    1:  (3, "0 1 C4; 0 3 G3; 1 1.5 G4; 2.5 .25 A4; 2.75 .25 G4", "0 3 C2 G2 C3"),
    2:  (3, "0 1 F#4; 0 3 A3; 1 2 D4", "0 3 D2 A2 D3"),
    3:  (3, "0 1 C4; 0 3 G3; 1 2 G4", "0 3 C2 G2 C3"),
    4:  (3, "0 3 F#4; 0 3 A3", "0 3 D2 A2 D3"),
    5:  (3, "0 1 C4; 0 3 G3; 1 1.5 G4; 2.5 .25 A4; 2.75 .25 G4", "0 3 C2 G2 C3"),
    6:  (3, "0 1 > F#4; 0 3 > A3; 1 2 > D4", "0 3 > D2 A2 D3"),
    7:  (3, "0 1 > E4; 0 6 B3; 1 5 > B4", "0 6 > E2 B2 E3"),
    8:  (3, "", ""),
    9:  (3, "0 1 > C4; 0 3 > G3; 1 2 > G4", "0 3 > C2 G2 C3"),
    10: (4, "0 2.5 > F#4; 0 4 > A3; 2.5 .5 D4; 3 .5 F#4; 3.5 .5 D4", "0 4 > D2 A2 D3"),
    11: (3, "0 6 > B3 E4", "0 6 > E2 B2 E3"),
    12: (3, "", ""),
    13: (3, "0 1 > C4; 0 3 > G3; 1 2 > G4", "0 3 > C2 G2 C3"),
    14: (4, "0 1 > F#4; 0 4 > A3; 1 2.5 > A4; 3.5 .25 G4; 3.75 .25 A4", "0 4 > D2 A2 D3"),
    15: (3, "0 5 > G3 B3 E4; 2 3 B4", "0 5 > E2 B2 E3"),
    16: (2, "", ""),
    # ---------------- The King of the Golden Hall  (Slower, q = 63)
    17: (4, "0 2 > E3; .5 .25 A3; .75 .25 A3; 1 .5 A3; 1.5 .5 C4; 2 1 > D3 G3 B3; 3 1 > E3 G3 C4",
            "0 2 > A1 A2; 2 1 > B1 B2; 3 1 > C2 C3"),
    18: (4, "0 1 > F#3 A3 D4; 1 .5 > A3; 1.5 .5 > G3; 2 1 > F#3; 3 .5 > G3; 3.5 .5 > A3", "0 4 > D2 D3"),
    19: (4, "0 2 > E3; 0 .5 > A3; .5 .25 A3; .75 .25 A3; 1 .5 A3; 1.5 .5 C4; 2 1 > D3 G3 B3; 3 1 > E3 G3 C4",
            "0 2 > A1 A2; 2 1 > B1 B2; 3 1 > C2 C3"),
    20: (4, "0 1 > D4 F#4 A4; 1 3 > A4; 1 .5 > E4; 1.5 .5 > D4; 2 .5 > E4; 2.5 .5 > D4; 3 .5 > C4; 3.5 .5 > D4",
            "0 4 > D2 D3"),
    21: (4, "0 2 > A3 C4; .5 .25 E4 A4 C5; .75 .25 E4 A4 C5; 1 .25 E4 A4 C5; 1.25 .25 E4 A4 C5; "
            "1.5 .25 E4 A4 C5; 1.75 .25 > E4 A4 C5; 2 1 > D4 G4 B4; 3 .5 > E4 G4 C5; 3.5 .25 E4 G4 C5; 3.75 .25 E4 G4 C5",
            "0 2 > A1 A2; 2 1 > B1 B2; 3 1 > C2 C3"),
    22: (4, "0 1 > F#4 A4 D5; 1 3 > D4 F#4 A4", "0 4 > D2 A2; .5 1.5 F#3; 2 2 D3"),
    23: (4, "0 1 > B4; 0 4 E4; 1 1 G4; 2 1.5 F#4; 3.5 .5 G4", "0 4 > B1 B2 E3 G3"),
    24: (4, "0 1 > C4 E4 G4; 1 3 > C4 E4 G4", "0 4 R > C2 G2 C3 E3"),
    25: (4, ".5 .25 > A4; .75 .25 > A4; 1 .5 > A4; 1.5 .5 C5; 2 1 > D4 G4 B4; 3 1 > E4 G4 C5",
            "0 2 > A2 C3 E3; 2 1 > B1 B2; 3 1 > C2 C3"),
    26: (4, "0 1 > F#4 A4 D5; 1 3 > D4 F#4 A4", "0 4 > D2 D3; 1.5 .5 > F#3; 2 .5 > A3; 2.5 1 > G3; 3.5 .5 > A3"),
    27: (4, ".5 .25 A4; .75 .25 A4; 1 .5 A4; 1.5 .5 C5; 2 1 > D4 G4 B4; 3 1 > E4 G4 C5",
            "0 2 > A2 E3 A3; 2 1 > B1 B2; 3 1 > C2 C3"),
    28: (4, "0 1 > F#4 A4 D5; 1 1 > F#4 A4 D5; 2 1 > F#4 A4 D5; 3 1 > B4",
            "0 4 > D2 D3; 1.5 .5 > A3; 2 .5 > B3; 2.5 1 > C4; 3.5 .5 > D#4"),
    29: (4, "0 1 > E4 G4 B4; 1 1 > B3 E4 G4; 2 1.5 F#4; 3.5 .125 G4; 3.625 .125 A4; 3.75 .25 B4", "0 4 > E2 B2 E3"),
    30: (4, "0 2 > F#4 A4 D5; 2 1 > D4 F#4 A4; 3 .25 A4; 3.25 .25 B4; 3.5 .25 C5; 3.75 .25 D5", "0 4 > D2 A2 D3"),
    31: (4, "0 2 > E4 G4 C5 E5; 2 1.75 > E4 G4; 3 .75 A4; 3.75 .25 C5 E5", "0 4 > C2 G2 C3 E3"),
    32: (4, "0 4 E5; 0 1 G4 B4; 1 1 G4; 2 1.5 F#4; 3.5 .5 G4", "0 4 > E2 B2 E3 G3"),
    33: (4, "0 1 B4 E5; 1 2.25 G4; 3.25 .25 A4; 3.5 .25 B4; 3.75 .25 D5", "0 4 > E2 B2 E3 G3"),
    34: (4, "0 4 C4 E4; 0 1 C5; 1 1 B4; 2 1.5 A4; 3.5 .25 A4; 3.75 .25 G4", "0 4 C2 G2 C3 E3"),
    35: (4, "0 4 D4 F#4; 2.5 .5 A4; 3 .5 D5; 3.5 .5 E5", "0 4 R D2 A2 D3 F#3"),
    36: (4, "0 2 F4 A4; 0 1 F5; 1 1 C5; 2 1 D4 G4 C5; 3 1 D4 G4 B4", "0 2 F2 C3 F3; 2 1 G2 D3 G3; 3 1 G2 D3 G3"),
    37: (4, "1 .75 C5; 1.75 .25 E5; 2 2 R D4 F#4 A4 D5", "2 2 D2 A2"),
    38: (4, "0 4 R D4 F#4 A4 D5", "0 4 R D2 A2 D3"),
}

# ------------------------------------------------------------------ interpretation
TEMPO = lambda bar: 70.0 if bar <= 16 else 58.0          # a touch under the marks: let it breathe
PHRASES = [(1, 4), (5, 8), (9, 12), (13, 16), (17, 20), (21, 24), (25, 28), (29, 33), (34, 38)]

def tempo_mult(bar, beat, beats):
    """rubato: each phrase pushes gently forward to its middle and relaxes into its cadence."""
    m = 1.0
    for a, b in PHRASES:
        if a <= bar <= b:
            nb = b - a + 1
            x = ((bar - a) + beat / beats) / nb
            m *= 1.0 + 0.07 * math.sin(math.pi * x) - 0.04
            if bar == a and beat < 0.5:
                m *= 0.88                     # lean on the first downbeat of a phrase
            if bar == b and beat >= beats - 1.5:
                m *= 0.80                     # breathe at the cadence
    special = {
        8: 0.85, 12: 0.85,
        15: 0.80, 16: 0.45,                   # long ritard + held breath before the hall
        24: 0.9, 28: 0.94, 31: 0.92,          # broaden the climax
        36: 0.82, 37: 0.62, 38: 0.35,         # final ritardando and fermatas
    }
    m *= special.get(bar, 1.0)
    if bar == 37 and beat >= 2:
        m *= 0.55
    return m

# dynamic level (MIDI velocity base) at the start of each bar; linear in between = hairpins
DYN = {1: 42, 2: 50, 3: 44, 4: 50, 5: 52, 6: 62, 7: 64, 8: 58, 9: 64, 10: 66, 11: 62, 12: 54,
       13: 56, 14: 64, 15: 50, 16: 40,
       17: 70, 18: 78, 19: 74, 20: 82, 21: 78, 22: 88, 23: 78, 24: 80, 25: 82, 26: 88,
       27: 80, 28: 94, 29: 92, 30: 98, 31: 104, 32: 96, 33: 88, 34: 60, 35: 58, 36: 64,
       37: 46, 38: 56, 39: 50}

# where the harmony changes (pedal is changed there); default = downbeat only
CHANGES = {b: [0, 2, 3] for b in (17, 19, 21, 25, 27, 36)}
CHANGES.update({8: [], 12: [], 16: []})       # held-over bars: keep the pedal

PC = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}
def note_num(tok):
    m = re.fullmatch(r'([A-G])([b#]?)(-?\d)', tok)
    return (int(m.group(3)) + 1) * 12 + PC[m.group(1)] + {'b': -1, '#': 1, '': 0}[m.group(2)]

EDITED_MIDI = os.path.join(HERE, "rohan_score_edited.mid")   # user's MuseScore corrections (wins over BARS)

def raw_from_edited_midi(old_raw, bar_start):
    """Notes/rhythm from the user's MuseScore export; accents + rolled chords carried over from
    the transcription at matching (bar, beat, hand), plus accents MuseScore wrote as louder velocity."""
    import midi_ticks, statistics
    importlib.reload(midi_ticks)
    div, ns, ts, tp = midi_ticks.notes(EDITED_MIDI)
    acc_at = {(r['b'], r['bt'], r['hand']) for r in old_raw if r['acc']}
    roll_at = {(r['b'], r['bt'], r['hand']) for r in old_raw if r['roll'] >= 0}
    starts = sorted(bar_start.items(), key=lambda kv: kv[1])
    def locate(gb):
        b = starts[0][0]
        for bb, s in starts:
            if s <= gb + 1e-6:
                b = bb
        return b, gb - bar_start[b]
    q = lambda x, g: round(x / g) * g
    rows = []
    for on, off, n, vel, trk, ch in ns:
        gb = q(on / div, 1 / 24)                        # onsets: 16ths, triplets, 32nds
        du = max(0.125, q((off - on) / div / 0.95, 0.125))   # undo MuseScore's ~95% gate
        b, bt = locate(gb)
        hand = 'R' if trk == min(t for _, _, _, _, t, _ in ns) else 'L'
        rows.append(dict(n=n, b=b, bt=round(bt, 4), gb=gb, du=du, hand=hand, vel=vel))
    # velocity accents relative to the bar
    by_bar = {}
    for r in rows:
        by_bar.setdefault((r['b'], r['hand']), []).append(r['vel'])
    groups = {}
    for r in rows:
        groups.setdefault((r['gb'], r['hand']), []).append(r)
    out = []
    for (gb, hand), grp in groups.items():
        grp.sort(key=lambda r: r['n'])
        for i, r in enumerate(grp):
            med = statistics.median(by_bar[(r['b'], hand)])
            key = (r['b'], r['bt'], hand)
            out.append(dict(n=r['n'], b=r['b'], bt=r['bt'], gb=gb, du=r['du'], hand=hand,
                            acc=key in acc_at or r['vel'] >= med + 10,
                            roll=i if key in roll_at else -1, chord=len(grp)))
    return out

def build():
    rnd = random.Random(1954)
    # beat grid -> seconds via the tempo map
    bar_start, pos = {}, 0.0
    for b in sorted(BARS):
        bar_start[b] = pos
        pos += BARS[b][0]
    total_beats = pos
    STEP = 1 / 32
    grid = [0.0]
    b_iter = sorted(BARS)
    for b in b_iter:
        beats = BARS[b][0]
        for i in range(int(beats / STEP)):
            bt = i * STEP
            grid.append(grid[-1] + STEP * 60.0 / (TEMPO(b) * tempo_mult(b, bt + STEP / 2, beats)))
    def sec(gb):
        gb = max(0.0, gb)
        i = int(gb / STEP)
        if i >= len(grid) - 1:
            return grid[-1] + (gb - (len(grid) - 1) * STEP) * 60.0 / 58.0 * 2.0
        return grid[i] + (grid[i + 1] - grid[i]) * (gb / STEP - i)
    BAR_SEC.clear()
    BAR_SEC.update({b: sec(bar_start[b]) for b in BARS})
    BAR_SEC["end"] = sec(total_beats)
    BAR_BEAT.clear()
    BAR_BEAT.update(bar_start)
    BAR_BEAT[max(BARS) + 1] = total_beats
    PEDAL_BEATS[:] = [bar_start[b] + bt for b in sorted(BARS) for bt in CHANGES.get(b, [0])]
    def dyn(b, bt):
        beats = BARS[b][0]
        nxt = b + 1 if b + 1 in DYN else b
        return DYN[b] + (DYN[nxt] - DYN[b]) * bt / beats

    raw = []                                   # (midi, gbeat_on, gbeat_off, hand, accent, rolled_index)
    for b, (beats, rh, lh) in sorted(BARS.items()):
        for hand, txt in (("R", rh), ("L", lh)):
            for ev in filter(None, (e.strip() for e in txt.split(';'))):
                tok = ev.split()
                bt, du = float(tok[0]), float(tok[1])
                rest = tok[2:]
                rolled = 'R' in rest
                acc = '>' in rest
                names = [t for t in rest if t not in ('R', '>')]
                for i, nm in enumerate(sorted(names, key=note_num)):
                    raw.append(dict(n=note_num(nm), b=b, bt=bt, gb=bar_start[b] + bt, du=du,
                                    hand=hand, acc=acc, roll=i if rolled else -1, chord=len(names)))
    if os.path.exists(EDITED_MIDI):
        raw = raw_from_edited_midi(raw, bar_start)
    # voicing: find top of RH and bottom of LH at each onset
    tops, bots = {}, {}
    for r in raw:
        k = round(r['gb'], 3)
        if r['hand'] == 'R':
            tops[k] = max(tops.get(k, 0), r['n'])
        else:
            bots[k] = min(bots.get(k, 200), r['n'])
    notes = []
    for r in raw:
        k = round(r['gb'], 3)
        v = dyn(r['b'], r['bt'])
        top = r['hand'] == 'R' and r['n'] == tops[k]
        bass = r['hand'] == 'L' and r['n'] == bots[k]
        if top:
            v += 7                                  # sing the melody
        elif bass:
            v += 3
        else:
            v -= 7                                  # inner voices recede
        if r['acc']:
            v += 9 if r['b'] >= 17 else 5          # marcato in the hall, gentler in Eowyn's theme
        if r['bt'] == 0:
            v += 3
        if r['du'] <= 0.25:
            v -= 4                                  # ornamental 16ths lighter
        v += rnd.gauss(0, 2.5)
        v = int(max(18, min(118, v)))
        # timing: melody slightly ahead, bass anticipates downbeats, rolled chords spread
        t_on = sec(r['gb'])
        if top:
            t_on -= 0.012
        if bass and r['bt'] == 0 and r['b'] >= 17:
            t_on -= 0.025
        if r['roll'] >= 0:
            t_on += r['roll'] * (0.075 if r['b'] >= 37 else 0.05)
        t_on += rnd.gauss(0, 0.007)
        # articulation
        span = sec(r['gb'] + r['du']) - sec(r['gb'])
        if r['acc'] and r['du'] <= 1 and r['b'] >= 17:
            span *= 0.78                            # detached marcato
        elif r['chord'] > 1 and r['du'] <= 1:
            span *= 0.9
        elif r['hand'] == 'R' and r['chord'] == 1:
            span += 0.05                            # finger legato overlap on the line
        notes.append((r['n'], t_on, t_on + max(0.06, span), v))
        SCORE_NOTES.append((r['n'], r['gb'], r['gb'] + r['du'], r['hand'], v))
    # pedal: legato (syncopated) pedalling at each harmony change
    marks = []
    for b in sorted(BARS):
        for bt in CHANGES.get(b, [0]):
            marks.append(sec(bar_start[b] + bt))
    marks.append(max(n[2] for n in notes) + 1.5)
    pedal = [(a + 0.09, nb - 0.02) for a, nb in zip(marks, marks[1:])]
    notes.sort(key=lambda x: x[1])
    return notes, pedal

SCORE_NOTES = []
BAR_SEC = {}
BAR_BEAT = {}
PEDAL_BEATS = []

# A recording of the user playing: if present it supplies the timing and the audio.
# Drop it in the project folder as rohan_recording_in.<wav|mp3|m4a|flac|ogg>, or set RECORDING before exec.
def find_recording():
    if globals().get("RECORDING"):
        return RECORDING
    for ext in (".wav", ".mp3", ".m4a", ".flac", ".ogg", ".aac"):
        p = os.path.join(HERE, "rohan_recording_in" + ext)
        if os.path.exists(p):
            return p
    return None

def write_score_midi(path, tpq=480):
    """Notation-friendly MIDI: quantized rhythm, RH/LH tracks, real tempos + time signatures."""
    import struct
    def trk(events):
        events.sort(key=lambda e: (e[0], e[1]))
        out, last = bytearray(), 0
        for t, _, data in events:
            out += E._vlq(t - last) + data
            last = t
        out += b'\x00\xFF\x2F\x00'
        return b'MTrk' + struct.pack('>I', len(out)) + bytes(out)
    meta, pos, prev_ts, prev_tempo = [], 0, None, None
    meta.append((0, 0, b'\xFF\x03' + bytes([5]) + b'Rohan'))
    for b in sorted(BARS):
        beats = BARS[b][0]
        if beats != prev_ts:
            meta.append((pos, 0, b'\xFF\x58\x04' + bytes([beats, 2, 24, 8])))
            prev_ts = beats
        q = 76 if b <= 16 else 63
        if q != prev_tempo:
            meta.append((pos, 1, b'\xFF\x51\x03' + int(60e6 / q).to_bytes(3, 'big')))
            prev_tempo = q
        pos += int(beats * tpq)
    tracks = [trk(meta)]
    for hand, name, ch in (("R", b"Right Hand", 0), ("L", b"Left Hand", 1)):
        ev = [(0, 0, b'\xFF\x03' + bytes([len(name)]) + name)]
        for n, a, z, h, v in SCORE_NOTES:
            if h != hand:
                continue
            ev.append((round(a * tpq), 2, bytes([0x90 | ch, n, max(1, min(127, v))])))
            ev.append((round(z * tpq), 1, bytes([0x80 | ch, n, 0])))
        tracks.append(trk(ev))
    with open(path, 'wb') as f:
        f.write(b'MThd' + struct.pack('>IHHH', 6, 1, len(tracks), tpq))
        for t in tracks:
            f.write(t)

NOTES, PEDAL = build()
SCORE_MIDI = os.path.join(HERE, "rohan_score_generated.mid")   # never overwrite the user's files
write_score_midi(SCORE_MIDI)
print("score midi:", SCORE_MIDI, len(SCORE_NOTES), "notes")
if globals().get("MIDI_ONLY"):
    PERF_MIDI = os.path.join(HERE, "rohan_piano.mid")
    t0 = min(n[1] for n in NOTES)
    E.write_midi(PERF_MIDI, [(n, a - t0, b - t0, v) for n, a, b, v in NOTES], [(a - t0, b - t0) for a, b in PEDAL])
    print("performance midi:", PERF_MIDI)
elif find_recording():
    import piano_recording
    importlib.reload(piano_recording)
    RESULT = piano_recording.perform_recording(
        [(n, a, z, h) for n, a, z, h, v in SCORE_NOTES], find_recording(), "rohan_piano",
        bar_beats=BAR_BEAT, pedal_beats=PEDAL_BEATS)
else:
    RESULT = E.perform(NOTES, PEDAL, "rohan_piano")
    print(RESULT)
    # bar -> frame timing for the camera director (camera_rohan.py)
    import json
    fps = bpy.context.scene.render.fps / bpy.context.scene.render.fps_base
    t0 = min(n[1] for n in NOTES)
    timing = {str(b): E.START_FRAME + (s - t0) * fps for b, s in BAR_SEC.items()}
    timing["frame_end"] = bpy.context.scene.frame_end
    with open(os.path.join(HERE, "rohan_timing.json"), "w") as f:
        json.dump(timing, f, indent=1)
