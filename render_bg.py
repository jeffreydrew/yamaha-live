# Background render helper:  blender -b file.blend --python render_bg.py [-- start end]
# Forces the sound strips to load (a mixdown) before rendering; without this, background
# renders came out with a silent audio track.
import bpy, sys, os, tempfile
sc = bpy.context.scene
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
if len(argv) >= 2:
    sc.frame_start, sc.frame_end = int(argv[0]), int(argv[1])
if len(argv) >= 3:
    sc.render.filepath = argv[2]
tmp = os.path.join(tempfile.gettempdir(), "piano_mix_warmup.wav")
bpy.ops.sound.mixdown(filepath=tmp, container='WAV', codec='PCM', format='S16')
bpy.ops.render.render(animation=True)
