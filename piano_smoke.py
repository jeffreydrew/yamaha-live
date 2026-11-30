# Light wisps. Each struck key releases ONE slow, thin, glowing wisp that detaches from the key,
# rises slowly while it curls, and fades within a few seconds; nothing shows between notes.
# The drawing is the original one (curling filaments, a sheer body, a few embers) with richer
# colour, purely additive light, and long soft ends and a smooth glow decay so nothing is cut off.
#
# Behaviour (the web version must use the same three functions): with t = seconds since the strike
# and vn = velocity/127, a wisp spans from tail(t) to top(t) metres above the key with brightness
# glow(t). Per wisp object: 'glow', 'top', 'tail' (animated) and 'seed' (one value per strike).
import bpy, math

H = 1.25                 # plane height (m); ribbons stop rising at about RISE_MAX + 0.12
PLANE_W = 0.6
RISE_MAX = 1.0
SLOTS = 3
MIN_GAP_S = 0.55         # faster repeats on one key just re-brighten the ribbon that is rising
FADE_S = 0.5             # a ribbon still glowing when its slot is needed again fades over this time
BRIGHT = 16.0
H0 = 0.75                # height scale of the original wisp drawing
LIGHT_W = 8.0

def puff_glow(t, vn, np=math):
    tau = 1.1 + 0.6 * vn
    d = np.maximum(t - 0.35, 0.0) if np is not math else max(t - 0.35, 0.0)
    ramp = np.clip(t / 0.03, 0.0, 1.0) if np is not math else min(max(t / 0.03, 0.0), 1.0)
    return (0.65 + 0.6 * vn ** 1.2) * ramp * (0.85 * np.exp(-d / tau) + 0.15 * np.exp(-d / (2.2 * tau)))

def puff_top(t, vn, np=math):
    return 0.12 + RISE_MAX * (1.0 - np.exp(-t * (0.12 + 0.045 * vn) / RISE_MAX))

def puff_tail(t, np=math):
    d = np.maximum(t - 0.5, 0.0) if np is not math else max(t - 0.5, 0.0)
    return 0.9 * RISE_MAX * (1.0 - np.exp(-d * 0.0825 / (0.9 * RISE_MAX)))

GREEN = (0.03, 0.42, 0.14); GOLD = (1.0, 0.62, 0.16); CREAM = (1.0, 0.90, 0.70); CRIMSON = (0.85, 0.05, 0.03)

# colour themes: gradient stops from the lowest to the highest key, plus the two ember colours.
# The scene picks one with the custom property scene["smoke_theme"] (default "rohan").
THEMES = {
    "rohan": dict(stops=[(0.0, GREEN), (0.45, (0.35, 0.75, 0.15)), (0.7, GOLD), (1.0, CREAM)],
                  embers=(GOLD, CRIMSON)),
    # Pride & Prejudice: misty dawn over the English/Scottish countryside - heather, sage,
    # sunrise gold, rose and a pale morning cream at the top
    "pride": dict(stops=[(0.0, (0.42, 0.30, 0.85)), (0.3, (0.35, 0.62, 0.40)), (0.55, (1.0, 0.70, 0.38)),
                         (0.8, (1.0, 0.55, 0.62)), (1.0, (1.0, 0.93, 0.82))],
                  embers=((1.0, 0.78, 0.45), (0.95, 0.40, 0.55))),
}

def theme():
    return THEMES.get(bpy.context.scene.get("smoke_theme", "rohan"), THEMES["rohan"])

def key_colour(n):
    x = (n - 21) / 87.0
    stops = theme()["stops"]
    for (a, ca), (b, cb) in zip(stops, stops[1:]):
        if x <= b:
            t = (x - a) / (b - a)
            return tuple(ca[i] + (cb[i] - ca[i]) * t for i in range(3))
    return stops[-1][1]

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

    def mr(v, a, b, c, d, smooth=True):
        n = N("ShaderNodeMapRange"); n.interpolation_type = 'SMOOTHSTEP' if smooth else 'LINEAR'; n.clamp = True
        for i, x in enumerate((v, a, b, c, d)):
            inp(n, i, x)
        return n.outputs[0]

    def attr(name):
        n = N("ShaderNodeAttribute"); n.attribute_type = 'OBJECT'; n.attribute_name = name
        return n.outputs["Fac"]

    def vec(x, y, z):
        n = N("ShaderNodeCombineXYZ")
        inp(n, 0, x); inp(n, 1, y); inp(n, 2, z)
        return n.outputs[0]

    def noise(v, w=None, detail=2.0, rough=0.5, distortion=0.0):
        n = N("ShaderNodeTexNoise")
        n.noise_dimensions = '4D' if w is not None else '3D'
        n.inputs["Scale"].default_value = 1.0
        n.inputs["Detail"].default_value = detail
        n.inputs["Roughness"].default_value = rough
        n.inputs["Distortion"].default_value = distortion
        L(v, n.inputs["Vector"])
        if w is not None:
            L(w, n.inputs["W"])
        return n

    tc = N("ShaderNodeTexCoord")
    sep = N("ShaderNodeSeparateXYZ"); L(tc.outputs["Object"], sep.inputs[0])
    X, Y, Z = sep.outputs[0], sep.outputs[1], sep.outputs[2]
    oi = N("ShaderNodeObjectInfo")
    tv = N("ShaderNodeValue"); tv.label = "time"
    tv.outputs[0].driver_add("default_value").driver.expression = "frame/24"
    T = tv.outputs[0]
    glow, top, tail, seed = attr("glow"), attr("top"), attr("tail"), attr("seed")
    # The original wisp drawing (curling filaments + a soft body + embers), on the original scale:
    # heights are measured in units of H0.
    zn = m('DIVIDE', Z, H0)
    topn, tailn = m('DIVIDE', top, H0), m('DIVIDE', tail, H0)
    # curl: two slow noises bend the wisp sideways, more the higher it climbs
    nb = noise(vec(seed, m('MULTIPLY', T, 0.05), m('MULTIPLY', Z, 2.2)), detail=1.5)
    sc = N("ShaderNodeSeparateColor"); L(nb.outputs["Color"], sc.inputs[0])
    amp = m('MULTIPLY', m('POWER', zn, 1.4), 0.26)
    xs = m('SUBTRACT', X, m('MULTIPLY', m('SUBTRACT', sc.outputs[0], 0.5), amp))
    ys = m('SUBTRACT', Y, m('MULTIPLY', m('SUBTRACT', sc.outputs[1], 0.5), amp))
    r = m('SQRT', m('ADD', m('MULTIPLY', xs, xs), m('MULTIPLY', ys, ys)))
    width = m('ADD', m('MULTIPLY', zn, 0.07), 0.007)
    hmask = mr(r, 0.0, width, 1.0, 0.0)
    # thin curling filaments: ridges of a distorted noise, drifting up slowly
    cf = vec(m('MULTIPLY', xs, 7.0), m('MULTIPLY', ys, 7.0),
             m('MULTIPLY', m('SUBTRACT', Z, m('MULTIPLY', T, 0.03)), 3.5))
    nf = noise(cf, m('ADD', seed, m('MULTIPLY', T, 0.07)), detail=2.0, rough=0.5, distortion=1.4)
    nf.inputs["Scale"].default_value = 1.6
    ridge = m('ABSOLUTE', m('SUBTRACT', nf.outputs["Fac"], 0.5))
    fil = mr(ridge, 0.0, m('ADD', 0.035, m('MULTIPLY', zn, 0.05)), 1.0, 0.0)   # filaments widen as they rise
    body = mr(nf.outputs["Fac"], 0.35, 0.65, 0.0, 0.26)                        # a little sheerer than the original
    strand = m('ADD', fil, body, clamp=True)
    # the wisp's extent: between tail and top, both rising over its life; long soft ends
    head = mr(zn, topn, m('SUBTRACT', topn, m('ADD', 0.14, m('MULTIPLY', topn, 0.18))), 0.0, 1.0)
    foot = mr(zn, tailn, m('ADD', tailn, m('ADD', 0.12, m('MULTIPLY', tailn, 0.25))), 0.0, 1.0)
    base = mr(zn, 0.0, 0.03, 0.0, 1.0)
    fade = m('MAXIMUM', m('SUBTRACT', 1.0, m('MULTIPLY', zn, 0.5)), 0.0)
    # a plane seen edge-on would show as a bright line; and nothing may reach the top of the plane
    geo = N("ShaderNodeNewGeometry")
    dot = N("ShaderNodeVectorMath"); dot.operation = 'DOT_PRODUCT'
    L(geo.outputs["Normal"], dot.inputs[0]); L(geo.outputs["Incoming"], dot.inputs[1])
    facing = m('MULTIPLY', mr(m('ABSOLUTE', dot.outputs["Value"]), 0.10, 0.45, 0.0, 1.0), mr(Z, H - 0.25, H, 1.0, 0.0))
    ext = m('MULTIPLY', m('MULTIPLY', head, foot), m('MULTIPLY', glow, facing))
    dens = m('MULTIPLY', m('MULTIPLY', strand, hmask), m('MULTIPLY', m('MULTIPLY', base, fade), ext))
    alpha = m('MULTIPLY', dens, 2.6, clamp=True)
    core = m('POWER', dens, 2.0, clamp=True)
    hsv = N("ShaderNodeHueSaturation")                                       # keep the colour rich
    hsv.inputs["Saturation"].default_value = 1.7
    L(oi.outputs["Color"], hsv.inputs["Color"])
    mc = N("ShaderNodeMix"); mc.data_type = 'RGBA'
    L(core, mc.inputs["Factor"]); L(hsv.outputs["Color"], mc.inputs["A"])
    mc.inputs["B"].default_value = (*CREAM, 1)
    em = N("ShaderNodeEmission"); L(mc.outputs["Result"], em.inputs["Color"])
    L(m('MULTIPLY', m('MULTIPLY', dens, alpha), BRIGHT), em.inputs["Strength"])
    # a few embers inside the wisp
    ne = noise(cf, m('ADD', seed, m('MULTIPLY', T, 0.4)), detail=0.0)
    ne.inputs["Scale"].default_value = 150.0
    spark = m('MULTIPLY', m('MULTIPLY', mr(ne.outputs["Fac"], 0.79, 0.82, 0.0, 1.0), hmask), ext)
    ec = N("ShaderNodeMix"); ec.data_type = 'RGBA'
    L(m('MINIMUM', zn, 1.0), ec.inputs["Factor"])
    e1, e2 = theme()["embers"]
    ec.inputs["A"].default_value = (*e1, 1); ec.inputs["B"].default_value = (*e2, 1)
    em2 = N("ShaderNodeEmission"); L(ec.outputs["Result"], em2.inputs["Color"])
    L(m('MULTIPLY', spark, 12.0), em2.inputs["Strength"])
    # additive light (transparent + emission): order-independent, never darkens what is behind
    tr = N("ShaderNodeBsdfTransparent")
    add1 = N("ShaderNodeAddShader"); L(em.outputs[0], add1.inputs[0]); L(em2.outputs[0], add1.inputs[1])
    add = N("ShaderNodeAddShader"); L(tr.outputs[0], add.inputs[0]); L(add1.outputs[0], add.inputs[1])
    out = N("ShaderNodeOutputMaterial"); L(add.outputs[0], out.inputs["Surface"])
    return mat

def build_wisps(played=None):
    """(Re)create the Piano_Wisps collection: SLOTS wisps + 1 glow light for each played key."""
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
    w, S = PLANE_W, 4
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
        if played is not None and n not in played:
            continue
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
        wisps[n] = (objs, ld)
    return wisps

def plan_puffs(strikes, fps):
    """[(on_f, off_f, vel, ...)] for one key -> ribbons [(on_s, vel, slot, seed)].
    Very fast repeats re-brighten the ribbon that is already rising instead of starting another.
    Each ribbon takes the slot that has been quiet the longest."""
    puffs = []
    for st in sorted(strikes):
        on, v = st[0] / fps, st[2]
        if puffs and on - puffs[-1][0] < MIN_GAP_S:
            puffs[-1][1] = min(127, max(puffs[-1][1], v) + 6)
        else:
            puffs.append([on, v])
    free = [-1e9] * SLOTS
    out = []
    for j, (on, v) in enumerate(puffs):
        s = min(range(SLOTS), key=lambda i: free[i])
        free[s] = on
        out.append((on, v, s, (j * 5.3 + s * 41.3) % 97))
    return out

def animate(per_key, total_frames, fps, write_curve):
    """per_key: {midi: [(on_frame, off_frame, vel, ...)]} -> wisp curves."""
    import numpy as np
    wisps = build_wisps(set(per_key))
    T = np.arange(0, int(total_frames) + 2, dtype=np.float64)
    for n, (objs, ld) in wisps.items():
        puffs = plan_puffs(per_key.get(n, []), fps)
        energy = np.zeros_like(T)
        for s, o in enumerate(objs):
            lane = [p for p in puffs if p[2] == s]
            if not lane:
                o.hide_render = o.hide_viewport = True
                continue
            glow = np.zeros_like(T); top = np.zeros_like(T); tail = np.zeros_like(T)
            seedf, seedv = [], []
            for j, (on, v, _, sd) in enumerate(lane):
                f_on = on * fps
                nxt = lane[j + 1][0] * fps if j + 1 < len(lane) else 1e12
                t = np.maximum((T - f_on) / fps, 0.0)
                live = (T >= f_on) & (T < nxt)
                vn = v / 127.0
                g = puff_glow(t, vn, np) * np.clip((nxt - 1 - T) / (FADE_S * fps), 0, 1)
                glow = np.where(live, g, glow)
                top = np.where(live, puff_top(t, vn, np), top)
                tail = np.where(live, puff_tail(t, np), tail)
                seedf += [f_on - 0.05, f_on]
                seedv += [seedv[-1] if seedv else 0.0, (n * 13.7 + sd) % 97]
            energy = np.maximum(energy, glow)
            active = glow > 0.004
            keep = active | np.roll(active, 1) | np.roll(active, -1)
            keep[0] = keep[-1] = True
            fr = T[keep]
            write_curve(o, '["glow"]', fr, np.where(active[keep], glow[keep], 0.0))
            write_curve(o, '["top"]', fr, top[keep])
            write_curve(o, '["tail"]', fr, tail[keep])
            write_curve(o, '["seed"]', seedf, seedv)
            # a wisp with nothing to show is hidden, so the renderer skips its planes entirely
            edge = np.flatnonzero(np.diff(np.concatenate(([0], active.astype(np.int8), [0]))))
            hf, hv = [0.0], [1.0]
            for i0, i1 in zip(edge[0::2], edge[1::2]):
                s0, s1 = max(T[i0] - 1, hf[-1] + 0.5), T[i1 - 1] + 1
                hf += [s0 - 0.01, s0, s1, s1 + 0.01]; hv += [1.0, 0.0, 0.0, 1.0]
            write_curve(o, 'hide_render', hf, hv)
            write_curve(o, 'hide_viewport', hf, hv)
        active = energy > 0.004
        keep = active | np.roll(active, 1) | np.roll(active, -1)
        keep[0] = keep[-1] = True
        write_curve(ld, 'energy', T[keep], np.where(active[keep], LIGHT_W * energy[keep], 0.0))
