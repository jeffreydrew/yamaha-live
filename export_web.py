# Export a piece for the web player in web/ (three.js, see web/index.html).
#
#   blender.exe -b <song>_piano.blend --python export_web.py -- <song> [options]
#
# writes   web/piano.glb             the piano only (collection Grand_Piano + Piano_Rig), shared by all pieces
#          web/pieces/<song>.json    baked performance: key / hammer / damper / pedal keyframes and the wisps
#          web/pieces/<song>.<ext>   the soundtrack (a copy of <song>_piano_recording.<ext>)
#
# options  --title "Shown title"     default: the song name, capitalised
#          --no-glb                  only (re)write the piece, keep the existing web/piano.glb
#          --no-draco                write a plain .glb (about 8x larger; the default is Draco mesh
#                                    compression, which the page decodes with the vendored wasm decoder)
#          --audio-kbps N            re-encode the soundtrack to MP3 at N kbit/s instead of copying it
#
# The notes come from <song>_notes.json ({"duration", "notes": [[midi, on_s, off_s, vel]],
# "pedal": [[down_s, up_s]]}, seconds of the recording). The key motion is piano_engine.key_motion()
# (hammers: hammer_motion(), dampers: damper_motion()) and the wisps are piano_smoke.plan_puffs(), i.e. the very functions that animate the .blend, so the
# browser only has to interpolate. Audio time 0 is frame piano_engine.START_FRAME in Blender.
#
# This script changes the opened scene in memory only. It NEVER saves the .blend.
import bpy, sys, os, re, json, math, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import piano_engine as E
import piano_smoke as S

WEB = os.path.join(HERE, "web")
AUDIO_EXTS = (".mp3", ".m4a", ".ogg", ".opus", ".aac", ".flac", ".wav")
BLACK = (1, 3, 6, 8, 10)


def log(*a):
    print("[export_web]", *a)


# ------------------------------------------------------------------ the performance
def load_notes(song):
    path = os.path.join(HERE, song + "_notes.json")
    if not os.path.exists(path):
        raise SystemExit("export_web: %s not found (the web export needs <song>_notes.json)" % path)
    data = json.load(open(path))
    # the song script may drop transcription specks before it animates: use the same threshold
    min_note = 0.0
    src = os.path.join(HERE, "song_%s.py" % song)
    if os.path.exists(src):
        mm = re.search(r"^MIN_NOTE_S\s*=\s*([0-9.]+)", open(src, encoding="utf-8").read(), re.M)
        if mm:
            min_note = float(mm.group(1))
    notes = [tuple(n) for n in data["notes"] if n[2] - n[1] >= min_note]
    pedal = [tuple(p) for p in data.get("pedal", []) if p[1] - p[0] > 0.12]
    duration = float(data.get("duration") or max(n[2] for n in notes) + 3.0)
    return notes, pedal, duration, min_note


def pedal_motion(pedal, ped_angle, fps):
    """the pedal part of piano_engine.animate_keys(), on frames."""
    F = lambda s: E.START_FRAME + s * fps
    fr, val = [], []
    for a, b in sorted(pedal):
        a, b = F(a), F(b)
        if fr and a - 1.5 <= fr[-1]:
            val[-1] = ped_angle * 0.25
        else:
            fr.append(a - 2.0); val.append(0.0)
        fr += [a, max(a + 0.2, b - 1.5), b]
        val += [ped_angle, ped_angle, 0.0]
    cf, cv = [], []
    for f, v in zip(fr, val):
        if not cf or f > cf[-1] + 0.05:
            cf.append(f); cv.append(v)
    return cf, cv


def compare_with_blend(arm, curves):
    """how close the baked curves are to what is keyed in the .blend (information only)."""
    act = arm.animation_data.action if arm.animation_data else None
    if not act:
        return "the rig has no action in this .blend (nothing to compare with)"
    same = diff = 0
    worst = 0.0
    seen = set()
    for fc in E.all_fcurves(act):
        mm = re.match(r'pose\.bones\["(.+)"\]\.(rotation_euler|location)', fc.data_path)
        if not mm or fc.array_index != (0 if mm.group(2) == "rotation_euler" else 1) or mm.group(1) not in curves:
            continue
        seen.add(mm.group(1))
        fr, val = curves[mm.group(1)]
        kp = fc.keyframe_points
        if len(kp) != len(fr):
            diff += 1
            continue
        d = max((max(abs(k.co[0] - f), abs(k.co[1] - v)) for k, f, v in zip(kp, fr, val)), default=0.0)
        worst = max(worst, d)
        same += d < 1e-3
        diff += d >= 1e-3
    missing = len(set(curves) - seen)
    return "%d curves identical to the .blend, %d different, %d not keyed in the .blend (max deviation %.5f)" % (
        same, diff, missing, worst)


def bake_piece(song, title):
    sc = bpy.context.scene
    fps = sc.render.fps / sc.render.fps_base
    arm = bpy.data.objects["Piano_Rig"]
    key_angle, ped_angle = float(arm["key_press_angle"]), float(arm["pedal_press_angle"])
    notes, pedal, duration, min_note = load_notes(song)
    bones = {pb.get("midi_note"): pb for pb in arm.pose.bones if pb.name.startswith("Key_")}
    T = lambda f: (f - E.START_FRAME) / fps              # frame -> seconds of the recording
    hammer_b = {pb.get("midi_note"): pb for pb in arm.pose.bones if pb.name.startswith("Hammer_")}
    damper_b = {pb.get("midi_note"): pb for pb in arm.pose.bones if pb.name.startswith("Damper_")}
    per_key, skipped = {}, 0
    for (n, on, off, vel), sp in zip(notes, E.strike_speed(notes)):
        if n in bones:
            per_key.setdefault(int(n), []).append((E.START_FRAME + on * fps, E.START_FRAME + off * fps, vel, sp))
        else:
            skipped += 1

    def pack(fr, val, full):
        """[t_ms, value_permille, ...]; value 1000 = fully down."""
        out = []
        for f, v in zip(fr, val):
            out += [int(round(T(f) * 1000)), int(round(1000 * v / full))]
        return out

    curves, keys, puffs, hammers, key_curves = {}, {}, {}, {}, {}
    for n in sorted(per_key):
        fr, val = E.key_motion(per_key[n], key_angle, fps)
        curves[bones[n].name] = key_curves[n] = (fr, val)
        keys[str(n)] = pack(fr, val, key_angle)
        if n in hammer_b:
            ang = float(hammer_b[n]["strike_angle"])
            fr, val = E.hammer_motion(per_key[n], ang, fps)
            curves[hammer_b[n].name] = (fr, val)
            hammers[str(n)] = [round(ang, 5), pack(fr, val, ang)]
        flat = []
        for on, v, slot, seed in S.plan_puffs(per_key[n], fps):
            flat += [round(on - E.START_FRAME / fps, 3), round(v / 127.0, 3), int(slot),
                     round((n * 13.7 + seed) % 97, 2)]
        puffs[str(n)] = flat
    pfr, pval = pedal_motion(pedal, ped_angle, fps)
    curves["Pedal_Sustain"] = (pfr, pval)
    dampers = None
    if damper_b:
        (df, dv), played = E.damper_motion(key_curves, key_angle, pfr, pval, ped_angle)
        lift = float(next(iter(damper_b.values()))["lift"])
        for n, pb in damper_b.items():
            f, v = played.get(n, (df, dv))
            if len(f) > 2:
                curves[pb.name] = (f, v * lift)
        dampers = dict(lift=lift, notes=sorted(int(n) for n in damper_b), pedal=pack(df, dv, 1.0) if len(df) > 2 else [],
                       keys={str(n): pack(f, v, 1.0) for n, (f, v) in played.items() if n in damper_b})
    log("keys:", compare_with_blend(arm, curves))

    theme = S.THEMES.get(sc.get("smoke_theme", "rohan"), S.THEMES["rohan"])
    r3 = lambda c: [round(x, 4) for x in c]
    piece = dict(
        version=2, name=song, title=title, duration=round(duration, 3),
        keyPress=round(key_angle, 5), pedalPress=round(ped_angle, 5),
        keys=keys, pedal=pack(pfr, pval, ped_angle) if pfr else [],
        hammers=hammers,                                   # {midi: [strike angle, [t_ms, permille ...]]}
        dampers=dampers,                                   # lift 0..1000 permille of 'lift' metres
        smoke=dict(                                        # wisps: piano_smoke.puff_glow / puff_top / puff_tail
            slots=S.SLOTS, riseMax=S.RISE_MAX, fade=S.FADE_S, h0=S.H0, planeH=S.H, bright=S.BRIGHT,
            timeOffset=round(E.START_FRAME / fps, 4),      # Blender's shader clock = audio time + this
            white=[-0.56, 0.736], black=[-0.47, 0.75],     # y, z of a wisp's foot on the key (Blender axes)
            stops=[[a, r3(c)] for a, c in theme["stops"]], embers=[r3(c) for c in theme["embers"]],
            puffFields=["on_s", "vn", "slot", "seed"], puffs=puffs),
    )
    return piece, dict(notes=len(notes), out_of_range=skipped, keys=len(keys), pedal_spans=len(pedal),
                       hammers=len(hammers), dampers=len(damper_b),
                       puffs=sum(len(v) // 4 for v in puffs.values()), min_note_s=min_note)


# ------------------------------------------------------------------ audio
def export_audio(song, kbps):
    src = next((os.path.join(HERE, song + "_piano_recording" + e) for e in AUDIO_EXTS
                if os.path.exists(os.path.join(HERE, song + "_piano_recording" + e))), None)
    if not src:
        src = next((os.path.join(HERE, song + "_piano" + e) for e in AUDIO_EXTS
                    if os.path.exists(os.path.join(HERE, song + "_piano" + e))), None)
    if not src:
        raise SystemExit("export_web: no soundtrack found (%s_piano_recording.* or %s_piano.wav)" % (song, song))
    web_native = os.path.splitext(src)[1].lower() in (".mp3", ".m4a")
    if not kbps and web_native:
        dst = os.path.join(WEB, "pieces", song + os.path.splitext(src)[1].lower())
        shutil.copyfile(src, dst)
        return dst, "copied from " + os.path.basename(src)
    # re-encode with Blender's ffmpeg: MP3 plays everywhere, including Safari on iPhone
    kbps = kbps or 160
    sc = bpy.context.scene
    se = sc.sequence_editor or sc.sequence_editor_create()
    strips = se.strips if hasattr(se, "strips") else se.sequences
    for s in list(strips):
        s.mute = True
    strip = strips.new_sound("Web_Export_Audio", src, channel=max([s.channel for s in strips] + [0]) + 1, frame_start=1)
    sc.frame_start, sc.frame_end = 1, int(strip.frame_final_end)
    dst = os.path.join(WEB, "pieces", song + ".mp3")
    bpy.ops.sound.mixdown(filepath=dst, check_existing=False, container='MP3', codec='MP3',
                          format='S16', bitrate=int(kbps), relative_path=False)
    return dst, "re-encoded from %s at %d kbit/s" % (os.path.basename(src), kbps)


# ------------------------------------------------------------------ the model
def prepare_piano():
    """Everything here happens in memory only. Returns the objects to export."""
    sc = bpy.context.scene
    coll = bpy.data.collections["Grand_Piano"]
    arm = bpy.data.objects["Piano_Rig"]
    # keys up, pedals up, everything else (lid, fallboard ...) posed as it is in the scene
    sc.frame_set(1)
    arm.animation_data_clear()
    for pb in arm.pose.bones:
        if pb.name.startswith(("Key_", "Pedal_", "Hammer_", "Damper_")):
            pb.rotation_euler = (0, 0, 0)
            pb.rotation_quaternion = (1, 0, 0, 0)
            pb.location = (0, 0, 0)
    arm.data.pose_position = 'POSE'
    widgets = {pb.custom_shape for pb in arm.pose.bones if pb.custom_shape}
    objs = [o for o in coll.all_objects
            if o not in widgets and not o.hide_render and o.type in {'MESH', 'CURVE', 'SURFACE', 'FONT', 'ARMATURE'}]
    for lc in bpy.context.view_layer.layer_collection.children:      # make sure nothing is excluded
        _include(lc, coll)
    # curves (strings, bridges): fewer sides, then real meshes
    for o in [o for o in objs if o.type != 'MESH' and o.type != 'ARMATURE']:
        if o.type == 'CURVE':
            cu = o.data
            cu.bevel_resolution = 0 if "string" in o.name.lower() else min(cu.bevel_resolution, 1)
            cu.resolution_u = min(cu.resolution_u, 6)
            cu.render_resolution_u = 0
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    out = []
    for o in objs:
        if o.type in {'MESH', 'ARMATURE'}:
            out.append(o)
            continue
        me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
        if not len(me.polygons):
            continue
        new = bpy.data.objects.new(o.name + "_mesh", me)
        coll.objects.link(new)
        new.parent, new.parent_type, new.parent_bone = o.parent, o.parent_type, o.parent_bone
        new.matrix_parent_inverse = o.matrix_parent_inverse.copy()
        new.matrix_basis = o.matrix_basis.copy()
        out.append(new)
    # glTF has no procedural textures: a colour that comes from nodes becomes a plain colour
    uses_images = False
    for mat in {s.material for o in out for s in getattr(o, "material_slots", []) if s.material}:
        if not mat.node_tree:
            continue
        uses_images |= any(n.type == 'TEX_IMAGE' and n.image for n in mat.node_tree.nodes)
        bsdf = next((n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
        if not bsdf:
            continue
        for sock in bsdf.inputs:
            if sock.is_linked and sock.links[0].from_node.type != 'TEX_IMAGE' and sock.name != "Normal":
                colour = _flat_colour(sock.links[0].from_node) if sock.type == 'RGBA' else None
                mat.node_tree.links.remove(sock.links[0])
                if colour:
                    sock.default_value = colour
    bpy.context.view_layer.update()
    return out, uses_images


def _include(lc, coll):
    if lc.collection == coll or coll in lc.collection.children_recursive or lc.collection in coll.children_recursive:
        lc.exclude = False
        lc.hide_viewport = False
        lc.collection.hide_viewport = False
    for c in lc.children:
        _include(c, coll)


def _flat_colour(node, depth=0):
    """a representative colour for a procedural node chain: the mean of its colour ramps / RGB inputs."""
    cols = []
    def walk(n, d):
        if d > 6:
            return
        if n.type == 'VALTORGB':
            cols.extend(tuple(e.color) for e in n.color_ramp.elements)
            return
        if n.type == 'RGB':
            cols.append(tuple(n.outputs[0].default_value))
            return
        for i in n.inputs:
            if i.is_linked:
                walk(i.links[0].from_node, d + 1)
            elif i.type == 'RGBA' and n.type in {'MIX', 'MIX_RGB'}:
                cols.append(tuple(i.default_value))
    walk(node, depth)
    if not cols:
        return None
    return tuple(sum(c[i] for c in cols) / len(cols) for i in range(3)) + (1.0,)


def export_glb(path, draco):
    objs, uses_images = prepare_piano()
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    for o in objs:
        o.hide_viewport = False
        o.hide_set(False)
        o.select_set(True)
    bpy.context.view_layer.objects.active = bpy.data.objects["Piano_Rig"]
    want = dict(
        filepath=path, export_format='GLB', use_selection=True, check_existing=False,
        export_apply=True, export_yup=True, export_extras=True,
        export_animations=False, export_skins=True, export_rest_position_armature=False,
        export_all_influences=False, export_morph=False,
        export_cameras=False, export_lights=False,
        export_texcoords=uses_images, export_normals=True, export_tangents=False,
        export_vertex_color='NONE', export_materials='EXPORT',
        export_draco_mesh_compression_enable=False,
    )
    props = bpy.ops.export_scene.gltf.get_rna_type().properties
    want = {k: v for k, v in want.items() if k in props}
    if draco:
        want.update(export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=6,
                    export_draco_position_quantization=14, export_draco_normal_quantization=10,
                    export_draco_generic_quantization=12)
    bpy.ops.export_scene.gltf(**{k: v for k, v in want.items() if k in props})
    return dict(objects=len(objs), bytes=os.path.getsize(path), draco=bool(draco), uvs=uses_images)


# ------------------------------------------------------------------ main
def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    opt = dict(title=None, glb=True, draco=True, kbps=0)
    pos = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--title":
            i += 1; opt["title"] = argv[i]
        elif a == "--audio-kbps":
            i += 1; opt["kbps"] = int(argv[i])
        elif a == "--no-glb":
            opt["glb"] = False
        elif a == "--no-draco":
            opt["draco"] = False
        else:
            pos.append(a)
        i += 1
    if len(pos) != 1:
        raise SystemExit("usage: blender -b <song>_piano.blend --python export_web.py -- <song> [--title T] "
                         "[--no-glb] [--no-draco] [--audio-kbps N]")
    song = pos[0]
    os.makedirs(os.path.join(WEB, "pieces"), exist_ok=True)

    piece, info = bake_piece(song, opt["title"] or song.replace("_", " ").title())
    audio, how = export_audio(song, opt["kbps"])
    piece["audio"] = os.path.basename(audio)
    out = os.path.join(WEB, "pieces", song + ".json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(piece, f, separators=(",", ":"))
    log("piece:", out, os.path.getsize(out), "bytes", json.dumps(info))
    log("audio:", audio, os.path.getsize(audio), "bytes,", how)
    if opt["glb"]:
        glb = os.path.join(WEB, "piano.glb")
        log("glb:", glb, json.dumps(export_glb(glb, opt["draco"])))      # last: it rearranges the scene
    log("done (the .blend was not saved)")


main()
