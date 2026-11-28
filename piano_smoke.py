# Light-smoke wisps: each struck key releases ONE slow, thin, glowing wisp that detaches from the
# key, rises slowly while it curls, and dissipates after a few seconds. Nothing shows between notes.
# Two wisp objects per key let a new wisp start while the previous one is still fading.
import bpy, math

H = 0.75                 # max wisp height (m)
SLOTS = 2
MIN_GAP_S = 0.55         # faster repeats on one key just re-brighten the current wisp
GREEN = (0.03, 0.42, 0.14); GOLD = (1.0, 0.62, 0.16); CREAM = (1.0, 0.90, 0.70); CRIMSON = (0.85, 0.05, 0.03)

def key_colour(n):
    x = (n - 21) / 87.0
    stops = [(0.0, GREEN), (0.45, (0.35, 0.75, 0.15)), (0.7, GOLD), (1.0, CREAM)]
    for (a, ca), (b, cb) in zip(stops, stops[1:]):
        if x <= b:
            t = (x - a) / (b - a)
            return tuple(ca[i] + (cb[i] - ca[i]) * t for i in range(3))
    return CREAM

def build_material():
    old = bpy.data.materials.get("Wisp_Smoke")
    if old:
        bpy.data.materials.remove(old)
    mat = bpy.data.materials.new("Wisp_Smoke")
    mat.use_nodes = True
    for a, v in (("surface_render_method", 'BLENDED'), ("use_backface_culling", False)):
        try:
            setattr(mat, a, v)
        except Exception:
            pass
    nt = mat.node_tree
    nt.nodes.clear()
    N, L = nt.nodes.new, nt.links.new

    def inp(node, i, x):
        if isinstance(x, (int, float)):
            node.inputs[i].default_value = x
        else:
            L(x, node.inputs[i])

    def m(op, a, b=None, clamp=False):
        n = N("ShaderNodeMath"); n.operation = op; n.use_clamp = clamp
        inp(n, 0, a)
        if b is not None:
            inp(n, 1, b)
        return n.outputs[0]

    def mr(v, a, b, c, d):
        n = N("ShaderNodeMapRange"); n.interpolation_type = 'SMOOTHSTEP'; n.clamp = True
        for i, x in enumerate((v, a, b, c, d)):
            inp(n, i, x)
        return n.outputs[0]

    def attr(name):
        n = N("ShaderNodeAttribute"); n.attribute_type = 'OBJECT'; n.attribute_name = name
        return n.outputs["Fac"]

    tc = N("ShaderNodeTexCoord")
    sep = N("ShaderNodeSeparateXYZ"); L(tc.outputs["Object"], sep.inputs[0])
    X, Y, Z = sep.outputs[0], sep.outputs[1], sep.outputs[2]
    oi = N("ShaderNodeObjectInfo")
    tv = N("ShaderNodeValue"); tv.label = "time"
    tv.outputs[0].driver_add("default_value").driver.expression = "frame/24"
    T = tv.outputs[0]
    glow, top, tail, seed = attr("glow"), attr("top"), attr("tail"), attr("seed")
    zn = m('DIVIDE', Z, H)
    # curl: two slow noises bend the wisp sideways, more the higher it climbs
    cb = N("ShaderNodeCombineXYZ")
    inp(cb, 0, seed); inp(cb, 1, m('MULTIPLY', T, 0.05)); inp(cb, 2, m('MULTIPLY', Z, 2.2))
    nb = N("ShaderNodeTexNoise"); nb.inputs["Scale"].default_value = 1.0
    nb.inputs["Detail"].default_value = 1.5
    L(cb.outputs[0], nb.inputs["Vector"])
    sc = N("ShaderNodeSeparateColor"); L(nb.outputs["Color"], sc.inputs[0])
    amp = m('MULTIPLY', m('POWER', zn, 1.4), 0.26)
    xs = m('SUBTRACT', X, m('MULTIPLY', m('SUBTRACT', sc.outputs[0], 0.5), amp))
    ys = m('SUBTRACT', Y, m('MULTIPLY', m('SUBTRACT', sc.outputs[1], 0.5), amp))
    r = m('SQRT', m('ADD', m('MULTIPLY', xs, xs), m('MULTIPLY', ys, ys)))
    width = m('ADD', m('MULTIPLY', zn, 0.07), 0.007)
    hmask = mr(r, 0.0, width, 1.0, 0.0)
    # thin curling filaments: ridges of a distorted noise, drifting up slowly
    cf = N("ShaderNodeCombineXYZ")
    inp(cf, 0, m('MULTIPLY', xs, 7.0)); inp(cf, 1, m('MULTIPLY', ys, 7.0))
    inp(cf, 2, m('MULTIPLY', m('SUBTRACT', Z, m('MULTIPLY', T, 0.03)), 3.5))
    nf = N("ShaderNodeTexNoise"); nf.noise_dimensions = '4D'
    nf.inputs["Scale"].default_value = 1.6; nf.inputs["Detail"].default_value = 2.0
    nf.inputs["Roughness"].default_value = 0.5; nf.inputs["Distortion"].default_value = 1.4
    L(cf.outputs[0], nf.inputs["Vector"])
    L(m('ADD', seed, m('MULTIPLY', T, 0.07)), nf.inputs["W"])
    ridge = m('ABSOLUTE', m('SUBTRACT', nf.outputs["Fac"], 0.5))
    fil = mr(ridge, 0.0, m('ADD', 0.035, m('MULTIPLY', zn, 0.05)), 1.0, 0.0)   # filaments widen as they rise
    # soft body so it reads as smoke, not only lines
    body = mr(nf.outputs["Fac"], 0.35, 0.65, 0.0, 0.35)
    strand = m('ADD', fil, body, clamp=True)
    # the wisp's extent: between tail and top, both rising over its life
    head = mr(zn, top, m('SUBTRACT', top, 0.14), 0.0, 1.0)
    foot = mr(zn, tail, m('ADD', tail, 0.12), 0.0, 1.0)
    base = mr(zn, 0.0, 0.03, 0.0, 1.0)
    fade = m('SUBTRACT', 1.0, m('MULTIPLY', zn, 0.6))
    dens = m('MULTIPLY', m('MULTIPLY', strand, hmask), m('MULTIPLY', head, foot))
    dens = m('MULTIPLY', m('MULTIPLY', dens, base), m('MULTIPLY', fade, glow))
    alpha = m('MULTIPLY', dens, 2.6, clamp=True)
    core = m('POWER', dens, 2.0)
    mc = N("ShaderNodeMix"); mc.data_type = 'RGBA'
    L(core, mc.inputs["Factor"]); L(oi.outputs["Color"], mc.inputs["A"])
    mc.inputs["B"].default_value = (*CREAM, 1)
    em = N("ShaderNodeEmission"); L(mc.outputs["Result"], em.inputs["Color"])
    L(m('MULTIPLY', dens, 16.0), em.inputs["Strength"])
    tr = N("ShaderNodeBsdfTransparent")
    mix = N("ShaderNodeMixShader")
    L(alpha, mix.inputs[0]); L(tr.outputs[0], mix.inputs[1]); L(em.outputs[0], mix.inputs[2])
    # a few gold/crimson embers inside the wisp
    ne = N("ShaderNodeTexNoise"); ne.noise_dimensions = '4D'
    ne.inputs["Scale"].default_value = 150.0; ne.inputs["Detail"].default_value = 0.0
    L(cf.outputs[0], ne.inputs["Vector"]); L(m('ADD', seed, m('MULTIPLY', T, 0.4)), ne.inputs["W"])
    spark = mr(ne.outputs["Fac"], 0.79, 0.82, 0.0, 1.0)
    spark = m('MULTIPLY', m('MULTIPLY', spark, hmask), m('MULTIPLY', m('MULTIPLY', head, foot), glow))
    ec = N("ShaderNodeMix"); ec.data_type = 'RGBA'
    L(zn, ec.inputs["Factor"])
    ec.inputs["A"].default_value = (*GOLD, 1); ec.inputs["B"].default_value = (*CRIMSON, 1)
    em2 = N("ShaderNodeEmission"); L(ec.outputs["Result"], em2.inputs["Color"])
    L(m('MULTIPLY', spark, 12.0), em2.inputs["Strength"])
    add = N("ShaderNodeAddShader"); L(mix.outputs[0], add.inputs[0]); L(em2.outputs[0], add.inputs[1])
    out = N("ShaderNodeOutputMaterial"); L(add.outputs[0], out.inputs["Surface"])
    return mat

def build_wisps():
    """(Re)create the Piano_Wisps collection: SLOTS wisps + 1 glow light per key."""
    coll = bpy.data.collections.get("Piano_Wisps")
    if coll:
        for o in list(coll.objects):
            bpy.data.objects.remove(o, do_unlink=True)
    else:
        coll = bpy.data.collections.new("Piano_Wisps")
        bpy.context.scene.collection.children.link(coll)
    for ld in [l for l in bpy.data.lights if l.name.startswith("WispLight_") and l.users == 0]:
        bpy.data.lights.remove(ld)
    mat = build_material()
    me = bpy.data.meshes.get("Wisp_Cross")
    if me:
        bpy.data.meshes.remove(me)
    me = bpy.data.meshes.new("Wisp_Cross")
    w, S = 0.5, 16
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
    me.materials.append(mat)
    arm = bpy.data.objects["Piano_Rig"]
    wisps = {}
    for pb in arm.pose.bones:
        if not pb.name.startswith("Key_"):
            continue
        n = pb["midi_note"]
        black = (n % 12) in (1, 3, 6, 8, 10)
        x = pb.bone.head_local.x
        y = -0.47 if black else -0.56
        z = 0.75 if black else 0.736
        objs = []
        for s in range(SLOTS):
            o = bpy.data.objects.new("Wisp_%03d_%d" % (n, s), me)
            o.location = (x, y, z)
            o.rotation_euler = (0, 0, 0.6 * s + n * 0.37)
            o["midi_note"] = n
            for k in ("glow", "top", "tail", "seed"):
                o[k] = 0.0
            o.color = (*key_colour(n), 1.0)
            o.visible_shadow = False
            coll.objects.link(o)
            objs.append(o)
        ld = bpy.data.lights.new("WispLight_%03d" % n, 'POINT')
        ld.color = key_colour(n); ld.shadow_soft_size = 0.04
        ld.use_shadow = False; ld.energy = 0.0
        try:
            ld.specular_factor = 0.0
        except Exception:
            pass
        lo = bpy.data.objects.new("WispLight_%03d" % n, ld)
        lo.location = (x, y - 0.02, z + 0.08)
        coll.objects.link(lo)
        fc = ld.driver_add("energy")
        for s, o in enumerate(objs):
            v = fc.driver.variables.new()
            v.name = "g%d" % s; v.type = 'SINGLE_PROP'
            v.targets[0].id_type = 'OBJECT'; v.targets[0].id = o; v.targets[0].data_path = '["glow"]'
        fc.driver.expression = "8.0*max(%s)" % ", ".join("g%d" % s for s in range(SLOTS)) if SLOTS > 1 else "4.0*g0"
        wisps[n] = objs
    return wisps

def animate(per_key, total_frames, fps, write_curve):
    """per_key: {midi: [(on_frame, off_frame, vel)]} -> wisp curves."""
    import numpy as np
    wisps = build_wisps()
    T = np.arange(0, int(total_frames) + 2, dtype=np.float64)
    for n, objs in wisps.items():
        strikes = sorted(per_key.get(n, []))
        # group: very fast repeats re-brighten the current wisp instead of spawning a new one
        puffs = []
        for on, off, v in strikes:
            if puffs and (on - puffs[-1][0]) / fps < MIN_GAP_S:
                puffs[-1][2] = min(127, max(puffs[-1][2], v) + 6)
            else:
                puffs.append([on, off, v])
        lanes = [[] for _ in objs]
        for i, p in enumerate(puffs):
            lanes[i % len(objs)].append(p)
        for o, lane in zip(objs, lanes):
            if not lane:
                continue
            glow = np.zeros_like(T); top = np.zeros_like(T); tail = np.zeros_like(T)
            seedf, seedv = [], []
            for j, (on, off, v) in enumerate(lane):
                nxt = lane[j + 1][0] if j + 1 < len(lane) else 1e12
                t = (T - on) / fps                       # seconds since strike
                live = (T >= on) & (T < nxt)
                vn = v / 127.0
                g = (0.65 + 0.6 * vn ** 1.2) * np.clip(t / 0.03, 0, 1) * np.exp(-np.maximum(t - 0.35, 0) / (1.1 + 0.6 * vn))
                glow = np.where(live, g, glow)
                top = np.where(live, np.clip(0.16 + t * (0.16 + 0.06 * vn), 0, 1.2), top)
                tail = np.where(live, np.clip((t - 0.5) * 0.11, 0, 1.0), tail)
                seedf += [on - 0.05, on]
                seedv += [seedv[-1] if seedv else 0.0, (n * 13.7 + j * 5.3 + o["midi_note"] * 0.1) % 97]
            active = glow > 0.003
            keep = active | np.roll(active, 1) | np.roll(active, -1)
            keep[0] = keep[-1] = True
            fr = T[keep]
            write_curve(o, '["glow"]', fr, np.where(active[keep], glow[keep], 0.0))
            write_curve(o, '["top"]', fr, top[keep])
            write_curve(o, '["tail"]', fr, tail[keep])
            write_curve(o, '["seed"]', seedf, seedv)
