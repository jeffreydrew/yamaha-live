# Fast-render preset: 720p, few EEVEE samples, cheap volumes/shadows, no raytracing/DOF,
# straight to an H.264 .mp4 with the piano audio. Run render_full_quality() to undo.
import bpy, os
sc = bpy.context.scene
ee = sc.eevee
_stem = os.path.splitext(os.path.basename(bpy.data.filepath))[0].split("_")[0] or "piano"   # rohan_ / pride_
OUT = os.path.join(os.path.dirname(bpy.data.filepath), "render", _stem + "_")

def _set(obj, attr, val):
    try:
        setattr(obj, attr, val)
    except Exception as e:
        print("skip", attr, e)

def render_fast(samples=4):
    sc.render.resolution_x, sc.render.resolution_y = 1280, 720    # exact: H.264 needs even sizes
    sc.render.resolution_percentage = 100
    _set(ee, "taa_render_samples", samples)
    _set(ee, "use_raytracing", False)
    _set(ee, "volumetric_tile_size", '16')
    _set(ee, "volumetric_samples", 24)
    _set(ee, "use_volumetric_shadows", False)
    _set(ee, "shadow_resolution_scale", 0.5)
    _set(ee, "shadow_ray_count", 1)
    _set(ee, "shadow_step_count", 2)
    _set(sc.render, "use_motion_blur", False)
    sc.camera.data.dof.use_dof = False
    # output: one mp4 with audio
    r = sc.render
    r.filepath = OUT
    try:
        r.image_settings.media_type = 'VIDEO'          # Blender 4.5+/5.x
    except Exception:
        pass
    _set(r.image_settings, "file_format", 'FFMPEG')
    _set(r.ffmpeg, "format", 'MPEG4')
    _set(r.ffmpeg, "codec", 'H264')
    _set(r.ffmpeg, "constant_rate_factor", 'MEDIUM')
    _set(r.ffmpeg, "ffmpeg_preset", 'REALTIME')
    _set(r.ffmpeg, "audio_codec", 'AAC')
    _set(r.ffmpeg, "audio_bitrate", 192)
    _set(r.ffmpeg, "audio_channels", 'STEREO')
    r.use_sequencer = True         # REQUIRED for audio: with it off the soundtrack renders silent.
                                   # (the VSE holds only sound strips, so the picture is still the 3D scene)

def render_full_quality():
    sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
    sc.render.resolution_percentage = 100
    _set(ee, "taa_render_samples", 64)
    _set(ee, "use_raytracing", True)
    _set(ee, "volumetric_tile_size", '4')
    _set(ee, "volumetric_samples", 96)
    _set(ee, "use_volumetric_shadows", True)
    _set(ee, "shadow_resolution_scale", 1.0)
    sc.camera.data.dof.use_dof = True

render_fast()
print(sc.render.resolution_x * sc.render.resolution_percentage // 100, "px wide,", ee.taa_render_samples, "samples ->", OUT)
