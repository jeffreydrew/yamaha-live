# Audio -> piano notes, for pieces with no score (blind transcription with Transkun, a piano
# transcription network). Run with the project's transcription venv, NOT inside Blender:
#
#   .venv-transcribe\Scripts\python.exe transcribe_audio.py <audio.wav> <name>
#
# Writes <name>_notes.json  {"duration", "notes": [[midi, on_s, off_s, vel]], "pedal": [[down_s, up_s]]}
#        <name>_transcription.mid  (same thing, to open in MuseScore / a DAW)
# Times are seconds from the start of the audio file, so the audio stays in sync as-is.
# Input must be a .wav (decode mp3 etc. first, e.g. with Blender's aud: see song_pemberley.py).
import sys, os, json, wave
import numpy as np
import torch

def read_wav(path):
    with wave.open(path) as w:
        fs, ch, sw = w.getframerate(), w.getnchannels(), w.getsampwidth()
        raw = np.frombuffer(w.readframes(w.getnframes()), dtype={2: np.int16, 4: np.int32}[sw])
    return fs, raw.reshape(-1, ch).astype(np.float32) / float(2 ** (8 * sw - 1))

def transcribe(wav_path, device="cpu"):
    import moduleconf, soxr, transkun
    from transkun.Data import writeMidi
    base = os.path.join(os.path.dirname(transkun.__file__), "pretrained")
    cm = moduleconf.parseFromFile(os.path.join(base, "2.0.conf"))
    TransKun = cm["Model"].module.TransKun
    model = TransKun(conf=cm["Model"].config).to(device)
    ck = torch.load(os.path.join(base, "2.0.pt"), map_location=device, weights_only=False)
    model.load_state_dict(ck.get("best_state_dict", ck.get("state_dict")), strict=False)
    model.eval()
    torch.set_grad_enabled(False)
    fs, audio = read_wav(wav_path)
    dur = len(audio) / fs
    if fs != model.fs:
        audio = soxr.resample(audio, fs, model.fs)
    est = model.transcribe(torch.from_numpy(audio).to(device), discardSecondHalf=False)
    return est, dur, writeMidi

if __name__ == "__main__":
    wav_path, name = sys.argv[1], sys.argv[2]
    here = os.path.dirname(os.path.abspath(__file__))
    est, dur, writeMidi = transcribe(wav_path, "cuda" if torch.cuda.is_available() else "cpu")
    notes = sorted([int(n.pitch), round(float(n.start), 4), round(float(n.end), 4), int(n.velocity)]
                   for n in est if n.pitch > 0)
    notes.sort(key=lambda n: (n[1], n[0]))
    pedal = sorted([round(float(n.start), 4), round(float(n.end), 4)] for n in est if n.pitch == -64)
    with open(os.path.join(here, name + "_notes.json"), "w") as f:
        json.dump(dict(duration=round(dur, 3), notes=notes, pedal=pedal), f, separators=(",", ":"))
    writeMidi(est).write(os.path.join(here, name + "_transcription.mid"))
    print("notes:", len(notes), "pedal spans:", len(pedal), "duration: %.1f s" % dur)
    print("range:", min(n[0] for n in notes), "-", max(n[0] for n in notes),
          "first on %.2f last off %.2f" % (notes[0][1], max(n[2] for n in notes)))
