# Minimal tick-level MIDI reader (keeps tracks/channels, time signatures, tempos).
import struct

def read(path):
    data = open(path, 'rb').read()
    assert data[:4] == b'MThd'
    _, fmt, ntrk, div = struct.unpack('>IHHH', data[4:14])
    pos, tracks = 14, []
    for ti in range(ntrk):
        while data[pos:pos + 4] != b'MTrk':
            pos += 8 + struct.unpack('>I', data[pos + 4:pos + 8])[0]
        ln = struct.unpack('>I', data[pos + 4:pos + 8])[0]
        p, end, tick, status = pos + 8, pos + 8 + ln, 0, 0
        ev, name = [], ""
        def vlq():
            nonlocal p
            v = 0
            while True:
                b = data[p]; p += 1
                v = (v << 7) | (b & 0x7F)
                if b < 0x80:
                    return v
        while p < end:
            tick += vlq()
            b = data[p]
            if b >= 0x80:
                status = b; p += 1
            if status == 0xFF:
                typ = data[p]; p += 1
                l = vlq(); body = data[p:p + l]; p += l
                if typ == 0x51:
                    ev.append((tick, 'tempo', int.from_bytes(body, 'big')))
                elif typ == 0x58:
                    ev.append((tick, 'ts', body[0], 2 ** body[1]))
                elif typ == 0x03:
                    name = body.decode('latin1')
            elif status in (0xF0, 0xF7):
                l = vlq(); p += l
            else:
                hi, ch = status & 0xF0, status & 0x0F
                nargs = 1 if hi in (0xC0, 0xD0) else 2
                a = data[p:p + nargs]; p += nargs
                if hi == 0x90 and a[1] > 0:
                    ev.append((tick, 'on', a[0], a[1], ch))
                elif hi == 0x80 or (hi == 0x90 and a[1] == 0):
                    ev.append((tick, 'off', a[0], 0, ch))
        tracks.append(dict(name=name, events=ev))
        pos = end
    return div, tracks

def notes(path):
    """-> div, [(tick_on, tick_off, midi, vel, track, channel)], timesigs[(tick,num,den)], tempos[(tick,us)]"""
    div, tracks = read(path)
    out, ts, tempo = [], [], []
    for ti, t in enumerate(tracks):
        open_ = {}
        for e in sorted(t['events'], key=lambda e: (e[0], 0 if e[1] == 'off' else 1)):
            if e[1] == 'ts':
                ts.append((e[0], e[2], e[3]))
            elif e[1] == 'tempo':
                tempo.append((e[0], e[2]))
            elif e[1] == 'on':
                open_.setdefault((e[2], e[4]), []).append((e[0], e[3]))
            elif e[1] == 'off' and open_.get((e[2], e[4])):
                on, v = open_[(e[2], e[4])].pop(0)
                out.append((on, e[0], e[2], v, ti, e[4]))
    return div, sorted(out), sorted(set(ts)), sorted(set(tempo))
