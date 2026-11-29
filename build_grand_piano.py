# Yamaha C3X-style grand piano (186 cm long, 149 cm wide, polished ebony): 88 keys, rigged
# (keys, hammers, dampers, pedals, lid, lid flap, prop, fallboard) + bench. Modelled on photos of the real instrument:
# stepped rim, scooped arms, mahogany inner rim, gold plate with struts, square tapered legs on
# brass double casters, gold fallboard lettering.
# Re-runnable: deletes and rebuilds the "Grand_Piano" collection.
# Units: metres. Player sits at -Y, keyboard runs along X, tail points to +Y.
import bpy, bmesh, math
from mathutils import Vector, Matrix

C = bpy.context
COLL = "Grand_Piano"

if C.object and C.object.mode != 'OBJECT':
    bpy.ops.object.mode_set(mode='OBJECT')

# ------------------------------------------------------------------ cleanup
old = bpy.data.collections.get(COLL)
if old:
    def _rec(c):
        for ch in list(c.children):
            _rec(ch)
        for o in list(c.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(c)
    _rec(old)
cube = bpy.data.objects.get("Cube")
if cube and cube.type == 'MESH':
    bpy.data.objects.remove(cube, do_unlink=True)
for blocks in (bpy.data.meshes, bpy.data.curves, bpy.data.armatures):
    for b in list(blocks):
        if b.users == 0:
            blocks.remove(b)

coll = bpy.data.collections.new(COLL)
C.scene.collection.children.link(coll)
wcoll = bpy.data.collections.new("Piano_Widgets")
coll.children.link(wcoll)

# ------------------------------------------------------------------ materials
def _set(node, names, val):
    for n in names:
        if n in node.inputs:
            node.inputs[n].default_value = val
            return

def make_mat(name, col, rough=0.5, metal=0.0, coat=0.0, coat_rough=0.03, sheen=0.0):
    m = bpy.data.materials.get(name)
    if m:
        bpy.data.materials.remove(m)
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:
        pass
    b = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    _set(b, ['Base Color'], (*col, 1))
    _set(b, ['Roughness'], rough)
    _set(b, ['Metallic'], metal)
    if coat:
        _set(b, ['Coat Weight', 'Coat'], coat)
        _set(b, ['Coat Roughness'], coat_rough)
    if sheen:
        _set(b, ['Sheen Weight', 'Sheen'], sheen)
    m.diffuse_color = (*col, 1)
    m.roughness = rough
    m.metallic = metal
    return m

def wood_mat(name, c1, c2, stretch=(3.0, 3.0, 60.0), rough=0.4, coat=0.5):
    """streaky veneer: noise stretched along the grain (the small stretch axes run along it)."""
    m = make_mat(name, c1, rough, coat=coat)
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    tc = nt.nodes.new('ShaderNodeTexCoord')
    mp = nt.nodes.new('ShaderNodeMapping')
    mp.inputs['Scale'].default_value = stretch
    nz = nt.nodes.new('ShaderNodeTexNoise')
    _set(nz, ['Scale'], 1.0)
    _set(nz, ['Detail'], 5.0)
    _set(nz, ['Roughness'], 0.6)
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.3
    ramp.color_ramp.elements[1].position = 0.7
    ramp.color_ramp.elements[0].color = (*c1, 1)
    ramp.color_ramp.elements[1].color = (*c2, 1)
    nt.links.new(tc.outputs['Object'], mp.inputs['Vector'])
    nt.links.new(mp.outputs['Vector'], nz.inputs['Vector'])
    nt.links.new(nz.outputs['Fac'], ramp.inputs['Fac'])
    nt.links.new(ramp.outputs['Color'], b.inputs['Base Color'])
    return m

LACQ   = make_mat("Piano_BlackLacquer", (0.002, 0.002, 0.0025), 0.035, coat=1.0, coat_rough=0.015)
IVORY  = make_mat("Piano_WhiteKey", (0.90, 0.89, 0.85), 0.22, coat=0.4, coat_rough=0.1)
EBONY  = make_mat("Piano_BlackKey", (0.006, 0.006, 0.006), 0.32)
BRASS  = make_mat("Piano_Brass", (0.93, 0.70, 0.34), 0.2, metal=1.0)
GOLDL  = make_mat("Piano_GoldLetter", (0.90, 0.72, 0.38), 0.32, metal=1.0)
PLATEM = make_mat("Piano_GoldPlate", (0.80, 0.50, 0.21), 0.36, metal=1.0)
STEEL  = make_mat("Piano_Steel", (0.86, 0.86, 0.88), 0.2, metal=1.0)
COPPER = make_mat("Piano_Copper", (0.95, 0.55, 0.33), 0.25, metal=1.0)
FELT_R = make_mat("Piano_RedFelt", (0.42, 0.02, 0.03), 1.0, sheen=0.5)
FELT_B = make_mat("Piano_BlackFelt", (0.02, 0.02, 0.02), 1.0, sheen=0.3)
VELVET = make_mat("Piano_Velvet", (0.010, 0.010, 0.011), 0.5)      # black bench cushion
SPRUCE = wood_mat("Piano_Spruce", (0.80, 0.56, 0.30), (0.66, 0.42, 0.19), (70.0, 3.0, 3.0), 0.4, 0.4)
MAHOG  = wood_mat("Piano_Mahogany", (0.30, 0.085, 0.04), (0.17, 0.04, 0.02), (2.5, 2.5, 55.0), 0.3, 0.8)
FELT_W = make_mat("Piano_HammerFelt", (0.88, 0.86, 0.80), 1.0, sheen=0.4)
HAMWD  = make_mat("Piano_HammerWood", (0.62, 0.44, 0.25), 0.5)
DARKW  = make_mat("Piano_ActionWood", (0.035, 0.025, 0.02), 0.8)
BRIDGW = make_mat("Piano_BridgeWood", (0.22, 0.07, 0.03), 0.45, coat=0.4)

# ------------------------------------------------------------------ helpers
def finish(name, bm, mats, parent_coll=None):
    me = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    for p in me.polygons:
        p.use_smooth = True
    o = bpy.data.objects.new(name, me)
    (parent_coll or coll).objects.link(o)
    return o

def bevel(o, w, seg=3, angle=35):
    md = o.modifiers.new("Bevel", 'BEVEL')
    md.width = w
    md.segments = seg
    md.limit_method = 'ANGLE'
    md.angle_limit = math.radians(angle)
    md.harden_normals = True
    return md

BOX_FACES = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]

def bm_box(bm, x0, x1, y0, y1, z0, z1, mi=0):
    vs = [bm.verts.new(c) for c in [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
                                    (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]]
    for f in BOX_FACES:
        bm.faces.new([vs[i] for i in f]).material_index = mi
    return vs

def bm_verts8(bm, corners, mi=0):
    vs = [bm.verts.new(c) for c in corners]
    for f in BOX_FACES:
        bm.faces.new([vs[i] for i in f]).material_index = mi
    return vs

def area(pts):
    n = len(pts)
    return sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n))

def ccw(pts):
    return pts if area(pts) > 0 else pts[::-1]

def bm_prism(bm, pts, z0, z1, mi=0):
    pts = ccw(pts)
    n = len(pts)
    b = [bm.verts.new((x, y, z0)) for x, y in pts]
    t = [bm.verts.new((x, y, z1)) for x, y in pts]
    bm.faces.new(list(reversed(b))).material_index = mi
    bm.faces.new(t).material_index = mi
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((b[i], b[j], t[j], t[i])).material_index = mi
    return b + t

def bm_prism_x(bm, pts_yz, x0, x1, mi=0):
    """polygon in the YZ plane, extruded along X."""
    vs = bm_prism(bm, pts_yz, x0, x1, mi)
    for v in vs:
        v.co = (v.co.z, v.co.x, v.co.y)
    return vs

def bm_cyl(bm, a, b, r, seg=12, mi=0):
    a, b = Vector(a), Vector(b)
    d = b - a
    rot = d.to_track_quat('Z', 'Y').to_matrix().to_4x4()
    M = Matrix.Translation((a + b) / 2) @ rot
    res = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg,
                                radius1=r, radius2=r, depth=d.length, matrix=M)
    for v in res['verts']:
        for f in v.link_faces:
            f.material_index = mi
    return res['verts']

def catmull(pts, n_per=10):
    out = []
    for i in range(1, len(pts) - 2):
        p0, p1, p2, p3 = [Vector(p) for p in pts[i - 1:i + 3]]
        for k in range(n_per):
            t = k / n_per
            t2, t3 = t * t, t * t * t
            v = 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2
                       + (-p0 + 3 * p1 - 3 * p2 + p3) * t3)
            out.append((v.x, v.y))
    out.append(tuple(pts[-2]))
    return out

def offset_path(path, d):
    """Offset an open clockwise path; d>0 moves inward (to the right of travel)."""
    n = len(path)
    P = [Vector(p) for p in path]
    out = []
    for i in range(n):
        t = (P[min(i + 1, n - 1)] - P[max(i - 1, 0)]).normalized()
        out.append(tuple(P[i] + Vector((t.y, -t.x)) * d))
    return out

def clip_y(poly, y0, keep_above=True):
    out, n = [], len(poly)
    inside = (lambda p: p[1] >= y0) if keep_above else (lambda p: p[1] <= y0)
    for i in range(n):
        A, B = poly[i], poly[(i + 1) % n]
        ia, ib = inside(A), inside(B)
        if ia:
            out.append(A)
        if ia != ib:
            t = (y0 - A[1]) / (B[1] - A[1])
            out.append((A[0] + t * (B[0] - A[0]), y0))
    return out

def ymax_at(poly, x):
    best = None
    n = len(poly)
    for i in range(n):
        (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % n]
        if x1 != x2 and (x1 - x) * (x2 - x) <= 0:
            y = y1 + (x - x1) / (x2 - x1) * (y2 - y1)
            if best is None or y > best:
                best = y
    return best

# ------------------------------------------------------------------ dimensions
HALF_W = 0.745         # half case width (149 cm)
FRONT_Y = -0.45        # where the rim begins (behind the keyboard)
TAIL_Y = 1.215         # 186 cm from the key slip to the tail
RIM_Z0, RIM_Z1 = 0.60, 0.97
RIM_STEP = 0.66        # the rim's lower band (below this) is set back, as on the real case
RIM_T = 0.06
KB_HALF = 0.615        # half keyboard width
ARM_X = HALF_W - RIM_T # inner face of the arms

# straight spine on the bass side, round tail, S-curved bentside on the treble side
CTRL = [(-HALF_W, 0.45), (-HALF_W, 0.93), (-0.705, 1.10), (-0.59, 1.195), (-0.43, TAIL_Y),
        (-0.27, 1.19), (-0.12, 1.12), (0.0, 1.0), (0.10, 0.84), (0.20, 0.68), (0.33, 0.53),
        (0.48, 0.41), (0.62, 0.30), (0.71, 0.17), (HALF_W, 0.0), (HALF_W, -0.25)]
OUT_PATH = [(-HALF_W, FRONT_Y)] + catmull(CTRL, 10) + [(HALF_W, FRONT_Y)]   # clockwise, open at front
INNER_PATH = offset_path(OUT_PATH, RIM_T)
OUTER_POLY = ccw(list(OUT_PATH))
INNER_POLY = ccw(list(INNER_PATH))
PLATE_POLY = ccw(offset_path(OUT_PATH, 0.095))
SKIRT_POLY = ccw(offset_path(OUT_PATH, 0.022))

# ------------------------------------------------------------------ case
bm = bmesh.new()
# rim wall (quad strips so bevels stay clean); the inner face is mahogany veneer
n = len(OUT_PATH)
ob = [bm.verts.new((x, y, RIM_STEP)) for x, y in OUT_PATH]
ot = [bm.verts.new((x, y, RIM_Z1)) for x, y in OUT_PATH]
ib = [bm.verts.new((x, y, RIM_STEP)) for x, y in INNER_PATH]
it = [bm.verts.new((x, y, RIM_Z1)) for x, y in INNER_PATH]
for i in range(n - 1):
    j = i + 1
    bm.faces.new((ob[i], ob[j], ot[j], ot[i]))
    bm.faces.new((ib[j], ib[i], it[i], it[j])).material_index = 1
    bm.faces.new((ot[i], ot[j], it[j], it[i]))
    bm.faces.new((ob[j], ob[i], ib[i], ib[j]))
bm.faces.new((ob[0], ot[0], it[0], ib[0]))
bm.faces.new((ib[-1], it[-1], ot[-1], ob[-1]))
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
# set-back lower band + bottom
bm_prism(bm, SKIRT_POLY, RIM_Z0, RIM_STEP + 0.001)
# arms: full rim height at the back, scooping down to the key blocks at the front
arm_prof = [(FRONT_Y + 0.012, RIM_Z0), (-0.665, RIM_Z0), (-0.665, 0.792), (-0.655, 0.80)]
arm_prof += [(-0.60 + 0.10 * math.sin(math.radians(t)), RIM_Z1 - 0.17 * math.cos(math.radians(t)))
             for t in range(0, 91, 10)]
arm_prof += [(FRONT_Y + 0.012, RIM_Z1)]
for sgn in (-1, 1):
    xa, xb = sorted((sgn * ARM_X, sgn * HALF_W))
    bm_prism_x(bm, arm_prof, xa, xb)
    xa, xb = sorted((sgn * KB_HALF, sgn * (ARM_X + 0.002)))
    bm_box(bm, xa, xb, -0.662, FRONT_Y + 0.01, RIM_Z0, 0.775)          # key block
# keybed, key slip, nameboard, action cover
bm_box(bm, -KB_HALF, KB_HALF, -0.662, -0.30, RIM_Z0, 0.68)
bm_box(bm, -KB_HALF, KB_HALF, -0.655, -0.624, 0.66, 0.708)
bm_box(bm, -ARM_X, ARM_X, -0.425, -0.40, 0.745, 0.955)
bm_box(bm, -ARM_X, ARM_X, -0.40, -0.30, 0.88, 0.90)
case = finish("Piano_Case", bm, [LACQ, MAHOG])
bevel(case, 0.006, 4)

# ------------------------------------------------------------------ legs
LEGS = [(-0.60, -0.30), (0.60, -0.30), (-0.37, 0.90)]
bm = bmesh.new()
for (lx, ly) in LEGS:
    bm_box(bm, lx - 0.088, lx + 0.088, ly - 0.088, ly + 0.088, 0.515, RIM_Z0 + 0.001)   # top block
    vs = bm_box(bm, lx - 0.066, lx + 0.066, ly - 0.066, ly + 0.066, 0.085, 0.515)
    for v in vs[:4]:  # square taper
        v.co.x = lx + (v.co.x - lx) * 0.62
        v.co.y = ly + (v.co.y - ly) * 0.62
    bm_box(bm, lx - 0.03, lx + 0.03, ly - 0.03, ly + 0.03, 0.052, 0.086, mi=1)          # brass socket
    bm_box(bm, lx - 0.006, lx + 0.006, ly - 0.032, ly + 0.006, 0.02, 0.055, mi=1)       # fork
    for wx in (-0.017, 0.017):                                                           # double wheel
        bm_cyl(bm, (lx + wx - 0.009, ly - 0.02, 0.029), (lx + wx + 0.009, ly - 0.02, 0.029), 0.029, 20, mi=1)
legs = finish("Piano_Legs", bm, [LACQ, BRASS])
bevel(legs, 0.004)

# ------------------------------------------------------------------ pedal lyre
bm = bmesh.new()
bm_box(bm, -0.15, 0.15, -0.30, -0.18, 0.075, 0.165)
for sx in (-0.10, 0.10):
    bm_box(bm, sx - 0.024, sx + 0.024, -0.268, -0.212, 0.165, RIM_Z0 + 0.001)
for sx in (-0.05, 0.05):
    bm_cyl(bm, (sx, -0.19, 0.15), (sx * 2.2, 0.26, RIM_Z0), 0.006, 8, mi=1)
lyre = finish("Piano_Lyre", bm, [LACQ, BRASS])
bevel(lyre, 0.004)

PEDALS = [("Pedal_Soft", -0.055), ("Pedal_Sostenuto", 0.0), ("Pedal_Sustain", 0.055)]
PED_Z = 0.12
bm = bmesh.new()
ped_verts = {}
for name, px in PEDALS:
    shape = [(px - 0.008, -0.26), (px + 0.008, -0.26), (px + 0.008, -0.37), (px + 0.016, -0.40),
             (px + 0.014, -0.435), (px - 0.014, -0.435), (px - 0.016, -0.40), (px - 0.008, -0.37)]
    ped_verts[name] = bm_prism(bm, shape, PED_Z - 0.007, PED_Z + 0.007)
bm.verts.index_update()
ped_idx = {k: [v.index for v in vs] for k, vs in ped_verts.items()}
pedals = finish("Piano_Pedals", bm, [BRASS])

# ------------------------------------------------------------------ keys
WK = 0.0235
NW = 52
X0 = -NW * WK / 2
GAP = 0.0011
YF, YS, YB = -0.62, -0.57, -0.40
WZ0, WZ1 = 0.700, 0.722
BW = 0.0137
BYF = -0.566
BZ0, BZ1 = 0.712, 0.735
NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
BLACK = {1, 3, 6, 8, 10}
OFF = {1: -0.0016, 3: 0.0016, 6: -0.0022, 8: 0.0, 10: 0.0022}

keys = []
wi = 0
for midi in range(21, 109):
    pc = midi % 12
    nm = f"{NAMES[pc]}{midi // 12 - 1}"
    k = dict(midi=midi, note=nm, bone=f"Key_{midi:03d}_{nm}", black=pc in BLACK)
    if k['black']:
        k['xc'] = X0 + wi * WK + OFF[pc]
    else:
        k['xl'] = X0 + wi * WK
        k['xr'] = k['xl'] + WK
        k['xc'] = k['xl'] + WK / 2
        wi += 1
    keys.append(k)

bm = bmesh.new()
key_verts = []
for i, k in enumerate(keys):
    if k['black']:
        xc, h, ti = k['xc'], BW / 2, 0.0012
        corners = [(xc - h, BYF, BZ0), (xc + h, BYF, BZ0), (xc + h, YB, BZ0), (xc - h, YB, BZ0),
                   (xc - h + ti, BYF + 0.007, BZ1), (xc + h - ti, BYF + 0.007, BZ1),
                   (xc + h - ti, YB, BZ1), (xc - h + ti, YB, BZ1)]
        key_verts.append(bm_verts8(bm, corners, mi=1))
    else:
        lb = keys[i - 1] if i > 0 and keys[i - 1]['black'] else None
        rb = keys[i + 1] if i < len(keys) - 1 and keys[i + 1]['black'] else None
        xa, xb = k['xl'] + GAP / 2, k['xr'] - GAP / 2
        ca = lb['xc'] + BW / 2 + GAP / 2 if lb else xa
        cb = rb['xc'] - BW / 2 - GAP / 2 if rb else xb
        pts = [(xa, YF), (xb, YF)]
        if rb:
            pts += [(xb, YS), (cb, YS)]
        pts += [(cb, YB), (ca, YB)]
        if lb:
            pts += [(ca, YS), (xa, YS)]
        key_verts.append(bm_prism(bm, pts, WZ0, WZ1, mi=0))
bm.verts.index_update()
key_idx = [[v.index for v in vs] for vs in key_verts]
keymesh = finish("Piano_Keys", bm, [IVORY, EBONY])

# red felt strip behind keys (under fallboard)
bm = bmesh.new()
bm_box(bm, -KB_HALF, KB_HALF, -0.452, -0.445, 0.70, 0.745)
felt = finish("Piano_KeyFelt", bm, [FELT_R])

# ------------------------------------------------------------------ fallboard / music desk
FB_X = ARM_X - 0.002
bm = bmesh.new()
bm_box(bm, -FB_X, FB_X, -0.447, -0.428, 0.746, 0.915)
fallboard = finish("Piano_Fallboard", bm, [LACQ])
bevel(fallboard, 0.004)

def logo(text, cap_h, z):
    """gold lettering on the fallboard, facing the player (converted to a mesh)."""
    cu = bpy.data.curves.new("tmp_logo", 'FONT')
    cu.body = text
    for fp in (r"C:\Windows\Fonts\timesbd.ttf", "/System/Library/Fonts/Supplemental/Times New Roman Bold.ttf"):
        try:
            cu.font = bpy.data.fonts.load(fp)
            break
        except Exception:
            pass
    cu.size = cap_h / 0.66
    cu.space_character = 1.55
    cu.align_x, cu.align_y = 'CENTER', 'CENTER'
    cu.extrude = 0.0004
    tmp = bpy.data.objects.new("tmp_logo", cu)
    coll.objects.link(tmp)
    dg_ = C.evaluated_depsgraph_get()
    dg_.update()
    me = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg_))
    bpy.data.objects.remove(tmp, do_unlink=True)
    font = cu.font
    bpy.data.curves.remove(cu)
    if font and font.users == 0 and font.filepath != "<builtin>":
        bpy.data.fonts.remove(font)
    me.transform(Matrix.Translation((0, -0.4478, z)) @ Matrix.Rotation(math.radians(90), 4, 'X'))
    me.name = "Piano_Logo"
    me.materials.append(GOLDL)
    o = bpy.data.objects.new("Piano_Logo", me)
    coll.objects.link(o)
    return o

logo_obj = logo("YAMAHA", 0.0125, 0.838)

# music desk: a flat panel with rounded top corners, leaning back on a low base
bm = bmesh.new()
DW, DH, DR = 0.36, 0.265, 0.035
dpts = [(-DW, 0.0), (DW, 0.0)]
dpts += [(DW - DR + DR * math.cos(math.radians(t)), DH - DR + DR * math.sin(math.radians(t))) for t in range(0, 91, 15)]
dpts += [(-DW + DR - DR * math.sin(math.radians(t)), DH - DR + DR * math.cos(math.radians(t))) for t in range(0, 91, 15)]
bm_prism(bm, dpts, 0.0, 0.014)
bm_box(bm, -DW, DW, 0.0, 0.012, 0.014, 0.036)                      # ledge the music rests on
bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(72), 3, 'X'))
bmesh.ops.translate(bm, verts=bm.verts, vec=(0, -0.335, 0.972))
bm_box(bm, -0.40, 0.40, -0.40, -0.21, 0.957, 0.972)
desk = finish("Piano_MusicDesk", bm, [LACQ])
bevel(desk, 0.003)

# ------------------------------------------------------------------ interior
GAP_Y0, GAP_Y1 = -0.185, -0.085      # the hammers come up through this gap, in front of the dampers
bm = bmesh.new()
bm_box(bm, -0.66, 0.66, -0.40, -0.20, 0.835, 0.856)                 # pin block under the plate web
bm_box(bm, -ARM_X, ARM_X, GAP_Y1, GAP_Y1 + 0.02, RIM_STEP, 0.80)    # belly rail under the soundboard edge
bm_box(bm, -ARM_X, ARM_X, -0.30, GAP_Y1, RIM_STEP, 0.70)            # action bed
finish("Piano_ActionFrame", bm, [DARKW])

bm = bmesh.new()
sb = clip_y(INNER_POLY, GAP_Y1, True)
bm.faces.new([bm.verts.new((x, y, 0.80)) for x, y in ccw(sb)])
soundboard = finish("Piano_Soundboard", bm, [SPRUCE])

bm = bmesh.new()
bm_prism(bm, clip_y(clip_y(PLATE_POLY, -0.32, True), GAP_Y0, False), 0.855, 0.868)     # pin-block web
bm_prism(bm, clip_y(PLATE_POLY, GAP_Y1, True), 0.855, 0.868)
plate = finish("Piano_Plate", bm, [PLATEM])
cutters = []
holes = [(-0.47, 0.42, 0.085), (-0.13, 0.30, 0.085), (0.19, 0.22, 0.075), (-0.46, 0.80, 0.075),
         (-0.14, 0.66, 0.07), (0.43, 0.06, 0.05)]
for hx, hy, hr in holes:
    bm = bmesh.new()
    bm_cyl(bm, (hx, hy, 0.82), (hx, hy, 0.90), hr, 32)
    cutters.append(finish("tmp_cutter", bm, []))
for c in cutters:
    md = plate.modifiers.new("Hole", 'BOOLEAN')
    md.operation = 'DIFFERENCE'
    md.object = c
    md.solver = 'EXACT'
dg = C.evaluated_depsgraph_get()
dg.update()
baked = bpy.data.meshes.new_from_object(plate.evaluated_get(dg))
old_me = plate.data
plate.modifiers.clear()
plate.data = baked
baked.name = "Piano_Plate"
bpy.data.meshes.remove(old_me)
for c in cutters:
    bpy.data.objects.remove(c, do_unlink=True)
for p in plate.data.polygons:
    p.use_smooth = True
bevel(plate, 0.003, 2)

# plate struts and the pin-block bar (raised, same gold casting), red felt across the strings
bm = bmesh.new()
bm_box(bm, -0.645, 0.645, -0.31, -0.215, 0.866, 0.893)
for sx in (-0.29, 0.03, 0.31, 0.50):
    ye = ymax_at(PLATE_POLY, sx) - 0.015
    bm_box(bm, sx - 0.016, sx + 0.016, -0.22, ye, 0.866, 0.899)
struts = finish("Piano_PlateStruts", bm, [PLATEM])
bevel(struts, 0.005, 3)
bm = bmesh.new()
bm_box(bm, -0.63, 0.63, -0.205, -0.19, 0.884, 0.8885)
finish("Piano_StringFelt", bm, [FELT_R])

# strings
def string_curve(name, segs, r, mat):
    cu = bpy.data.curves.new(name, 'CURVE')
    cu.dimensions = '3D'
    cu.bevel_depth = r
    cu.bevel_resolution = 1
    for a, b in segs:
        sp = cu.splines.new('POLY')
        sp.points.add(1)
        sp.points[0].co = (*a, 1)
        sp.points[1].co = (*b, 1)
    cu.materials.append(mat)
    o = bpy.data.objects.new(name, cu)
    coll.objects.link(o)
    return o

treble, bass, tbridge, bbridge, pins = [], [], [], [], []
x = -0.262
while x <= 0.632:
    ye = ymax_at(PLATE_POLY, x) - 0.05
    treble.append(((x, -0.24, 0.885), (x, ye, 0.885)))
    tbridge.append((x, ye - 0.07))
    pins.append((x, -0.27))
    x += 0.0105
x = -0.625
while x <= -0.285:
    xe = x + 0.30
    ye = ymax_at(PLATE_POLY, xe) - 0.06
    bass.append(((x, -0.22, 0.896), (xe, ye, 0.896)))
    bbridge.append((xe, ye - 0.08))
    pins.append((x, -0.25))
    x += 0.017
string_curve("Piano_Strings_Treble", treble, 0.0006, STEEL)
string_curve("Piano_Strings_Bass", bass, 0.0015, COPPER)

def bridge_curve(name, pts, z):
    cu = bpy.data.curves.new(name, 'CURVE')
    cu.dimensions = '3D'
    cu.bevel_depth = 0.009
    cu.bevel_resolution = 0
    sp = cu.splines.new('POLY')
    sp.points.add(len(pts) - 1)
    for p, (px, py) in zip(sp.points, pts):
        p.co = (px, py, z, 1)
    cu.materials.append(BRIDGW)
    o = bpy.data.objects.new(name, cu)
    coll.objects.link(o)
    return o

bridge_curve("Piano_Bridge_Treble", tbridge, 0.873)
bridge_curve("Piano_Bridge_Bass", bbridge, 0.882)

bm = bmesh.new()
for px, py in pins:
    bm_cyl(bm, (px, py, 0.866), (px, py, 0.902), 0.0032, 8)
finish("Piano_TuningPins", bm, [STEEL])

# dampers: one per key (the top octave and a half has none), resting on the strings just behind the
# hammers. Each lifts with its key; the sustain pedal lifts them all.
HAM_X = lambda i: -0.618 + i * (1.243 / 87)
DAMP_LIFT, DAMP_KEYS = 0.008, 72
dampers = []
bm = bmesh.new()
damp_verts = []
for i, k in enumerate(keys[:DAMP_KEYS]):
    dx = HAM_X(i)
    zs = 0.8975 if dx < -0.275 else 0.8856                           # top of the string
    vs = bm_box(bm, dx - 0.0045, dx + 0.0045, -0.065, -0.035, zs, zs + 0.016, mi=0)
    vs += bm_box(bm, dx - 0.004, dx + 0.004, -0.06, -0.04, zs + 0.016, zs + 0.041, mi=1)
    damp_verts.append(vs)
    dampers.append(dict(bone="Damper_%03d_%s" % (k['midi'], k['note']), midi=k['midi'], x=dx, z=zs))
bm.verts.index_update()
damp_idx = [[v.index for v in vs] for vs in damp_verts]
dampmesh = finish("Piano_Dampers", bm, [FELT_B, LACQ])

# ------------------------------------------------------------------ hammers
# One per key, bass (big) to treble (small). Each pivots on its flange under the pin block; the
# felt head rests 45 mm below its string and swings up through the gap to strike it.
HAM_YP, HAM_YS, HAM_BLOW = -0.262, -0.135, 0.045
hammers = []
bm = bmesh.new()
ham_verts = []
for i, k in enumerate(keys):
    f = 1.0 - i / 87.0
    hx = HAM_X(i)
    zs = (0.896 - 0.0015) if hx < -0.275 else (0.885 - 0.0006)       # underside of the string
    zt = zs - HAM_BLOW
    hh, fl, hw = 0.040 + 0.016 * f, 0.018 + 0.010 * f, 0.0046 + 0.0008 * f
    hf = 0.6 * hh
    zsh = zt - 0.8 * hh
    ys = HAM_YS
    vs = bm_box(bm, hx - 0.0028, hx + 0.0028, HAM_YP - 0.012, ys + 0.2 * fl, zsh - 0.003, zsh + 0.003, mi=1)   # shank
    mold = [(ys - 0.15 * fl, zt - hh), (ys + 0.15 * fl, zt - hh), (ys + 0.24 * fl, zt - 0.5 * hf), (ys - 0.24 * fl, zt - 0.5 * hf)]
    vs += bm_prism_x(bm, mold, hx - hw * 0.85, hx + hw * 0.85, mi=1)
    felt_p = [(ys - 0.30 * fl, zt - hf), (ys + 0.30 * fl, zt - hf), (ys + 0.50 * fl, zt - 0.55 * hf),
              (ys + 0.33 * fl, zt - 0.18 * hf), (ys + 0.12 * fl, zt - 0.02 * hf), (ys - 0.12 * fl, zt - 0.02 * hf),
              (ys - 0.33 * fl, zt - 0.18 * hf), (ys - 0.50 * fl, zt - 0.55 * hf)]
    vs += bm_prism_x(bm, felt_p, hx - hw, hx + hw, mi=0)
    ham_verts.append(vs)
    # angle that lifts the crown of the felt by the blow distance
    ry, rz = ys - HAM_YP, zt - zsh
    lo, hi = 0.0, 0.9
    for _ in range(40):
        a = (lo + hi) / 2
        if ry * math.sin(a) + rz * (math.cos(a) - 1) < HAM_BLOW:
            lo = a
        else:
            hi = a
    hammers.append(dict(bone="Hammer_%03d_%s" % (k['midi'], k['note']), midi=k['midi'], x=hx, z=zsh, angle=a))
bm.verts.index_update()
ham_idx = [[v.index for v in vs] for vs in ham_verts]
hammesh = finish("Piano_Hammers", bm, [FELT_W, HAMWD])

# ------------------------------------------------------------------ lid, flap, prop, hinges
LID_Z0, LID_Z1 = RIM_Z1, RIM_Z1 + 0.02
FLAP_Y = -0.15
lid_path = offset_path(OUT_PATH, -0.008)
lid_path[0] = (lid_path[0][0], FRONT_Y - 0.008)
lid_path[-1] = (lid_path[-1][0], FRONT_Y - 0.008)
LID_POLY = ccw(lid_path)
HINGE_X = min(p[0] for p in LID_POLY)

bm = bmesh.new()
bm_prism(bm, clip_y(LID_POLY, FLAP_Y + 0.001, True), LID_Z0, LID_Z1)
lid = finish("Piano_Lid", bm, [LACQ])
bevel(lid, 0.004)
bm = bmesh.new()
bm_prism(bm, clip_y(LID_POLY, FLAP_Y - 0.001, False), LID_Z0, LID_Z1)
flap = finish("Piano_LidFlap", bm, [LACQ])
bevel(flap, 0.004)

LID_OPEN = math.radians(40)
PROP_Y, PROP_S = 0.24, 1.22          # the long prop leans back from the treble-side rim
prop_base = Vector((HALF_W - RIM_T / 2, -0.10, RIM_Z1 + 0.005))
prop_top = Vector((HINGE_X + PROP_S * math.cos(LID_OPEN) + 0.02 * math.sin(LID_OPEN), PROP_Y,
                   LID_Z1 + PROP_S * math.sin(LID_OPEN) - 0.02 * math.cos(LID_OPEN)))
bm = bmesh.new()
bm_cyl(bm, prop_base, prop_top, 0.011, 12, mi=0)
bm_cyl(bm, prop_base - Vector((0, 0, 0.004)), prop_base + Vector((0, 0, 0.02)), 0.018, 16, mi=1)
_d = (prop_top - prop_base).normalized()
bm_cyl(bm, prop_top - _d * 0.012, prop_top + _d * 0.012, 0.022, 16, mi=1)        # brass cup under the lid
prop = finish("Piano_LidProp", bm, [LACQ, BRASS])

bm = bmesh.new()
for hy in (0.02, 0.72):
    bm_box(bm, HINGE_X - 0.006, HINGE_X + 0.012, hy - 0.03, hy + 0.03, LID_Z0 - 0.02, LID_Z1 - 0.004)
hinges = finish("Piano_LidHinges", bm, [BRASS])

# ------------------------------------------------------------------ bench
bm = bmesh.new()
BY0, BY1 = -1.27, -0.93
for bx in (-0.34, 0.34):
    for by in (BY0 + 0.03, BY1 - 0.03):
        vs = bm_box(bm, bx - 0.024, bx + 0.024, by - 0.024, by + 0.024, 0.0, 0.40)
        for v in vs[:4]:
            v.co.x = bx + (v.co.x - bx) * 0.7
            v.co.y = by + (v.co.y - by) * 0.7
bm_box(bm, -0.37, 0.37, BY0, BY1, 0.40, 0.47)                       # apron
bm_box(bm, -0.36, 0.36, BY0 + 0.01, BY1 - 0.01, 0.47, 0.515, mi=1)  # cushion
bench = finish("Piano_Bench", bm, [LACQ, VELVET])
bevel(bench, 0.008, 4)

# ------------------------------------------------------------------ widgets
def widget(name, hw, y0, y1):
    bm = bmesh.new()
    vs = [bm.verts.new(c) for c in [(-hw, y0, 0), (hw, y0, 0), (hw, y1, 0), (-hw, y1, 0)]]
    for i in range(4):
        bm.edges.new((vs[i], vs[(i + 1) % 4]))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    wcoll.objects.link(o)
    return o

KEY_LEN = -YF
WGT_W = widget("WGT_KeyWhite", 0.0105 / KEY_LEN, -YB / KEY_LEN, 1.0)
WGT_B = widget("WGT_KeyBlack", 0.0062 / KEY_LEN, -YB / KEY_LEN, -BYF / KEY_LEN)
wcoll.hide_viewport = True
wcoll.hide_render = True

# ------------------------------------------------------------------ armature
arm_data = bpy.data.armatures.new("Piano_Rig")
arm = bpy.data.objects.new("Piano_Rig", arm_data)
coll.objects.link(arm)
arm.show_in_front = True
for o in C.view_layer.objects:
    o.select_set(False)
C.view_layer.objects.active = arm
arm.select_set(True)

bc_keys = arm_data.collections.new("Keys")
bc_ped = arm_data.collections.new("Pedals")
bc_case = arm_data.collections.new("Case")
bc_ham = arm_data.collections.new("Hammers")
bc_damp = arm_data.collections.new("Dampers")

bpy.ops.object.mode_set(mode='EDIT')
eb = arm_data.edit_bones
signs = {}

def new_bone(name, head, tail, parent=None, bcoll=None):
    b = eb.new(name)
    b.head, b.tail, b.roll = head, tail, 0.0
    if parent:
        b.parent = eb[parent]
    if bcoll:
        bcoll.assign(b)
    return b

def sign_for(b, axis, d, want):
    ax = b.matrix.to_3x3().col[axis].normalized()
    return 1.0 if ax.cross(Vector(d)).dot(Vector(want)) > 0 else -1.0

new_bone("Root", (0, -0.9, 0), (0, -0.4, 0), bcoll=bc_case)
for k in keys:
    z = BZ1 if k['black'] else WZ1
    b = new_bone(k['bone'], (k['xc'], 0.0, z), (k['xc'], YF, z), "Root", bc_keys)
    signs[k['bone']] = sign_for(b, 0, (0, -1, 0), (0, 0, -1))
for h in hammers:
    b = new_bone(h['bone'], (h['x'], HAM_YP, h['z']), (h['x'], HAM_YS, h['z']), "Root", bc_ham)
    signs[h['bone']] = sign_for(b, 0, (0, 1, 0), (0, 0, 1))
for d in dampers:                                   # bone points up: its local Y is the lift
    new_bone(d['bone'], (d['x'], -0.05, d['z']), (d['x'], -0.05, d['z'] + 0.05), "Root", bc_damp)
for name, px in PEDALS:
    b = new_bone(name, (px, -0.24, PED_Z), (px, -0.44, PED_Z), "Root", bc_ped)
    signs[name] = sign_for(b, 0, (0, -1, 0), (0, 0, -1))
b = new_bone("Lid", (HINGE_X, FRONT_Y, LID_Z1), (HINGE_X, 1.1, LID_Z1), "Root", bc_case)
signs["Lid"] = sign_for(b, 1, (1, 0, 0), (0, 0, 1))
b = new_bone("Lid_Flap", (HINGE_X, FLAP_Y, LID_Z1), (-HINGE_X, FLAP_Y, LID_Z1), "Lid", bc_case)
signs["Lid_Flap"] = sign_for(b, 1, (0, -1, 0), (0, 0, 1))
new_bone("Lid_Prop", tuple(prop_base), tuple(prop_top), "Root", bc_case)
b = new_bone("Fallboard", (-FB_X, -0.447, 0.746), (FB_X, -0.447, 0.746), "Root", bc_case)
signs["Fallboard"] = sign_for(b, 1, (0, 0, 1), (0, -1, 0))
bpy.ops.object.mode_set(mode='OBJECT')

# ------------------------------------------------------------------ binding
def parent_bone(o, bname):
    bb = arm_data.bones[bname]
    pm = arm.matrix_world @ bb.matrix_local @ Matrix.Translation((0, bb.length, 0))
    o.parent = arm
    o.parent_type = 'BONE'
    o.parent_bone = bname
    o.matrix_parent_inverse = pm.inverted()

def skin(o, groups):
    o.parent = arm
    for gname, idx in groups:
        vg = o.vertex_groups.new(name=gname)
        vg.add(idx, 1.0, 'REPLACE')
    md = o.modifiers.new("Armature", 'ARMATURE')
    md.object = arm

skin(keymesh, [(k['bone'], idx) for k, idx in zip(keys, key_idx)])
bevel(keymesh, 0.0008, 2, 30)
skin(hammesh, [(h['bone'], idx) for h, idx in zip(hammers, ham_idx)])
skin(dampmesh, [(d['bone'], idx) for d, idx in zip(dampers, damp_idx)])
skin(pedals, [(n, ped_idx[n]) for n, _ in PEDALS])
bevel(pedals, 0.0015, 2)

parent_bone(lid, "Lid")
parent_bone(hinges, "Root")
parent_bone(flap, "Lid_Flap")
parent_bone(prop, "Lid_Prop")
parent_bone(fallboard, "Fallboard")
parent_bone(logo_obj, "Fallboard")
for o in coll.objects:
    if o.parent is None and o is not arm and o.name != "Piano_Bench":
        parent_bone(o, "Root")

# ------------------------------------------------------------------ pose setup
KEY_PRESS = math.atan(0.010 / KEY_LEN)   # 10 mm key dip at the front edge
PEDAL_PRESS = math.radians(9)

def setup_pb(name, axis, lo, hi, shape=None):
    p = arm.pose.bones[name]
    p.rotation_mode = 'XYZ'
    p.lock_location = (True, True, True)
    p.lock_scale = (True, True, True)
    p.lock_rotation = tuple(i != axis for i in range(3))
    c = p.constraints.new('LIMIT_ROTATION')
    c.owner_space = 'LOCAL'
    c.use_limit_x = c.use_limit_y = c.use_limit_z = True
    mins, maxs = [0, 0, 0], [0, 0, 0]
    mins[axis], maxs[axis] = min(lo, hi), max(lo, hi)
    c.min_x, c.min_y, c.min_z = mins
    c.max_x, c.max_y, c.max_z = maxs
    if shape:
        p.custom_shape = shape
    return p

for k in keys:
    setup_pb(k['bone'], 0, 0.0, signs[k['bone']] * KEY_PRESS, WGT_B if k['black'] else WGT_W)
    arm.pose.bones[k['bone']]["midi_note"] = k['midi']
for h in hammers:
    setup_pb(h['bone'], 0, 0.0, signs[h['bone']] * h['angle'])
    arm.pose.bones[h['bone']]["midi_note"] = h['midi']
    arm.pose.bones[h['bone']]["strike_angle"] = signs[h['bone']] * h['angle']     # rest = 0, at the string = this
for d in dampers:
    p = arm.pose.bones[d['bone']]
    p.rotation_mode = 'XYZ'
    p.lock_rotation = (True, True, True)
    p.lock_scale = (True, True, True)
    p.lock_location = (True, False, True)
    c = p.constraints.new('LIMIT_LOCATION')
    c.owner_space = 'LOCAL'
    c.use_min_y = c.use_max_y = True
    c.min_y, c.max_y = 0.0, DAMP_LIFT
    p["midi_note"] = d['midi']
    p["lift"] = DAMP_LIFT                           # location.y: 0 = on the string, this = fully lifted
bc_ham.is_visible = False
bc_damp.is_visible = False
for name, _ in PEDALS:
    setup_pb(name, 0, 0.0, signs[name] * PEDAL_PRESS)
setup_pb("Lid", 1, 0.0, signs["Lid"] * math.radians(50))
setup_pb("Lid_Flap", 1, 0.0, signs["Lid_Flap"] * math.pi)
setup_pb("Fallboard", 1, 0.0, signs["Fallboard"] * math.radians(90))

# store press angles so animators/scripts can use them
arm["key_press_angle"] = signs[keys[0]['bone']] * KEY_PRESS
arm["pedal_press_angle"] = signs["Pedal_Sustain"] * PEDAL_PRESS

pb = arm.pose.bones
pb["Lid"].rotation_euler[1] = signs["Lid"] * LID_OPEN
pb["Lid_Flap"].rotation_euler[1] = signs["Lid_Flap"] * math.pi

C.view_layer.update()
print("built: keys", len(keys), "| bones", len(arm_data.bones),
      "| signs", signs[keys[0]['bone']], signs["Lid"], signs["Fallboard"])
