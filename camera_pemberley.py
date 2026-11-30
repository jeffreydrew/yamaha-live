# Camera director for "Pemberley". There is no score (so no bars): the shots are planned from the
# transcribed notes themselves. Cuts land in the breaths between phrases, and every keyboard
# close-up orbits the stretch of keys that is actually being played during that shot.
# Same moves as camera_pride.py (key close-up orbits + behind-the-bench, always drifting), plus an
# occasional slow wide orbit that shows the whole piano, and now and then a look inside at the hammers.
# Also re-times the stage projection cross-fades to this piece. Re-runnable; run after song_pemberley.py.
import bpy, json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.path.dirname(bpy.data.filepath)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from piano_engine import all_fcurves, START_FRAME
data = json.load(open(os.path.join(HERE, "pemberley_notes.json")))
NOTES = sorted(data["notes"], key=lambda n: n[1])
sc = bpy.context.scene
FPS = sc.render.fps / sc.render.fps_base
END = sc.frame_end
F = lambda s: START_FRAME + s * FPS

SHOT_S = 8.5                                   # target shot length
KEY_Y, KEY_Z = -0.5, 0.74
key_x = lambda n: (n - 21) / 87.0 * 1.2 - 0.6  # A0 -0.60 .. middle C -0.06 .. C8 +0.60

# ---- cut points: near every SHOT_S, in the longest gap between onsets (a phrase breath)
onsets = sorted(set(round(n[1], 3) for n in NOTES))
cuts, t = [0.0], SHOT_S
last = onsets[-1]
while t < last - SHOT_S * 0.6:
    cand = [(b - a, b) for a, b in zip(onsets, onsets[1:]) if abs(b - t) <= 2.2]
    cut = max(cand)[1] if cand else t
    cuts.append(cut)
    t = cut + SHOT_S
cuts.append(data["duration"] + 1)

def arc(tx0, tx1, a0, a1, r0, r1, z0, z1, steps=9):
    cam, tgt = [], []
    for i in range(steps):
        u = i / (steps - 1)
        a = math.radians(a0 + (a1 - a0) * u)
        r = r0 + (r1 - r0) * u
        tx = tx0 + (tx1 - tx0) * u
        cam.append((tx + r * math.sin(a), KEY_Y - r * math.cos(a), z0 + (z1 - z0) * u))
        tgt.append((tx, KEY_Y + 0.02, KEY_Z))
    return cam, tgt

def bench(a0, a1, r0, r1, z0, z1, steps=9):
    cam, tgt = [], []
    for i in range(steps):
        u = i / (steps - 1)
        a = math.radians(a0 + (a1 - a0) * u)
        r = r0 + (r1 - r0) * u
        cam.append((r * math.sin(a), -0.5 - r * math.cos(a), z0 + (z1 - z0) * u))
        tgt.append((0.25 * math.sin(a), -0.35, 1.08))    # high enough to keep the rising smoke in frame
    return cam, tgt

def action(tx, steps=9):
    """inside the piano, from the tail side: looking down through the strings at the hammers."""
    cam = [(tx + 0.42 - 0.24 * i / (steps - 1), 0.26 + 0.04 * i / (steps - 1), 1.36 + 0.08 * i / (steps - 1))
           for i in range(steps)]
    return cam, [(tx, -0.14, 0.87)] * steps

def hero(a0, a1, r0, r1, z0, z1, steps=9):
    """slow wide orbit of the whole piano, so the tall smoke columns are in frame."""
    cam, tgt = [], []
    for i in range(steps):
        u = i / (steps - 1)
        a = math.radians(a0 + (a1 - a0) * u)
        r = r0 + (r1 - r0) * u
        cam.append((r * math.sin(a), 0.1 - r * math.cos(a), z0 + (z1 - z0) * u))
        tgt.append((0.0, 0.0, 1.15))
    return cam, tgt

HERO = [(38, 22, 3.5, 3.2, 1.45, 1.6), (-34, -18, 3.3, 3.6, 1.7, 1.5), (12, -10, 3.7, 3.4, 1.35, 1.5)]
BENCH = [(-24, -8, 1.75, 1.45, 1.55, 1.42), (12, -10, 1.55, 1.5, 1.45, 1.5), (-6, 8, 1.5, 1.75, 1.35, 1.75),
         (18, -14, 1.45, 1.85, 1.4, 1.95), (-26, -4, 1.6, 1.45, 1.5, 1.45)]
# key close-ups: (angle0, angle1, r0, r1, z0, z1, lens, fstop); the angle sign is set per shot
KEYS = [(58, 38, 1.1, 0.95, 1.0, 0.95, 42, 2.8), (30, 12, 0.8, 0.72, 1.0, 0.97, 45, 2.8),
        (48, 24, 0.85, 0.75, 1.0, 0.96, 45, 2.8), (8, -18, 0.5, 0.55, 1.45, 1.4, 30, 4.0),
        (32, 52, 0.85, 0.9, 0.98, 1.0, 50, 2.4), (44, 24, 0.85, 0.78, 1.0, 0.96, 45, 2.8)]

def focus_x(t0, t1):
    """velocity-weighted centre of the keys struck in [t0, t1), clamped to the keyboard."""
    seg = [(key_x(n[0]), n[3]) for n in NOTES if t0 <= n[1] < t1]
    if not seg:
        return None
    return max(-0.5, min(0.5, sum(x * w for x, w in seg) / sum(w for _, w in seg)))

SHOTS, nb, nk = [], 0, 0
for i, (t0, t1) in enumerate(zip(cuts, cuts[1:])):
    final = i == len(cuts) - 2
    if i % 3 == 0 or final:                              # bench, keys, keys, bench, ...
        if final:
            p = (-4, 10, 1.5, 2.6, 1.45, 1.9)            # farewell: slow pull-back
            SHOTS.append(("Bench_%02d" % i, t0, t1, bench(*p), 30, 4.0))
        elif nb % 2 == 1:                                # every other one: the whole piano
            SHOTS.append(("Wide_%02d" % i, t0, t1, hero(*HERO[(nb // 2) % len(HERO)]), 35, 5.6)); nb += 1
        else:
            SHOTS.append(("Bench_%02d" % i, t0, t1, bench(*BENCH[(nb // 2) % len(BENCH)]), 30, 4.0)); nb += 1
    elif i % 6 == 4:                                     # now and then: the hammers at work
        x = focus_x(t0, t1)
        SHOTS.append(("Hammers_%02d" % i, t0, t1, action(max(-0.15, min(0.4, (x or 0.1) * 1.036))), 50, 4.0))
    else:
        a0, a1, r0, r1, z0, z1, lens, fstop = KEYS[nk % len(KEYS)]; nk += 1
        mid = (t0 + t1) / 2
        x0 = focus_x(t0, mid); x1 = focus_x(mid, t1)
        x0 = x1 if x0 is None else x0
        x1 = x0 if x1 is None else x1
        if x0 is None:
            x0 = x1 = -0.06
        x1 = x0 + max(-0.16, min(0.16, x1 - x0))         # glide, never whip
        side = 1 if (x0 + x1) / 2 >= -0.06 else -1       # watch from the side the hands are on
        SHOTS.append(("Keys_%02d" % i, t0, t1, arc(x0, x1, side * a0, side * a1, r0, r1, z0, z1), lens, fstop))

# ---- build
for m in [m for m in sc.timeline_markers if m.name.startswith("Shot_")]:
    sc.timeline_markers.remove(m)
coll = bpy.data.collections.get("Cameras")
if coll:
    for o in list(coll.objects):
        data_ = o.data
        bpy.data.objects.remove(o, do_unlink=True)
        if data_ and data_.users == 0:
            bpy.data.cameras.remove(data_)
else:
    coll = bpy.data.collections.new("Cameras")
    sc.collection.children.link(coll)

def key_path(obj, pts, f0, f1):
    for i, p in enumerate(pts):
        obj.location = p
        obj.keyframe_insert("location", frame=f0 + (f1 - f0) * i / max(1, len(pts) - 1))

first_cam = None
for i, (name, t0, t1, (cam_pts, tgt_pts), lens, fstop) in enumerate(SHOTS):
    f0 = 1 if i == 0 else F(t0) - 2                      # cut lands just before the phrase starts
    f1 = END if i == len(SHOTS) - 1 else F(t1)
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
    for o in (cam, tgt):
        for fc in all_fcurves(o.animation_data.action):
            for kp in fc.keyframe_points:
                kp.interpolation = 'LINEAR'              # constant, never-stopping drift
    mk = sc.timeline_markers.new("Shot_%02d_%s" % (i + 1, name), frame=int(round(f0)))
    mk.camera = cam
    first_cam = first_cam or cam
    print("%-10s %6.1f-%6.1f s  frames %5d-%5d" % (name, t0, min(t1, data["duration"]), f0, f1))
sc.camera = first_cam

# ---- projections: highlands -> fields & Pemberley -> garden -> ... re-timed to this piece.
# Scene changes sit on camera cuts (phrase breaths) nearest to 1/4, 1/2 and 3/4 of the piece.
mat = next((m for m in bpy.data.materials if m.node_tree and m.node_tree.nodes.get("ProjBrightness")), None)
if mat:
    nt = mat.node_tree
    bright = nt.nodes["ProjBrightness"].outputs[0]
    em = next(n for n in nt.nodes if n.type == 'EMISSION')
    mixB = em.inputs["Color"].links[0].from_node
    mixA = mixB.inputs["A"].links[0].from_node
    socks = (mixA.inputs["Factor"], mixB.inputs["Factor"], bright)
    if nt.animation_data and nt.animation_data.action:
        for fc in list(all_fcurves(nt.animation_data.action)):
            from piano_engine import remove_fcurve
            remove_fcurve(nt.animation_data.action, fc)
    D = data["duration"]
    near = lambda frac: min(cuts[1:-1], key=lambda c: abs(c - frac * D))
    keys = [  # (seconds, mixA 0=highlands 1=fields, mixB 0=A 1=garden, brightness)
        (-1, 0, 0, 0.0), (0.0, 0, 0, 1.0), (near(0.25), 1, 0, 1.6), (near(0.5), 1, 1, 1.9),
        (near(0.72), 1, 0, 1.8), (near(0.9), 0, 0, 1.2), (D - 6, 0, 0, 0.4)]
    fade = FPS * 1.5
    prev = keys[0][1:]
    for s, *vals in keys:
        f = max(1, F(s))
        for sock, pv_, nv in zip(socks, prev, vals):
            sock.default_value = pv_
            sock.keyframe_insert("default_value", frame=f)
            sock.default_value = nv
            sock.keyframe_insert("default_value", frame=f + fade)
        prev = vals
    for fc in all_fcurves(nt.animation_data.action):
        for kp in fc.keyframe_points:
            kp.interpolation = 'SINE'
    print("projection changes at s:", [round(k[0], 1) for k in keys])
