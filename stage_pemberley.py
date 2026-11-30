# Pemberley stage additions (the scene itself is the Pride & Prejudice stage, see stage_pride.py).
# Polished black lacquer only looks like lacquer when it has something bright to reflect, so this
# adds tall studio "strip" softboxes around the piano. They are almost pure highlight: very little
# diffuse light and none in the haze, so the stage stays dark. Re-runnable.
import bpy
from mathutils import Vector

sc = bpy.context.scene
coll = bpy.data.collections.get("Stage") or sc.collection
for o in [o for o in bpy.data.objects if o.name.startswith("Softbox_")]:
    ld = o.data
    bpy.data.objects.remove(o, do_unlink=True)
    if ld.users == 0:
        bpy.data.lights.remove(ld)

AIM = Vector((0.0, 0.2, 0.85))
BOXES = [  # name, position, (width, height), watts, colour
    ("Softbox_Treble", (3.4, -1.3, 1.5), (0.28, 2.6), 200, (1.0, 0.96, 0.90)),
    ("Softbox_Bass",   (-3.2, -2.4, 1.7), (0.28, 2.6), 180, (1.0, 0.95, 0.88)),
    ("Softbox_Tail",   (1.8, 3.6, 1.8), (0.35, 2.4), 200, (0.92, 0.95, 1.0)),
    ("Softbox_Top",    (-0.6, -0.6, 4.2), (2.2, 1.2), 200, (1.0, 0.97, 0.92)),
]
for name, loc, (w, h), watts, col in BOXES:
    ld = bpy.data.lights.new(name, 'AREA')
    ld.shape = 'RECTANGLE'
    ld.size, ld.size_y = w, h
    ld.energy = watts
    ld.color = col
    ld.diffuse_factor = 0.12
    ld.specular_factor = 1.0
    ld.volume_factor = 0.0
    ld.use_shadow = False
    o = bpy.data.objects.new(name, ld)
    o.location = loc
    o.rotation_euler = (AIM - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    coll.objects.link(o)
# the stage's round spotlights would mirror as white discs in the lacquer: keep their light, drop the glare
for o in bpy.data.objects:
    if o.type == 'LIGHT' and o.data.type == 'SPOT':
        o.data.specular_factor = 0.15
# glossy edges and thin smoke need a few more samples than the fast preset's 4
try:
    sc.eevee.taa_render_samples = 8
except Exception:
    pass
print("softboxes:", [b[0] for b in BOXES])
