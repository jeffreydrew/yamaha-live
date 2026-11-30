# Blender Piano Performance Engine

An animated 88-key grand piano in Blender (5.3). Keys and the sustain pedal are rigged.
Glowing smoke wisps rise from each key as it is struck, under a stage rig in the colours of
the Rohan flag. A camera director cuts between moving close-ups. Two ways to drive it:

1. **Score → performance** (`song_rohan.py`): a hand transcription plus an *interpretation
   layer* (rubato, dynamics, voicing, articulation, pedalling) and a synthesized soundtrack.
2. **Score + your recording** (`piano_recording.py`): the score says *which* notes to play.
   Your recording supplies the *timing, loudness and audio*. The keys line up with the
   notes you actually played.

Everything is driven from Python scripts. They are run inside Blender (through the Blender MCP
add-on, or the Scripting tab), and every script can be re-run safely.

---

## Files

| File | What it does |
|---|---|
| `build_grand_piano.py` | Builds the grand piano model (Yamaha C3X proportions, 186 × 149 cm; the Rohan/Pride .blend files still hold the older, longer model) plus the armature `Piano_Rig` (one bone per key, `midi_note` property; `Pedal_Sustain` bone) |
| `piano_engine.py` | Shared engine: MIDI writer, f-curve helpers (Blender layered actions), key/pedal animation with re-strikes, numpy additive piano synth + convolution reverb, audio strip, `perform()` |
| `piano_smoke.py` | Ribbons of light on crossed additive planes (3 slots per played key). Each strike releases one twisting silk ribbon that detaches from the key, rises slowly and fades in a few seconds, tapering at both ends. Driven by `glow`/`top`/`tail`/`seed` per wisp (`puff_glow`, `puff_top`, `puff_tail` at the top of the file). `web/smoke.js` is its GLSL port |
| `stage_rohan.py` | Stage: dark tiled floor, green velvet drape, three Rohan banners, volumetric haze, spot rig (cream key light, green backs, gold side, crimson floor) |
| `camera_rohan.py` | Camera director: 19 shots (key close-up orbits + behind-the-bench), one per 2 bars. Constant linear drift, cuts via timeline markers bound to cameras, DOF on a moving target |
| `song_rohan.py` | "Rohan" (Eowyn's Theme + King of the Golden Hall): transcription (`BARS`), interpretation (tempo map, `DYN`, `CHANGES`), reads `rohan_score_edited.mid` corrections, and picks synth or recording mode |
| `piano_recording.py` | **Recording-driven engine** (score-to-audio alignment, see below) |
| `midi_ticks.py` | Tick-level MIDI reader (tracks, channels, time signatures, tempos) |
| `render_fast.py` | Fast preset: 1280×720, EEVEE 4 samples, no raytracing/DOF, H.264 + AAC MP4 (`use_sequencer=True` so audio is muxed) |
| `render_bg.py` | Background render helper: `blender -b file.blend --python render_bg.py -- [start end out]` |
| `animate_piano.py` | First song (Merry Christmas) via the same engine |
| `rohan_piano.blend` | The main scene |
| `rohan_score_edited.mid` | Your MuseScore-corrected score (it wins over the hand transcription) |

---

## Workflow A: synthesized performance

1. **Transcribe** the score into `BARS` in a `song_*.py`. Each bar is
   `(beats, RH, LH)`, and each event is `"beat dur [R=rolled] [>=accent] notes"`.
2. **Check the notes in MuseScore 4.**
   - `song_rohan.py` with `MIDI_ONLY=True` writes `rohan_score_generated.mid`. Open it in
     MuseScore, fix the notes, and save the result as `.mscz`.
   - Then export it:
     `MuseScore4.exe -o rohan_score_edited.mid rohan_score_check.mscz`
   - The edited MIDI overrides `BARS`. Onsets are quantized to 1/24 beat, and durations are
     corrected for MuseScore's ~95% gate.
3. **Interpret.**
   - Tempo map: phrase arches, cadence breaths, fermatas (`tempo_mult`).
   - Velocity map with hairpins (`DYN`).
   - Voicing: melody +7, bass +3, inner voices −7. Accents.
   - Timing: melody leads by 12 ms, bass anticipates, chords roll.
   - Articulation: legato overlap, detached marcato.
   - Harmonic legato pedal (`CHANGES`).
4. **Perform**: `E.perform(NOTES, PEDAL, name)`.
   - Animates the keys. Every onset is a separate strike, and repeated notes partly lift and
     re-strike.
   - Animates the pedal and the smoke.
   - Writes `name.mid` and `name.wav`, and attaches the audio at frame 10.
   - Writes `rohan_timing.json` (bar → frame) for the camera director.
5. **Stage + cameras**: run `stage_rohan.py`, then `camera_rohan.py`.
6. **Render**: run `render_fast.py`, save, then
   `blender.exe -b rohan_piano.blend --python render_bg.py`.

## Workflow B: your own recording

1. Put the recording in the project folder as **`rohan_recording_in.wav`** (or `.mp3`, `.m4a`,
   `.flac`, `.ogg`, `.aac`). You can also set `RECORDING = r"path"` before exec'ing the song script.
2. Keep the score MIDI (`rohan_score_edited.mid`) correct. It must contain the notes you
   actually play.
3. Run `song_rohan.py`. When it finds a recording it calls
   `piano_recording.perform_recording(...)`:
   - The keys, pedal and smoke follow **your** timing.
   - Your recording is copied to `rohan_piano_recording.<ext>` and becomes the soundtrack.
   - `rohan_piano_aligned.mid`: the notes at your timing (handy to check in MuseScore or a DAW).
   - **`rohan_piano_aligncheck.wav`**: your recording plus a soft sine "ping" on every detected
     note. Listen to it: the pings should land exactly on your notes.
   - `rohan_timing.json` is rewritten from your timing, so re-run `camera_rohan.py`. The cuts
     then follow your phrasing.
4. Render as usual.

For any other piece: `score, bars, pedal = piano_recording.score_from_midi("piece.mid")`, then
`piano_recording.perform_recording(score, "recording.mp3", "piece_piano", bars, pedal)`.

## Workflow C: a recording with no score (Pemberley)

When there is only audio, the notes are extracted from it with **Transkun**, a neural piano
transcriber. It returns each note's key, onset, release and velocity plus the sustain pedal, and
it mostly ignores non-piano background sound.

1. Decode the recording to WAV (the transcription venv has no ffmpeg; Blender's `aud` has):
   `blender.exe -b --python song_pemberley.py -- decode out.wav`
2. Transcribe: `.venv-transcribe\Scripts\python.exe transcribe_audio.py out.wav pemberley`
   - Writes `pemberley_notes.json` (seconds of the recording) and `pemberley_transcription.mid`.
3. In `pemberley_piano.blend` run `song_pemberley.py`, then `camera_pemberley.py`, `render_fast.py`
   and `stage_pemberley.py` (softboxes for the lacquer, 8 samples). Run `build_grand_piano.py`
   first if the piano model itself changed: it rebuilds the rig, so the song must be re-run.
   - The notes drive the keys, pedal and smoke directly. The original recording is the
     soundtrack, so the ambiance is kept and nothing needs aligning.
   - It prints how many notes have a matching energy rise at their own pitch in the audio, and
     writes `pemberley_piano_aligncheck.wav` (recording + a ping on every note).
   - The camera has no bars to follow, so it cuts in the gaps between phrases and aims each
     close-up at the keys played during that shot.

Setting up the venv (once): `python -m venv .venv-transcribe`, then
`pip install --no-deps transkun` and
`pip install torch torchaudio numpy moduleconf pretty_midi pydub mir_eval soxr scipy "setuptools<81"`.
A plain `pip install transkun` fails on Windows without a C++ compiler (the `ncls` dependency,
which transcription does not use).

### How the alignment works

The engine does score-informed alignment, not blind transcription. The score already says
which notes to look for, which is far more reliable than detecting pitches from scratch.

1. **Decode.** Blender's `aud` (ffmpeg) decodes the recording to mono 22.05 kHz.
   - A semitone spectrogram is built for A0–C8 (4096-point FFT, 11.6 ms hop).
2. **Global alignment (DTW).**
   - Features from the recording:
     - Chroma.
     - Decaying onset-chroma (spectral flux).
   - The same features are synthesized from the score at a nominal tempo, with piano
     partials at 1×, 2×, 3× and 4× and decaying notes.
   - The DTW is vectorized along anti-diagonals (~3 s for a 2.5 min piece).
   - Leading and trailing silence are skipped.
3. **Refine each chord.**
   - The strongest pitch-specific onset is searched for within ±250 ms of the DTW estimate,
     with a Gaussian prior. The window is bounded by the neighbouring chords.
   - The result is snapped to the hammer transient: broadband flux from a short 23 ms window.
   - Each note is then refined within ±30 ms to catch a leading melody or a slightly rolled chord.
4. **Velocity from the recording**: the energy rise at the note's pitch and octave, blended
   with overall loudness. It is mapped by percentiles to velocities 34–114, which drive the key
   speed and smoke brightness.
5. **Offsets and pedal changes** are mapped through the beat → time warp. A repeated key always
   comes up before its next strike.

Tested on a known performance (the engine's own synth rendering of Rohan, with heavy rubato):
- Median onset error is 11 ms. 88% of notes are within 40 ms, and one frame at 24 fps is 42 ms.
- Remaining misses are re-struck notes inside long held chords.
- For best results, record close to the piano with little room noise, and play the notes in
  the score MIDI.

---

## Lessons learned / gotchas

- **Fcurves (Blender 5.x)** live in `action.layers[].strips[].channelbags[]`, not
  `action.fcurves`.
  - Bulk keys: `keyframe_points.add(n)` + `foreach_set("co")`.
- **Audio in the MP4.** FFmpeg renders are silent unless `render.use_sequencer = True`.
  - Verify with `aud.Sound(mp4).data()`.
- **H.264** needs even dimensions. Use exactly 1280×720 at 100%.
- **Half-rate preview.**
  - Settings: `frame_map_old=2, frame_map_new=1`, fps 12.
  - Markers must be halved, and the sound strip moved from frame 10 to frame 5.
  - Do this in a copy of the .blend.
- **Wisps.**
  - Clear the mesh's material slots before appending, or the planes render opaque white.
  - Set the wisp lights' `specular_factor=0`, or they make bokeh discs on the lacquer.
- **PowerShell** mangles `--python-expr` quotes. Use `--python script.py` instead.
- **Render speed** on this GPU: the 1280×720 EEVEE preset takes about 26 min for 3,840 frames
  (2:40 at 24 fps), or about 7 min at 12 fps.
- **Never overwrite the user's files.** Generated MIDI goes to `*_generated.mid`, and
  user-edited files are only read.

## Requirements

- Blender 5.3 (numpy and aud are bundled).
- Optional: MuseScore 4 (`winget install Musescore.Musescore`) for editing scores.
- Optional: the Blender MCP add-on, to drive Blender from Claude Code.

---

## Web version

`web/` is a static page (three.js r170, vendored, no build step) that shows the piano playing a
piece in sync with its recording. The visitor can orbit the piano. Nothing is simulated in the
browser: it reads the audio clock every frame and interpolates baked keyframes, so pausing and
seeking cannot drift.

**Export a piece** (headless, never saves the .blend):

```
"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" -b pemberley_piano.blend --python export_web.py -- pemberley --title "Pemberley"
```

| Output | Contents |
|---|---|
| `web/piano.glb` | The `Grand_Piano` collection + `Piano_Rig` only, modifiers applied, curves meshed, Draco-compressed (~0.2 MB). Shared by all pieces; `--no-glb` keeps the existing one |
| `web/pieces/<song>.json` | Key, hammer, damper and pedal keyframes (`piano_engine.key_motion()`, `hammer_motion()`, `damper_motion()`), the wisp strikes per key and slot (`piano_smoke.plan_puffs()`: on, velocity, slot, seed), the theme colours. Times are seconds of the recording |
| `web/pieces/<song>.mp3` | A copy of `<song>_piano_recording.mp3`. `--audio-kbps 128` re-encodes it smaller with Blender's ffmpeg |

- The notes come from `<song>_notes.json` (Workflow C), with the `MIN_NOTE_S` filter of
  `song_<song>.py`. The export prints how many key curves are identical to the ones keyed in the
  .blend; they should all be.
- Procedural materials (mahogany, spruce) become a flat colour in the .glb: glTF has no node textures.
- The smoke is `web/smoke.js`, a GLSL port of `piano_smoke.build_material()`. If the constants
  change there, change them in the shader too. The puff timing is baked, so only re-export.

**Preview locally**: `python web\serve.py 8000`, then open `http://localhost:8000/?piece=pemberley`.

**The iPad note**: `web/note.md` is drawn on the iPad standing on the music desk (`web/ipad.js`). The first line, `# Title`, is the heading; blank lines separate paragraphs. Tapping the iPad opens the note full size. Delete the file and the iPad disappears.

**Deploy**: `bash scripts/deploy.sh` on `main` syncs `web/` to the Hetzner box and serves it at https://piano.jeffdrew.me (nginx config in `deploy/nginx.conf`).
- Do not use `python -m http.server`: it ignores HTTP Range requests, and then the browser cannot
  seek in the audio.
- `&t=42.5` opens the page at that second (handy for checking a passage).

**Publish**: upload the `web/` folder as it is to any static host (GitHub Pages, Netlify, ...).
Note that `web/pieces/*.mp3` is your recording: `.gitignore` does not exclude it, so committing
`web/` publishes it.
