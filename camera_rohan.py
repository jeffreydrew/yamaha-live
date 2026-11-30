# Camera director for the Rohan performance: one moving camera per shot, cuts on phrase
# boundaries (timeline markers bound to cameras). Reads bar timing from rohan_timing.json,
# written by song_rohan.py. Re-runnable.
import bpy, json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.path.dirname(bpy.data.filepath)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from piano_engine import all_fcurves
timing = json.load(open(os.path.join(HERE, "rohan_timing.json")))
BAR = {int(k): v for k, v in timing.items() if k.isdigit()}
END = timing["frame_end"]
sc = bpy.context.scene

def bar_frame(b):
    return BAR.get(b, END)

C = (0.0, 0.5, 0.9)   # piano centre
def orbit(deg, rad, z, c=C):
    a = math.radians(deg)
    return (c[0] + rad * math.sin(a), c[1] - rad * math.cos(a), z)

KEY_Y, KEY_Z = -0.5, 0.74

def arc(tx0, tx1, a0, a1, r0, r1, z0, z1, steps=9, cy=KEY_Y):
    """camera orbits a point on the keyboard (angle 0 = player's side, + = treble side),
    while the look-at point glides along the keys. Constant speed, never stops."""
    cam, tgt = [], []
    for i in range(steps):
        t = i / (steps - 1)
        a = math.radians(a0 + (a1 - a0) * t)
        r = r0 + (r1 - r0) * t
        tx = tx0 + (tx1 - tx0) * t
        cam.append((tx + r * math.sin(a), cy - r * math.cos(a), z0 + (z1 - z0) * t))
        tgt.append((tx, KEY_Y + 0.02, KEY_Z))
    return cam, tgt

def bench(a0, a1, r0, r1, z0, z1, steps=9):
    """from behind the bench looking over it at the keyboard / music desk."""
    cam, tgt = [], []
    for i in range(steps):
        t = i / (steps - 1)
        a = math.radians(a0 + (a1 - a0) * t)
        r = r0 + (r1 - r0) * t
        cam.append((r * math.sin(a), -0.5 - r * math.cos(a), z0 + (z1 - z0) * t))
        tgt.append((0.25 * math.sin(a), -0.35, 0.92))
    return cam, tgt

def shot(name, b0, b1, path, lens, fstop):
    return (name, b0, b1, path[0], path[1], lens, fstop)

# keyboard x: A0 -0.60 .. C2 -0.39 .. middle C -0.06 .. C5 0.08 .. C8 +0.60
SHOTS = [
    shot("Bench_Open",       1,  2, bench(-24, -8, 1.75, 1.45, 1.55, 1.42), 32, 4.0),
    shot("Keys_Treble_Arc",  3,  4, arc(0.15, 0.0, 62, 44, 1.25, 1.1, 1.0, 0.95), 40, 2.8),
    shot("Keys_Bass_Arc",    5,  6, arc(-0.30, -0.15, -55, -35, 0.85, 0.75, 1.0, 0.96), 45, 2.8),
    shot("Keys_High_Arc",    7,  8, arc(-0.05, 0.05, -12, 16, 0.55, 0.5, 1.42, 1.38), 32, 4.0),
    shot("Keys_Low_Arc",     9, 10, arc(0.05, -0.1, 28, 8, 0.75, 0.7, 0.9, 0.92), 45, 2.8),
    shot("Bench_Drift",     11, 12, bench(12, -10, 1.55, 1.5, 1.45, 1.5), 35, 4.0),
    shot("Keys_Treble_Low", 13, 14, arc(0.1, 0.2, 58, 40, 1.0, 0.9, 0.92, 0.9), 45, 2.8),
    shot("Bench_Rise",      15, 16, bench(-6, 6, 1.5, 1.7, 1.35, 1.7), 32, 4.0),
    shot("Keys_Bass_King",  17, 18, arc(-0.40, -0.25, -62, -38, 1.0, 0.85, 0.98, 0.95), 40, 2.8),
    shot("Keys_Mid_Arc",    19, 20, arc(-0.15, 0.0, 34, 14, 0.8, 0.72, 1.0, 0.97), 45, 2.8),
    shot("Bench_Sweep",     21, 22, bench(-26, -4, 1.6, 1.45, 1.5, 1.45), 32, 4.0),
    shot("Keys_Treble_Arc2", 23, 24, arc(0.15, 0.05, 48, 26, 0.85, 0.78, 1.0, 0.96), 45, 2.8),
    shot("Keys_Over",       25, 26, arc(0.0, -0.15, 8, -18, 0.5, 0.55, 1.45, 1.4), 30, 4.0),
    shot("Keys_Low_Bass",   27, 28, arc(-0.25, -0.05, -32, -12, 0.75, 0.7, 0.88, 0.9), 40, 2.8),
    shot("Keys_Treble_Climb", 29, 30, arc(0.2, 0.05, 60, 32, 1.15, 0.95, 0.95, 1.1), 38, 2.8),
    shot("Bench_Climax",    31, 32, bench(18, -14, 1.45, 1.8, 1.4, 1.95), 28, 4.0),
    shot("Keys_Bass_Arc2",  33, 34, arc(-0.2, -0.05, -40, -20, 0.8, 0.72, 1.0, 0.96), 45, 2.8),
    shot("Keys_Tender",     35, 36, arc(0.25, 0.1, 30, 52, 0.85, 0.9, 0.98, 1.0), 50, 2.4),
    shot("Bench_Farewell",  37, 99, bench(-4, 10, 1.5, 2.6, 1.45, 1.9), 32, 4.0),
]
_UNUSED_OLD_SHOTS = [
    ("Wide_Push",      1,  4, [(6.2, -6.8, 3.3), (4.3, -4.8, 2.3)], [(0, 0.4, 0.9), (0, 0.2, 0.85)], 35, 5.6),
    ("Keys_Treble",    5,  8, [(1.35, -0.95, 0.98), (1.05, -1.05, 0.93)], [(-0.3, -0.5, 0.74), (-0.6, -0.5, 0.74)], 40, 2.8),
    ("Overhead",       9, 12, [(0.35, -0.85, 1.6), (-0.35, -0.8, 1.5)], [(0.25, -0.45, 0.74), (-0.3, -0.42, 0.74)], 32, 4.0),
    ("Lid_Reveal",    13, 16, [(2.9, 0.9, 1.2), (2.3, 1.9, 2.5)], [(0, 0.6, 1.1), (0, 3.4, 2.1)], 30, 4.0),
    ("Low_Fog_Wide",  17, 20, [(-3.6, -4.1, 0.35), (-2.5, -3.1, 0.5)], [(0, 0.5, 0.9), (0, 0.5, 1.15)], 26, 5.6),
    ("Keys_Bass",     21, 22, [(-1.15, -1.0, 1.05), (-0.9, -1.12, 1.0)], [(-0.35, -0.5, 0.74), (-0.1, -0.5, 0.74)], 50, 2.8),
    ("Over_Shoulder", 23, 24, [(0.2, -1.8, 1.5), (-0.15, -1.6, 1.42)], [(0, 0.5, 1.2), (0, 0.9, 1.4)], 30, 4.0),
    ("High_Side",     25, 26, [(3.6, -0.2, 3.4), (3.0, 1.4, 3.1)], [(0, 0.2, 0.8), (0, 0.5, 0.8)], 35, 5.6),
    ("Keys_Mid",      27, 27, [(0.65, -1.08, 1.02), (0.42, -1.12, 0.98)], [(0.0, -0.5, 0.74), (-0.15, -0.5, 0.74)], 55, 2.8),
    ("Low_Hero",      28, 28, [(1.5, -2.3, 0.28), (1.2, -2.0, 0.45)], [(0, -0.2, 1.2), (0, 0.0, 1.5)], 22, 5.6),
    ("Orbit",         29, 30, [orbit(-55, 4.0, 1.9), orbit(-30, 3.8, 1.8), orbit(-5, 3.7, 1.7)], [(0, 0.4, 0.9), (0, 0.5, 0.9)], 32, 5.6),
    ("Crane_Climax",  31, 33, [(4.4, -4.9, 0.55), (5.6, -6.6, 4.6)], [(0, 0.2, 0.95), (0, 1.6, 1.5)], 26, 5.6),
    ("Keys_Tender",   34, 36, [(0.98, -1.06, 1.0), (0.82, -1.0, 0.95)], [(0.35, -0.5, 0.74), (0.15, -0.5, 0.74)], 50, 2.4),
    ("Final_Pullback", 37, 99, [(2.4, -2.7, 1.45), (7.8, -8.8, 4.2)], [(0, 0.0, 0.85), (0, 1.6, 1.6)], 35, 5.6),
]

# clean previous shots
for m in [m for m in sc.timeline_markers if m.name.startswith("Shot_")]:
    sc.timeline_markers.remove(m)
coll = bpy.data.collections.get("Cameras")
if coll:
    for o in list(coll.objects):
        bpy.data.objects.remove(o, do_unlink=True)
else:
    coll = bpy.data.collections.new("Cameras")
    sc.collection.children.link(coll)

def key_path(obj, pts, f0, f1):
    for i, p in enumerate(pts):
        f = f0 + (f1 - f0) * i / max(1, len(pts) - 1)
        obj.location = p
        obj.keyframe_insert("location", frame=f)

first_cam = None
for i, (name, b0, b1, cam_pts, tgt_pts, lens, fstop) in enumerate(SHOTS):
    f0 = 1 if i == 0 else bar_frame(b0) - 2          # cut lands just before the downbeat
    f1 = END if b1 >= 99 else bar_frame(b1 + 1)
    tgt = bpy.data.objects.new("ShotTarget_" + name, None)
    tgt.empty_display_size = 0.1
    coll.objects.link(tgt)
    key_path(tgt, tgt_pts, f0, f1)
    cd = bpy.data.cameras.new("Shot_" + name)
    cd.lens = lens
    cd.dof.use_dof = True
    cd.dof.focus_object = tgt
    cd.dof.aperture_fstop = fstop
    cd.clip_start = 0.02
    cam = bpy.data.objects.new("Shot_%02d_%s" % (i + 1, name), cd)
    coll.objects.link(cam)
    key_path(cam, cam_pts, f0, f1)
    con = cam.constraints.new('TRACK_TO')
    con.target = tgt
    con.track_axis = 'TRACK_NEGATIVE_Z'
    con.up_axis = 'UP_Y'
    # linear waypoints along an arc -> smooth continuous orbit
    for o in (cam, tgt):
        for fc in all_fcurves(o.animation_data.action):
            for kp in fc.keyframe_points:
                kp.interpolation = 'LINEAR'          # constant, never-stopping drift
    mk = sc.timeline_markers.new("Shot_%02d_%s" % (i + 1, name), frame=int(round(f0)))
    mk.camera = cam
    first_cam = first_cam or cam
    print("%-16s bars %2d-%-2d frames %5d-%5d" % (name, b0, min(b1, 38), f0, f1))
sc.camera = first_cam
