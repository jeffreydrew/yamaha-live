# Animates Piano_Rig (built by build_grand_piano.py) from either:
#   - a MIDI file (set MIDI_PATH to an existing .mid), or
#   - the built-in hand transcription of the piano part of
#     "Merry Christmas, Merry Christmas" (SATB arr., pp. 23-31), which is also written out
#     as a .mid next to this script so it can be auditioned / corrected in any notation app.
import bpy, re, os, struct, math

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.path.dirname(bpy.data.filepath)
MIDI_PATH = ""                       # e.g. r"C:\path\to\song.mid" to drive the rig from a real MIDI
OUT_MIDI = os.path.join(HERE, "merry_christmas_piano_transcription.mid")
TEMPO_QPM = 164                      # half note = 82 (cut time)
START_FRAME = 10

# ------------------------------------------------------------------ transcription
# One entry per bar: (rh, lh, ottava, pedal). Events "beat dur [R] notes..." separated by ';'.
# beat/dur in quarter notes (bar = 4). R = rolled chord. Ottava raises RH by an octave.
B1R = "0 1 F4 Bb4 D5 F5; 1 2 G4 Bb4 Eb5 G5; 3 .5 F4 Bb4 D5 F5; 3.5 .5 F4 Bb4 D5 F5"
B7R = "0 1 F4 Ab4 Db5 F5; 1 .5 F4 Ab4 Db5 F5; 1.5 .5 F4 Ab4 Db5 F5; 2 .5 F4 Ab4 Db5 F5; 2.5 .5 G4 Bb4 Eb5 G5; 3 1 G4 Bb4 C5 E5"
B9R = "0 1 F5; 1 1.5 F5; 3 .5 F5; 3.5 .5 F5"
B17L = "0 1 Bb2 D3 F3 Bb3; 1 1 Bb3; 2 1 F2 C3 A3; 3 1 F3"
B18R = "0 .5 D4 Bb4; .5 .5 F4 C5; 1 1 Bb4 D5; 2 1 D4 F4"
B18L = "0 1 Bb2 D3 F3 Bb3; 1 1 Bb3; 2 1 Bb2 D3 Bb3; 3 1 G3"
B19R = "0 1 Eb4 G4; 1 .5 C5 Eb5; 1.5 .5 Bb4 D5; 2 .5 A4 C5; 2.5 .5 G4 Bb4; 3 1 A4 C5"
B19L = "0 1 Eb2 Bb2 Eb3; 1 1 Eb3; 2 .5 F2 C3 A3; 2.5 .5 G3; 3 1 A3"
B25R = "1 1 F4 Bb4 D5 F5; 3 1 C4 F4 Bb4 C5"
B25L = "0 2 Bb3 D4 F4; 2 2 R Bb1 F2 Bb2 D3"
B29L = "0 2 Bb2 D3 F3 Bb3; 2 2 R Bb1 F2 Bb2 D3"
B34R = "1 1 F4; 2 .5 Bb3; 2.5 .5 Eb4; 3 .5 D4; 3.5 .5 C4"
B34L = "0 2 F3 A3 C4 Eb4; .5 .5 D3; 1 .5 Eb3; 1.5 .5 F3; 2 1 Bb2 D3 F3"
OCT_DOWN = "0 .5 Bb4 Bb5; .5 .5 A4 A5; 1 .5 G4 G5; 1.5 .5 F4 F5; 2 .5 Eb4 Eb5; 2.5 .5 D4 D5; 3 .5 C4 C5"
B41R = OCT_DOWN + "; 3.5 .5 Bb3 Bb4"
B49R = "0 .5 F4 F5; .5 .5 Bb4; 1 .5 F4 F5; 1.5 .5 F4 F5; 2 .5 Bb4 F5; 2.5 .5 Eb4; 3 .5 Bb3 Bb4; 3.5 .5 Eb4"
B49L = "0 2 Bb2 D3 F3 Bb3; 2 2 Eb2 G2 Bb2 Eb3"
SEPT = "; ".join(f"{3 + i / 7:.4f} .14 {n}" for i, n in enumerate("F4 G4 A4 Bb4 C5 D5 Eb5".split()))

SCORE = {
    0:  ("3 .5 F4 Bb4 D5 F5; 3.5 .5 F4 Bb4 D5 F5", "3 .5 Bb3; 3.5 .5 Bb3", False, False),
    1:  (B1R, "0 1 Bb3; 1 2 Bb3; 3 .5 Bb3; 3.5 .5 Bb3", False, False),
    2:  (B1R, "0 1 Bb3; 1 2 Bb3; 3 .5 Bb3; 3.5 .5 Bb3", False, False),
    3:  ("0 1 F4 Bb4 D5 F5; 1 .5 F4 A4 C5 Eb5; 1.5 .5 F4 Bb4 D5; 2 .5 Ab4 C5; 2.5 .5 Bb4 D5; 3 1 A4 C5 Eb5",
         "0 1 Bb3; 1 .5 F3; 1.5 .5 F3; 2 .5 Eb3 C4; 2.5 .5 F3 D4; 3 1 Ab3 Eb4", False, False),
    4:  ("0 1 F4 Bb4 D5; 1 1.5 C4 Eb4 Ab4 C5; 3 .5 F4 Bb4 D5 F5; 3.5 .5 F4 Bb4 D5 F5",
         "0 1 Bb3 D4; 1 .5 Eb2 Eb3; 1.5 .5 F2 F3; 2 1 Bb2 Bb3; 3 .5 Eb2 Eb3; 3.5 .5 F2 F3", False, False),
    5:  (B1R, "0 3 Bb2; 0 1 Bb3; 1 2 Eb3 G3 Bb3; 3 .5 D3 F3 Bb3; 3.5 .5 D3 F3 Bb3", False, False),
    6:  (B1R, "0 1 Bb3 D4; 1 2 Eb3 G3 Bb3; 3 .5 Bb3 D4; 3.5 .5 Bb3 D4", False, False),
    7:  (B7R, "0 1 Bb2 F3 Db4; 1 .5 F3 Db4; 1.5 .5 F3 Db4; 2 .5 F3 Db4; 2.5 .5 G3 Eb4; 3 1 C3 Bb3 E4", False, False),
    8:  ("0 2.5 F4 A4 C5 F5", "0 2.5 F3 A3 C4; 1 1 C2; 2 1 F1", False, True),
    9:  (B9R, "", False, False),
    10: (B9R, "", False, False),
    11: ("0 1 F5; 1 .5 Eb5; 1.5 .5 D5; 2 .5 C5; 2.5 .5 D5; 3 1 Eb5", "", False, False),
    12: ("0 1 D5; 1 1.5 C5; 3 .5 F5; 3.5 .5 F5",
         "1 .5 Eb2 Eb3; 1.5 .5 F2 F3; 2 1 Bb2 Bb3; 3 .5 Eb2 Eb3; 3.5 .5 F2 F3", False, False),
    13: ("0 8 F4 Bb4 D5 F5", "0 5 Bb2 Bb3", False, True),
    14: ("", "", False, True),
    15: ("0 2.5 F4 Ab4 Db5 F5; 3 1 G4 Bb4 C5 E5", "0 2.5 Bb2 F3 Ab3 Db4; 3 1 C4", False, True),
    16: ("0 1 F5; 1 1 C6; 2 1 F6", "0 1 F3; 1 1 C3; 2 1 F2", False, False),
    17: ("0 .5 D5 F5; .5 .5 C5 Eb5; 1 1 Bb4 D5; 2 .5 C5 Eb5; 2.5 .5 Bb4 D5; 3 1 A4 C5", B17L, True, False),
    18: (B18R, B18L, True, False),
    19: (B19R, B19L, True, False),
    20: ("0 1 Bb4 D5; 1 1 A4 C5; " + SEPT, "0 1 Bb2 D3 Bb3; 1 1 F2 C3 A3", True, False),
    21: ("0 .5 D5 F5; .5 .5 C5 Eb5; 1 1 Bb4 D5; 2 1 C5 Eb5; 3 .5 Bb4 D5; 3.5 .5 A4 C5", B17L, True, False),
    22: (B18R, B18L, True, False),
    23: (B19R, B19L, True, False),
    24: ("0 .5 Bb4; .5 .25 C4; .75 .25 D4; 1 .25 Eb4; 1.25 .25 F4; 1.5 .25 G4; 1.75 .25 A4; 2 1 Bb4",
         "0 1 Bb2 D3 Bb3; 1 1 F2 F3; 2 1 Bb1", True, False),
    25: (B25R, B25L, True, True),
    26: (B25R, B25L, True, True),
    27: ("0 1 F4 Bb4 D5 F5; 1 .5 G4 Bb4 Eb5; 1.5 .5 F4 Bb4 D5; 2 .5 Eb4 Ab4 C5; 2.5 .5 F4 Bb4 D5; 3 1 Eb4 A4 C5 Eb5",
         "0 .5 Bb2 D3 Bb3; .5 .5 F3; 1 .5 F3; 1.5 .5 F3; 2 .5 Ab2 Eb3 Ab3; 2.5 .5 Eb3; 3 .5 Eb3; 3.5 .5 Eb3", True, False),
    28: ("0 1 Eb4 G4 Bb4 D5; 1 1.5 C4 Eb4 Ab4 C5; 3 .5 F4 F5; 3.5 .5 F4 F5",
         "0 .5 Bb2 D3 Bb3; .5 .5 F3; 1 .5 Ab2 Eb3 Ab3; 1.5 .5 Eb3; 2 .5 F2; 2.5 .5 C3; 3 .5 F3; 3.5 .5 F2", True, False),
    29: ("0 1 F4 F5; " + B25R, B29L, True, True),
    30: (B25R, B29L, True, True),
    31: (B7R, "0 2 Bb1 F2 Ab2 Db3; 2 1 Bb1 Bb2; 3 1 C2 C3", True, False),
    32: ("0 2.5 F4 A4 C5 F5; 2 .5 F3; 2.5 .5 Eb3; 3 .5 D3; 3.5 .5 C3",   # loco run written 8vb to cancel ottava
         "0 1 F1 F2; 1 1 C2; 2 1 F2; 3 1 F3", True, True),
    33: ("0.5 .5 F5; 1 .5 Eb5; 1.5 .5 D5; 2.5 .5 Eb5; 3 .5 D5; 3.5 .5 C5",
         "0 1 Bb3 D4 F4; 1 1 D4; 2 1 A3 C4 Eb4; 3 1 D4", False, False),
    34: (B34R, B34L, False, False),
    35: ("0 .5 Eb4 G4 Bb4; .5 .5 Bb4; 1 .5 Bb4; 1.5 .5 Bb4; 1.9 .1 C5; 2 1 Bb4",
         "0 2 Eb2 Bb2; 2 .5 C4; 2.5 .5 Bb3; 3 1 Eb3 A3 C4", False, False),
    36: ("0.5 .5 F4; 1 .5 F4; 1.5 .5 F4; 1.9 .1 E5; 2 1 F5; 3 1 F4",
         "0 1 F3 Bb3 D4; 1 1 F3 A3 C4 Eb4; 2.5 .5 Eb3; 3 .5 D3; 3.5 .5 C3", False, False),
    37: ("0 .5 D4 F4; .5 .5 F5; 1 .5 Eb5; 1.5 .5 D5; 2.5 .5 Eb5; 3 .5 D5; 3.5 .5 C5",
         "0 2 Bb2 F3; 2 2 A2 F3; 1 1 D4; 2 1 C4 Eb4; 3 1 D4", False, False),
    38: (B34R, B34L, False, False),
    39: ("0 1 Bb3 Eb4 G4; 1 .5 C5 Eb5; 1.5 .5 Bb4 D5; 2 .5 A4 C5; 2.5 .5 G4 Bb4; 3 1 A4 C5",
         "0 2 Eb2 Bb2; 2 2 F2 C3", False, False),
    40: ("0 .5 Bb4; .5 .25 C5; .75 .25 D5; 1 .25 Eb5; 1.25 .25 F5; 1.5 .25 G5; 1.75 .25 A5; 2 1 Bb5",
         "0 1 Bb2 Bb3; 1 1 F2 F3; 2 1 Bb1", False, False),
    41: (B41R, B29L, True, True),
    42: (B41R, B29L, True, True),
    43: (OCT_DOWN + "; 3.5 .5 Eb4 Eb5", "0 2 Bb2 D3 F3 Bb3; 2 2 Ab2; 2 .5 Ab3; 2.5 .5 Bb3; 3 1 C4", True, True),
    44: ("0 .5 D4 D5; .5 .5 Bb4; 1 .5 Ab4 Ab5; 1.5 .5 F5; 2 .5 C5 C6; 2.5 .5 A5; 3 .5 Bb4 Bb5; 3.5 .5 Bb5",
         "0 1 Bb2 D3 F3; 1 1 C3 Ab3; 2 1 Ab2; 3 1 F2 F3", True, False),
    45: (B41R, B29L, True, True),
    46: (B41R, "0 2 Bb2 D3 F3 Bb3; 2 2 R Eb2 Bb2 Eb3 G3", True, True),
    47: ("0 .5 F4 F5; .5 .5 Db5; 1 .5 Db5 Db6; 1.5 .5 Ab5; 2 .5 F5; 2.5 .5 Db5; 3 .5 G4 G5; 3.5 .5 E5",
         "0 1 Bb2 Db3 F3; 1 .5 Bb2 Db3 F3; 1.5 .5 Bb2 Db3 F3; 2 .5 Bb2 Db3 F3; 3 1 G2 C3 E3", True, False),
    48: ("0 .5 A4 A5; .5 .5 F5; 1 .5 C5 C6; 1.5 .5 A5; 2 .5 F5 F6", "0 1 F2 F3; 1 1 C2; 2 1 F1", True, False),
    49: (B49R, B49L, True, True),
    50: (B49R, B49L, True, True),
    51: ("0 .5 F4 F5; .5 .5 Bb4; 1 .5 F5; 1.5 .5 Bb4 Bb5; 2 .5 C5 C6; 2.5 .5 F5; 3 .5 C5; 3.5 .5 F5",
         "0 .5 F2 F3; 1 2 Bb1 F2; 3 1 F2 F3", True, False),
    52: ("0 .5 Bb4 Bb5; .5 .5 F5; 1 .5 C5 C6; 1.5 .5 F5; 2 .5 C5; 2.5 .5 F5; 3 .5 F5; 3.5 .5 A4",
         "0 1 Bb2 D3 F3; 1 1.5 Ab2 C3 Eb3; 3 1 F2 F3", True, False),
    53: (B49R, B49L, True, True),
    54: (B49R, B49L, True, True),
    55: ("2 2 A4 C5", "0 2 Eb2 Bb2 Eb3; 2 2 F2 C3", False, True),
}

PC = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}

def note_num(tok):
    m = re.fullmatch(r'([A-G])([b#]?)(-?\d)', tok)
    if not m:
        raise ValueError(f"bad note {tok!r}")
    acc = {'b': -1, '#': 1, '': 0}[m.group(2)]
    return (int(m.group(3)) + 1) * 12 + PC[m.group(1)] + acc

def transcription_notes():
    """-> notes [(midi, on_s, off_s, vel)], pedal [(on_s, off_s)]"""
    spq = 60.0 / TEMPO_QPM
    first_beat = 3.0  # pickup starts on beat 4 of bar 0
    T = lambda beats: (beats - first_beat) * spq
    notes, pedal = [], []
    for bar, (rh, lh, ottava, ped) in sorted(SCORE.items()):
        for hand, txt in (("R", rh), ("L", lh)):
            for ev in filter(None, (e.strip() for e in txt.split(';'))):
                tok = ev.split()
                beat, dur = float(tok[0]), float(tok[1])
                rolled = tok[2] == 'R'
                names = tok[3:] if rolled else tok[2:]
                for i, nm in enumerate(names):
                    n = note_num(nm) + (12 if (hand == "R" and ottava) else 0)
                    on = bar * 4 + beat + (0.06 * i if rolled else 0.0)
                    notes.append((n, T(on), T(bar * 4 + beat + dur), 80))
        if ped:
            pedal.append((T(bar * 4 + 0.1), T(bar * 4 + 3.85)))
    return notes, pedal

# ------------------------------------------------------------------ MIDI io
def _vlq(v):
    out = [v & 0x7F]
    v >>= 7
    while v:
        out.append((v & 0x7F) | 0x80)
        v >>= 7
    return bytes(reversed(out))

def write_midi(path, notes, pedal, qpm=TEMPO_QPM, tpq=480):
    tps = tpq * qpm / 60.0
    ev = []
    for n, on, off, vel in notes:
        ev.append((round(on * tps), 1, bytes([0x90, n, vel])))
        ev.append((round(off * tps), 0, bytes([0x80, n, 0])))
    for on, off in pedal:
        ev.append((round(on * tps), 1, bytes([0xB0, 64, 127])))
        ev.append((round(off * tps), 0, bytes([0xB0, 64, 0])))
    ev.sort(key=lambda e: (e[0], e[1]))
    trk = bytearray(b'\x00\xFF\x51\x03' + int(60e6 / qpm).to_bytes(3, 'big'))
    last = 0
    for t, _, data in ev:
        trk += _vlq(max(0, t - last)) + data
        last = max(last, t)
    trk += b'\x00\xFF\x2F\x00'
    with open(path, 'wb') as f:
        f.write(b'MThd' + struct.pack('>IHHH', 6, 0, 1, tpq))
        f.write(b'MTrk' + struct.pack('>I', len(trk)) + trk)

def read_midi(path):
    data = open(path, 'rb').read()
    assert data[:4] == b'MThd'
    _, fmt, ntrk, div = struct.unpack('>IHHH', data[4:14])
    pos, events = 14, []
    for _ in range(ntrk):
        while data[pos:pos + 4] != b'MTrk':
            pos += 8 + struct.unpack('>I', data[pos + 4:pos + 8])[0]
        ln = struct.unpack('>I', data[pos + 4:pos + 8])[0]
        p, end, tick, status = pos + 8, pos + 8 + ln, 0, 0
        while p < end:
            v = 0
            while True:
                b = data[p]; p += 1
                v = (v << 7) | (b & 0x7F)
                if b < 0x80:
                    break
            tick += v
            b = data[p]
            if b >= 0x80:
                status = b; p += 1
            if status == 0xFF:
                typ = data[p]; p += 1
                l = 0
                while True:
                    c = data[p]; p += 1
                    l = (l << 7) | (c & 0x7F)
                    if c < 0x80:
                        break
                if typ == 0x51:
                    events.append((tick, 'tempo', int.from_bytes(data[p:p + 3], 'big')))
                p += l
            elif status in (0xF0, 0xF7):
                l = 0
                while True:
                    c = data[p]; p += 1
                    l = (l << 7) | (c & 0x7F)
                    if c < 0x80:
                        break
                p += l
            else:
                hi = status & 0xF0
                nargs = 1 if hi in (0xC0, 0xD0) else 2
                a = data[p:p + nargs]; p += nargs
                if hi == 0x90 and a[1] > 0:
                    events.append((tick, 'on', a[0], a[1]))
                elif hi == 0x80 or (hi == 0x90 and a[1] == 0):
                    events.append((tick, 'off', a[0]))
                elif hi == 0xB0 and a[0] == 64:
                    events.append((tick, 'ped', a[1] >= 64))
        pos = end
    events.sort(key=lambda e: (e[0], 0 if e[1] == 'tempo' else 1))
    us_per_q, last_tick, sec = 500000, 0, 0.0
    open_notes, notes, ped_on, pedal = {}, [], None, []
    for e in events:
        sec += (e[0] - last_tick) * us_per_q / 1e6 / div
        last_tick = e[0]
        if e[1] == 'tempo':
            us_per_q = e[2]
        elif e[1] == 'on':
            open_notes.setdefault(e[2], []).append((sec, e[3]))
        elif e[1] == 'off' and open_notes.get(e[2]):
            on, vel = open_notes[e[2]].pop(0)
            notes.append((e[2], on, sec, vel))
        elif e[1] == 'ped':
            if e[2] and ped_on is None:
                ped_on = sec
            elif not e[2] and ped_on is not None:
                pedal.append((ped_on, sec)); ped_on = None
    return notes, pedal

# ------------------------------------------------------------------ animation
def all_fcurves(action):
    try:
        return list(action.fcurves)
    except Exception:
        out = []
        for layer in action.layers:
            for strip in layer.strips:
                for cb in strip.channelbags:
                    out.extend(cb.fcurves)
        return out

def key_intervals(pb, intervals, press, attack, release):
    """intervals: sorted [(on_frame, off_frame)] -> keyframes on rotation_euler.x"""
    merged = []
    for on, off in sorted(intervals):
        if merged and on <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], off)
        else:
            merged.append([on, off])
    last_key = -1e9
    def k(frame, val):
        nonlocal last_key
        pb.rotation_euler[0] = val
        pb.keyframe_insert("rotation_euler", index=0, frame=frame, group=pb.name)
        last_key = frame
    for i, (on, off) in enumerate(merged):
        hold_end = max(on + 0.4, off - release)
        nxt = merged[i + 1][0] if i + 1 < len(merged) else 1e9
        if on - attack > last_key + 0.05:
            k(on - attack, 0.0)
        k(on, press)
        k(hold_end, press)
        rel = min(hold_end + release, max(hold_end + 0.3, nxt - attack * 0.6))
        k(rel, 0.0)

def animate(notes, pedal):
    sc = bpy.context.scene
    fps = sc.render.fps / sc.render.fps_base
    arm = bpy.data.objects["Piano_Rig"]
    key_angle = arm["key_press_angle"]
    ped_angle = arm["pedal_press_angle"]
    # clear previous key/pedal animation, keep everything else
    if arm.animation_data and arm.animation_data.action:
        act = arm.animation_data.action
        for fc in all_fcurves(act):
            if 'Key_' in fc.data_path or 'Pedal_' in fc.data_path:
                try:
                    act.fcurves.remove(fc)
                except Exception:
                    for layer in act.layers:
                        for strip in layer.strips:
                            for cb in strip.channelbags:
                                if fc in list(cb.fcurves):
                                    cb.fcurves.remove(fc)
    bones = {pb.get("midi_note"): pb for pb in arm.pose.bones if pb.name.startswith("Key_")}
    for pb in bones.values():
        pb.rotation_euler = (0, 0, 0)
    t0 = min(n[1] for n in notes)
    F = lambda s: START_FRAME + (s - t0) * fps
    per_key, skipped = {}, 0
    for n, on, off, vel in notes:
        if n not in bones:
            skipped += 1
            continue
        per_key.setdefault(n, []).append((F(on), F(off)))
    for n, iv in per_key.items():
        key_intervals(bones[n], iv, key_angle, attack=1.0, release=1.5)
    if pedal:
        key_intervals(arm.pose.bones["Pedal_Sustain"], [(F(a), F(b)) for a, b in pedal],
                      ped_angle, attack=2.0, release=2.0)
    for fc in all_fcurves(arm.animation_data.action):
        if 'Key_' in fc.data_path or 'Pedal_' in fc.data_path:
            for kp in fc.keyframe_points:
                kp.interpolation = 'LINEAR'
    last = max(F(n[2]) for n in notes)
    sc.frame_start = 1
    sc.frame_end = int(last + fps)
    sc.frame_set(1)
    return len(notes), skipped, len(per_key), fps, sc.frame_end

# ------------------------------------------------------------------ audio
OUT_WAV = os.path.join(HERE, "merry_christmas_piano.wav")

def synth_wav(path, notes, pedal, sr=44100):
    """Simple additive piano-like synth honoring the sustain pedal; time 0 = first note."""
    import numpy as np, wave
    t0 = min(n[1] for n in notes)
    total = max(n[2] for n in notes) - t0 + 3.0
    out = np.zeros(int(total * sr) + 1, dtype=np.float64)
    def pedal_release(t):
        for a, b in pedal:
            if a - t0 <= t <= b - t0:
                return b - t0
        return t
    for n, on, off, vel in notes:
        on, off = on - t0, off - t0
        rel_t = max(off, pedal_release(off))
        f = 440.0 * 2 ** ((n - 69) / 12)
        decay = 0.6 + 0.045 * (n - 21)                 # higher notes ring shorter
        length = min(rel_t - on + 0.25, 6.0 / decay + 0.25)
        t = np.arange(int(length * sr)) / sr
        B = 0.0004                                     # string inharmonicity
        tone = np.zeros_like(t)
        for h in range(1, 8):
            fh = f * h * math.sqrt(1 + B * h * h)
            if fh > sr / 2.2:
                break
            amp = (1.0 / h ** 1.3) * math.exp(-0.0006 * fh)
            tone += amp * np.sin(2 * math.pi * fh * t) * np.exp(-t * decay * (1 + 0.35 * h))
        env = np.minimum(t / 0.004, 1.0)
        rel_start = rel_t - on
        env *= np.where(t > rel_start, np.exp(-(t - rel_start) / 0.06), 1.0)
        tone *= env * (vel / 127.0) * (0.9 if n < 48 else 0.7)
        i0 = int(on * sr)
        seg = tone[: len(out) - i0]
        out[i0:i0 + len(seg)] += seg
    out /= max(1e-9, np.max(np.abs(out))) / 0.85
    # light stereo spread by pitch is overkill here; write mono-duplicated stereo
    pcm = (out * 32767).astype(np.int16)
    stereo = np.column_stack([pcm, pcm]).ravel()
    with wave.open(path, 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(stereo.tobytes())
    return total

def attach_audio(path, frame):
    sc = bpy.context.scene
    se = sc.sequence_editor or sc.sequence_editor_create()
    coll = se.strips if hasattr(se, "strips") else se.sequences
    old = coll.get("Piano_Audio")
    if old:
        coll.remove(old)
    snd = bpy.data.sounds.get(os.path.basename(path))
    if snd:
        bpy.data.sounds.remove(snd)
    s = coll.new_sound("Piano_Audio", path, channel=1, frame_start=frame)
    sc.sync_mode = 'AUDIO_SYNC'
    return s

if MIDI_PATH and os.path.exists(MIDI_PATH):
    NOTES, PEDAL = read_midi(MIDI_PATH)
    src = MIDI_PATH
else:
    NOTES, PEDAL = transcription_notes()
    write_midi(OUT_MIDI, NOTES, PEDAL)
    src = "built-in transcription (wrote " + OUT_MIDI + ")"
# shared engine: re-striking repeated notes, light-smoke wisps, synth + reverb audio
import sys, importlib
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import piano_engine
importlib.reload(piano_engine)
print("source:", src)
print(piano_engine.perform(NOTES, PEDAL, "merry_christmas_piano"))
