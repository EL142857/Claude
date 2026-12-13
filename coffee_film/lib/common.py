"""
Shared foundation for "FROM BEAN TO CUP" -- an industrial / mechanical coffee film.

Import from a shot script (run with: blender -b --factory-startup --python shots/sXX.py -- [args]):

    import sys, os
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib'))
    import common as C

CONVENTIONS
-----------
* Units: 1 Blender unit (BU) = 1 cm.  scene.unit_settings.scale_length = 0.01.
  A roasted bean is ~1.1 x 0.8 x 0.55 BU.  An espresso cup is ~6-7 BU tall.
  Rigid-body / physics: set scene.gravity = (0, 0, -981) (cm/s^2).
* Up axis is +Z.  Cameras usually sit on the -Y side looking toward +Y (the
  studio world's softbox panels are arranged for that; rotate with
  setup_world(rotation_deg=...) when a shot looks another way).
* Animation is BAKED: every animated property gets one key per frame computed
  in Python (C.bake / C.bake_loc / ...).  Motion is therefore exact and easing
  is just maths (C.ease_* functions).  Never rely on Bezier auto-handles.
* Frame numbering inside every shot starts at 1.
* Materials are cached by name: calling C.mat_brushed_steel() twice returns the
  same material.  Pass a different name= for a variant.
"""
import argparse
import json
import math
import os
import random
import sys

import bmesh
import bpy
from mathutils import Euler, Matrix, Quaternion, Vector, noise

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FPS = 24
FONT_DIR = '/usr/share/fonts'
FONT_MONO = '/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Regular.ttf'
FONT_MONO_BOLD = '/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Bold.ttf'
FONT_SANS = '/usr/share/fonts/opentype/inter/Inter-Medium.otf'
FONT_SANS_LIGHT = '/usr/share/fonts/opentype/inter/Inter-Light.otf'

QUALITY = {
    # name:     (res_x, res_y, samples, adaptive_threshold)
    # Measured on this 4-core CPU box: ~1.6 s per sample per 1080p frame for a busy
    # scene, so 'final' is ~30-50 s/frame.  Keep scenes lean (see STORYBOARD.md).
    'preview': (960, 540, 16, 0.05),
    'draft': (1280, 720, 24, 0.04),
    'final': (1920, 1080, 32, 0.04),
}


# =============================================================================
# CLI
# =============================================================================
def parse_args():
    """Arguments after '--' on the blender command line.

    --quality preview|draft|final   resolution / samples preset
    --stills 1,60,120               render these frames as PNG stills
    --anim                          render the frame range as a PNG sequence
    --start N --end M               limit the --anim range
    --samples N                     override sample count
    --res PCT                       resolution percentage override (e.g. 50)
    --out DIR                       output directory override
    --save-blend PATH               save the built scene as .blend
    --no-render                     build only (for validation)
    """
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    p = argparse.ArgumentParser(prog='shot')
    p.add_argument('--quality', default='preview', choices=list(QUALITY))
    p.add_argument('--stills', default='')
    p.add_argument('--anim', action='store_true')
    p.add_argument('--start', type=int, default=None)
    p.add_argument('--end', type=int, default=None)
    p.add_argument('--samples', type=int, default=None)
    p.add_argument('--res', type=int, default=None)
    p.add_argument('--out', default=None)
    p.add_argument('--save-blend', default='')
    p.add_argument('--no-render', action='store_true')
    return p.parse_args(argv)


# =============================================================================
# Scene / render setup
# =============================================================================
def reset_scene():
    """Delete everything in the file (objects, meshes, materials, ...)."""
    for coll in (bpy.data.objects, bpy.data.meshes, bpy.data.materials, bpy.data.lights,
                 bpy.data.cameras, bpy.data.curves, bpy.data.images, bpy.data.node_groups,
                 bpy.data.worlds, bpy.data.actions, bpy.data.collections, bpy.data.textures):
        for item in list(coll):
            try:
                coll.remove(item)
            except Exception:
                pass
    return bpy.context.scene


def setup_scene(frames, quality='preview', samples=None, res_pct=None, motion_blur=False,
                exposure=-0.3, look='AgX - Medium High Contrast'):
    """Configure Cycles (CPU), colour management, units and frame range 1..frames."""
    s = bpy.context.scene
    s.render.engine = 'CYCLES'
    s.cycles.device = 'CPU'
    rx, ry, spp, thr = QUALITY[quality]
    s.render.resolution_x, s.render.resolution_y = rx, ry
    s.render.resolution_percentage = res_pct or 100
    s.cycles.samples = samples or spp
    s.cycles.use_adaptive_sampling = True
    s.cycles.adaptive_threshold = thr
    s.cycles.adaptive_min_samples = 8
    s.cycles.use_denoising = True
    s.cycles.denoiser = 'OPENIMAGEDENOISE'
    s.cycles.denoising_input_passes = 'RGB_ALBEDO_NORMAL'
    s.cycles.denoising_prefilter = 'ACCURATE'
    s.cycles.max_bounces = 10
    s.cycles.diffuse_bounces = 2
    s.cycles.glossy_bounces = 4
    s.cycles.transmission_bounces = 8
    s.cycles.transparent_max_bounces = 10
    s.cycles.volume_bounces = 0
    s.cycles.caustics_reflective = False
    s.cycles.caustics_refractive = False
    s.cycles.blur_glossy = 0.5
    s.cycles.sample_clamp_direct = 0.0
    s.cycles.sample_clamp_indirect = 6.0
    s.cycles.use_animated_seed = True
    s.cycles.use_light_tree = True
    s.render.use_persistent_data = True
    s.render.fps = FPS
    s.frame_start, s.frame_end = 1, frames
    s.frame_set(1)
    s.render.use_motion_blur = motion_blur
    s.render.motion_blur_shutter = 0.5
    s.render.film_transparent = False
    s.render.image_settings.file_format = 'PNG'
    s.render.image_settings.color_mode = 'RGB'
    s.render.image_settings.color_depth = '8'
    s.render.image_settings.compression = 15
    s.view_settings.view_transform = 'AgX'
    s.view_settings.look = look
    s.view_settings.exposure = exposure
    s.view_settings.gamma = 1.0
    us = s.unit_settings
    us.system = 'METRIC'
    us.scale_length = 0.01
    us.length_unit = 'CENTIMETERS'
    s.gravity = (0.0, 0.0, -981.0)
    return s


# =============================================================================
# Node-building helpers
# =============================================================================
def sock(node, name, output=False):
    """Return the first *enabled* socket called `name` (Mix / MapRange nodes have
    several same-named sockets for different data types)."""
    socks = node.outputs if output else node.inputs
    for sk in socks:
        if sk.name == name and sk.enabled:
            return sk
    for sk in socks:
        if sk.name == name:
            return sk
    raise KeyError(f'{node.bl_idname} has no socket {name!r}')


class NB:
    """Tiny node-tree builder.

        nb = NB(material.node_tree)
        tex = nb.n('ShaderNodeTexNoise', Scale=40.0, Detail=6.0)
        nb.link(tex, 'Factor', bsdf, 'Roughness')
    Keyword args set inputs by socket name (if such an input exists) else node attributes.
    """

    def __init__(self, tree, clear=True):
        self.t = tree
        self.x = 0
        if clear:
            tree.nodes.clear()

    def n(self, kind, **kw):
        node = self.t.nodes.new(kind)
        node.location = (self.x, 0)
        self.x += 220
        # attributes first (they can change which sockets are enabled)
        for k, v in kw.items():
            if hasattr(node, k) and not any(s.name == k for s in node.inputs):
                setattr(node, k, v)
        for k, v in kw.items():
            if any(s.name == k for s in node.inputs):
                sk = sock(node, k)
                if isinstance(v, bpy.types.NodeSocket):
                    self.t.links.new(v, sk)
                else:
                    sk.default_value = v
        return node

    def link(self, a, a_out, b, b_in):
        """a_out / b_in may be socket names or indices."""
        so = sock(a, a_out, output=True) if isinstance(a_out, str) else a.outputs[a_out]
        si = sock(b, b_in) if isinstance(b_in, str) else b.inputs[b_in]
        self.t.links.new(so, si)
        return b

    def out(self, node, name):
        return sock(node, name, output=True)

    def math(self, op, a, b=None, clamp=False):
        """Float math. a / b are numbers or sockets. Returns output socket."""
        m = self.t.nodes.new('ShaderNodeMath')
        m.location = (self.x, -200)
        self.x += 160
        m.operation = op
        m.use_clamp = clamp
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, bpy.types.NodeSocket):
                self.t.links.new(v, m.inputs[i])
            else:
                m.inputs[i].default_value = v
        return m.outputs[0]

    def maprange(self, val, fmin, fmax, tmin=0.0, tmax=1.0, interp='SMOOTHSTEP'):
        m = self.n('ShaderNodeMapRange', data_type='FLOAT', interpolation_type=interp)
        for nm, v in (('Value', val), ('From Min', fmin), ('From Max', fmax), ('To Min', tmin), ('To Max', tmax)):
            sk = sock(m, nm)
            if isinstance(v, bpy.types.NodeSocket):
                self.t.links.new(v, sk)
            else:
                sk.default_value = v
        return sock(m, 'Result', output=True)

    def mix_rgb(self, fac, a, b, blend='MIX'):
        m = self.n('ShaderNodeMix', data_type='RGBA', blend_type=blend)
        for nm, v in (('Factor', fac), ('A', a), ('B', b)):
            sk = sock(m, nm)
            if isinstance(v, bpy.types.NodeSocket):
                self.t.links.new(v, sk)
            else:
                sk.default_value = v if len(v) == 4 else (*v, 1.0)
        return sock(m, 'Result', output=True)

    def ramp(self, fac, stops, interp='LINEAR'):
        """stops = [(pos, (r,g,b)), ...]  -> Color output socket."""
        r = self.n('ShaderNodeValToRGB')
        cr = r.color_ramp
        cr.interpolation = interp
        while len(cr.elements) > 1:
            cr.elements.remove(cr.elements[-1])
        cr.elements[0].position = stops[0][0]
        cr.elements[0].color = (*stops[0][1], 1.0)
        for pos, col in stops[1:]:
            e = cr.elements.new(pos)
            e.color = (*col, 1.0)
        self.t.links.new(fac, r.inputs['Factor'])
        return r.outputs['Color']


def _new_material(name):
    if name in bpy.data.materials:
        return bpy.data.materials[name], False
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:
        pass
    return m, True


def _finish(nb, bsdf, displacement=None):
    out = nb.n('ShaderNodeOutputMaterial', target='ALL')
    nb.link(bsdf, 0, out, 'Surface')
    if displacement is not None:
        nb.t.links.new(displacement, out.inputs['Displacement'])
    return out


def _bump(nb, height, strength, distance=0.02, normal=None):
    b = nb.n('ShaderNodeBump', Strength=strength, Distance=distance)
    nb.t.links.new(height, b.inputs['Height'])
    if normal is not None:
        nb.t.links.new(normal, b.inputs['Normal'])
    return b.outputs['Normal']


def kelvin(k):
    """Approximate linear RGB of a black body at k Kelvin (normalised)."""
    t = k / 100.0
    if t <= 66:
        r = 255
        g = 99.4708025861 * math.log(t) - 161.1195681661
        b = 0 if t <= 19 else 138.5177312231 * math.log(t - 10) - 305.0447927307
    else:
        r = 329.698727446 * ((t - 60) ** -0.1332047592)
        g = 288.1221695283 * ((t - 60) ** -0.0755148492)
        b = 255
    c = [max(0.0, min(255.0, v)) / 255.0 for v in (r, g, b)]
    c = [v ** 2.2 for v in c]  # sRGB-ish -> linear
    m = max(c)
    return tuple(v / m for v in c)


# =============================================================================
# MATERIAL LIBRARY  (industrial)
# =============================================================================
def mat_metal(name='Metal', color=(0.8, 0.8, 0.8), rough=0.25, finish='plain', aniso=0.0,
              bump=0.0, scale=1.0, axis='Z', coat=0.0):
    """Generic metal.
    finish:
      'plain'    – uniform
      'brushed'  – linear brushing along object X (anisotropic streaks)
      'turned'   – lathe/spun finish: concentric rings around object origin
                   (circles on faces, fine bands on cylinder sides). Use for
                   any round machined part.
      'blasted'  – bead blasted / sand blasted micro-noise
    scale multiplies the texture frequency (bigger = finer pattern).
    """
    m, new = _new_material(name)
    if not new:
        return m
    nb = NB(m.node_tree)
    tc = nb.n('ShaderNodeTexCoord')
    bsdf = nb.n('ShaderNodeBsdfPrincipled', Metallic=1.0, Roughness=rough)
    sock(bsdf, 'Base Color').default_value = (*color, 1.0)
    if coat:
        sock(bsdf, 'Coat Weight').default_value = coat
        sock(bsdf, 'Coat Roughness').default_value = 0.08
    height = None
    if finish == 'brushed':
        mp = nb.n('ShaderNodeMapping', Scale=(0.6 * scale, 260.0 * scale, 260.0 * scale))
        nb.link(tc, 'Object', mp, 'Vector')
        nz = nb.n('ShaderNodeTexNoise', Scale=6.0, Detail=4.0, Roughness=0.6)
        nb.link(mp, 'Vector', nz, 'Vector')
        height = nb.out(nz, 'Factor')
        # roughness variation along streaks
        rv = nb.maprange(height, 0.3, 0.7, rough * 0.8, rough * 1.25, interp='LINEAR')
        nb.t.links.new(rv, sock(bsdf, 'Roughness'))
        # constant tangent along object X for anisotropy
        vt = nb.n('ShaderNodeVectorTransform', vector_type='VECTOR', convert_from='OBJECT', convert_to='WORLD')
        sock(vt, 'Vector').default_value = (1.0, 0.0, 0.0)
        nb.t.links.new(vt.outputs[0], sock(bsdf, 'Tangent'))
        sock(bsdf, 'Anisotropic').default_value = aniso or 0.7
        bump = bump or 0.06
    elif finish == 'turned':
        wv = nb.n('ShaderNodeTexWave', wave_type='RINGS', rings_direction='SPHERICAL',
                  wave_profile='SIN', Scale=90.0 * scale, Distortion=1.5, Detail=3.0)
        sock(wv, 'Detail Scale').default_value = 2.0
        nb.link(tc, 'Object', wv, 'Vector')
        height = nb.out(wv, 'Factor')
        tg = nb.n('ShaderNodeTangent', direction_type='RADIAL', axis=axis)
        nb.link(tg, 'Tangent', bsdf, 'Tangent')
        sock(bsdf, 'Anisotropic').default_value = aniso or 0.55
        bump = bump or 0.04
    elif finish == 'blasted':
        nz = nb.n('ShaderNodeTexNoise', Scale=400.0 * scale, Detail=2.0, Roughness=0.5)
        nb.link(tc, 'Object', nz, 'Vector')
        height = nb.out(nz, 'Factor')
        bump = bump or 0.05
    else:
        if aniso:
            tg = nb.n('ShaderNodeTangent', direction_type='RADIAL', axis=axis)
            nb.link(tg, 'Tangent', bsdf, 'Tangent')
            sock(bsdf, 'Anisotropic').default_value = aniso
    if height is not None and bump:
        nb.t.links.new(_bump(nb, height, bump, 0.01), sock(bsdf, 'Normal'))
    _finish(nb, bsdf)
    return m


def mat_brushed_steel(name='BrushedSteel', scale=1.0):
    return mat_metal(name, (0.72, 0.72, 0.73), 0.26, 'brushed', aniso=0.75, scale=scale)


def mat_turned_steel(name='TurnedSteel', scale=1.0, axis='Z', rough=0.2):
    return mat_metal(name, (0.78, 0.78, 0.79), rough, 'turned', scale=scale, axis=axis)


def mat_chrome(name='Chrome'):
    return mat_metal(name, (0.86, 0.87, 0.89), 0.035, 'plain')


def mat_aluminum(name='BlastedAluminum'):
    return mat_metal(name, (0.90, 0.91, 0.92), 0.42, 'blasted')


def mat_anodized(name='DarkAnodized', color=(0.045, 0.047, 0.052), rough=0.33):
    return mat_metal(name, color, rough, 'blasted', bump=0.03)


def mat_brass(name='Brass', rough=0.22, finish='turned'):
    return mat_metal(name, (0.93, 0.72, 0.40), rough, finish)


def mat_copper(name='Copper', rough=0.18, finish='plain'):
    return mat_metal(name, (0.95, 0.60, 0.46), rough, finish)


def mat_gunmetal(name='Gunmetal'):
    return mat_metal(name, (0.20, 0.21, 0.22), 0.3, 'turned')


def mat_knurled(name='Knurled', color=(0.75, 0.75, 0.76), rough=0.3, around=96, pitch=1.2, strength=0.6):
    """Diamond knurl for cylinders whose axis is object Z.
    around = number of diamonds around the circumference, pitch = diamonds per BU along Z."""
    m, new = _new_material(name)
    if not new:
        return m
    nb = NB(m.node_tree)
    tc = nb.n('ShaderNodeTexCoord')
    sep = nb.n('ShaderNodeSeparateXYZ')
    nb.link(tc, 'Object', sep, 'Vector')
    ang = nb.math('ARCTAN2', nb.out(sep, 'Y'), nb.out(sep, 'X'))
    u = nb.math('MULTIPLY', ang, around / (2 * math.pi))
    v = nb.math('MULTIPLY', nb.out(sep, 'Z'), pitch * 4.0)
    a = nb.math('FRACT', nb.math('ADD', u, v))
    b = nb.math('FRACT', nb.math('SUBTRACT', u, v))
    ra = nb.math('ABSOLUTE', nb.math('SUBTRACT', a, 0.5))
    rb = nb.math('ABSOLUTE', nb.math('SUBTRACT', b, 0.5))
    h = nb.math('MINIMUM', ra, rb)
    bsdf = nb.n('ShaderNodeBsdfPrincipled', Metallic=1.0, Roughness=rough)
    sock(bsdf, 'Base Color').default_value = (*color, 1.0)
    # darken grooves slightly (dirt / occlusion)
    cv = nb.maprange(h, 0.0, 0.18, 0.55, 1.0)
    col = nb.mix_rgb(cv, (color[0] * 0.4, color[1] * 0.4, color[2] * 0.4), color)
    nb.t.links.new(col, sock(bsdf, 'Base Color'))
    nb.t.links.new(_bump(nb, h, strength, 0.05), sock(bsdf, 'Normal'))
    _finish(nb, bsdf)
    return m


def mat_powdercoat(name='BlackPowdercoat', color=(0.012, 0.012, 0.013), rough=0.48):
    """Textured powder coat / wrinkle paint (dielectric)."""
    m, new = _new_material(name)
    if not new:
        return m
    nb = NB(m.node_tree)
    tc = nb.n('ShaderNodeTexCoord')
    nz = nb.n('ShaderNodeTexNoise', Scale=90.0, Detail=3.0, Roughness=0.55)
    nb.link(tc, 'Object', nz, 'Vector')
    bsdf = nb.n('ShaderNodeBsdfPrincipled', Metallic=0.0, Roughness=rough)
    sock(bsdf, 'Base Color').default_value = (*color, 1.0)
    sock(bsdf, 'Specular IOR Level').default_value = 0.6
    nb.t.links.new(_bump(nb, nb.out(nz, 'Factor'), 0.12, 0.01), sock(bsdf, 'Normal'))
    _finish(nb, bsdf)
    return m


def mat_paint(name='Paint', color=(0.6, 0.05, 0.02), rough=0.25, coat=0.6):
    """Glossy enamel / automotive-like paint (accent colour)."""
    m, new = _new_material(name)
    if not new:
        return m
    nb = NB(m.node_tree)
    bsdf = nb.n('ShaderNodeBsdfPrincipled', Metallic=0.0, Roughness=rough)
    sock(bsdf, 'Base Color').default_value = (*color, 1.0)
    sock(bsdf, 'Coat Weight').default_value = coat
    sock(bsdf, 'Coat Roughness').default_value = 0.05
    _finish(nb, bsdf)
    return m


def mat_section(name='SectionCut', color=(0.85, 0.32, 0.06)):
    """Flat colour for cut-away section faces (technical-illustration look)."""
    return mat_paint(name, color, rough=0.55, coat=0.0)


def mat_rubber(name='Rubber', color=(0.015, 0.015, 0.015)):
    m, new = _new_material(name)
    if not new:
        return m
    nb = NB(m.node_tree)
    bsdf = nb.n('ShaderNodeBsdfPrincipled', Metallic=0.0, Roughness=0.72)
    sock(bsdf, 'Base Color').default_value = (*color, 1.0)
    sock(bsdf, 'Specular IOR Level').default_value = 0.35
    _finish(nb, bsdf)
    return m


def mat_glass(name='Glass', tint=(1.0, 1.0, 1.0), rough=0.0, ior=1.47):
    m, new = _new_material(name)
    if not new:
        return m
    nb = NB(m.node_tree)
    bsdf = nb.n('ShaderNodeBsdfPrincipled', Metallic=0.0, Roughness=rough, IOR=ior)
    sock(bsdf, 'Base Color').default_value = (*tint, 1.0)
    sock(bsdf, 'Transmission Weight').default_value = 1.0
    _finish(nb, bsdf)
    return m


def mat_ceramic(name='Ceramic', color=(0.82, 0.81, 0.78), rough=0.12, coat=0.5):
    m, new = _new_material(name)
    if not new:
        return m
    nb = NB(m.node_tree)
    bsdf = nb.n('ShaderNodeBsdfPrincipled', Metallic=0.0, Roughness=rough)
    sock(bsdf, 'Base Color').default_value = (*color, 1.0)
    sock(bsdf, 'Subsurface Weight').default_value = 0.08
    sock(bsdf, 'Subsurface Scale').default_value = 0.05
    sock(bsdf, 'Coat Weight').default_value = coat
    sock(bsdf, 'Coat Roughness').default_value = 0.03
    _finish(nb, bsdf)
    return m


def mat_matte_ceramic(name='MatteBlackCeramic', color=(0.018, 0.018, 0.019)):
    m, new = _new_material(name)
    if not new:
        return m
    nb = NB(m.node_tree)
    tc = nb.n('ShaderNodeTexCoord')
    nz = nb.n('ShaderNodeTexNoise', Scale=150.0, Detail=2.0)
    nb.link(tc, 'Object', nz, 'Vector')
    bsdf = nb.n('ShaderNodeBsdfPrincipled', Metallic=0.0, Roughness=0.55)
    sock(bsdf, 'Base Color').default_value = (*color, 1.0)
    nb.t.links.new(_bump(nb, nb.out(nz, 'Factor'), 0.08, 0.01), sock(bsdf, 'Normal'))
    _finish(nb, bsdf)
    return m


def mat_wood(name='Walnut', dark=(0.05, 0.022, 0.010), light=(0.16, 0.075, 0.035), rough=0.35):
    """Oiled walnut (e.g. tamper / portafilter handle). Grain runs along object Z."""
    m, new = _new_material(name)
    if not new:
        return m
    nb = NB(m.node_tree)
    tc = nb.n('ShaderNodeTexCoord')
    mp = nb.n('ShaderNodeMapping', Scale=(6.0, 6.0, 0.4))
    nb.link(tc, 'Object', mp, 'Vector')
    wv = nb.n('ShaderNodeTexWave', wave_type='RINGS', rings_direction='Z', Scale=3.0, Distortion=6.0, Detail=4.0)
    nb.link(mp, 'Vector', wv, 'Vector')
    col = nb.ramp(nb.out(wv, 'Factor'), [(0.0, dark), (0.55, light), (1.0, dark)])
    bsdf = nb.n('ShaderNodeBsdfPrincipled', Roughness=rough)
    nb.t.links.new(col, sock(bsdf, 'Base Color'))
    sock(bsdf, 'Coat Weight').default_value = 0.3
    nb.t.links.new(_bump(nb, nb.out(wv, 'Factor'), 0.05, 0.01), sock(bsdf, 'Normal'))
    _finish(nb, bsdf)
    return m


def mat_emission(name='Emit', color=(1.0, 0.9, 0.8), strength=5.0):
    m, new = _new_material(name)
    if not new:
        return m
    nb = NB(m.node_tree)
    em = nb.n('ShaderNodeEmission', Strength=strength)
    sock(em, 'Color').default_value = (*color, 1.0)
    _finish(nb, em)
    return m


def mat_heat(name='HeatGlow', temperature=1300.0, strength=8.0):
    """Glowing heating element. Object custom property 'heat' (0..1, default treated as 0)
    scales the glow, so animate obj['heat'] with C.bake_prop(obj, 'heat', fn).
    Unlit surface is dark oxidised metal."""
    m, new = _new_material(name)
    if not new:
        return m
    nb = NB(m.node_tree)
    at = nb.n('ShaderNodeAttribute', attribute_type='OBJECT', attribute_name='heat')
    bb = nb.n('ShaderNodeBlackbody', Temperature=temperature)
    bsdf = nb.n('ShaderNodeBsdfPrincipled', Metallic=0.8, Roughness=0.45)
    sock(bsdf, 'Base Color').default_value = (0.08, 0.06, 0.05, 1.0)
    nb.link(bb, 'Color', bsdf, 'Emission Color')
    st = nb.math('MULTIPLY', nb.out(at, 'Factor'), strength)
    nb.t.links.new(st, sock(bsdf, 'Emission Strength'))
    _finish(nb, bsdf)
    return m


def mat_backdrop(name='Backdrop', color=(0.016, 0.017, 0.019), rough=0.85):
    """Dark seamless studio backdrop with very subtle concrete-like mottling."""
    m, new = _new_material(name)
    if not new:
        return m
    nb = NB(m.node_tree)
    tc = nb.n('ShaderNodeTexCoord')
    nz = nb.n('ShaderNodeTexNoise', Scale=0.08, Detail=6.0, Roughness=0.6)
    nb.link(tc, 'Object', nz, 'Vector')
    col = nb.mix_rgb(nb.out(nz, 'Factor'), tuple(c * 0.7 for c in color), tuple(c * 1.3 for c in color))
    bsdf = nb.n('ShaderNodeBsdfPrincipled', Roughness=rough)
    nb.t.links.new(col, sock(bsdf, 'Base Color'))
    sock(bsdf, 'Specular IOR Level').default_value = 0.15
    _finish(nb, bsdf)
    return m


def mat_concrete(name='Concrete', color=(0.10, 0.10, 0.105)):
    """Polished dark concrete / stone worktop."""
    m, new = _new_material(name)
    if not new:
        return m
    nb = NB(m.node_tree)
    tc = nb.n('ShaderNodeTexCoord')
    n1 = nb.n('ShaderNodeTexNoise', Scale=0.6, Detail=8.0, Roughness=0.65)
    nb.link(tc, 'Object', n1, 'Vector')
    vo = nb.n('ShaderNodeTexVoronoi', Scale=12.0)
    nb.link(tc, 'Object', vo, 'Vector')
    col = nb.mix_rgb(nb.out(n1, 'Factor'), tuple(c * 0.6 for c in color), tuple(c * 1.4 for c in color))
    col = nb.mix_rgb(nb.maprange(nb.out(vo, 'Distance'), 0.0, 0.08, 0.25, 0.0), col, tuple(c * 1.8 for c in color))
    bsdf = nb.n('ShaderNodeBsdfPrincipled')
    nb.t.links.new(col, sock(bsdf, 'Base Color'))
    r = nb.maprange(nb.out(n1, 'Factor'), 0.3, 0.7, 0.18, 0.45)
    nb.t.links.new(r, sock(bsdf, 'Roughness'))
    nb.t.links.new(_bump(nb, nb.out(n1, 'Factor'), 0.05, 0.02), sock(bsdf, 'Normal'))
    _finish(nb, bsdf)
    return m


# ---- coffee materials -------------------------------------------------------
BEAN_RAMP = [  # roast level -> colour (linear albedo)
    (0.00, (0.105, 0.160, 0.082)),  # green: jade / sage (dried, washed arabica)
    (0.09, (0.20, 0.21, 0.105)),    # first drying, yellow-green
    (0.18, (0.40, 0.35, 0.17)),     # drying / yellow
    (0.38, (0.28, 0.15, 0.055)),    # cinnamon
    (0.62, (0.11, 0.048, 0.019)),   # medium (city+)
    (0.85, (0.055, 0.025, 0.011)),  # full city / vienna
    (1.00, (0.028, 0.014, 0.008)),  # dark
]


def mat_bean(name='Bean'):
    """Coffee bean. Reads object custom property 'roast' (0 = green, ~0.75 = medium-dark,
    1 = very dark) and the mesh point attribute 'crease' written by make_bean().
    Animate roast with C.bake_prop(obj, 'roast', fn).
    Green beans get jade/olive hue drift, cloudy patches, a waxy coat, fine longitudinal
    wrinkles + cell dimples and fibrous silverskin in (and flaking beside) the crease; the
    silverskin turns tan and thins out as the bean roasts.  All noise is offset per object
    (Object Info > Random) so linked crowd beans differ."""
    m, new = _new_material(name)
    if not new:
        return m
    nb = NB(m.node_tree)
    tc = nb.n('ShaderNodeTexCoord')
    obj = nb.out(tc, 'Object')
    roast = nb.out(nb.n('ShaderNodeAttribute', attribute_type='OBJECT', attribute_name='roast'), 'Factor')
    crease = nb.out(nb.n('ShaderNodeAttribute', attribute_type='GEOMETRY', attribute_name='crease'), 'Factor')
    oinfo = nb.n('ShaderNodeObjectInfo')
    rnd = nb.math('MULTIPLY', nb.math('SUBTRACT', nb.out(oinfo, 'Random'), 0.5), 0.1)
    # per-object offset of all noise so linked crowd beans differ
    ofs = nb.n('ShaderNodeVectorMath', operation='SCALE')
    nb.link(oinfo, 'Random', ofs, 'Scale')
    sock(ofs, 'Vector').default_value = (37.0, 11.0, 23.0)
    co = nb.n('ShaderNodeVectorMath', operation='ADD')
    nb.t.links.new(obj, co.inputs[0])
    nb.link(ofs, 'Vector', co, 1)
    co = nb.out(co, 'Vector')
    green = nb.maprange(roast, 0.02, 0.2, 1.0, 0.0)          # 1 = green bean features

    def noise(scale, detail=4.0, rough=0.55, distortion=0.0, stretch=None, vec=None):
        v = vec if vec is not None else co
        if stretch is not None:
            mp = nb.n('ShaderNodeMapping', Scale=stretch)
            nb.t.links.new(v, mp.inputs['Vector'])
            v = nb.out(mp, 'Vector')
        nz = nb.n('ShaderNodeTexNoise', Scale=scale, Detail=detail, Roughness=rough, Distortion=distortion)
        nb.t.links.new(v, nz.inputs['Vector'])
        return nb.out(nz, 'Factor')

    # ---------- colour ----------
    mot = noise(2.2, 2.0, 0.6)
    motv = nb.math('MULTIPLY', nb.math('SUBTRACT', mot, 0.5), 0.12)
    r_eff = nb.math('ADD', nb.math('ADD', roast, rnd), motv, clamp=True)
    base = nb.ramp(r_eff, BEAN_RAMP)
    # green: jade <-> olive hue drift + lighter/darker cloudy patches
    hue = nb.maprange(noise(3.2, 2.0, 0.6, 0.6), 0.32, 0.68, 0.0, 1.0)
    gcol = nb.mix_rgb(hue, (0.070, 0.150, 0.098), (0.170, 0.185, 0.072))
    base = nb.mix_rgb(nb.math('MULTIPLY', green, 0.75), base, gcol)
    cloud = nb.maprange(noise(7.5, 2.0, 0.5), 0.3, 0.7, 0.82, 1.14, interp='LINEAR')
    cloud_rgb = nb.n('ShaderNodeCombineXYZ')
    for i in range(3):
        nb.t.links.new(cloud, cloud_rgb.inputs[i])
    vm = nb.n('ShaderNodeVectorMath', operation='MULTIPLY')
    nb.t.links.new(base, vm.inputs[0])
    nb.link(cloud_rgb, 'Vector', vm, 1)
    base = nb.out(vm, 'Vector')
    # ---------- silverskin (chaff) ----------
    cm = nb.maprange(crease, 0.04, 0.30, 0.0, 1.0)
    patch = nb.maprange(noise(9.0, 2.0, 0.6, 0.0, (0.5, 1.6, 1.6)), 0.34, 0.58, 0.35, 1.0)
    flake = nb.math('MULTIPLY', nb.maprange(crease, 0.03, 0.22, 0.0, 1.0),
                    nb.maprange(noise(5.0, 2.0, 0.6, 0.4), 0.64, 0.7, 0.0, 0.85))
    ss = nb.math('MAXIMUM', nb.math('MULTIPLY', cm, patch), nb.math('MULTIPLY', flake, green))
    ss = nb.math('MULTIPLY', ss, nb.maprange(roast, 0.0, 0.6, 1.0, 0.6, interp='LINEAR'))
    fib = noise(14.0, 3.0, 0.7, 0.0, (0.25, 4.0, 4.0))
    ss_col = nb.mix_rgb(fib, (0.52, 0.53, 0.45), (0.86, 0.86, 0.78))
    ss_col = nb.mix_rgb(nb.maprange(roast, 0.05, 0.5, 0.0, 1.0), ss_col, (0.55, 0.42, 0.25))
    base = nb.mix_rgb(ss, base, ss_col)
    # ---------- micro relief ----------
    soft = noise(6.0, 2.0, 0.5)                                   # lumpy organic undulation
    wr = noise(7.0, 1.0, 0.5, 0.0, (0.35, 2.2, 2.2))               # longitudinal wrinkles
    wr = nb.math('SUBTRACT', 1.0, nb.math('ABSOLUTE', nb.math('SUBTRACT', nb.math('MULTIPLY', wr, 2.0), 1.0)))
    vo = nb.n('ShaderNodeTexVoronoi', Scale=110.0, Randomness=0.9)
    nb.t.links.new(co, vo.inputs['Vector'])
    dimple = nb.math('POWER', nb.math('MINIMUM', nb.out(vo, 'Distance'), 1.0), 0.6)
    wr_w = nb.maprange(green, 0.0, 1.0, 0.08, 0.16, interp='LINEAR')
    h = nb.math('MULTIPLY', soft, 0.45)
    h = nb.math('ADD', h, nb.math('MULTIPLY', wr, wr_w))
    h = nb.math('ADD', h, nb.math('MULTIPLY', dimple, 0.07))
    # fibre relief follows the crease mask only (cheap: the bump evaluates this subtree 3x)
    h = nb.math('ADD', h, nb.math('MULTIPLY', nb.math('MULTIPLY', fib, cm), 0.18))
    # ---------- BSDF ----------
    bsdf = nb.n('ShaderNodeBsdfPrincipled')
    nb.t.links.new(base, sock(bsdf, 'Base Color'))
    rough_r = nb.maprange(r_eff, 0.0, 1.0, 0.50, 0.30, interp='LINEAR')
    rough_g = nb.maprange(noise(4.0, 1.0, 0.5), 0.3, 0.7, 0.38, 0.52, interp='LINEAR')
    rm1 = nb.n('ShaderNodeMix', data_type='FLOAT')
    nb.t.links.new(green, sock(rm1, 'Factor'))
    nb.t.links.new(rough_r, sock(rm1, 'A'))
    nb.t.links.new(rough_g, sock(rm1, 'B'))
    rm2 = nb.n('ShaderNodeMix', data_type='FLOAT', B=0.30)
    nb.t.links.new(ss, sock(rm2, 'Factor'))
    nb.t.links.new(sock(rm1, 'Result', output=True), sock(rm2, 'A'))
    rough = sock(rm2, 'Result', output=True)
    nb.t.links.new(rough, sock(bsdf, 'Roughness'))
    coat_r = nb.maprange(r_eff, 0.7, 1.0, 0.0, 0.15)
    coat = nb.math('MAXIMUM', coat_r, nb.math('MULTIPLY', green, 0.32))
    nb.t.links.new(coat, sock(bsdf, 'Coat Weight'))
    nb.t.links.new(nb.maprange(green, 0.0, 1.0, 0.1, 0.15, interp='LINEAR'), sock(bsdf, 'Coat Roughness'))
    sock(bsdf, 'Specular IOR Level').default_value = 0.45
    nb.t.links.new(nb.maprange(green, 0.0, 1.0, 0.06, 0.14, interp='LINEAR'), sock(bsdf, 'Subsurface Weight'))
    srad = nb.n('ShaderNodeMix', data_type='VECTOR')
    nb.t.links.new(green, sock(srad, 'Factor'))
    sock(srad, 'A').default_value = (1.0, 0.45, 0.2)
    sock(srad, 'B').default_value = (0.6, 1.0, 0.45)
    nb.t.links.new(sock(srad, 'Result', output=True), sock(bsdf, 'Subsurface Radius'))
    sock(bsdf, 'Subsurface Scale').default_value = 0.035
    bsdf.subsurface_method = 'BURLEY'     # ~0.3 mm radius: same look as random walk, ~8% cheaper
    nb.t.links.new(nb.math('MULTIPLY', ss, 0.7), sock(bsdf, 'Sheen Weight'))
    sock(bsdf, 'Sheen Roughness').default_value = 0.35
    nrm = _bump(nb, h, 0.32, 0.02)
    nb.t.links.new(nrm, sock(bsdf, 'Normal'))
    nb.t.links.new(nrm, sock(bsdf, 'Coat Normal'))
    _finish(nb, bsdf)
    return m


def mat_espresso(name='Espresso', density=6.0, color=(0.30, 0.11, 0.035)):
    """Espresso liquid: glossy, transmissive with Beer-Lambert absorption.
    Thin streams glow amber when back-lit, bulk liquid reads near-black.
    density is per BU (cm); raise for darker thin streams."""
    m, new = _new_material(name)
    if not new:
        return m
    nb = NB(m.node_tree)
    bsdf = nb.n('ShaderNodeBsdfPrincipled', Roughness=0.03, IOR=1.34)
    sock(bsdf, 'Base Color').default_value = (1.0, 0.85, 0.7, 1.0)
    sock(bsdf, 'Transmission Weight').default_value = 1.0
    vol = nb.n('ShaderNodeVolumeAbsorption', Density=density)
    sock(vol, 'Color').default_value = (*color, 1.0)
    out = nb.n('ShaderNodeOutputMaterial', target='ALL')
    nb.link(bsdf, 0, out, 'Surface')
    nb.link(vol, 0, out, 'Volume')
    return m


def mat_crema(name='Crema'):
    """Hazelnut crema with tiger-striping and micro-bubbles (use on the top surface)."""
    m, new = _new_material(name)
    if not new:
        return m
    nb = NB(m.node_tree)
    tc = nb.n('ShaderNodeTexCoord')
    nz = nb.n('ShaderNodeTexNoise', Scale=1.2, Detail=6.0, Roughness=0.6, Distortion=0.8)
    nb.link(tc, 'Object', nz, 'Vector')
    sp = nb.n('ShaderNodeTexVoronoi', Scale=7.0)
    nb.link(tc, 'Object', sp, 'Vector')
    col = nb.ramp(nb.out(nz, 'Factor'), [(0.25, (0.30, 0.14, 0.05)), (0.5, (0.55, 0.31, 0.13)),
                                      (0.75, (0.70, 0.45, 0.22))])
    speck = nb.maprange(nb.out(sp, 'Distance'), 0.0, 0.12, 1.0, 0.0)
    col = nb.mix_rgb(nb.math('MULTIPLY', speck, 0.55), col, (0.16, 0.07, 0.025))
    bub = nb.n('ShaderNodeTexVoronoi', Scale=60.0)
    nb.link(tc, 'Object', bub, 'Vector')
    bsdf = nb.n('ShaderNodeBsdfPrincipled', Roughness=0.32)
    nb.t.links.new(col, sock(bsdf, 'Base Color'))
    sock(bsdf, 'Subsurface Weight').default_value = 0.35
    sock(bsdf, 'Subsurface Radius').default_value = (1.0, 0.55, 0.3)
    sock(bsdf, 'Subsurface Scale').default_value = 0.08
    nb.t.links.new(_bump(nb, nb.out(bub, 'Distance'), 0.25, 0.01), sock(bsdf, 'Normal'))
    _finish(nb, bsdf)
    return m


def mat_grounds(name='Grounds'):
    """Ground coffee (for particles / instanced granules / a puck surface)."""
    m, new = _new_material(name)
    if not new:
        return m
    nb = NB(m.node_tree)
    tc = nb.n('ShaderNodeTexCoord')
    oi = nb.n('ShaderNodeObjectInfo')
    nz = nb.n('ShaderNodeTexNoise', Scale=30.0, Detail=4.0)
    nb.link(tc, 'Object', nz, 'Vector')
    f = nb.math('ADD', nb.math('MULTIPLY', nb.out(nz, 'Factor'), 0.6), nb.math('MULTIPLY', nb.out(oi, 'Random'), 0.4))
    col = nb.ramp(f, [(0.2, (0.06, 0.03, 0.014)), (0.6, (0.16, 0.085, 0.04)), (0.95, (0.30, 0.17, 0.08))])
    vo = nb.n('ShaderNodeTexVoronoi', Scale=120.0)
    nb.link(tc, 'Object', vo, 'Vector')
    bsdf = nb.n('ShaderNodeBsdfPrincipled', Roughness=0.7)
    nb.t.links.new(col, sock(bsdf, 'Base Color'))
    nb.t.links.new(_bump(nb, nb.out(vo, 'Distance'), 0.6, 0.02), sock(bsdf, 'Normal'))
    _finish(nb, bsdf)
    return m


def mat_engrave(name='Engrave', color=(0.02, 0.02, 0.022)):
    """For text / scale markings."""
    return mat_paint(name, color, rough=0.5, coat=0.0)


# =============================================================================
# WORLD (procedural studio: invisible to camera, visible in reflections)
# =============================================================================
def setup_world(bg=(0.0035, 0.0038, 0.0045), strength=1.0, rotation_deg=0.0, panels=None):
    """Studio environment.  Camera rays see the flat dark `bg` colour; reflection
    and diffuse rays see soft-box panels, so metals pick up crisp studio reflections
    while the background stays black.

    panels: list of (azimuth_deg, half_width_deg, elev_min_deg, elev_max_deg, strength).
    Azimuth 0 = +X, 90 = +Y (behind subject when camera is on -Y), -90 = toward camera.
    """
    if panels is None:
        panels = [
            (0, 180, 72, 90, 0.55),       # overhead diffuser
            (-130, 22, 8, 42, 1.1),       # front-left key softbox
            (-50, 14, 5, 30, 0.35),       # front-right fill
            (35, 3.0, -5, 55, 3.0),       # rear-right strip
            (145, 3.0, -5, 55, 3.0),      # rear-left strip
            (90, 30, -8, 4, 0.12),        # low back glow (horizon)
        ]
    s = bpy.context.scene
    w = bpy.data.worlds.new('Studio')
    s.world = w
    try:
        w.use_nodes = True
    except Exception:
        pass
    nb = NB(w.node_tree)
    tc = nb.n('ShaderNodeTexCoord')
    mp = nb.n('ShaderNodeMapping', Rotation=(0.0, 0.0, math.radians(-rotation_deg)))
    nb.link(tc, 'Generated', mp, 'Vector')
    nrm = nb.n('ShaderNodeVectorMath', operation='NORMALIZE')
    nb.link(mp, 'Vector', nrm, 0)
    sep = nb.n('ShaderNodeSeparateXYZ')
    nb.link(nrm, 'Vector', sep, 'Vector')
    az = nb.math('MULTIPLY', nb.math('ARCTAN2', nb.out(sep, 'Y'), nb.out(sep, 'X')), 180 / math.pi)
    el = nb.math('MULTIPLY', nb.math('ARCSINE', nb.out(sep, 'Z')), 180 / math.pi)
    total = None
    for (a0, aw, e0, e1, st) in panels:
        # wrapped angular distance |az - a0|
        d = nb.math('SUBTRACT', az, float(a0))
        d = nb.math('ABSOLUTE', nb.math('SUBTRACT', nb.math('FLOORED_MODULO', nb.math('ADD', d, 180.0), 360.0), 180.0))
        soft_a = max(0.6, aw * 0.15)
        fa = nb.maprange(d, aw, aw - soft_a, 0.0, 1.0)
        ec, ew = (e0 + e1) / 2, (e1 - e0) / 2
        de = nb.math('ABSOLUTE', nb.math('SUBTRACT', el, ec))
        soft_e = max(0.8, ew * 0.2)
        fe = nb.maprange(de, ew, ew - soft_e, 0.0, 1.0)
        p = nb.math('MULTIPLY', nb.math('MULTIPLY', fa, fe), st)
        total = p if total is None else nb.math('ADD', total, p)
    # faint ambient so nothing is pure black in reflections
    total = nb.math('ADD', total, 0.012)
    env = nb.n('ShaderNodeBackground', Strength=strength)
    cw = nb.n('ShaderNodeCombineXYZ')  # neutral-cool tint
    nb.t.links.new(nb.math('MULTIPLY', total, 0.97), cw.inputs[0])
    nb.t.links.new(nb.math('MULTIPLY', total, 0.99), cw.inputs[1])
    nb.t.links.new(total, cw.inputs[2])
    nb.t.links.new(cw.outputs[0], sock(env, 'Color'))
    bgn = nb.n('ShaderNodeBackground', Strength=1.0)
    sock(bgn, 'Color').default_value = (*bg, 1.0)
    lp = nb.n('ShaderNodeLightPath')
    mix = nb.n('ShaderNodeMixShader')
    nb.link(lp, 'Is Camera Ray', mix, 0)
    nb.link(env, 0, mix, 1)
    nb.link(bgn, 0, mix, 2)
    out = nb.n('ShaderNodeOutputWorld')
    nb.link(mix, 0, out, 'Surface')
    return w


# =============================================================================
# OBJECT / GEOMETRY HELPERS
# =============================================================================
def link(obj, collection=None):
    (collection or bpy.context.scene.collection).objects.link(obj)
    return obj


def assign(obj, *mats):
    obj.data.materials.clear()
    for m in mats:
        obj.data.materials.append(m)
    return obj


def place(obj, loc=(0, 0, 0), rot=(0, 0, 0), scale=None, parent=None):
    obj.location = loc
    obj.rotation_euler = Euler([math.radians(a) for a in rot], 'XYZ')
    if scale is not None:
        obj.scale = scale if hasattr(scale, '__len__') else (scale, scale, scale)
    if parent is not None:
        obj.parent = parent
    return obj


def empty(name, loc=(0, 0, 0), rot=(0, 0, 0), parent=None, size=1.0):
    e = bpy.data.objects.new(name, None)
    e.empty_display_size = size
    link(e)
    return place(e, loc, rot, parent=parent)


def mesh_object(name, verts, faces, mat=None, smooth=True, sharp_angle=35.0, loc=(0, 0, 0), rot=(0, 0, 0)):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], [tuple(f) for f in faces])
    me.validate()
    me.update()
    finalize_shading(me, smooth, sharp_angle)
    obj = link(bpy.data.objects.new(name, me))
    if mat is not None:
        mats = mat if isinstance(mat, (list, tuple)) else [mat]
        assign(obj, *mats)
    return place(obj, loc, rot)


def finalize_shading(me, smooth=True, sharp_angle=35.0):
    """Smooth shading with edges sharper than sharp_angle kept crisp."""
    bm = bmesh.new()
    bm.from_mesh(me)
    lim = math.radians(sharp_angle)
    for f in bm.faces:
        f.smooth = smooth
    for e in bm.edges:
        if len(e.link_faces) == 2:
            e.smooth = e.calc_face_angle(0.0) < lim
        else:
            e.smooth = False
    bm.to_mesh(me)
    bm.free()


def round_corners(points, radius, segments=3, closed=False, min_angle_deg=20.0):
    """Fillet (segments>1) or chamfer (segments=1) every corner of a 2D polyline whose
    turning angle exceeds min_angle_deg.  radius may be a number or a list per point
    (0 = keep sharp).  Use on lathe profiles to get machined edges that catch highlights."""
    pts = [Vector((p[0], p[1])) for p in points]
    n = len(pts)
    radii = radius if isinstance(radius, (list, tuple)) else [radius] * n
    out = []
    for i in range(n):
        p = pts[i]
        if not closed and (i == 0 or i == n - 1):
            out.append(p)
            continue
        a, c = pts[(i - 1) % n], pts[(i + 1) % n]
        d1, d2 = (a - p), (c - p)
        if d1.length < 1e-9 or d2.length < 1e-9 or radii[i] <= 0:
            out.append(p)
            continue
        ang = d1.angle(d2)
        if math.degrees(math.pi - ang) < min_angle_deg:
            out.append(p)
            continue
        r = min(radii[i], d1.length * 0.45, d2.length * 0.45)
        p1, p2 = p + d1.normalized() * r, p + d2.normalized() * r
        if segments <= 1:
            out += [p1, p2]
        else:
            # quadratic bezier through the corner (good-looking fillet)
            for k in range(segments + 1):
                t = k / segments
                out.append((1 - t) ** 2 * p1 + 2 * (1 - t) * t * p + t ** 2 * p2)
    return [(v.x, v.y) for v in out]


def lathe(name, profile, segments=128, mat=None, cap_mat=None, closed=False, angle=360.0,
          start_angle=0.0, sharp_angle=35.0, loc=(0, 0, 0), rot=(0, 0, 0), flip=False):
    """Revolve a 2D profile [(r, z), ...] around the object Z axis.

    * Open profile: list points bottom->top along the OUTSIDE surface (normals face +r).
      Points with r == 0 collapse to a pole (closed ends).
    * closed=True: the profile is a cross-section loop (e.g. a wall with thickness);
      orientation is fixed automatically.
    * angle < 360 with closed=True makes a CUT-AWAY: the two cut faces are capped with
      the profile polygon and get material slot 1 (cap_mat, e.g. C.mat_section()).
    Wrap profiles in round_corners() for chamfered / filleted machined edges.
    """
    prof = [(max(0.0, float(r)), float(z)) for r, z in profile]
    full = abs(angle - 360.0) < 1e-6
    if closed:
        area = 0.0
        for i in range(len(prof)):
            x1, y1 = prof[i]
            x2, y2 = prof[(i + 1) % len(prof)]
            area += x1 * y2 - x2 * y1
        if area < 0:
            prof = prof[::-1]
    if flip:
        prof = prof[::-1]
    nseg = segments if full else max(2, int(round(segments * angle / 360.0)))
    nang = nseg if full else nseg + 1
    a0 = math.radians(start_angle)
    da = math.radians(angle) / nseg
    verts, index = [], []
    for (r, z) in prof:
        if r < 1e-7:
            index.append([len(verts)] * nang)
            verts.append((0.0, 0.0, z))
        else:
            row = []
            for j in range(nang):
                a = a0 + j * da
                row.append(len(verts))
                verts.append((r * math.cos(a), r * math.sin(a), z))
            index.append(row)
    faces, fmat = [], []
    npro = len(prof)
    rows = range(npro) if closed else range(npro - 1)
    for i in rows:
        i2 = (i + 1) % npro
        for j in range(nseg):
            j2 = (j + 1) % nang
            q = [index[i][j], index[i][j2], index[i2][j2], index[i2][j]]
            # remove duplicated pole vertices
            f = []
            for v in q:
                if v not in f:
                    f.append(v)
            if len(f) >= 3:
                faces.append(f)
                fmat.append(0)
    if closed and not full:
        faces.append([index[i][0] for i in range(npro)])
        fmat.append(1)
        faces.append([index[i][nang - 1] for i in reversed(range(npro))])
        fmat.append(1)
    obj = mesh_object(name, verts, faces, None, True, sharp_angle, loc, rot)
    if mat is not None:
        assign(obj, mat, cap_mat or mat)
        for p, mi in zip(obj.data.polygons, fmat):
            p.material_index = mi
    return obj


def cylinder(name, r, h, mat=None, segments=128, chamfer=0.03, z0=0.0, loc=(0, 0, 0), rot=(0, 0, 0)):
    """Solid cylinder from z0 to z0+h with chamfered rim edges."""
    c = chamfer
    prof = [(0, z0), (r - c, z0), (r, z0 + c), (r, z0 + h - c), (r - c, z0 + h), (0, z0 + h)]
    return lathe(name, prof, segments, mat, loc=loc, rot=rot)


def tube(name, r_out, r_in, h, mat=None, segments=128, chamfer=0.02, z0=0.0, loc=(0, 0, 0), rot=(0, 0, 0),
         angle=360.0, cap_mat=None):
    """Hollow tube / ring with chamfered edges (closed cross-section)."""
    c = chamfer
    prof = [(r_in + c, z0), (r_out - c, z0), (r_out, z0 + c), (r_out, z0 + h - c), (r_out - c, z0 + h),
            (r_in + c, z0 + h), (r_in, z0 + h - c), (r_in, z0 + c)]
    return lathe(name, prof, segments, mat, cap_mat, closed=True, angle=angle, loc=loc, rot=rot)


def box(name, size, mat=None, bevel=0.05, segments=3, loc=(0, 0, 0), rot=(0, 0, 0)):
    """Box (size = full dimensions) with a bevel modifier for rounded machined edges."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * size[0], v.co.y * size[1], v.co.z * size[2]))
    bm.to_mesh(me)
    bm.free()
    obj = link(bpy.data.objects.new(name, me))
    if bevel > 0:
        bv = obj.modifiers.new('Bevel', 'BEVEL')
        bv.width = bevel
        bv.segments = segments
        bv.limit_method = 'ANGLE'
        bv.harden_normals = True
    for p in me.polygons:
        p.use_smooth = True
    if mat is not None:
        assign(obj, mat)
    return place(obj, loc, rot)


def hex_prism(name, across_flats, h, mat=None, chamfer=0.03, loc=(0, 0, 0), rot=(0, 0, 0)):
    """Hex nut / bolt head (axis Z, from z=0 to h)."""
    r = across_flats / 2 / math.cos(math.pi / 6)
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=6, radius1=r, radius2=r, depth=h)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, h / 2))
    bm.to_mesh(me)
    bm.free()
    obj = link(bpy.data.objects.new(name, me))
    bv = obj.modifiers.new('Bevel', 'BEVEL')
    bv.width = chamfer
    bv.segments = 2
    bv.limit_method = 'ANGLE'
    bv.harden_normals = True
    for p in me.polygons:
        p.use_smooth = True
    if mat is not None:
        assign(obj, mat)
    return place(obj, loc, rot)


def socket_screw(name, d=0.5, mat=None, loc=(0, 0, 0), rot=(0, 0, 0), parent=None):
    """Socket-head cap screw head (domed cylinder with a hex socket), axis +Z, sits on z=0.
    Great for scattering precise fastener details on machine panels."""
    r = d / 2
    h = d * 0.62
    rs = d * 0.22
    prof = round_corners([(0, h - 0.18 * d), (rs, h - 0.18 * d), (rs, h), (r * 0.9, h), (r, h * 0.82),
                          (r, 0), (0, 0)], d * 0.06, 2)
    obj = lathe(name, prof[::-1], 48, mat or mat_gunmetal(), loc=loc, rot=rot)
    if parent:
        obj.parent = parent
    return obj


def polar_array(obj, count, radius=None, axis_center=(0, 0, 0), start_deg=0.0, linked=True):
    """Copies of obj rotated about world Z around axis_center. The original stays as copy 0.
    If radius is given the original is first moved to (radius, 0, z) relative to centre."""
    objs = [obj]
    cx, cy, cz = axis_center
    if radius is not None:
        obj.location = (cx + radius, cy, obj.location.z)
    base_loc = obj.location.copy()
    base_rot = obj.rotation_euler.copy()
    for i in range(count):
        a = math.radians(start_deg) + 2 * math.pi * i / count
        o = obj if i == 0 else obj.copy()
        if i and not linked:
            o.data = obj.data.copy()
        if i:
            link(o)
            objs.append(o)
        rel = Vector((base_loc.x - cx, base_loc.y - cy, 0.0))
        rel.rotate(Euler((0, 0, a)))
        o.location = (cx + rel.x, cy + rel.y, base_loc.z)
        o.rotation_euler = (base_rot.x, base_rot.y, base_rot.z + a)
    return objs


def text(name, body, size=1.0, mat=None, font=FONT_MONO, extrude=0.0, align='CENTER',
         loc=(0, 0, 0), rot=(0, 0, 0), parent=None):
    cu = bpy.data.curves.new(name, 'FONT')
    cu.body = body
    cu.size = size
    cu.extrude = extrude
    cu.align_x = align
    cu.align_y = 'CENTER'
    try:
        cu.font = bpy.data.fonts.load(font, check_existing=True)
    except Exception:
        pass
    obj = link(bpy.data.objects.new(name, cu))
    if mat is not None:
        cu.materials.append(mat)
    place(obj, loc, rot, parent=parent)
    return obj


def backdrop(name='Backdrop', width=400.0, depth=300.0, height=200.0, curve_r=60.0, mat=None,
             loc=(0, 0, 0), rot=(0, 0, 0)):
    """Seamless cyclorama: floor toward -Y that bends up into a wall at +Y."""
    prof = [(-depth, 0.0)]
    steps = 16
    for i in range(steps + 1):
        a = math.pi / 2 * i / steps
        prof.append((curve_r * math.sin(a), curve_r - curve_r * math.cos(a)))
    prof.append((curve_r, height))
    hw = width / 2
    verts, faces = [], []
    for (y, z) in prof:
        verts += [(-hw, y, z), (hw, y, z)]
    for i in range(len(prof) - 1):
        a = 2 * i
        faces.append((a, a + 1, a + 3, a + 2))
    obj = mesh_object(name, verts, faces, mat or mat_backdrop(), True, 80.0, loc, rot)
    return obj


# =============================================================================
# COFFEE BEAN GENERATOR
# =============================================================================
_BEAN_GREEN = dict(a=0.50, b=0.35, c=0.29, flat=0.34, w=0.016, depth=0.05, sh_w=0.045, sh_d=0.011)
_BEAN_ROAST = dict(a=0.565, b=0.405, c=0.335, flat=0.38, w=0.017, depth=0.12, sh_w=0.08, sh_d=0.03)


def _bean_point(theta, phi, P, var):
    x = math.cos(theta)
    st = math.sin(theta)
    y = st * math.cos(phi)
    z = st * math.sin(phi)
    # slightly blunter ends (superellipse along length)
    xs = math.copysign(abs(x) ** 0.92, x)
    X = P['a'] * xs * var['sa']
    Y = P['b'] * y * var['sb']
    fz = P['flat'] + (1.0 - P['flat']) / (1.0 + math.exp(-z * 7.0))
    Z = P['c'] * z * fz * var['sc']
    # banana bend + asymmetry
    Z += var['bend'] * (x * x - 0.35) * P['c']
    Y += var['skew'] * x * P['b'] * 0.08
    crease = 0.0
    if z < 0.3:
        # S-curved slit that tapers to points before the ends; the two halves of
        # the seed roll into it (shoulder), like the fold of a real coffee bean.
        s = var['samp'] * math.sin(math.pi * x * 0.9 + var['sphase']) * P['b']
        d = Y - s
        taper = max(0.0, 1.0 - (x / 0.82) ** 2)
        tw, td = taper ** 0.5, taper ** 0.7
        side = min(1.0, max(0.0, (-z - 0.05) / 0.4))
        side = side * side * (3 - 2 * side)
        w = P['w'] * var['wmul'] * (0.35 + 0.65 * tw)
        slit = math.exp(-(d / w) ** 2)
        shoulder = math.exp(-(d / (P['sh_w'] * (0.5 + 0.5 * tw))) ** 2)
        Z += (P['depth'] * slit + P['sh_d'] * shoulder) * td * side
        crease = min(1.0, slit * 1.2 + 0.25 * shoulder) * td * side
    # organic irregularity
    n = noise.noise(Vector((X * 2.2 + var['off'], Y * 2.2, Z * 2.2)))
    k = 1.0 + 0.018 * n
    return Vector((X * k, Y * k, Z * k)), crease


def make_bean(name='Bean', seed=0, detail='high', roast=0.0, mat=None, shape_key=True,
              loc=(0, 0, 0), rot=(0, 0, 0)):
    """Procedural coffee bean (crease on the flat -Z side, long axis = X, ~1 BU long).

    detail: 'hero' (~45k verts, extreme macro), 'high' (~16k), 'low' (~2.5k, crowds).
    roast: sets obj['roast'] (drives colour/gloss in mat_bean).
    shape_key: adds shape key 'Roasted' (green beans swell ~13% and the crease opens when
               roasted).  Basis = green shape.  Animate with
               C.bake(obj.data.shape_keys.key_blocks['Roasted'], 'value', fn) or use
               C.set_roast(obj, value) for a still.
    For crowds call make_bean once per variant and use C.instance(obj, ...) (linked mesh).
    """
    rnd = random.Random(seed)
    var = dict(sa=rnd.uniform(0.93, 1.07), sb=rnd.uniform(0.92, 1.06), sc=rnd.uniform(0.92, 1.08),
               bend=rnd.uniform(-0.06, 0.06), skew=rnd.uniform(-1, 1), samp=rnd.uniform(0.05, 0.12),
               sphase=rnd.uniform(-0.3, 0.3), off=rnd.uniform(0, 100),
               wmul={'hero': 1.0, 'high': 1.25, 'low': 2.4}[detail])
    nt, nu, nd = {'hero': (180, 200, 160), 'high': (100, 112, 80), 'low': (36, 40, 16)}[detail]
    thetas = [math.pi * i / nt for i in range(nt + 1)]
    phi0 = 1.5 * math.pi
    phis = set(round(2 * math.pi * j / nu, 6) for j in range(nu))
    for j in range(nd + 1):
        phis.add(round(phi0 - 0.42 + 0.84 * j / nd, 6))
    phis = sorted(p % (2 * math.pi) for p in phis)
    # drop near-duplicates
    clean = []
    for p in phis:
        if not clean or p - clean[-1] > 1e-4:
            clean.append(p)
    phis = clean
    nphi = len(phis)
    verts_g, verts_r, crease = [], [], []
    index = []
    for i, th in enumerate(thetas):
        if i == 0 or i == nt:
            vg, cg = _bean_point(th, 0.0, _BEAN_GREEN, var)
            vr, _ = _bean_point(th, 0.0, _BEAN_ROAST, var)
            index.append([len(verts_g)] * nphi)
            verts_g.append(vg)
            verts_r.append(vr)
            crease.append(0.0)
            continue
        row = []
        for ph in phis:
            vg, cg = _bean_point(th, ph, _BEAN_GREEN, var)
            vr, cr = _bean_point(th, ph, _BEAN_ROAST, var)
            row.append(len(verts_g))
            verts_g.append(vg)
            verts_r.append(vr)
            crease.append(max(cg, cr))
        index.append(row)
    faces = []
    for i in range(nt):
        for j in range(nphi):
            j2 = (j + 1) % nphi
            q = [index[i][j], index[i + 1][j], index[i + 1][j2], index[i][j2]]
            f = []
            for v in q:
                if v not in f:
                    f.append(v)
            if len(f) >= 3:
                faces.append(f)
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts_g], [], faces)
    me.validate()
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(me)
    bm.free()
    attr = me.attributes.new('crease', 'FLOAT', 'POINT')
    attr.data.foreach_set('value', crease)
    obj = link(bpy.data.objects.new(name, me))
    if shape_key:
        obj.shape_key_add(name='Basis', from_mix=False)
        sk = obj.shape_key_add(name='Roasted', from_mix=False)
        for k, v in enumerate(verts_r):
            sk.data[k].co = v
        sk.value = min(1.0, roast / 0.7)
    obj['roast'] = float(roast)
    assign(obj, mat or mat_bean())
    return place(obj, loc, rot)


def set_roast(obj, roast):
    """Set colour (obj['roast']) and swelling shape key for a still."""
    obj['roast'] = float(roast)
    if obj.data.shape_keys and 'Roasted' in obj.data.shape_keys.key_blocks:
        obj.data.shape_keys.key_blocks['Roasted'].value = min(1.0, roast / 0.7)


def instance(src, name, loc=(0, 0, 0), rot=(0, 0, 0), scale=None, roast=None):
    """Linked duplicate (shares mesh): cheap crowds of beans / bolts / granules."""
    o = src.copy()
    o.name = name
    link(o)
    if roast is not None:
        o['roast'] = float(roast)
    return place(o, loc, rot, scale)


# =============================================================================
# LIGHTS
# =============================================================================
def _aim(obj, target):
    d = Vector(target) - obj.location
    obj.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()


def area_light(name, loc, target=(0, 0, 0), size=(20.0, 20.0), irradiance=3.0, kelvin_k=5600,
               color=None, shape='RECTANGLE', spread_deg=180.0, visible_glossy=True, visible_camera=False):
    """Area light aimed at target.  `irradiance` = light delivered at the target
    (calibrated, scale independent).  Under AgX a mid-grey card reads mid-grey at ~2.
    Typical: key 1.2-2, fill 0.1-0.3, rim strip 2-5.  Keep the total modest: the look is
    LOW-KEY (dark, contrasty) and roasted coffee has albedo ~0.05-0.1."""
    L = bpy.data.lights.new(name, 'AREA')
    L.shape = shape
    L.size = size[0]
    L.size_y = size[1]
    L.color = color or kelvin(kelvin_k)
    L.spread = math.radians(spread_deg)
    obj = link(bpy.data.objects.new(name, L))
    obj.location = Vector(loc)
    _aim(obj, target)
    d = (Vector(target) - Vector(loc)).length
    L.energy = irradiance * math.pi * d * d
    obj.visible_camera = visible_camera
    obj.visible_glossy = visible_glossy
    return obj


def spot_light(name, loc, target=(0, 0, 0), irradiance=3.0, kelvin_k=3200, color=None, angle_deg=30.0,
               blend=0.5, radius=1.0):
    L = bpy.data.lights.new(name, 'SPOT')
    L.spot_size = math.radians(angle_deg)
    L.spot_blend = blend
    L.shadow_soft_size = radius
    L.color = color or kelvin(kelvin_k)
    obj = link(bpy.data.objects.new(name, L))
    obj.location = Vector(loc)
    _aim(obj, target)
    d = (Vector(target) - Vector(loc)).length
    L.energy = irradiance * 4 * math.pi * d * d * 1.8  # calibrated: ~irradiance at target
    return obj


def point_light(name, loc, power=100.0, kelvin_k=3000, color=None, radius=0.5):
    L = bpy.data.lights.new(name, 'POINT')
    L.energy = power
    L.shadow_soft_size = radius
    L.color = color or kelvin(kelvin_k)
    obj = link(bpy.data.objects.new(name, L))
    obj.location = Vector(loc)
    return obj


def studio_rig(target=(0, 0, 0), dist=60.0, key=1.2, rim=3.0, top=0.25, fill=0.1, warm_accent=0.0,
               cam_az_deg=-90.0):
    """Classic dark-studio product lighting around `target`:
    big soft key (front-left-high), two hard rim strips behind (left/right), overhead
    diffuser and a weak front-right fill.  cam_az_deg = azimuth of the camera as seen from the
    subject (default -90 = camera on -Y).  dist scales the rig to the subject.
    Returns dict of light objects (tweak energy / position per shot)."""
    t = Vector(target)

    def at(az, el, r):
        a = math.radians(cam_az_deg + az)
        e = math.radians(el)
        return t + Vector((math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), math.sin(e))) * r

    rig = {}
    rig['key'] = area_light('Key', at(-45, 40, dist), t, (dist * 0.6, dist * 0.4), key, 5600)
    rig['rimL'] = area_light('RimL', at(-150, 15, dist * 0.9), t, (dist * 0.04, dist * 0.9), rim, 7000,
                             spread_deg=60)
    rig['rimR'] = area_light('RimR', at(150, 15, dist * 0.9), t, (dist * 0.04, dist * 0.9), rim, 7000,
                             spread_deg=60)
    rig['top'] = area_light('Top', t + Vector((0, 0, dist)), t, (dist * 0.8, dist * 0.8), top, 6000)
    if fill:
        rig['fill'] = area_light('Fill', at(55, 15, dist), t, (dist * 0.5, dist * 0.5), fill, 5000)
    if warm_accent:
        rig['warm'] = area_light('Warm', at(110, 5, dist * 0.7), t, (dist * 0.15, dist * 0.15),
                                 warm_accent, 2700, spread_deg=90)
    return rig


# =============================================================================
# CAMERA
# =============================================================================
def camera_rig(loc=(0, -30, 10), target=(0, 0, 0), lens=50.0, fstop=4.0, sensor=36.0, focus=None,
               clip_start=0.05, clip_end=5000.0):
    """Camera with a Track-To constraint aimed at empty 'CamTarget'.
    DOF focuses on 'CamFocus' (defaults to the target location; move it for rack focus).
    Returns (cam, target_empty, focus_empty).  Animate cam / target / focus with bake_loc.

    fstop is a REAL photographic f-number. Cycles DOF ignores the cm unit scale, so this
    sets aperture_fstop = fstop / 100 (physically correct for 1 BU = 1 cm).  Real macro
    on a bean at f/8 is razor thin; f/16-f/32 keeps a whole bean sharp; a 30 cm machine
    at f/2.8-f/5.6 gives a pleasant product-shot falloff.
    To animate:  C.bake(cam.data.dof, 'aperture_fstop', lambda f: real_fstop(f) / 100)."""
    cd = bpy.data.cameras.new('Camera')
    cd.lens = lens
    cd.sensor_width = sensor
    cd.clip_start = clip_start
    cd.clip_end = clip_end
    cam = link(bpy.data.objects.new('Camera', cd))
    cam.location = loc
    tgt = empty('CamTarget', target, size=1.0)
    foc = empty('CamFocus', focus if focus is not None else target, size=0.5)
    c = cam.constraints.new('TRACK_TO')
    c.target = tgt
    c.track_axis = 'TRACK_NEGATIVE_Z'
    c.up_axis = 'UP_Y'
    cd.dof.use_dof = True
    cd.dof.focus_object = foc
    cd.dof.aperture_fstop = fstop / 100.0
    cd.dof.aperture_blades = 7
    cd.dof.aperture_rotation = math.radians(10)
    bpy.context.scene.camera = cam
    return cam, tgt, foc


# =============================================================================
# ANIMATION (baked per-frame)
# =============================================================================
def clamp01(t):
    return 0.0 if t < 0 else 1.0 if t > 1 else t


def lerp(a, b, t):
    if hasattr(a, '__len__'):
        return tuple(x + (y - x) * t for x, y in zip(a, b))
    return a + (b - a) * t


def remap(f, f0, f1):
    """Frame f -> 0..1 between frames f0 and f1 (clamped)."""
    return clamp01((f - f0) / float(f1 - f0)) if f1 != f0 else float(f >= f1)


def smoothstep(t):
    t = clamp01(t)
    return t * t * (3 - 2 * t)


def smootherstep(t):
    t = clamp01(t)
    return t * t * t * (t * (t * 6 - 15) + 10)


def ease_in_cubic(t):
    t = clamp01(t)
    return t ** 3


def ease_out_cubic(t):
    t = clamp01(t)
    return 1 - (1 - t) ** 3


def ease_in_out_cubic(t):
    t = clamp01(t)
    return 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def ease_in_out_sine(t):
    t = clamp01(t)
    return -(math.cos(math.pi * t) - 1) / 2


def ease_out_expo(t):
    t = clamp01(t)
    return 1.0 if t >= 1 else 1 - 2 ** (-10 * t)


def ease_out_back(t, s=1.70158):
    t = clamp01(t)
    return 1 + (s + 1) * (t - 1) ** 3 + s * (t - 1) ** 2


def ease_out_bounce(t):
    t = clamp01(t)
    n, d = 7.5625, 2.75
    if t < 1 / d:
        return n * t * t
    if t < 2 / d:
        t -= 1.5 / d
        return n * t * t + 0.75
    if t < 2.5 / d:
        t -= 2.25 / d
        return n * t * t + 0.9375
    t -= 2.625 / d
    return n * t * t + 0.984375


def damped_spring(t, freq=3.0, damping=4.0):
    """0 -> 1 with a mechanical overshoot/settle (t in seconds after the trigger)."""
    if t <= 0:
        return 0.0
    return 1 - math.exp(-damping * t) * math.cos(2 * math.pi * freq * t)


def fcurves_of(idblock):
    idblock = getattr(idblock, 'id_data', None) or idblock  # ShapeKey / node socket -> owning ID
    ad = idblock.animation_data
    if not ad or not ad.action:
        return []
    from bpy_extras import anim_utils
    cb = anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot)
    return list(cb.fcurves) if cb else []


def _linearize(idblock):
    for fc in fcurves_of(idblock):
        for kp in fc.keyframe_points:
            kp.interpolation = 'LINEAR'


def bake(idblock, data_path, fn, f0=1, f1=None, index=-1, step=1):
    """Key `idblock.<data_path>` on every frame f0..f1 with value fn(frame).
    data_path is an attribute ('location', 'value', 'lens', ...) or a custom
    property path like '["roast"]'.  fn may return a scalar or a sequence."""
    f1 = f1 or bpy.context.scene.frame_end
    for f in range(f0, f1 + 1, step):
        v = fn(f)
        if data_path.startswith('["'):
            idblock[data_path[2:-2]] = v
        elif index >= 0:
            getattr(idblock, data_path)[index] = v
        else:
            setattr(idblock, data_path, v)
        idblock.keyframe_insert(data_path, index=index, frame=f)
    _linearize(idblock)


def bake_loc(obj, fn, f0=1, f1=None):
    bake(obj, 'location', lambda f: Vector(fn(f)), f0, f1)


def bake_rot(obj, fn, f0=1, f1=None):
    """fn returns Euler angles in DEGREES (x, y, z)."""
    bake(obj, 'rotation_euler', lambda f: Euler([math.radians(a) for a in fn(f)], obj.rotation_mode
                                                if obj.rotation_mode in {'XYZ', 'XZY', 'YXZ', 'YZX', 'ZXY', 'ZYX'}
                                                else 'XYZ'), f0, f1)


def bake_scale(obj, fn, f0=1, f1=None):
    bake(obj, 'scale', lambda f: Vector(fn(f)) if hasattr(fn(f), '__len__') else Vector((fn(f),) * 3), f0, f1)


def bake_prop(obj, prop, fn, f0=1, f1=None):
    """Animate a custom property such as obj['roast'] or obj['heat'] (read by materials)."""
    if prop not in obj:
        obj[prop] = 0.0
    bake(obj, f'["{prop}"]', fn, f0, f1)


def bake_matrix(obj, fn, f0=1, f1=None):
    """fn(frame) -> 4x4 world Matrix; keys location/rotation/scale every frame."""
    f1 = f1 or bpy.context.scene.frame_end
    obj.rotation_mode = 'XYZ'
    prev = None
    for f in range(f0, f1 + 1):
        m = fn(f)
        loc, q, sc = m.decompose()
        e = q.to_euler('XYZ', prev) if prev is not None else q.to_euler('XYZ')
        prev = e
        obj.location, obj.rotation_euler, obj.scale = loc, e, sc
        obj.keyframe_insert('location', frame=f)
        obj.keyframe_insert('rotation_euler', frame=f)
        obj.keyframe_insert('scale', frame=f)
    _linearize(obj)


def hide_between(obj, visible_fn, f0=1, f1=None):
    """Key render visibility: visible_fn(frame) -> bool."""
    f1 = f1 or bpy.context.scene.frame_end
    for f in range(f0, f1 + 1):
        obj.hide_render = not visible_fn(f)
        obj.keyframe_insert('hide_render', frame=f)
        obj.hide_viewport = obj.hide_render
        obj.keyframe_insert('hide_viewport', frame=f)


def orbit(center, radius, az_deg, el_deg):
    """Point on a sphere around center (az 0 = +X, -90 = -Y)."""
    a, e = math.radians(az_deg), math.radians(el_deg)
    c = Vector(center)
    return c + Vector((math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), math.sin(e))) * radius


# =============================================================================
# RENDER / OUTPUT
# =============================================================================
def shot_dir(shot, quality):
    d = os.path.join(ROOT, 'renders', shot, quality)
    os.makedirs(d, exist_ok=True)
    return d


def finalize(shot, args, events=None):
    """Write events.json (frame markers for sound design), then render per args."""
    s = bpy.context.scene
    base = os.path.join(ROOT, 'renders', shot)
    os.makedirs(base, exist_ok=True)
    if events is not None:
        with open(os.path.join(base, 'events.json'), 'w') as fh:
            json.dump({'shot': shot, 'frames': s.frame_end, 'fps': FPS, 'events': events}, fh, indent=2)
    if args.save_blend:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(args.save_blend))
    if args.no_render:
        return
    out = args.out or shot_dir(shot, args.quality)
    os.makedirs(out, exist_ok=True)
    if args.stills:
        frames = [int(x) for x in args.stills.split(',') if x.strip()]
        for f in frames:
            s.frame_set(f)
            s.render.filepath = os.path.join(out, f'{shot}_f{f:04d}.png')
            bpy.ops.render.render(write_still=True)
            print(f'[still] {s.render.filepath}', flush=True)
    if args.anim:
        if args.start:
            s.frame_start = args.start
        if args.end:
            s.frame_end = args.end
        os.makedirs(os.path.join(out, 'frames'), exist_ok=True)
        s.render.filepath = os.path.join(out, 'frames', '')
        s.render.use_overwrite = False
        s.render.use_placeholder = True
        bpy.ops.render.render(animation=True)
