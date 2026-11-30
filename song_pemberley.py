# "Pemberley" (the user's own piece): there is no score, so the notes come straight from the
# recording. transcribe_audio.py (Transkun, run in .venv-transcribe) turns the audio into
# pemberley_notes.json: every note's key, onset, release and velocity plus the sustain pedal, in
# seconds of the recording. This script plays that on the rig and uses the original recording
# (with its background ambiance) as the soundtrack, so picture and sound stay locked.
#
#   1. decode:      blender -b --python song_pemberley.py -- decode     (mp3 -> wav for the transcriber)
#   2. transcribe:  .venv-transcribe\Scripts\python.exe transcribe_audio.py <wav> pemberley
#   3. perform:     run this script inside pemberley_piano.blend, then camera_pemberley.py
import bpy, sys, os, json, shutil, importlib
HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.path.dirname(bpy.data.filepath)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import numpy as np
import piano_engine as E, piano_recording as R, piano_smoke
for m in (E, R, piano_smoke):
    importlib.reload(m)

NAME = "pemberley"
SOURCE = globals().get("RECORDING") or os.path.join(HERE, "pemberley_recording_in.mp3")
MIN_NOTE_S = 0.045          # shorter detections are transcription specks, not played notes

def decode_wav(dst):
    """source recording -> 16-bit wav at its own rate (Blender's aud reads mp3; the venv has no ffmpeg)."""
    import aud, wave
    s = aud.Sound(SOURCE)
    x = np.asarray(s.data())
    pcm = (np.clip(x, -1, 1) * 32767).astype(np.int16)
    with wave.open(dst, "wb") as w:
        w.setnchannels(pcm.shape[1] if pcm.ndim == 2 else 1); w.setsampwidth(2)
        w.setframerate(int(s.specs[0])); w.writeframes(pcm.tobytes())
    return dst

def verify(notes, x):
    """How many transcribed notes have a real energy rise at their own pitch in the recording?"""
    S = R.semitone_spectrogram(x)
    L = np.log1p(100.0 * S / (S.max() + 1e-9))
    flux = np.maximum(np.diff(L, axis=0, prepend=L[:1]), 0)
    fps_a = R.SR / R.HOP
    weak = []
    for i, (p, on, off, v) in enumerate(notes):
        f = int(on * fps_a)
        k = p - 21
        a, b = max(0, f - 6), min(len(flux), f + 7)            # +-70 ms
        peak = flux[a:b, k].max() if b > a else 0
        ref = np.median(flux[max(0, f - 130):f + 130, k]) + 0.02
        if peak < 2.5 * ref:
            weak.append(i)
    return weak

def perform():
    data = json.load(open(os.path.join(HERE, NAME + "_notes.json")))
    notes = [tuple(n) for n in data["notes"] if n[2] - n[1] >= MIN_NOTE_S]
    pedal = [tuple(p) for p in data["pedal"] if p[1] - p[0] > 0.12]
    dropped = len(data["notes"]) - len(notes)
    sc = bpy.context.scene
    sc["smoke_theme"] = "pride"
    fps = sc.render.fps / sc.render.fps_base
    # recording time 0 lands on START_FRAME: the keys use recording seconds as they are
    per_key, skipped = E.animate_keys(notes, pedal, fps, 0.0)
    sc.frame_start = 1
    sc.frame_end = int(E.START_FRAME + data["duration"] * fps)
    piano_smoke.animate(per_key, sc.frame_end, fps, E.write_curve)
    local = os.path.join(HERE, NAME + "_piano_recording" + os.path.splitext(SOURCE)[1].lower())
    if os.path.abspath(local) != os.path.abspath(SOURCE):
        shutil.copyfile(SOURCE, local)                         # the user's original is only read
    E.attach_audio(local, E.START_FRAME)
    E.write_midi(os.path.join(HERE, NAME + "_piano.mid"), notes, pedal)
    x = R.load_audio(local)
    R.write_check_wav(os.path.join(HERE, NAME + "_piano_aligncheck.wav"), x, notes)
    weak = verify(notes, x)
    sc.frame_set(1)
    out = dict(notes=len(notes), dropped_specks=dropped, pedal_spans=len(pedal), keys=len(per_key),
               out_of_range=skipped, frame_end=sc.frame_end, seconds=data["duration"],
               audio_supported_pct=round(100 - 100.0 * len(weak) / len(notes), 1),
               weak_notes=[(notes[i][0], round(notes[i][1], 2), notes[i][3]) for i in weak][:60])
    print("PEMBERLEY", json.dumps(out))
    return out

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
if argv[:1] == ["decode"]:
    print("decoded ->", decode_wav(argv[1] if len(argv) > 1 else os.path.join(HERE, NAME + "_decoded.wav")))
else:
    RESULT = perform()
