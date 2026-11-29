---
name: piano-performance
description: Animate the rigged Blender grand piano for a new song or recording. Covers transcribing or importing a score, the interpretation layer, aligning a user's recording to the score, smoke wisps, stage, camera director, and fast renders with audio. Use when the user brings a new piece, score images, a MIDI, or a recording of themselves playing, or asks to re-render.
---

# Piano performance pipeline

The full process, the file map and the gotchas are in `README.md` at the project root. Read it first.

## Running scripts in Blender (MCP)
```python
p = r"C:\Users\sue_k\Desktop\Blender\<script>.py"
exec(compile(open(p, encoding='utf-8-sig').read(), p, 'exec'), {'__file__': p, '__name__': '__main__'})
```
- The MCP exec namespace does not persist between calls. Stash objects in `bpy.app.driver_namespace`.
- Modules are imported from the project folder and reloaded with `importlib.reload`.

## New song
1. **Score.** Score images: transcribe into a `song_<name>.py` modelled on `song_rohan.py`
   (`BARS`, `DYN`, `CHANGES`, `PHRASES`, `tempo_mult`).
   - Run it with `MIDI_ONLY=True` and let the user fix notes in MuseScore 4.
   - Export with `MuseScore4.exe -o <name>_score_edited.mid file.mscz`. The edited MIDI wins.
   - Given MIDI only: use `piano_recording.score_from_midi()`.
   - Given audio only (no score): README "Workflow C". Transcribe with `transcribe_audio.py`
     in `.venv-transcribe`, then model the song on `song_pemberley.py` / `camera_pemberley.py`.
     If Blender's MCP is not connected, run scripts headless: `blender.exe -b file.blend --python script.py`.
2. **Audio and timing.**
   - With a user recording: `piano_recording.perform_recording(score, recording, name, bar_beats, pedal_beats)`.
     The recording is the soundtrack. Ask the user to listen to `<name>_aligncheck.wav`
     (pings on each detected note) before rendering.
   - Without one: `piano_engine.perform(NOTES, PEDAL, name)` (synth + interpretation).
3. **Visuals.** `piano_smoke` is called by both paths. Then run `stage_*.py` and `camera_*.py`.
   - The camera reads `<song>_timing.json` (bar → frame).
   - The user likes key close-up orbits and behind-the-bench shots, always slowly moving.
4. **Render.**
   - Apply `render_fast.py`, save, then run in the background:
     `blender.exe -b file.blend --python render_bg.py`.
   - Check the audio with `aud`.
   - Full 24 fps 1280×720 takes about 10 min per minute of music on the user's GPU. Offer a
     12 fps preview first.

## Rules
- Never overwrite user-supplied files (scores, .mscz, recordings). Write `*_generated` / `*_aligned` instead.
- Save the .blend before big changes. Render from a saved copy.
- Verify by looking (`mcp__blender__look`) at a few frames before long renders.
