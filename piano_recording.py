# Recording-driven performance: line the score up with a real recording, so the recording
# supplies the timing and the audio and the score supplies which notes are played.
#
#   1. Decode the recording (any format Blender/ffmpeg can read), convert to mono 22.05 kHz,
#      and build a semitone spectrogram for A0..C8.
#   2. Global alignment: DTW between the recording's chroma and decaying onset-chroma
#      features and the same features synthesised from the score at a nominal tempo.
#   3. Local refinement: snap each score onset (chord / beat position) to the strongest
#      pitch-specific onset in the recording near its DTW estimate, then refine each note
#      within a few ms (catches rolled chords and a leading melody note).
#   4. Velocities come from the recording (energy rise at each note's pitch plus overall
#      loudness). Offsets and pedal changes are mapped through the beat->time warp.
# Only numpy is needed. aud (bundled with Blender) is used for decoding.
import os, math, json, shutil
import numpy as np

SR = 22050
HOP = 256                      # fine analysis hop (11.6 ms)
NFFT = 4096
PITCHES = np.arange(21, 109)   # A0..C8
ONSET_88 = False               # onset features per key (not folded to 12 pitch classes)
COARSE_LAG = 0.05              # DTW estimate runs early (sparse passages ~120 ms, dense ~0)

# ------------------------------------------------------------------ audio
def load_audio(path, sr=SR):
    """-> mono float32 at sr. Uses Blender's aud (ffmpeg: wav/mp3/m4a/flac/ogg...), or wave."""
    try:
        import aud
        snd = aud.Sound(path)
        x = np.asarray(snd.data(), dtype=np.float32)
        rate = int(snd.specs[0])
    except ImportError:
        import wave
        with wave.open(path) as w:
            rate, ch, sw = w.getframerate(), w.getnchannels(), w.getsampwidth()
            raw = np.frombuffer(w.readframes(w.getnframes()), dtype={2: np.int16, 4: np.int32}[sw])
            x = raw.reshape(-1, ch).astype(np.float32) / float(2 ** (8 * sw - 1))
    if x.ndim == 2:
        x = x.mean(axis=1)
    if rate != sr:                                     # light low-pass, then linear resample
        k = max(1, int(round(rate / sr)))
        if k > 1:
            x = np.convolve(x, np.ones(k) / k, mode='same')
        t_new = np.arange(int(len(x) * sr / rate)) * (rate / sr)
        x = np.interp(t_new, np.arange(len(x)), x).astype(np.float32)
    return x

def semitone_spectrogram(x):
    """-> S[T, 88] magnitude per piano key (triangular bands, 1 semitone wide)."""
    freqs = np.fft.rfftfreq(NFFT, 1.0 / SR)
    fb = np.zeros((len(freqs), len(PITCHES)), np.float32)
    for k, p in enumerate(PITCHES):
        fc = 440.0 * 2 ** ((p - 69) / 12.0)
        lo, hi = fc * 2 ** (-1 / 12.0), fc * 2 ** (1 / 12.0)
        w = np.clip(1 - np.abs(np.log2(np.maximum(freqs, 1e-3) / fc)) * 12, 0, 1)
        w[(freqs < lo) | (freqs > hi)] = 0
        if w.sum() == 0:                               # low keys narrower than an FFT bin
            w[np.argmin(np.abs(freqs - fc))] = 1
        fb[:, k] = w / w.sum()
    win = np.hanning(NFFT).astype(np.float32)
    xp = np.concatenate([np.zeros(NFFT // 2, np.float32), x, np.zeros(NFFT, np.float32)])
    T = 1 + len(x) // HOP
    S = np.zeros((T, len(PITCHES)), np.float32)
    B = 512
    for t0 in range(0, T, B):
        idx = np.arange(t0, min(T, t0 + B))[:, None] * HOP + np.arange(NFFT)[None, :]
        S[t0:t0 + len(idx)] = np.abs(np.fft.rfft(xp[idx] * win, axis=1)).astype(np.float32) @ fb
    return S

def transient_flux(x, nfft=512):
    """broadband spectral flux with a short window (23 ms): sharp timing of hammer attacks.
    Frame t is centred on sample t*HOP, like semitone_spectrogram."""
    win = np.hanning(nfft).astype(np.float32)
    xp = np.concatenate([np.zeros(nfft // 2, np.float32), x, np.zeros(nfft, np.float32)])
    T = 1 + len(x) // HOP
    lo = int(400 * nfft / SR)
    out = np.zeros(T, np.float32)
    prev = None
    B = 2048
    for t0 in range(0, T, B):
        idx = np.arange(t0, min(T, t0 + B))[:, None] * HOP + np.arange(nfft)[None, :]
        M = np.log1p(1000 * np.abs(np.fft.rfft(xp[idx] * win, axis=1))[:, lo:]).astype(np.float32)
        if prev is None:
            prev = M[:1]
        d = np.diff(np.concatenate([prev, M]), axis=0)
        out[t0:t0 + len(M)] = np.maximum(d, 0).sum(axis=1)
        prev = M[-1:]
    return out

def _harm(p):
    """piano partials that land on keys: fundamental, octave, 12th, 2 octaves."""
    return [(p, 1.0), (p + 12, 0.6), (p + 19, 0.4), (p + 24, 0.3)]

def _fold(M):
    C = np.zeros((M.shape[0], 12), np.float32)
    for k, p in enumerate(PITCHES):
        C[:, p % 12] += M[:, k]
    return C

def _decay(M, frames):
    """causal exponential smear (decaying onset features)."""
    a = math.exp(-1.0 / frames)
    out = M.copy()
    for t in range(1, len(out)):
        out[t] = np.maximum(out[t], out[t - 1] * a)
    return out

def _norm(M):
    return M / (np.linalg.norm(M, axis=1, keepdims=True) + 1e-6)

# ------------------------------------------------------------------ DTW
def dtw(C):
    """C[N, M] cost -> warping path [(i, j)] from (0,0) to (N-1,M-1). Steps: diag (weight 2),
    horizontal and vertical (weight 1). Vectorised along anti-diagonals."""
    N, M = C.shape
    D = np.full((N + 1, M + 1), np.inf, np.float32)
    D[0, 0] = 0
    for k in range(2, N + M + 1):
        i = np.arange(max(1, k - M), min(N, k - 1) + 1)
        j = k - i
        c = C[i - 1, j - 1]
        D[i, j] = np.minimum(np.minimum(D[i - 1, j - 1] + 2 * c, D[i - 1, j] + c), D[i, j - 1] + c)
    i, j, path = N, M, []
    while i > 0 and j > 0:
        path.append((i - 1, j - 1))
        opts = (D[i - 1, j - 1], D[i - 1, j], D[i, j - 1])
        s = int(np.argmin(opts))
        if s == 0:
            i, j = i - 1, j - 1
        elif s == 1:
            i -= 1
        else:
            j -= 1
    return path[::-1], float(D[N, M]) / (N + M)

# ------------------------------------------------------------------ alignment
def align(score, recording, pedal_beats=(), verbose=True):
    """score: [(midi, beat_on, beat_off)] (+ anything after, ignored).
    -> dict(notes=[(midi, on_s, off_s, vel)], pedal=[(a, b)], beat_to_sec=fn, duration=s, report={})"""
    x = load_audio(recording)
    dur = len(x) / SR
    S = semitone_spectrogram(x)
    fps_a = SR / HOP
    L = np.log1p(100.0 * S / (S.max() + 1e-9))
    flux = np.maximum(np.diff(L, axis=0, prepend=L[:1]), 0)
    rms = np.sqrt(np.convolve(x ** 2, np.ones(HOP) / HOP, mode='same')[::HOP][:len(L)] + 1e-12)
    db = 20 * np.log10(rms / rms.max())
    # active region (skip silence before the first note / after the last decay)
    act = np.where(db > -38)[0]
    a0, a1 = (act[0], act[-1]) if len(act) else (0, len(L) - 1)
    a0 = max(0, a0 - 3)

    sc = sorted((float(n[1]), float(n[2]), int(n[0])) for n in score)
    first_beat, last_beat = sc[0][0], max(b for _, b, _ in sc)
    beats_span = last_beat - first_beat
    # DTW resolution: ~46 ms, coarser for long pieces (keeps the cost matrix <= ~4000^2)
    agg = max(4, int(math.ceil((a1 - a0) / 4000.0)))
    Na = (a1 - a0) // agg
    def pool(M):
        M = M[a0:a0 + Na * agg]
        return M.reshape(Na, agg, -1).mean(axis=1)
    def onset_feat(O):
        # global (not per-frame) scaling + a constant dimension: frames without an onset all look
        # alike instead of being normalised noise
        O = O / (np.percentile(np.linalg.norm(O, axis=1), 95) + 1e-9)
        return _norm(np.concatenate([O, np.full((len(O), 1), 0.3, np.float32)], 1))
    chA = _norm(np.concatenate([_fold(pool(L)), np.full((Na, 1), 0.02, np.float32)], 1))
    onA = onset_feat(_decay(pool(flux), 3) if ONSET_88 else _fold(_decay(pool(flux), 3)))

    # score features at nominal tempo, scaled so the score spans the active audio
    Ms = Na
    spb = Ms / max(beats_span, 1e-6)                    # DTW frames per beat
    E_ = np.zeros((Ms, len(PITCHES)), np.float32)
    O_ = np.zeros((Ms, len(PITCHES)), np.float32)
    for b0, b1, p in sc:
        j0 = int((b0 - first_beat) * spb)
        j1 = max(j0 + 1, int((b1 - first_beat) * spb))
        for q, w in _harm(p):
            if 21 <= q <= 108:
                k = q - 21
                n = min(Ms, j1) - min(Ms - 1, j0)
                if n > 0:
                    E_[min(Ms - 1, j0):min(Ms, j1), k] += w * np.exp(-np.arange(n) * agg / fps_a / 2.5)
                O_[min(Ms - 1, j0), k] += w
    chS = _norm(np.concatenate([_fold(np.log1p(5 * E_)), np.full((Ms, 1), 0.02, np.float32)], 1))
    onS = onset_feat(_decay(O_, 3) if ONSET_88 else _fold(_decay(O_, 3)))
    C = (1 - chA @ chS.T) + 1.5 * (1 - onA @ onS.T)
    path, cost = dtw(C.astype(np.float32))
    # score frame j -> audio time (s)
    jj = np.array([p[1] for p in path]); ii = np.array([p[0] for p in path])
    a_of_j = np.zeros(Ms)
    for j in range(Ms):
        a_of_j[j] = ii[jj == j].mean()
    # +COARSE_LAG: the 186 ms analysis window "hears" each attack early
    coarse = lambda beat: (a0 + (np.interp((beat - first_beat) * spb, np.arange(Ms), a_of_j) + 0.5) * agg) / fps_a + COARSE_LAG

    # ---- refine onset groups
    groups = {}
    for b0, b1, p in sc:
        groups.setdefault(round(b0, 4), []).append(p)
    gb = sorted(groups)
    est = np.array([coarse(b) for b in gb])
    def pitch_flux(ps, f0, f1):
        f0, f1 = max(1, f0), min(len(flux), f1)
        acc = np.zeros(max(0, f1 - f0), np.float32)
        for p in ps:
            for q, w in _harm(p):
                if 21 <= q <= 108:
                    acc += w * flux[f0:f1, q - 21]
        return f0, acc
    refined, long_peak, strong = [], [], 0
    tflux = transient_flux(x)[:len(L)]
    for g, (b, t) in enumerate(zip(gb, est)):
        gap_prev = t - est[g - 1] if g else 1.0
        gap_next = est[g + 1] - t if g + 1 < len(est) else 1.0
        w_back, w_fwd = min(0.25, 0.45 * gap_prev), min(0.25, 0.45 * gap_next)
        f0, acc = pitch_flux(groups[b], int((t - w_back) * fps_a), int((t + w_fwd) * fps_a) + 1)
        if len(acc) == 0:
            refined.append(t); continue
        tt = (f0 + np.arange(len(acc))) / fps_a
        score_ = acc * np.exp(-0.5 * ((tt - t) / 0.10) ** 2)
        k = int(np.argmax(score_))
        if acc[k] > 2.0 * np.median(acc) + 1e-4:
            strong += 1
        long_peak.append(tt[k])
        # the long window sees an attack ~40 ms early: snap to the hammer transient
        s0 = int((tt[k] - 0.02) * fps_a); s1 = int((tt[k] + 0.075) * fps_a) + 1
        seg = tflux[max(0, s0):min(len(tflux), s1)]
        if len(seg) and seg.max() > 1.5 * np.median(tflux[max(0, s0 - 40):s1 + 40]) + 1e-6:
            refined.append((max(0, s0) + int(np.argmax(seg))) / fps_a)
        else:
            refined.append(tt[k] + 0.04)
    refined = np.array(refined)
    for g in range(1, len(refined)):                    # keep onsets in order
        refined[g] = max(refined[g], refined[g - 1] + 0.012)
    beat_to_sec = lambda beat: float(np.interp(beat, gb, refined,
                                               left=refined[0] + (beat - gb[0]) * (refined[1] - refined[0]) / max(1e-6, gb[1] - gb[0]),
                                               right=refined[-1] + (beat - gb[-1]) * (refined[-1] - refined[-2]) / max(1e-6, gb[-1] - gb[-2])))
    gtime = dict(zip(gb, refined))
    glong = dict(zip(gb, long_peak))

    # ---- per-note: onset (own peak relative to the chord's, +-30 ms), velocity, offset
    rows = []
    for b0, b1, p in sc:
        tg, tl = gtime[round(b0, 4)], glong[round(b0, 4)]
        f0, acc = pitch_flux([p], int((tl - 0.03) * fps_a), int((tl + 0.03) * fps_a) + 1)
        t_on = tg
        if len(acc) and acc.max() > 0:
            d = (f0 + int(np.argmax(acc))) / fps_a - tl
            if abs(d) <= 0.03:
                t_on = tg + d
        fa = int(t_on * fps_a)
        band = [q - 21 for q, _ in _harm(p)[:2] if 21 <= q <= 108]
        rise = L[fa:fa + 8, band].max() - L[max(0, fa - 5):fa + 1, band].min() if fa + 1 < len(L) else 0
        loud = db[min(len(db) - 1, fa + 3)]
        rows.append([p, t_on, beat_to_sec(b1), rise, loud])
    rise = np.array([r[3] for r in rows]); loud = np.array([r[4] for r in rows])
    def pct(v):
        lo, hi = np.percentile(v, 5), np.percentile(v, 95)
        return np.clip((v - lo) / max(1e-6, hi - lo), 0, 1)
    vel = 34 + 80 * (0.45 * pct(rise) + 0.55 * pct(loud))
    by_pitch = {}
    for i, r in enumerate(rows):
        by_pitch.setdefault(r[0], []).append(i)
    notes = []
    for i, (p, on, off, _, _) in enumerate(rows):
        later = [rows[k][1] for k in by_pitch[p] if rows[k][1] > on + 0.02]
        if later:
            off = min(off, min(later) - 0.03)          # a repeated key must come up first
        notes.append((p, on, max(on + 0.06, off), int(round(vel[i]))))
    notes.sort(key=lambda n: n[1])

    # ---- pedal: score's harmony-change points mapped onto the recording
    marks = sorted(beat_to_sec(b) for b in pedal_beats)
    marks.append(min(dur, max(n[2] for n in notes) + 1.5))
    pedal = [(a + 0.09, b - 0.02) for a, b in zip(marks, marks[1:]) if b - a > 0.15]

    shifts = np.abs(refined - est)
    report = dict(recording=os.path.basename(recording), seconds=round(dur, 1),
                  notes=len(notes), onset_groups=len(gb), dtw_cost=round(cost, 3),
                  strong_onsets_pct=round(100.0 * strong / max(1, len(gb)), 1),
                  refine_shift_ms_median=round(1000 * float(np.median(shifts)), 1),
                  first_note_s=round(refined[0], 2), last_onset_s=round(refined[-1], 2))
    if verbose:
        print("alignment:", report)
    return dict(notes=notes, pedal=pedal, beat_to_sec=beat_to_sec, duration=dur, report=report,
                audio=x, groups=(gb, est, refined))

def write_check_wav(path, x, notes):
    """recording + a soft sine 'ping' at every aligned note, to check the alignment by ear."""
    import wave
    y = x.astype(np.float64) * 0.8
    t = np.arange(int(0.18 * SR)) / SR
    env = np.exp(-t / 0.05)
    for p, on, off, v in notes:
        f = 440.0 * 2 ** ((p - 69) / 12.0)
        s = int(on * SR)
        seg = 0.12 * (v / 127.0) * np.sin(2 * np.pi * f * t) * env
        e = min(len(y), s + len(seg))
        if s < e:
            y[s:e] += seg[:e - s]
    y = np.clip(y / max(1.0, np.abs(y).max()), -1, 1)
    with wave.open(path, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((y * 32767).astype(np.int16).tobytes())

# ------------------------------------------------------------------ Blender side
def perform_recording(score, recording, name, bar_beats=None, pedal_beats=(), here=None):
    """Animate keys, pedal and smoke from the aligned notes and use the recording as the soundtrack.
    bar_beats: {bar: beat_of_downbeat} -> writes <name>_timing.json (bar -> frame) for the cameras."""
    import bpy, importlib, piano_engine as E, piano_smoke
    importlib.reload(piano_smoke)
    here = here or E.HERE
    res = align(score, recording, pedal_beats)
    notes, pedal = res['notes'], res['pedal']
    sc = bpy.context.scene
    fps = sc.render.fps / sc.render.fps_base
    # recording time 0 lands on START_FRAME; keys use recording seconds directly (t0 = 0)
    per_key, skipped = E.animate_keys(notes, pedal, fps, 0.0)
    sc.frame_start = 1
    sc.frame_end = int(E.START_FRAME + min(res['duration'], max(n[2] for n in notes) + 4.0) * fps)
    piano_smoke.animate(per_key, sc.frame_end, fps, E.write_curve)
    # keep a copy of the recording next to the project so renders never lose it
    ext = os.path.splitext(recording)[1].lower()
    local = os.path.join(here, name + "_recording" + ext)
    if os.path.abspath(local) != os.path.abspath(recording):
        shutil.copyfile(recording, local)
    E.attach_audio(local, E.START_FRAME)
    mid = os.path.join(here, name + "_aligned.mid")
    E.write_midi(mid, notes, pedal)
    check = os.path.join(here, name + "_aligncheck.wav")
    write_check_wav(check, res['audio'], notes)
    if bar_beats:
        timing = {str(b): E.START_FRAME + res['beat_to_sec'](bt) * fps for b, bt in bar_beats.items()}
        timing["frame_end"] = sc.frame_end
        with open(os.path.join(here, name.split('_')[0] + "_timing.json"), "w") as f:
            json.dump(timing, f, indent=1)
    sc.frame_set(1)
    out = dict(res['report'], keys=len(per_key), out_of_range=skipped, frame_end=sc.frame_end,
               audio=local, aligned_midi=mid, check_wav=check)
    print(out)
    return out

# ------------------------------------------------------------------ generic: any score MIDI
def score_from_midi(path):
    """score MIDI -> (score [(midi, beat_on, beat_off, hand)], bar_beats {bar: beat}, pedal_beats).
    Pedal changes: every downbeat, plus mid-bar where the lowest note changes."""
    import midi_ticks, importlib
    importlib.reload(midi_ticks)
    div, ns, ts, _ = midi_ticks.notes(path)
    lowest_trk = min(t for *_, t, _ in ns)
    score = [(n, on / div, max(on + 1, off) / div, 'R' if trk == lowest_trk else 'L')
             for on, off, n, v, trk, ch in ns]
    end = max(s[2] for s in score)
    ts = ts or [(0, 4, 4)]
    bars, b, beat = {}, 1, 0.0
    tsl = [(t / div, num * 4.0 / den) for t, num, den in ts]
    while beat < end + 1e-6:
        bars[b] = beat
        cur = [l for t, l in tsl if t <= beat + 1e-6][-1]
        beat += cur; b += 1
    bars[b] = beat
    pedal = set(bars.values())
    lows = {}
    for n, a, z, h in score:
        lows[round(a, 3)] = min(lows.get(round(a, 3), 200), n)
    prev = None
    for a in sorted(lows):
        if prev is not None and lows[a] != prev and lows[a] < 55:
            pedal.add(a)
        prev = lows[a]
    return score, bars, sorted(p for p in pedal if p <= end)
