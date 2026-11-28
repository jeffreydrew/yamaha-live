# Concert-stage set for the grand piano: dark tiled stage, velvet drapes, green/gold banners,
# floor haze, and a theatrical light rig in the Rohan banner palette (green, gold, cream, crimson).
# Re-runnable: rebuilds everything in the "Stage" collection.
import bpy, math
from mathutils import Vector

GREEN = (0.03, 0.42, 0.14); GOLD = (1.0, 0.62, 0.16); CREAM = (1.0, 0.90, 0.72); CRIMSON = (0.85, 0.05, 0.03)
sc = bpy.context.scene

coll = bpy.data.collections.get("Stage")
if coll:
    for o in list(coll.objects):
        bpy.data.objects.remove(o, do_unlink=True)
else:
    coll = bpy.data.collections.new("Stage")
    sc.collection.children.link(coll)

# old generic lights off (kept, just disabled)
for n in ("Light", "Piano_KeyLight", "Piano_RimLight"):
    o = bpy.data.objects.get(n)
    if o:
        o.hide_render = True
        o.hide_viewport = True

def link(o):
    coll.objects.link(o)
    return o

def principled(mat):
    return next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")

def new_mat(name):
    m = bpy.data.materials.get(name)
    if m:
        bpy.data.materials.remove(m)
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    return m

# ------------------------------------------------------------------ world: black with a breath of green
w = sc.world
w.use_nodes = True
bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")
bg.inputs[0].default_value = (0.0015, 0.004, 0.002, 1)
bg.inputs[1].default_value = 1.0

# ------------------------------------------------------------------ stage floor: large dark tiles, glossy
m = new_mat("Stage_Floor")
nt = m.node_tree; P = principled(m)
br = nt.nodes.new("ShaderNodeTexBrick")
br.offset = 0.0
br.inputs["Scale"].default_value = 1.0
br.inputs["Color1"].default_value = (0.045, 0.05, 0.048, 1)
br.inputs["Color2"].default_value = (0.03, 0.036, 0.033, 1)
br.inputs["Mortar"].default_value = (0.008, 0.009, 0.008, 1)
br.inputs["Mortar Size"].default_value = 0.006
br.inputs["Brick Width"].default_value = 1.2
br.inputs["Row Height"].default_value = 1.2
tc = nt.nodes.new("ShaderNodeTexCoord")
nt.links.new(tc.outputs["Object"], br.inputs["Vector"])
nt.links.new(br.outputs["Color"], P.inputs["Base Color"])
nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 3.0
rr = nt.nodes.new("ShaderNodeMapRange")
rr.inputs[3].default_value = 0.18; rr.inputs[4].default_value = 0.42
nt.links.new(nz.outputs["Fac"], rr.inputs[0]); nt.links.new(rr.outputs[0], P.inputs["Roughness"])
bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, 0))
floor = bpy.context.active_object; floor.name = "Stage_Floor"
floor.data.materials.append(m)
for c in floor.users_collection:
    c.objects.unlink(floor)
link(floor)

# ------------------------------------------------------------------ velvet drapes behind (folded)
m = new_mat("Stage_Velvet")
P = principled(m)
P.inputs["Base Color"].default_value = (0.006, 0.03, 0.012, 1)
P.inputs["Roughness"].default_value = 0.85
for k in ("Sheen Weight", "Sheen"):
    if k in P.inputs:
        P.inputs[k].default_value = 0.8
        break
if "Sheen Tint" in P.inputs:
    try:
        P.inputs["Sheen Tint"].default_value = (0.3, 0.8, 0.4, 1)
    except Exception:
        pass
me = bpy.data.meshes.new("Stage_Drape")
verts, faces = [], []
NX, NZ, W, H = 240, 2, 22.0, 9.0
for i in range(NX + 1):
    x = -W / 2 + W * i / NX
    y = 0.18 * math.sin(x * 5.2) + 0.07 * math.sin(x * 13.1 + 1.0)
    for j in range(NZ + 1):
        verts.append((x, y, H * j / NZ))
for i in range(NX):
    for j in range(NZ):
        a = i * (NZ + 1) + j
        faces.append((a, a + NZ + 1, a + NZ + 2, a + 1))
me.from_pydata(verts, [], faces)
for p in me.polygons:
    p.use_smooth = True
me.materials.append(m)
drape = link(bpy.data.objects.new("Stage_Drape", me))
drape.location = (0, 6.5, 0)

# ------------------------------------------------------------------ banners: green field, gold trim, crimson sun
def banner_image():
    import numpy as np
    name = "Rohan_Banner_Tex"
    img = bpy.data.images.get(name)
    if img:
        bpy.data.images.remove(img)
    Wp, Hp = 512, 1280
    y, x = np.mgrid[0:Hp, 0:Wp].astype(np.float32)
    rgb = np.zeros((Hp, Wp, 3), np.float32)
    rgb[:] = (0.035, 0.20, 0.09)                                    # field
    edge = np.minimum.reduce([x, Wp - 1 - x, y, Hp - 1 - y])
    rgb[edge < 34] = (0.32, 0.20, 0.06)                             # outer gold
    band = (edge >= 34) & (edge < 70)
    rgb[band] = (0.05, 0.22, 0.10)                                  # ornament band
    rgb[(edge >= 70) & (edge < 76)] = (0.45, 0.30, 0.08)            # inner gold rule
    # knotwork-ish band: interlaced sine strands + crimson dots
    s = (x + y) * 0.12
    strand = band & ((np.abs(np.sin(s) * 13 - (edge - 52)) < 2.2) | (np.abs(np.sin(s + np.pi) * 13 - (edge - 52)) < 2.2))
    rgb[strand] = (0.50, 0.34, 0.10)
    dots = band & (np.abs(edge - 52) < 4) & (np.abs(np.sin(s * 0.5)) < 0.15)
    rgb[dots] = (0.55, 0.03, 0.02)
    # sunburst emblem
    cx, cy = Wp / 2, Hp * 0.60
    dx, dy = x - cx, y - cy
    r = np.hypot(dx, dy); th = np.arctan2(dy, dx)
    rays = 120 + 45 * (0.5 + 0.5 * np.cos(th * 16)) ** 3
    flame = (r < rays) & (r > 70)
    rgb[flame] = (0.45, 0.30, 0.08)
    inner = flame & (r > 82) & (r < rays - 14) & (np.cos(th * 16) > 0.2)
    rgb[inner] = (0.50, 0.03, 0.02)
    disc = r < 70
    rgb[disc] = (0.50, 0.33, 0.09)
    rgb[disc & (r < 52) & (np.abs(np.sin(th * 8)) > 0.6)] = (0.55, 0.04, 0.02)
    # tongue/fringe at the bottom: swallow-tail notch handled by geometry
    img = bpy.data.images.new(name, Wp, Hp, alpha=False)
    rgba = np.dstack([rgb, np.ones((Hp, Wp), np.float32)])
    img.pixels.foreach_set(rgba.ravel())
    img.pack()
    return img

img = banner_image()
m = new_mat("Stage_Banner")
nt = m.node_tree; P = principled(m)
tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = img
nt.links.new(tex.outputs["Color"], P.inputs["Base Color"])
P.inputs["Roughness"].default_value = 0.7
for k in ("Sheen Weight", "Sheen"):
    if k in P.inputs:
        P.inputs[k].default_value = 0.5
        break

def banner(name, x, y, rot_z):
    me = bpy.data.meshes.new(name)
    BW, BH, NXb, NYb = 1.5, 3.75, 16, 30
    verts, faces, uvs = [], [], []
    for j in range(NYb + 1):
        v = j / NYb
        for i in range(NXb + 1):
            u = i / NXb
            px = (u - 0.5) * BW
            pz = -BH * (1 - v)
            py = 0.06 * math.sin(u * math.pi * 3 + v * 2) * (1 - v)   # cloth ripple
            if j == 0:                                                # swallow-tail bottom
                pz += 0.35 * (1 - abs(u - 0.5) * 2)
            verts.append((px, py, pz)); uvs.append((u, v))
    for j in range(NYb):
        for i in range(NXb):
            a = j * (NXb + 1) + i
            faces.append((a, a + 1, a + NXb + 2, a + NXb + 1))
    me.from_pydata(verts, [], faces)
    uvl = me.uv_layers.new()
    for poly in me.polygons:
        poly.use_smooth = True
        for li in poly.loop_indices:
            uvl.data[li].uv = uvs[me.loops[li].vertex_index]
    me.materials.append(m)
    o = link(bpy.data.objects.new(name, me))
    o.location = (x, y, 4.7)
    o.rotation_euler = (0, 0, rot_z)
    # gold pole
    bpy.ops.mesh.primitive_cylinder_add(radius=0.025, depth=1.75, location=(x, y, 4.72),
                                        rotation=(0, math.pi / 2, rot_z))
    pole = bpy.context.active_object; pole.name = name + "_Pole"
    for c in pole.users_collection:
        c.objects.unlink(pole)
    link(pole)
    pm = bpy.data.materials.get("Stage_GoldPole") or new_mat("Stage_GoldPole")
    pp = principled(pm)
    pp.inputs["Base Color"].default_value = (0.9, 0.6, 0.22, 1)
    pp.inputs["Metallic"].default_value = 1.0; pp.inputs["Roughness"].default_value = 0.3
    pole.data.materials.append(pm)
    return o

banner("Stage_Banner_L", -3.3, 5.6, math.radians(12))
banner("Stage_Banner_R", 3.3, 5.6, math.radians(-12))
banner("Stage_Banner_C", 0.0, 6.1, 0.0)

# ------------------------------------------------------------------ haze: thin room haze + floor fog
m = new_mat("Stage_Haze")
nt = m.node_tree
for n in list(nt.nodes):
    if n.type != "OUTPUT_MATERIAL":
        nt.nodes.remove(n)
out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
pv = nt.nodes.new("ShaderNodeVolumePrincipled")
pv.inputs["Color"].default_value = (0.85, 0.90, 0.86, 1)
pv.inputs["Anisotropy"].default_value = 0.45
tc = nt.nodes.new("ShaderNodeTexCoord")
sep = nt.nodes.new("ShaderNodeSeparateXYZ"); nt.links.new(tc.outputs["Object"], sep.inputs[0])
nz = nt.nodes.new("ShaderNodeTexNoise"); nz.noise_dimensions = '4D'
nz.inputs["Scale"].default_value = 0.9; nz.inputs["Detail"].default_value = 3.0
tv = nt.nodes.new("ShaderNodeValue"); d = tv.outputs[0].driver_add("default_value"); d.driver.expression = "frame/240"
nt.links.new(tv.outputs[0], nz.inputs["W"]); nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
low = nt.nodes.new("ShaderNodeMapRange")          # fog hugs the floor (local z: box spans -1..1 -> 0..4 m)
low.inputs[1].default_value = -1.0; low.inputs[2].default_value = -0.55
low.inputs[3].default_value = 1.0; low.inputs[4].default_value = 0.0
low.interpolation_type = 'SMOOTHSTEP'
nt.links.new(sep.outputs[2], low.inputs[0])
patch = nt.nodes.new("ShaderNodeMapRange")
patch.inputs[1].default_value = 0.35; patch.inputs[2].default_value = 0.7
nt.links.new(nz.outputs["Fac"], patch.inputs[0])
mul = nt.nodes.new("ShaderNodeMath"); mul.operation = 'MULTIPLY'
nt.links.new(low.outputs[0], mul.inputs[0]); nt.links.new(patch.outputs[0], mul.inputs[1])
dens = nt.nodes.new("ShaderNodeMath"); dens.operation = 'MULTIPLY_ADD'
nt.links.new(mul.outputs[0], dens.inputs[0])
dens.inputs[1].default_value = 0.35               # floor fog
dens.inputs[2].default_value = 0.008              # room haze (makes beams visible)
nt.links.new(dens.outputs[0], pv.inputs["Density"])
nt.links.new(pv.outputs[0], out.inputs["Volume"])
bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 0.8, 2.0))
haze = bpy.context.active_object; haze.name = "Stage_Haze"
haze.scale = (8, 7, 2)
haze.data.materials.append(m)
for c in haze.users_collection:
    c.objects.unlink(haze)
link(haze)
haze.visible_shadow = False

# ------------------------------------------------------------------ light rig
def spot(name, loc, target, color, power, size_deg, blend=0.3, radius=0.08, shadow=True, vol=1.0):
    ld = bpy.data.lights.get(name)
    if ld:
        bpy.data.lights.remove(ld)
    ld = bpy.data.lights.new(name, 'SPOT')
    ld.color = color; ld.energy = power
    ld.spot_size = math.radians(size_deg); ld.spot_blend = blend
    ld.shadow_soft_size = radius; ld.use_shadow = shadow
    try:
        ld.volume_factor = vol
    except Exception:
        pass
    o = link(bpy.data.objects.new(name, ld))
    o.location = loc
    o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    return o

def point(name, loc, color, power, radius=0.2):
    ld = bpy.data.lights.get(name)
    if ld:
        bpy.data.lights.remove(ld)
    ld = bpy.data.lights.new(name, 'POINT')
    ld.color = color; ld.energy = power; ld.shadow_soft_size = radius
    o = link(bpy.data.objects.new(name, ld))
    o.location = loc
    return o

# main follow-spot: hard-ish cream pool around piano and bench (like the reference)
spot("Spot_Key_Cream", (1.2, -3.2, 7.5), (0.0, 0.1, 0.0), (1.0, 0.92, 0.80), 12000, 34, 0.35, 0.12)
# green back-lights from high behind: rim the lid & case, paint beams in the haze
spot("Spot_Back_Green_L", (-3.5, 5.0, 6.5), (-0.2, 0.3, 0.6), GREEN, 5000, 30, 0.5, 0.2)
spot("Spot_Back_Green_R", (3.8, 4.5, 6.8), (0.3, 0.5, 0.8), GREEN, 5000, 30, 0.5, 0.2)
# gold side-light: warms the case curve and the lid underside
spot("Spot_Side_Gold", (4.5, -0.5, 2.2), (0.0, 0.6, 1.1), GOLD, 1800, 28, 0.6, 0.3)
# soft cream key-light on the keyboard from the audience side
spot("Spot_Keys_Cream", (2.0, -3.5, 2.6), (0.0, -0.5, 0.75), CREAM, 260, 18, 0.7, 0.4)
# banner washes (gold) and a green cyc wash on the drape
spot("Spot_Banner_L", (-2.0, 1.0, 1.0), (-3.3, 5.6, 2.9), GOLD, 5000, 42, 0.7, 0.2, vol=0.3)
spot("Spot_Banner_R", (2.0, 1.0, 1.0), (3.3, 5.6, 2.9), GOLD, 5000, 42, 0.7, 0.2, vol=0.3)
spot("Spot_Banner_C", (0.0, 2.6, 0.4), (0.0, 6.1, 2.9), GOLD, 3500, 42, 0.7, 0.2, vol=0.3)
spot("Spot_Drape_Green", (0.0, 1.0, 8.0), (0.0, 6.5, 0.5), GREEN, 2500, 70, 0.8, 0.5, shadow=False, vol=0.2)
# crimson floor glow far back (like the stage practical in the reference)
point("Glow_Crimson_Floor", (2.2, 4.2, 0.05), CRIMSON, 120, 0.1).data.volume_factor = 0.0
point("Glow_Crimson_Floor2", (-2.9, 2.8, 0.08), CRIMSON, 60, 0.1).data.volume_factor = 0.0

# ------------------------------------------------------------------ camera: low 3/4 audience view
cam = sc.camera
cam.location = (3.9, -4.6, 2.3)
cam.rotation_euler = (Vector((-0.3, 0.9, 1.25)) - cam.location).to_track_quat('-Z', 'Y').to_euler()
cam.data.lens = 32
cam.data.dof.use_dof = True
cam.data.dof.focus_distance = (Vector((0.0, -0.4, 0.8)) - cam.location).length
cam.data.dof.aperture_fstop = 2.8

# ------------------------------------------------------------------ render look
ee = sc.eevee
for a, v in (("volumetric_tile_size", '4'), ("volumetric_samples", 96), ("volumetric_end", 30.0),
             ("use_volumetric_shadows", True), ("volumetric_shadow_samples", 32),
             ("use_raytracing", True), ("taa_render_samples", 64)):
    try:
        setattr(ee, a, v)
    except Exception as e:
        print("skip", a, e)
vs = sc.view_settings
try:
    vs.view_transform = 'AgX'
    vs.look = 'AgX - Punchy'
except Exception:
    pass
vs.exposure = 0.0
sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
print("stage built:", len(coll.objects), "objects")
