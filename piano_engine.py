# Shared engine for the Grand_Piano rig (built by build_grand_piano.py).
#   perform(notes, pedal, name) -> key/hammer/damper/pedal animation (true re-strikes on repeated notes,
#   key speed from loudness and pace),
#   glowing smoke wisps that rise from every struck key, a synthesized audio track in the VSE,
#   and a .mid export.   notes = [(midi, on_s, off_s, velocity)], pedal = [(down_s, up_s)]
import bpy, os, math, struct

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.path.dirname(bpy.data.filepath)
START_FRAME = 10

# Rohan banner palette (green field, gold trim, cream horse, crimson sun)
PAL_GREEN = (0.03, 0.42, 0.14)
PAL_GOLD = (1.00, 0.62, 0.16)
PAL_CREAM = (1.00, 0.90, 0.70)
PAL_CRIMSON = (0.85, 0.05, 0.03)

# ------------------------------------------------------------------ MIDI io
def _vlq(v):
    out = [v & 0x7F]
    v >>= 7
    while v:
        out.append((v & 0x7F) | 0x80)
        v >>= 7
    return bytes(reversed(out))

def write_midi(path, notes, pedal, qpm=120, tpq=480):
    """times are seconds; written at a fixed 120 qpm so rubato is preserved exactly."""
    tps = tpq * qpm / 60.0
    ev = []
    for n, on, off, vel in notes:
        ev.append((round(on * tps), 1, bytes([0x90, n, max(1, min(127, int(vel)))])))
        ev.append((round(off * tps), 0, bytes([0x80, n, 0])))
    for on, off in pedal:
        ev.append((round(on * tps), 1, bytes([0xB0, 64, 127])))
        ev.append((round(off * tps), 0, bytes([0xB0, 64, 0])))
    ev.sort(key=lambda e: (e[0], e[1]))
    trk = bytearray(b'\x00\xFF\x51\x03' + int(60e6 / qpm).to_bytes(3, 'big'))
    last = 0
    for t, _, data in ev:
        trk += _vlq(max(0, t - last)) + data
        last = max(last, t)
    trk += b'\x00\xFF\x2F\x00'
    with open(path, 'wb') as f:
        f.write(b'MThd' + struct.pack('>IHHH', 6, 0, 1, tpq))
        f.write(b'MTrk' + struct.pack('>I', len(trk)) + trk)

# ------------------------------------------------------------------ fcurve helpers
def all_fcurves(action):
    try:
        return list(action.fcurves)
    except Exception:
        out = []
        for layer in action.layers:
            for strip in layer.strips:
                for cb in strip.channelbags:
                    out.extend(cb.fcurves)
        return out

def remove_fcurve(action, fc):
    try:
        action.fcurves.remove(fc)
        return
    except Exception:
        pass
    for layer in action.layers:
        for strip in layer.strips:
            for cb in strip.channelbags:
                if fc in list(cb.fcurves):
                    cb.fcurves.remove(fc)
                    return

def write_curve(idb, path, frames, values, index=-1):
    """Bulk-write a LINEAR fcurve for idb.<path>."""
    if idb.animation_data and idb.animation_data.action:
        for fc in all_fcurves(idb.animation_data.action):
            if fc.data_path == path and (index < 0 or fc.array_index == index):
                remove_fcurve(idb.animation_data.action, fc)
    if not len(frames):
        return
    kw = {} if index < 0 else {"index": index}
    idb.keyframe_insert(path, frame=frames[0], **kw)
    fc = next(f for f in all_fcurves(idb.animation_data.action)
              if f.data_path == path and (index < 0 or f.array_index == index))
    fc.keyframe_points.clear()
    fc.keyframe_points.add(len(frames))
    co = [0.0] * (2 * len(frames))
    co[0::2] = [float(f) for f in frames]
    co[1::2] = [float(v) for v in values]
    fc.keyframe_points.foreach_set("co", co)
    lin = bpy.types.Keyframe.bl_rna.properties["interpolation"].enum_items["LINEAR"].value
    fc.keyframe_points.foreach_set("interpolation", [lin] * len(frames))
    fc.update()

# ------------------------------------------------------------------ keys + hammers
HAMMER_CHECK = 0.5       # after the blow the hammer falls back and is caught half-way while the key is down

def strike_speed(notes):
    """0..1 for every note: how briskly its key goes down. Loud notes and notes inside quick
    passages are struck fast; soft notes in slow passages are pressed gently."""
    import numpy as np
    if not len(notes):
        return []
    v = np.array([n[3] for n in notes], dtype=float)
    lo, hi = np.percentile(v, 8), np.percentile(v, 92)
    absv = np.clip((v - 25.0) / 90.0, 0, 1)
    rel = np.clip((v - lo) / (hi - lo), 0, 1) if hi - lo >= 10 else absv     # relative to this piece
    vn = 0.6 * rel + 0.4 * absv
    on = np.array([n[1] for n in notes], dtype=float)
    groups = []                                # onsets within 35 ms are one chord
    for t in np.sort(on):
        if not groups or t - groups[-1] > 0.035:
            groups.append(t)
    groups = np.array(groups)
    gi = np.clip(np.searchsorted(groups, on + 1e-9) - 1, 0, len(groups) - 1)
    prev = np.where(gi > 0, groups[gi] - groups[np.maximum(gi - 1, 0)], 9.0)
    nxt = np.where(gi < len(groups) - 1, groups[np.minimum(gi + 1, len(groups) - 1)] - groups[gi], 9.0)
    x = np.clip((np.minimum(prev, nxt) - 0.10) / 0.45, 0, 1)
    quick = 1.0 - x * x * (3 - 2 * x)          # 1 in runs (notes 0.1 s apart), 0 when 0.55 s apart or more
    return [float(s) for s in np.clip(0.65 * vn + 0.35 * quick, 0, 1)]

def strike_times(speed):
    """(attack_s, release_s): key travel time down and back up for a strike speed 0..1."""
    return 0.150 - 0.115 * speed ** 0.8, 0.07 + 0.11 * (1.0 - speed)      # 150..35 ms, 180..70 ms

def _plan(strikes, fps):
    """strikes: [(on_f, off_f, vel[, speed])] for ONE key -> one dict per strike with the timing
    shared by the key and its hammer. Every onset is a separate strike: if a note repeats before
    the key is back up, the key lifts part-way (a grand's repetition action) and goes down again."""
    s = sorted((x[0], x[1], x[2], x[3] if len(x) > 3 else min(1.0, max(0.0, (x[2] - 25.0) / 90.0)))
               for x in strikes)
    ded = []                                   # same onset from two hands -> one strike
    for on, off, v, sp in s:
        if ded and on - ded[-1][0] < 0.5:
            ded[-1] = (ded[-1][0], max(ded[-1][1], off), max(ded[-1][2], v), max(ded[-1][3], sp))
        else:
            ded.append((on, off, v, sp))
    plan, last = [], None
    for i, (on, off, v, sp) in enumerate(ded):
        a_s, r_s = strike_times(sp)
        attack, release = a_s * fps, r_s * fps
        nxt = ded[i + 1][0] if i + 1 < len(ded) else 1e12
        gap = nxt - on
        p = dict(on=on, vel=v, speed=sp, attack=attack, release=release,
                 rest=last is None or on - attack > last + 0.05)
        hold_end = max(on + 0.3, off - release * 0.5)
        if hold_end + release + attack < nxt:          # key fully returns before the next strike
            p.update(full=True, hold_end=hold_end)
            last = hold_end + release
        else:                                          # repeated note: partial lift + re-strike
            up = nxt - max(0.35, min(attack, gap * 0.3))
            hold_end = min(hold_end, on + max(0.3, gap * 0.4), up - 0.3)
            hold_end = max(hold_end, on + 0.1)
            depth = max(0.0, 1.0 - (up - hold_end) / max(release, 0.01))
            p.update(full=False, hold_end=hold_end, up=up, depth=depth)
            last = up
        plan.append(p)
    return plan

def _keyer():
    fr, val = [], []
    def k(f, v):
        if fr and f <= fr[-1] + 0.05:
            f = fr[-1] + 0.05
        fr.append(f); val.append(v)
    return fr, val, k

def key_motion(strikes, press, fps):
    """Key angle keyframes for ONE key. The key accelerates down under the finger and reaches the
    key bed on the onset; it comes up quickly at first and then settles."""
    fr, val, k = _keyer()
    for p in _plan(strikes, fps):
        on = p["on"]
        if p["rest"]:
            k(on - p["attack"], 0.0)
            k(on - 0.45 * p["attack"], 0.30 * press)
        k(on, press)
        k(p["hold_end"], press)
        if p["full"]:
            k(p["hold_end"] + 0.4 * p["release"], 0.30 * press)
            k(p["hold_end"] + p["release"], 0.0)
        else:
            k(p["up"], press * 0.55 * p["depth"])
    return fr, val

def hammer_motion(strikes, angle, fps):
    """Hammer angle keyframes for ONE key: thrown at the string as the key goes down (it reaches
    the string on the onset), falls back at once, is caught half-way while the key is held and
    returns to rest with the key. The moment at the string is stretched to about one frame so the
    blow can be seen at 24 fps."""
    fr, val, k = _keyer()
    for p in _plan(strikes, fps):
        on, lim = p["on"], p["hold_end"]
        if p["rest"]:
            k(on - p["attack"], 0.0)
            k(on - 0.45 * p["attack"], 0.25 * angle)
        k(on, angle)
        t1 = min(on + 0.9, on + 0.45 * (lim - on))
        k(t1, 0.94 * angle)
        k(min(t1 + 1.2 + 1.3 * (1.0 - p["speed"]), lim - 0.06), HAMMER_CHECK * angle)
        k(lim, HAMMER_CHECK * angle)
        if p["full"]:
            k(lim + p["release"], 0.0)
        else:
            k(p["up"], HAMMER_CHECK * 0.55 * p["depth"] * angle)
    return fr, val

def animate_keys(notes, pedal, fps, t0):
    """Keys, hammers and sustain pedal. Returns per_key = {midi: [(on_f, off_f, vel, speed)]}."""
    arm = bpy.data.objects["Piano_Rig"]
    key_angle, ped_angle = arm["key_press_angle"], arm["pedal_press_angle"]
    if arm.animation_data and arm.animation_data.action:
        act = arm.animation_data.action
        for fc in all_fcurves(act):
            if any(t in fc.data_path for t in ('Key_', 'Pedal_', 'Hammer_', 'Damper_')):
                remove_fcurve(act, fc)
    bones = {pb.get("midi_note"): pb for pb in arm.pose.bones if pb.name.startswith("Key_")}
    hammers = {pb.get("midi_note"): pb for pb in arm.pose.bones if pb.name.startswith("Hammer_")}
    F = lambda s: START_FRAME + (s - t0) * fps
    per_key, skipped = {}, 0
    for (n, on, off, vel), sp in zip(notes, strike_speed(notes)):
        if n in bones:
            per_key.setdefault(n, []).append((F(on), F(off), vel, sp))
        else:
            skipped += 1
    for pb in list(bones.values()) + list(hammers.values()):
        pb.rotation_euler = (0, 0, 0)
    key_curves = {}
    for n, st in per_key.items():
        fr, val = key_motion(st, key_angle, fps)
        key_curves[n] = (fr, val)
        write_curve(arm, 'pose.bones["%s"].rotation_euler' % bones[n].name, fr, val, index=0)
        if n in hammers:                       # rigs built before the hammers existed have none
            fr, val = hammer_motion(st, hammers[n]["strike_angle"], fps)
            write_curve(arm, 'pose.bones["%s"].rotation_euler' % hammers[n].name, fr, val, index=0)
    if pedal:
        pb = arm.pose.bones["Pedal_Sustain"]
        pb.rotation_euler = (0, 0, 0)
        fr, val = [], []
        for a, b in sorted(pedal):
            a, b = F(a), F(b)
            if fr and a - 1.5 <= fr[-1]:              # quick pedal change: only half way up
                val[-1] = ped_angle * 0.25
            else:
                fr.append(a - 2.0); val.append(0.0)
            fr += [a, max(a + 0.2, b - 1.5), b]
            val += [ped_angle, ped_angle, ped_angle * 0.0]
        # strip non-increasing frames
        cf, cv = [], []
        for f, v in zip(fr, val):
            if not cf or f > cf[-1] + 0.05:
                cf.append(f); cv.append(v)
        write_curve(arm, 'pose.bones["Pedal_Sustain"].rotation_euler', cf, cv, index=0)
    else:
        cf, cv = [], []
    animate_dampers(arm, key_curves, key_angle, cf, cv, ped_angle)
    return per_key, skipped

def animate_dampers(arm, key_curves, key_angle, ped_f, ped_v, ped_angle):
    """A damper leaves its string once its key is about half-way down and drops back as the key
    comes up; the sustain pedal lifts every damper. Each damper follows whichever is higher."""
    dampers = {pb.get("midi_note"): pb for pb in arm.pose.bones if pb.name.startswith("Damper_")}
    if not dampers:                            # rigs built before the dampers existed
        return
    pedal_only, played = damper_motion(key_curves, key_angle, ped_f, ped_v, ped_angle)
    for n, pb in dampers.items():
        pb.location = (0, 0, 0)
        f, v = played.get(n, pedal_only)
        if len(f) > 2:
            write_curve(arm, 'pose.bones["%s"].location' % pb.name, f, v * pb["lift"], index=1)

def damper_motion(key_curves, key_angle, ped_f, ped_v, ped_angle):
    """-> (curve for a damper whose key is never played, {midi: curve}); a curve is (frames, lift 0..1)."""
    import numpy as np
    last = max([f[-1] for f, _ in key_curves.values()] + ([ped_f[-1]] if len(ped_f) else []) + [1.0])
    T = np.arange(0.0, last + 4.0, 0.5)
    # the pedal takes up its slack first, then raises the dampers
    ped = np.clip((np.interp(T, ped_f, np.array(ped_v) / ped_angle) - 0.25) / 0.6, 0, 1) if len(ped_f) else np.zeros_like(T)
    def thin(v):
        keep = np.ones(len(T), bool)
        keep[1:-1] = (np.abs(v[1:-1] - v[:-2]) > 1e-6) | (np.abs(v[1:-1] - v[2:]) > 1e-6)
        return T[keep], v[keep]
    played = {}
    for n, (fr, val) in key_curves.items():
        key = np.clip((np.interp(T, fr, np.array(val) / key_angle) - 0.4) / 0.5, 0, 1)
        played[n] = thin(np.maximum(key, ped))
    return thin(ped), played

# ------------------------------------------------------------------ light-smoke wisps
WISP_H = 0.62

def _wisp_material():
    mat = bpy.data.materials.get("Wisp_Smoke")
    if mat:
        return mat
    mat = bpy.data.materials.new("Wisp_Smoke")
    mat.use_nodes = True
    for a, v in (("surface_render_method", 'BLENDED'), ("blend_method", 'BLEND'),
                 ("use_backface_culling", False)):
        try:
            setattr(mat, a, v)
        except Exception:
            pass
    nt = mat.node_tree
    nt.nodes.clear()
    N = nt.nodes.new
    L = nt.links.new
    tc = N("ShaderNodeTexCoord")
    sep = N("ShaderNodeSeparateXYZ"); L(tc.outputs["Object"], sep.inputs[0])
    oi = N("ShaderNodeObjectInfo")
    ag = N("ShaderNodeAttribute"); ag.attribute_type = 'OBJECT'; ag.attribute_name = "glow"
    ar = N("ShaderNodeAttribute"); ar.attribute_type = 'OBJECT'; ar.attribute_name = "rise"
    tm = N("ShaderNodeValue"); tm.label = "time"
    d = tm.outputs[0].driver_add("default_value")
    d.driver.expression = "frame/24"

    def math(op, a, b=None, clamp=False):
        m = N("ShaderNodeMath"); m.operation = op; m.use_clamp = clamp
        for i, x in enumerate((a, b)):
            if x is None:
                continue
            if isinstance(x, (int, float)):
                m.inputs[i].default_value = x
            else:
                L(x, m.inputs[i])
        return m.outputs[0]

    def maprange(v, a, b, c, dd, smooth=True):
        m = N("ShaderNodeMapRange"); m.interpolation_type = 'SMOOTHSTEP' if smooth else 'LINEAR'
        m.clamp = True
        for i, x in zip((0, 1, 2, 3, 4), (v, a, b, c, dd)):
            if isinstance(x, (int, float)):
                m.inputs[i].default_value = x
            else:
                L(x, m.inputs[i])
        return m.outputs[0]

    zn = math('DIVIDE', sep.outputs[2], WISP_H)
    # upward flowing coordinates
    flow = math('MULTIPLY', tm.outputs[0], 0.22)
    zf = math('SUBTRACT', sep.outputs[2], flow)
    rnd10 = math('MULTIPLY', oi.outputs["Random"], 37.0)
    # sway: low-frequency noise bends the plume, more with height
    cmb_s = N("ShaderNodeCombineXYZ")
    L(rnd10, cmb_s.inputs[0]); L(zf, cmb_s.inputs[2])
    ns = N("ShaderNodeTexNoise"); ns.inputs["Scale"].default_value = 2.2
    ns.inputs["Detail"].default_value = 1.0
    L(cmb_s.outputs[0], ns.inputs["Vector"])
    sc = N("ShaderNodeSeparateColor"); L(ns.outputs["Color"], sc.inputs[0])
    amp = math('MULTIPLY', zn, 0.34)
    dx = math('MULTIPLY', math('SUBTRACT', sc.outputs[0], 0.5), amp)
    dy = math('MULTIPLY', math('SUBTRACT', sc.outputs[1], 0.5), amp)
    xs = math('SUBTRACT', sep.outputs[0], dx)
    ys = math('SUBTRACT', sep.outputs[1], dy)
    r = math('SQRT', math('ADD', math('MULTIPLY', xs, xs), math('MULTIPLY', ys, ys)))
    width = math('ADD', math('MULTIPLY', zn, 0.075), 0.008)
    hmask = maprange(r, 0.0, width, 1.0, 0.0)
    # turbulent smoke texture
    cmb = N("ShaderNodeCombineXYZ")
    L(math('ADD', xs, rnd10), cmb.inputs[0]); L(ys, cmb.inputs[1]); L(zf, cmb.inputs[2])
    nz = N("ShaderNodeTexNoise"); nz.noise_dimensions = '4D'
    nz.inputs["Scale"].default_value = 7.0; nz.inputs["Detail"].default_value = 6.0
    nz.inputs["Roughness"].default_value = 0.62; nz.inputs["Distortion"].default_value = 0.9
    L(cmb.outputs[0], nz.inputs["Vector"]); L(math('MULTIPLY', tm.outputs[0], 0.35), nz.inputs["W"])
    smoke = maprange(nz.outputs["Fac"], 0.42, 0.72, 0.0, 1.0)
    # vertical extent: grows with 'rise', soft top, soft base
    top = maprange(zn, ar.outputs["Fac"], math('SUBTRACT', ar.outputs["Fac"], 0.35), 0.0, 1.0)
    base = maprange(zn, 0.0, 0.05, 0.0, 1.0)
    fade = math('SUBTRACT', 1.0, math('MULTIPLY', zn, 0.55))
    dens = math('MULTIPLY', math('MULTIPLY', smoke, hmask), math('MULTIPLY', top, base))
    dens = math('MULTIPLY', math('MULTIPLY', dens, fade), ag.outputs["Fac"])
    alpha = math('MULTIPLY', dens, 1.4, clamp=True)
    # colour: per-key colour (object colour), white-hot core
    core = math('POWER', dens, 2.0)
    mixc = N("ShaderNodeMix"); mixc.data_type = 'RGBA'
    L(core, mixc.inputs["Factor"]); L(oi.outputs["Color"], mixc.inputs["A"])
    mixc.inputs["B"].default_value = (*PAL_CREAM, 1)
    em = N("ShaderNodeEmission"); L(mixc.outputs["Result"], em.inputs["Color"])
    L(math('MULTIPLY', dens, 7.0), em.inputs["Strength"])
    tr = N("ShaderNodeBsdfTransparent")
    mix = N("ShaderNodeMixShader")
    L(alpha, mix.inputs[0]); L(tr.outputs[0], mix.inputs[1]); L(em.outputs[0], mix.inputs[2])
    # crimson / gold embers riding in the smoke
    ne = N("ShaderNodeTexNoise"); ne.noise_dimensions = '4D'
    ne.inputs["Scale"].default_value = 140.0; ne.inputs["Detail"].default_value = 0.0
    L(cmb.outputs[0], ne.inputs["Vector"]); L(math('MULTIPLY', tm.outputs[0], 0.8), ne.inputs["W"])
    spark = maprange(ne.outputs["Fac"], 0.77, 0.80, 0.0, 1.0)
    wide = maprange(r, 0.0, math('MULTIPLY', width, 2.0), 1.0, 0.0)
    spark = math('MULTIPLY', math('MULTIPLY', spark, wide), math('MULTIPLY', top, ag.outputs["Fac"]))
    ecol = N("ShaderNodeMix"); ecol.data_type = 'RGBA'
    L(zn, ecol.inputs["Factor"])
    ecol.inputs["A"].default_value = (*PAL_GOLD, 1); ecol.inputs["B"].default_value = (*PAL_CRIMSON, 1)
    em2 = N("ShaderNodeEmission"); L(ecol.outputs["Result"], em2.inputs["Color"])
    L(math('MULTIPLY', spark, 18.0), em2.inputs["Strength"])
    add = N("ShaderNodeAddShader"); L(mix.outputs[0], add.inputs[0]); L(em2.outputs[0], add.inputs[1])
    out = N("ShaderNodeOutputMaterial"); L(add.outputs[0], out.inputs["Surface"])
    return mat

def key_colour(n):
    """low keys deep green -> gold -> cream in the treble (Rohan banner palette)."""
    x = (n - 21) / 87.0
    stops = [(0.0, PAL_GREEN), (0.45, (0.35, 0.75, 0.15)), (0.7, PAL_GOLD), (1.0, PAL_CREAM)]
    for (a, ca), (b, cb) in zip(stops, stops[1:]):
        if x <= b:
            t = (x - a) / (b - a)
            return tuple(ca[i] + (cb[i] - ca[i]) * t for i in range(3))
    return PAL_CREAM

def ensure_wisps():
    coll = bpy.data.collections.get("Piano_Wisps")
    if coll and len(coll.objects) >= 176:
        return {o["midi_note"]: o for o in coll.objects if o.type == 'MESH'}
    if coll:
        for o in list(coll.objects):
            bpy.data.objects.remove(o, do_unlink=True)
    else:
        coll = bpy.data.collections.new("Piano_Wisps")
        bpy.context.scene.collection.children.link(coll)
    mat = _wisp_material()
    w = 0.34
    me = bpy.data.meshes.get("Wisp_Cross") or bpy.data.meshes.new("Wisp_Cross")
    me.clear_geometry()
    H, S = WISP_H, 12
    verts, faces = [], []
    for axis in (0, 1):
        b0 = len(verts)
        for j in range(S + 1):
            z = H * j / S
            for s in (-1, 1):
                verts.append((s * w / 2, 0, z) if axis == 0 else (0, s * w / 2, z))
        for j in range(S):
            a = b0 + 2 * j
            faces.append((a, a + 1, a + 3, a + 2))
    me.from_pydata(verts, [], faces)
    me.materials.clear()
    me.materials.append(mat)
    arm = bpy.data.objects["Piano_Rig"]
    out = {}
    for pb in arm.pose.bones:
        if not pb.name.startswith("Key_"):
            continue
        n = pb["midi_note"]
        black = (n % 12) in (1, 3, 6, 8, 10)
        x = pb.bone.head_local.x
        y = -0.47 if black else -0.56
        z = 0.75 if black else 0.736
        o = bpy.data.objects.new("Wisp_%03d" % n, me)
        o.location = (x, y, z)
        o["midi_note"] = n
        o["glow"] = 0.0
        o["rise"] = 0.0
        o.color = (*key_colour(n), 1.0)
        o.visible_shadow = False
        coll.objects.link(o)
        ld = bpy.data.lights.new("WispLight_%03d" % n, 'POINT')
        ld.color = key_colour(n)
        ld.shadow_soft_size = 0.04
        ld.use_shadow = False
        ld.specular_factor = 0.05
        ld.energy = 0.0
        lo = bpy.data.objects.new("WispLight_%03d" % n, ld)
        lo.location = (x, y - 0.02, z + 0.12)
        coll.objects.link(lo)
        fc = ld.driver_add("energy")
        var = fc.driver.variables.new()
        var.name = "g"; var.type = 'SINGLE_PROP'
        var.targets[0].id_type = 'OBJECT'; var.targets[0].id = o
        var.targets[0].data_path = '["glow"]'
        fc.driver.expression = "g*6.0"
        out[n] = o
    return out

def animate_wisps(per_key, total_frames):
    import numpy as np
    wisps = ensure_wisps()
    T = np.arange(0, int(total_frames) + 2, dtype=np.float64)
    for n, o in wisps.items():
        st = sorted(per_key.get(n, []))
        if not st:
            write_curve(o, '["glow"]', [], [])
            write_curve(o, '["rise"]', [], [])
            o["glow"] = 0.0; o["rise"] = 0.0
            continue
        glow = np.zeros_like(T)
        rise = np.zeros_like(T)
        for i, (on, off, v) in enumerate(st):
            peak = 0.25 + 0.75 * (v / 127.0) ** 1.5
            dt = T - on
            held = np.minimum(dt, off - on)
            env = np.where(dt < 0, 0.0,
                  np.minimum(dt / 1.5, 1.0) * np.exp(-np.maximum(held, 0) / 60.0)
                  * np.exp(-np.maximum(dt - (off - on), 0) / 22.0))
            glow = np.maximum(glow, peak * env)
            nxt = st[i + 1][0] if i + 1 < len(st) else 1e12
            seg = (T >= on) & (T < nxt)
            start = max(0.25, rise[int(on) - 1] * 0.55) if on >= 1 else 0.25
            grow = start + (1.0 - start) * (1 - np.exp(-(T - on) / 22.0))
            rise = np.where(seg, grow, rise)
        active = glow > 0.004
        keep = active | np.roll(active, 1) | np.roll(active, -1)
        keep[0] = keep[-1] = True
        fr = T[keep]
        write_curve(o, '["glow"]', fr, np.where(active[keep], glow[keep], 0.0))
        write_curve(o, '["rise"]', fr, rise[keep])

# ------------------------------------------------------------------ audio
def synth_wav(path, notes, pedal, sr=44100, reverb=1.6):
    """Additive piano-ish synth: velocity-dependent brightness, pitch-panned stereo,
    sustain pedal, and a convolution hall reverb. time 0 = first note."""
    import numpy as np, wave
    t0 = min(n[1] for n in notes)
    total = max(n[2] for n in notes) - t0 + 4.0 + reverb
    N = int(total * sr) + 1
    L = np.zeros(N); R = np.zeros(N)
    ped = sorted((a - t0, b - t0) for a, b in pedal)
    def pedal_release(t):
        for a, b in ped:
            if a <= t <= b:
                return b
        return t
    for n, on, off, vel in notes:
        on, off = on - t0, off - t0
        rel_t = max(off, pedal_release(off))
        f = 440.0 * 2 ** ((n - 69) / 12)
        decay = 0.45 + 0.05 * max(0, n - 21)
        length = min(rel_t - on + 0.35, 7.0 / decay + 0.3)
        t = np.arange(int(length * sr)) / sr
        vn = vel / 127.0
        bright = 0.4 + 1.2 * vn
        tone = np.zeros_like(t)
        for h in range(1, 11):
            fh = f * h * math.sqrt(1 + 0.00035 * h * h)
            if fh > sr / 2.3:
                break
            amp = (1.0 / h ** (2.0 - bright * 0.8)) * math.exp(-0.00045 * fh)
            det = 1.0 + (0.0007 if h == 1 else 0.0)          # unison chorus on the fundamental
            tone += amp * (np.sin(2 * math.pi * fh * t) + (0.5 * np.sin(2 * math.pi * fh * det * t) if h == 1 else 0)) \
                * (0.7 * np.exp(-t * decay * (1 + 0.4 * h)) + 0.3 * np.exp(-t * decay * 0.25 * (1 + 0.2 * h)))
        # hammer thump
        tone += 0.25 * vn * np.random.default_rng(n).standard_normal(len(t)) * np.exp(-t / 0.004)
        env = np.minimum(t / 0.003, 1.0)
        rs = rel_t - on
        env *= np.where(t > rs, np.exp(-(t - rs) / 0.09), 1.0)
        tone *= env * vn ** 1.4 * (1.0 if n < 48 else 0.8)
        pan = min(1.0, max(0.0, (n - 21) / 87.0)) * 0.7 + 0.15
        i0 = int(on * sr)
        seg = tone[: N - i0]
        L[i0:i0 + len(seg)] += seg * math.cos(pan * math.pi / 2)
        R[i0:i0 + len(seg)] += seg * math.sin(pan * math.pi / 2)
    if reverb > 0:
        rng = np.random.default_rng(7)
        ir_n = int(reverb * sr)
        tt = np.arange(ir_n) / sr
        size = 1 << int(math.ceil(math.log2(N + ir_n)))
        out = []
        for ch, sig in enumerate((L, R)):
            ir = rng.standard_normal(ir_n) * np.exp(-tt * 6.9 / reverb) * np.minimum(tt / 0.012, 1)
            ir[0] = 0
            ir /= np.sqrt(np.sum(ir ** 2))
            wet = np.fft.irfft(np.fft.rfft(sig, size) * np.fft.rfft(ir, size), size)[:N]
            out.append(sig + 0.32 * wet)
        L, R = out
    peak = max(np.max(np.abs(L)), np.max(np.abs(R)), 1e-9)
    L, R = L / peak * 0.89, R / peak * 0.89
    pcm = np.column_stack([(L * 32767).astype(np.int16), (R * 32767).astype(np.int16)]).ravel()
    with wave.open(path, 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return total

def attach_audio(path, frame):
    sc = bpy.context.scene
    se = sc.sequence_editor or sc.sequence_editor_create()
    coll = se.strips if hasattr(se, "strips") else se.sequences
    old = coll.get("Piano_Audio")
    if old:
        coll.remove(old)
    snd = bpy.data.sounds.get(os.path.basename(path))
    if snd:
        bpy.data.sounds.remove(snd)
    s = coll.new_sound("Piano_Audio", path, channel=1, frame_start=frame)
    sc.sync_mode = 'AUDIO_SYNC'
    sc.use_audio = True
    return s

# ------------------------------------------------------------------ all together
def perform(notes, pedal, name):
    sc = bpy.context.scene
    fps = sc.render.fps / sc.render.fps_base
    t0 = min(n[1] for n in notes)
    per_key, skipped = animate_keys(notes, pedal, fps, t0)
    last = START_FRAME + (max(n[2] for n in notes) - t0) * fps
    sc.frame_start = 1
    sc.frame_end = int(last + 3 * fps)
    import importlib, piano_smoke
    importlib.reload(piano_smoke)
    piano_smoke.animate(per_key, sc.frame_end, fps, write_curve)
    mid = os.path.join(HERE, name + ".mid")
    wav = os.path.join(HERE, name + ".wav")
    write_midi(mid, [(n, a - t0, b - t0, v) for n, a, b, v in notes], [(a - t0, b - t0) for a, b in pedal])
    secs = synth_wav(wav, notes, pedal)
    attach_audio(wav, START_FRAME)
    sc.frame_set(1)
    return dict(notes=len(notes), out_of_range=skipped, keys=len(per_key),
                frame_end=sc.frame_end, audio=wav, midi=mid, seconds=round(secs, 1))
