"""S05 · EXTRACT · 萃取  (264 frames, 11.0 s)

Nine bars of pressure.  Liquid amber.

    blender -b --factory-startup --python shots/s05_extract.py -- --stills 1,40,58,90,118,150,200,260

Set
---
A saturated commercial group head (massive turned stainless body, bayonet collar with two
internal ears, 6 socket-head cap screws on the collar face, black gasket, perforated shower
screen with a centre screw) projects from a black powder-coated machine front panel on a
horizontal neck with a bolted flange.  Upper left on the panel: a 63 mm manometer (black dial,
white 0-16 bar scale, amber 8-10 bar arc, slim orange-tipped needle with a zero stop pin,
chrome bezel, glass).  Below: a slotted stainless drip-tray grate with the shared double-wall
glass cup.  The shared bottomless portafilter (lib/assets.py) carries a tamped puck.

Mechanism logic
---------------
* Bayonet: the portafilter lugs (0/180 deg local) pass up between the collar ears at yaw -35,
  the basket rim meets the gasket, then a +35 deg (CCW from above) turn slides the lugs over the
  ears' helical ramps, which pull the basket 1.2 mm up into the gasket.  The lugs bottom out on the
  ears' end at yaw 0: clack, micro rebound.
* Gauge: needle (pivot on the dial centre) driven by C.damped_spring 0 -> 9 bar, then a 7 Hz
  pump tremble.  It rests on a stop pin below zero before the pump starts.
* Extraction (frame-pure handler): metaball droplets bead on real hole centres
  (A.basket_hole_centers()) on the basket underside, grow, slide to the centre and pool into a
  hanging cone, which sheds a few drops and then a continuous tapered stream.  The stream radius
  follows mass conservation r ~ r0 * sqrt(v0 / v(z)) with v^2 = v0^2 + 2 g dz (deliberate
  ~0.45x slow motion).  The cup fills via A.animate_cup_fill with the volume that has arrived.
"""
import math
import os
import random
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Quaternion, Vector

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib'))
import common as C  # noqa: E402
import assets as A  # noqa: E402

SHOT, FRAMES = 's05_extract', 264
args = C.parse_args()
C.reset_scene()
scene = C.setup_scene(FRAMES, args.quality, args.samples, args.res)
# path budget: 6 transmission events cover camera -> double-wall glass (4) -> liquid; the
# 8 default added cost without visible change here
scene.cycles.transmission_bounces = 6
scene.cycles.max_bounces = 8
SPP_FINAL = {'A': 12, 'B': 12, 'C': 13}


def key_final_samples():
    """Render budget: at final quality the per-setup sample count is keyed (constant
    interpolation) so any frame rendered alone gets its own count.  OIDN cleans these to the
    same look as 32 spp here (32 spp cost ~33 / 57 / 40 s per 1080p frame for A / B / C)."""
    if args.quality != 'final' or args.samples is not None:
        return
    for f, k in ((1, 'A'), (F_B, 'B'), (F_C, 'C')):
        scene.cycles.samples = SPP_FINAL[k]
        scene.keyframe_insert('cycles.samples', frame=f)
    for fc in C.fcurves_of(scene):
        if fc.data_path == 'cycles.samples':
            for kp in fc.keyframe_points:
                kp.interpolation = 'CONSTANT'



# =============================================================================
# TIMING
# =============================================================================
F_B, F_C = 67, 121             # camera cuts (setup A 1-66, B 67-120, C 121-264)
F_RISE0, F_RISE1 = 1, 30       # portafilter rises into the group
F_ROT0, F_LOCK = 37, 55        # bayonet turn, lugs hit the ear stops (clack)
F_PUMP = 70                    # pump on
F_GAUGE0 = 73                  # needle leaves its stop pin
F_BEAD0 = 124                  # first droplets appear on the basket underside
F_MERGE0 = 148                 # droplets start sliding to the centre
F_DRIPS = (163, 169, 174)      # first single drops shed by the cone
F_STREAM = 178                 # continuous stream starts
YAW_IN = -35.0
Z_G = 12.8                     # gasket sealing plane (portafilter root z when locked)
Z_LOCK = Z_G - 0.004
RAMP = 0.12                    # lift of the bayonet ramps
G_EFF = 981.0 * 0.45 ** 2      # deliberate slow motion for the liquid (~0.45x)

# =============================================================================
# WORLD (procedural studio baked to an equirect like s01 -- cheaper per sample)
# =============================================================================
WORLD_STRENGTH = 0.32
_STUDIO_PANELS = [(0, 180, 72, 90, 0.55), (-130, 22, 8, 42, 1.1), (-50, 14, 5, 30, 0.35),
                  (35, 3.0, -5, 55, 3.0), (145, 3.0, -5, 55, 3.0), (90, 30, -8, 4, 0.12)]


def world_to_image(world, res=(2048, 1024)):
    w, h = res
    az = ((np.arange(w) + 0.5) / w - 0.5) * 360.0
    el = ((np.arange(h) + 0.5) / h - 0.5) * 180.0
    AZ, EL = np.meshgrid(az, el)

    def smooth_falloff(d, edge, soft):
        t = np.clip((edge - d) / soft, 0.0, 1.0)
        return t * t * (3.0 - 2.0 * t)
    total = np.full_like(AZ, 0.012)
    for (a0, aw, e0, e1, st) in _STUDIO_PANELS:
        d = np.abs(np.mod(AZ - a0 + 180.0, 360.0) - 180.0)
        fa = smooth_falloff(d, aw, max(0.6, aw * 0.15))
        ec, ew = (e0 + e1) / 2.0, (e1 - e0) / 2.0
        fe = smooth_falloff(np.abs(EL - ec), ew, max(0.8, ew * 0.2))
        total += fa * fe * st
    px = np.ones((h, w, 4), dtype=np.float32)
    px[..., 0], px[..., 1], px[..., 2] = total * 0.97, total * 0.99, total
    img = bpy.data.images.new('S05StudioEnv', w, h, alpha=True, float_buffer=True)
    img.colorspace_settings.name = 'Linear Rec.709'
    img.pixels.foreach_set(px.ravel())
    img.pack()
    nt = world.node_tree
    env = [n for n in nt.nodes if n.type == 'BACKGROUND' and n.inputs['Color'].is_linked][0]
    for lk in list(env.inputs['Color'].links):
        nt.links.remove(lk)
    nb = C.NB(nt, clear=False)
    tc = nb.n('ShaderNodeTexCoord')
    nrm = nb.n('ShaderNodeVectorMath', operation='NORMALIZE')
    nb.link(tc, 'Generated', nrm, 0)
    sep = nb.n('ShaderNodeSeparateXYZ')
    nb.link(nrm, 'Vector', sep, 'Vector')
    rot = nb.n('ShaderNodeValue')          # keyed per camera setup (world azimuth offset, in turns)
    rot.name = 'S05WorldRot'
    u = nb.math('ADD', nb.math('MULTIPLY', nb.math('ARCTAN2', nb.out(sep, 'Y'), nb.out(sep, 'X')), 0.5 / math.pi), 0.5)
    u = nb.math('SUBTRACT', u, rot.outputs[0])
    v = nb.math('ADD', nb.math('MULTIPLY', nb.math('ARCSINE', nb.out(sep, 'Z')), 1.0 / math.pi), 0.5)
    uv = nb.n('ShaderNodeCombineXYZ')
    nb.t.links.new(u, uv.inputs[0])
    nb.t.links.new(v, uv.inputs[1])
    it = nb.n('ShaderNodeTexImage', interpolation='Linear', extension='REPEAT')
    it.image = img
    nb.link(uv, 'Vector', it, 'Vector')
    nb.link(it, 'Color', env, 'Color')
    used, stack = set(), [n for n in nt.nodes if n.type == 'OUTPUT_WORLD']
    while stack:
        n = stack.pop()
        if n.name in used:
            continue
        used.add(n.name)
        stack += [lk.from_node for sk in n.inputs for lk in sk.links]
    for n in [n for n in nt.nodes if n.name not in used]:
        nt.nodes.remove(n)


C.setup_world(strength=WORLD_STRENGTH)
world_to_image(scene.world)
# setup C: swing the studio strips (az 35 / 145) 55 deg so they are not refracted as hard
# white bars straight through the middle of the double-wall glass
_wr = scene.world.node_tree.nodes['S05WorldRot'].outputs[0]
for _f in range(1, FRAMES + 1):
    _wr.default_value = (55.0 / 360.0) if _f >= 121 else 0.0
    _wr.keyframe_insert('default_value', frame=_f)
for _fc in C.fcurves_of(scene.world.node_tree):
    for _kp in _fc.keyframe_points:
        _kp.interpolation = 'CONSTANT'


# =============================================================================
# MATERIALS
# =============================================================================
def mat_turned_fine(name, color=(0.80, 0.80, 0.81), rough=0.15, scale=1.0, aniso=0.75):
    """Lathe finish: fine concentric grooves about the object origin, radial anisotropy."""
    m, new = C._new_material(name)
    if not new:
        return m
    nb = C.NB(m.node_tree)
    tc = nb.n('ShaderNodeTexCoord')
    w1 = nb.n('ShaderNodeTexWave', wave_type='RINGS', rings_direction='SPHERICAL', wave_profile='SIN',
              Scale=240.0 * scale, Distortion=0.12, Detail=1.0)
    nb.link(tc, 'Object', w1, 'Vector')
    w2 = nb.n('ShaderNodeTexWave', wave_type='RINGS', rings_direction='SPHERICAL', wave_profile='SAW',
              Scale=19.0 * scale, Distortion=0.6, Detail=2.0)
    nb.link(tc, 'Object', w2, 'Vector')
    h = nb.math('ADD', nb.math('MULTIPLY', nb.out(w1, 'Factor'), 0.75), nb.math('MULTIPLY', nb.out(w2, 'Factor'), 0.25))
    bsdf = nb.n('ShaderNodeBsdfPrincipled', Metallic=1.0)
    C.sock(bsdf, 'Base Color').default_value = (*color, 1.0)
    nb.t.links.new(nb.maprange(nb.out(w2, 'Factor'), 0.0, 1.0, rough * 0.85, rough * 1.2, interp='LINEAR'),
                   C.sock(bsdf, 'Roughness'))
    tg = nb.n('ShaderNodeTangent', direction_type='RADIAL', axis='Z')
    nb.link(tg, 'Tangent', bsdf, 'Tangent')
    C.sock(bsdf, 'Anisotropic').default_value = aniso
    nb.t.links.new(C._bump(nb, h, 0.03, 0.005), C.sock(bsdf, 'Normal'))
    C._finish(nb, bsdf)
    return m


def mat_screen(name='S05ShowerScreen'):
    """Shower screen: satin stainless with a fine square lattice of dark micro holes."""
    m, new = C._new_material(name)
    if not new:
        return m
    nb = C.NB(m.node_tree)
    M = nb.math
    tc = nb.n('ShaderNodeTexCoord')
    sep = nb.n('ShaderNodeSeparateXYZ')
    nb.link(tc, 'Object', sep, 'Vector')
    X, Y = nb.out(sep, 'X'), nb.out(sep, 'Y')
    p = 0.11
    fx = M('SUBTRACT', M('FRACT', M('DIVIDE', X, p)), 0.5)
    fy = M('SUBTRACT', M('FRACT', M('DIVIDE', Y, p)), 0.5)
    d = M('SQRT', M('ADD', M('MULTIPLY', fx, fx), M('MULTIPLY', fy, fy)))
    r = M('SQRT', M('ADD', M('MULTIPLY', X, X), M('MULTIPLY', Y, Y)))
    field = M('LESS_THAN', r, 2.45)
    hole = M('MULTIPLY', nb.maprange(d, 0.16, 0.24, 1.0, 0.0), field)
    col = nb.mix_rgb(hole, (0.78, 0.78, 0.79), (0.01, 0.01, 0.01))
    bsdf = nb.n('ShaderNodeBsdfPrincipled', Metallic=1.0, Roughness=0.24)
    nb.t.links.new(col, C.sock(bsdf, 'Base Color'))
    nb.t.links.new(nb.maprange(hole, 0, 1, 0.24, 0.7, interp='LINEAR'), C.sock(bsdf, 'Roughness'))
    tg = nb.n('ShaderNodeTangent', direction_type='RADIAL', axis='Z')
    nb.link(tg, 'Tangent', bsdf, 'Tangent')
    C.sock(bsdf, 'Anisotropic').default_value = 0.5
    nb.t.links.new(C._bump(nb, M('SUBTRACT', 1.0, hole), 0.4, 0.004), C.sock(bsdf, 'Normal'))
    C._finish(nb, bsdf)
    return m


def mat_stream(name='S05Espresso'):
    """Espresso for the droplets / stream: glossy transmissive surface with homogeneous
    Beer-Lambert absorption (thin edges glow amber when back-lit, the core reads dark) and
    faint 'tiger' banding along the flow (base colour modulated by a noise that the
    keyed node value 'S05Flow' scrolls downward)."""
    m, new = C._new_material(name)
    if not new:
        return m
    nb = C.NB(m.node_tree)
    tc = nb.n('ShaderNodeTexCoord')
    sep = nb.n('ShaderNodeSeparateXYZ')
    nb.link(tc, 'Object', sep, 'Vector')
    flow = nb.n('ShaderNodeValue')
    flow.name = 'S05Flow'
    flow.label = 'S05Flow'
    zz = nb.math('ADD', nb.out(sep, 'Z'), flow.outputs[0])
    cmb = nb.n('ShaderNodeCombineXYZ')
    nb.t.links.new(nb.math('MULTIPLY', nb.out(sep, 'X'), 1.5), cmb.inputs[0])
    nb.t.links.new(nb.math('MULTIPLY', nb.out(sep, 'Y'), 1.5), cmb.inputs[1])
    nb.t.links.new(nb.math('MULTIPLY', zz, 2.2), cmb.inputs[2])
    nz = nb.n('ShaderNodeTexNoise', Scale=1.0, Detail=3.0, Roughness=0.55)
    nb.link(cmb, 'Vector', nz, 'Vector')
    band = nb.maprange(nb.out(nz, 'Factor'), 0.40, 0.60, 0.0, 0.6)
    col = nb.mix_rgb(band, (1.0, 0.82, 0.60), (0.85, 0.58, 0.34))
    bsdf = nb.n('ShaderNodeBsdfPrincipled', Roughness=0.02, IOR=1.34)
    nb.t.links.new(col, C.sock(bsdf, 'Base Color'))
    C.sock(bsdf, 'Transmission Weight').default_value = 1.0
    vol = nb.n('ShaderNodeVolumeAbsorption', Density=4.5)
    C.sock(vol, 'Color').default_value = (0.85, 0.45, 0.10, 1.0)
    out = nb.n('ShaderNodeOutputMaterial', target='ALL')
    nb.link(bsdf, 0, out, 'Surface')
    nb.link(vol, 0, out, 'Volume')
    return m


def mat_dial(name='S05Dial'):
    """Gauge dial: deep black satin paint with a faint sunray brushing."""
    m, new = C._new_material(name)
    if not new:
        return m
    nb = C.NB(m.node_tree)
    tc = nb.n('ShaderNodeTexCoord')
    sep = nb.n('ShaderNodeSeparateXYZ')
    nb.link(tc, 'Object', sep, 'Vector')
    ang = nb.math('ARCTAN2', nb.out(sep, 'Y'), nb.out(sep, 'X'))
    cmb = nb.n('ShaderNodeCombineXYZ')
    nb.t.links.new(nb.math('MULTIPLY', ang, 60.0), cmb.inputs[0])
    nz = nb.n('ShaderNodeTexNoise', Scale=6.0, Detail=2.0)
    nb.link(cmb, 'Vector', nz, 'Vector')
    bsdf = nb.n('ShaderNodeBsdfPrincipled', Roughness=0.55)
    C.sock(bsdf, 'Base Color').default_value = (0.005, 0.005, 0.0055, 1.0)
    C.sock(bsdf, 'Specular IOR Level').default_value = 0.12
    C.sock(bsdf, 'Coat Weight').default_value = 0.0
    nb.t.links.new(C._bump(nb, nb.out(nz, 'Factor'), 0.05, 0.003), C.sock(bsdf, 'Normal'))
    C._finish(nb, bsdf)
    return m


def mat_thin_glass(name='S05GaugeGlass'):
    m, new = C._new_material(name)
    if not new:
        return m
    nb = C.NB(m.node_tree)
    bsdf = nb.n('ShaderNodeBsdfPrincipled', Roughness=0.0, IOR=1.52)
    C.sock(bsdf, 'Base Color').default_value = (1.0, 1.0, 1.0, 1.0)
    C.sock(bsdf, 'Transmission Weight').default_value = 1.0
    C._finish(nb, bsdf)
    return m


def mat_puck(name='S05Puck'):
    m, new = C._new_material(name)
    if not new:
        return m
    nb = C.NB(m.node_tree)
    tc = nb.n('ShaderNodeTexCoord')
    nz = nb.n('ShaderNodeTexNoise', Scale=60.0, Detail=4.0)
    nb.link(tc, 'Object', nz, 'Vector')
    col = nb.ramp(nb.out(nz, 'Factor'), [(0.3, (0.018, 0.009, 0.005)), (0.7, (0.05, 0.026, 0.013))])
    bsdf = nb.n('ShaderNodeBsdfPrincipled', Roughness=0.55)
    nb.t.links.new(col, C.sock(bsdf, 'Base Color'))
    C._finish(nb, bsdf)
    return m


def mat_grate(name='S05Grate'):
    """Brushed stainless along object X (bars run along X)."""
    return C.mat_metal(name, (0.72, 0.72, 0.73), 0.24, 'brushed', aniso=0.6, scale=1.5)


M_GROUP = mat_turned_fine('S05GroupBody', color=(0.82, 0.82, 0.83), rough=0.09, scale=0.55, aniso=0.6)
M_COLLAR = mat_turned_fine('S05Collar', color=(0.80, 0.80, 0.81), rough=0.14, scale=0.8, aniso=0.7)
M_CHROME = C.mat_chrome('S05Chrome')
M_RUBBER = C.mat_rubber('S05Gasket', color=(0.012, 0.012, 0.012))
M_SCREEN = mat_screen()
M_SCREW = C.mat_metal('S05ScrewBlack', (0.06, 0.062, 0.066), 0.28, 'turned', scale=4.0)
M_PANEL = C.mat_powdercoat('S05Panel', color=(0.006, 0.006, 0.0065), rough=0.55)
M_TRIM = C.mat_metal('S05Trim', (0.72, 0.72, 0.73), 0.22, 'brushed', aniso=0.5, scale=1.0)
M_GRATE = mat_grate()
M_TRAY = C.mat_anodized('S05Tray', color=(0.02, 0.02, 0.022), rough=0.4)
M_DIAL = mat_dial()
M_WHITE = C.mat_paint('S05DialWhite', (0.80, 0.80, 0.78), rough=0.45, coat=0.0)
M_AMBER = C.mat_paint('S05DialAmber', (0.85, 0.36, 0.035), rough=0.4, coat=0.0)
M_NEEDLE = C.mat_paint('S05Needle', (0.85, 0.30, 0.05), rough=0.3, coat=0.3)
M_GGLASS = mat_thin_glass()
M_PUCK = mat_puck()
M_STREAM = mat_stream()


# =============================================================================
# GEOMETRY HELPERS
# =============================================================================
def prism(name, pts2d, z0, z1, mat, bevel=0.01, segs=2, loc=(0, 0, 0), rot=(0, 0, 0), parent=None):
    """Extrude a CCW 2D polygon from z0 to z1 (with bevel modifier)."""
    bm = bmesh.new()
    bot = [bm.verts.new((x, y, z0)) for x, y in pts2d]
    top = [bm.verts.new((x, y, z1)) for x, y in pts2d]
    n = len(pts2d)
    bm.faces.new(top)
    bm.faces.new(bot[::-1])
    for k in range(n):
        k2 = (k + 1) % n
        bm.faces.new((bot[k], bot[k2], top[k2], top[k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    obj = C.link(bpy.data.objects.new(name, me))
    if bevel > 0:
        bv = obj.modifiers.new('Bevel', 'BEVEL')
        bv.width = bevel
        bv.segments = segs
        bv.limit_method = 'ANGLE'
        bv.angle_limit = math.radians(30)
        bv.harden_normals = True
    C.assign(obj, mat)
    C.place(obj, loc, rot, parent=parent)
    return obj


def sector_mesh(name, r0, r1, a0, a1, z, mat, n=48, parent=None):
    """Flat annular sector (angles in radians, CCW) at height z, facing +Z."""
    verts, faces = [], []
    for k in range(n + 1):
        a = a0 + (a1 - a0) * k / n
        verts += [(r0 * math.cos(a), r0 * math.sin(a), z), (r1 * math.cos(a), r1 * math.sin(a), z)]
    for k in range(n):
        i = 2 * k
        faces.append((i, i + 1, i + 3, i + 2))
    o = C.mesh_object(name, verts, faces, mat, smooth=False)
    if parent:
        o.parent = parent
    return o


def parent_keep(objs, parent):
    for o in objs:
        o.parent = parent
        o.matrix_parent_inverse = Matrix.Identity(4)


# =============================================================================
# MACHINE: front panel, group head, drip tray
# =============================================================================
PANEL_Y = 8.0
panel = C.box('FrontPanel', (90.0, 3.0, 70.0), M_PANEL, bevel=0.25, loc=(0, PANEL_Y + 1.5, Z_G + 10.0))
# brushed trim strip along the bottom edge of the panel, above the tray
trim = C.box('PanelTrim', (90.0, 0.6, 1.2), M_TRIM, bevel=0.12, loc=(0, PANEL_Y - 0.25, -1.0))

grp = C.empty('GroupHead', (0, 0, Z_G), size=3.0)

# bayonet collar: bore 4.55 below the gasket step, 3.64 above (holds the gasket)
collar_sec = C.round_corners([(4.55, -0.40), (5.30, -0.40), (5.30, 0.90), (3.64, 0.90), (3.64, -0.02),
                              (4.55, -0.02)], [0.04, 0.08, 0.0, 0.0, 0.03, 0.05], segments=3)
collar = C.lathe('GroupCollar', collar_sec, 192, M_COLLAR, closed=True, sharp_angle=40)
EAR_SPANS = ((-14.0, 40.0), (166.0, 220.0))
ears = []
for k, (a0, a1) in enumerate(EAR_SPANS):
    sec = C.round_corners([(3.84, -0.98), (4.62, -0.98), (4.62, -0.40), (4.43, -0.40), (4.43, -0.72), (3.84, -0.72)],
                          [0.03, 0.04, 0.0, 0.0, 0.02, 0.03], segments=2)
    ear = C.lathe(f'CollarEar{k}', sec, 288, M_COLLAR, M_COLLAR, closed=True, angle=a1 - a0, start_angle=a0,
                  sharp_angle=40)
    # helical lead-in ramp on the ear's top face (the lugs climb it while turning +Z)
    for v in ear.data.vertices:
        if v.co.z > -0.76 and math.hypot(v.co.x, v.co.y) < 4.45:
            a = (math.degrees(math.atan2(v.co.y, v.co.x)) - a0) % 360.0
            t = min(1.0, a / 14.0)
            v.co.z -= RAMP * (1.0 - C.smoothstep(t))
    ear.data.update()
    ears.append(ear)
    # stop block at the end of the lug pocket: the lug's leading edge (+19 deg) lands on it at yaw 0
    stop = C.lathe(f'EarStop{k}', C.round_corners([(3.84, -0.98), (4.43, -0.98), (4.43, -0.40), (3.84, -0.40)],
                                                   [0.02, 0.02, 0.0, 0.0], segments=2),
                   48, M_COLLAR, M_COLLAR, closed=True, angle=6.0, start_angle=a0 + 33.5, sharp_angle=40)
    ears.append(stop)
# black gasket and perforated shower screen recessed above it
gasket = C.lathe('Gasket', C.round_corners([(2.99, 0.0), (3.62, 0.0), (3.62, 0.62), (2.99, 0.62)],
                                           [0.06, 0.03, 0.03, 0.06], segments=3), 128, M_RUBBER, closed=True)
screen = C.cylinder('ShowerScreen', 2.985, 0.07, M_SCREEN, segments=128, chamfer=0.01, z0=0.62)
screen_screw = C.socket_screw('ScreenScrew', d=0.62, mat=M_CHROME, loc=(0, 0, 0.62), rot=(180, 0, 0))
# main body: massive turned block with decorative V-grooves and a domed cap
body_prof = [(0.0, 0.90), (5.62, 0.90), (5.62, 1.30), (5.55, 1.36), (5.62, 1.42), (5.62, 4.6), (5.55, 4.66),
             (5.62, 4.72), (5.62, 6.4), (4.9, 7.0), (4.9, 7.35), (3.6, 7.9), (0.0, 8.05)]
body_prof = C.round_corners(body_prof, [0, 0.05, 0, 0, 0, 0, 0, 0, 0.12, 0.10, 0.12, 0.8, 0], segments=5)
gbody = C.lathe('GroupBody', body_prof, 192, M_GROUP, sharp_angle=40)
# 6 socket-head cap screws on the collar face (heads point down)
scr0 = C.socket_screw('CollarScrew', d=0.44, mat=M_SCREW, loc=(4.93, 0, -0.40), rot=(180, 0, 0))
screws = C.polar_array(scr0, 6, start_deg=30.0)
# neck to the panel + bolted flange
neck = C.lathe('GroupNeck', C.round_corners([(0, 0), (2.3, 0), (2.3, 3.6), (0, 3.6)], [0, 0.08, 0.08, 0], 3), 96,
               M_GROUP, loc=(0, 4.6, 3.8), rot=(-90, 0, 0))
flange = C.cylinder('NeckFlange', 3.3, 0.45, M_COLLAR, segments=96, chamfer=0.06, loc=(0, PANEL_Y - 0.45, 3.8),
                    rot=(-90, 0, 0))
fs0 = C.socket_screw('FlangeScrew', d=0.42, mat=M_SCREW, loc=(0, 0, 0), rot=(90, 0, 0))
flange_screws = []
for k in range(4):
    a = math.radians(45 + 90 * k)
    o = fs0 if k == 0 else fs0.copy()
    if k:
        C.link(o)
    o.location = (2.65 * math.cos(a), PANEL_Y - 0.45, 3.8 + 2.65 * math.sin(a))
    flange_screws.append(o)
parent_keep([collar, gasket, screen, screen_screw, gbody, neck, flange] + ears + screws + flange_screws, grp)

# drip tray: slotted grate (real bars) over a dark tray
GR_X, GR_Y0, GR_Y1 = 13.0, -9.0, PANEL_Y - 0.1
grate_parts = []
bar = C.box('GrateBar', (2 * GR_X - 1.0, 0.26, 0.45), M_GRATE, bevel=0.05, segments=2, loc=(0, 0, -0.225))
pitch = 0.62
nbar = int((GR_Y1 - GR_Y0 - 1.0) / pitch)
for i in range(nbar):
    o = bar if i == 0 else bar.copy()
    if i:
        C.link(o)
    o.location = (0, GR_Y0 + 0.5 + pitch * (i + 0.5), -0.225)
    grate_parts.append(o)
frame_t = 0.5
for nm, sx, sy, lx, ly in (('GrateFrameF', 2 * GR_X, frame_t, 0, GR_Y0 + frame_t / 2),
                           ('GrateFrameB', 2 * GR_X, frame_t, 0, GR_Y1 - frame_t / 2),
                           ('GrateFrameL', frame_t, GR_Y1 - GR_Y0, -GR_X + frame_t / 2, (GR_Y0 + GR_Y1) / 2),
                           ('GrateFrameR', frame_t, GR_Y1 - GR_Y0, GR_X - frame_t / 2, (GR_Y0 + GR_Y1) / 2)):
    grate_parts.append(C.box(nm, (sx, sy, 0.5), M_GRATE, bevel=0.08, loc=(lx, ly, -0.25)))
tray = C.box('Tray', (2 * GR_X + 0.6, GR_Y1 - GR_Y0 + 0.6, 3.0), M_TRAY, bevel=0.2, loc=(0, (GR_Y0 + GR_Y1) / 2, -2.0))
tray_floor = C.box('TrayFloor', (2 * GR_X - 0.4, GR_Y1 - GR_Y0 - 0.4, 0.1), C.mat_powdercoat('S05TrayIn', (0.006, 0.006,
                                                                                                         0.007)),
                   bevel=0.0, loc=(0, (GR_Y0 + GR_Y1) / 2, -0.52))
tray.hide_render = True   # replaced by an open tray below (keep the grate slots dark, not filled)
tray_walls = []
for nm, sx, sy, lx, ly in (('TrayWallF', 2 * GR_X + 0.6, 0.4, 0, GR_Y0 - 0.2),
                           ('TrayWallL', 0.4, GR_Y1 - GR_Y0 + 0.6, -GR_X - 0.2, (GR_Y0 + GR_Y1) / 2),
                           ('TrayWallR', 0.4, GR_Y1 - GR_Y0 + 0.6, GR_X + 0.2, (GR_Y0 + GR_Y1) / 2)):
    tray_walls.append(C.box(nm, (sx, sy, 3.4), M_TRIM, bevel=0.12, loc=(lx, ly, -1.75)))

# =============================================================================
# GAUGE (manometer) on the panel, upper left
# =============================================================================
GAUGE_C = Vector((-15.0, PANEL_Y, Z_G + 10.5))
gauge = C.empty('Gauge', GAUGE_C, rot=(90, 0, 0), size=3.0)    # local +Z = toward -Y (out of the panel)
G_R = 3.15                     # dial radius
DIAL_Z = 2.0                   # dial plane in gauge local z (case depth)
case = C.lathe('GaugeCase', C.round_corners([(0, 0.0), (3.45, 0.0), (3.45, 1.80), (0, 1.80)], [0, 0.3, 0.1, 0], 4), 128,
               M_GROUP)
dial = C.cylinder('GaugeDial', G_R + 0.05, 0.20, M_DIAL, segments=128, chamfer=0.0, z0=DIAL_Z - 0.20)
bezel_p = C.round_corners([(3.05, DIAL_Z - 0.05), (3.62, DIAL_Z - 0.05), (3.62, DIAL_Z + 0.32), (3.45, DIAL_Z + 0.55),
                           (3.12, DIAL_Z + 0.55), (3.05, DIAL_Z + 0.45)], [0.0, 0.05, 0.12, 0.08, 0.03, 0.0],
                          segments=4)
bezel = C.lathe('GaugeBezel', bezel_p, 160, M_CHROME, closed=True, sharp_angle=40)
gglass = C.cylinder('GaugeGlass', 3.10, 0.09, M_GGLASS, segments=128, chamfer=0.02, z0=DIAL_Z + 0.36)
gglass.visible_shadow = False
gparts = [case, dial, bezel, gglass]
BAR_MAX = 16.0
SWEEP = 270.0


def bar_to_angle(v):
    """Dial angle (radians, CCW from +X in gauge local) of a pressure value."""
    return math.radians(225.0 - SWEEP * v / BAR_MAX)


# ticks: minor every 0.5 bar, major every 1 bar, numbers every 2
tv, tf = [], []
for k in range(int(BAR_MAX * 2) + 1):
    v = k * 0.5
    a = bar_to_angle(v)
    major = k % 2 == 0
    big = k % 4 == 0
    r1 = 2.95
    r0 = 2.45 if big else (2.62 if major else 2.75)
    hw = 0.045 if big else (0.03 if major else 0.018)
    ca, sa = math.cos(a), math.sin(a)
    tx, ty = -sa, ca
    i = len(tv)
    for rr, s in ((r0, -1), (r1, -1), (r1, 1), (r0, 1)):
        tv.append((rr * ca + s * hw * tx, rr * sa + s * hw * ty, DIAL_Z + 0.004))
    tf.append((i, i + 1, i + 2, i + 3))
ticks = C.mesh_object('GaugeTicks', tv, tf, M_WHITE, smooth=False)
gparts.append(ticks)
amber = sector_mesh('GaugeAmberArc', 2.97, 3.12, bar_to_angle(10.0), bar_to_angle(8.0), DIAL_Z + 0.003, M_AMBER, 40)
gparts.append(amber)
for k in range(0, int(BAR_MAX) + 1, 2):
    a = bar_to_angle(k)
    rr = 2.0
    t = C.text(f'GaugeNum{k}', str(k), size=0.42, mat=M_WHITE, font=C.FONT_SANS,
               loc=(rr * math.cos(a), rr * math.sin(a), DIAL_Z + 0.004))
    gparts.append(t)
lab = C.text('GaugeLabel', 'bar', size=0.42, mat=M_WHITE, font=C.FONT_SANS, loc=(0, -1.05, DIAL_Z + 0.004))
lab2 = C.text('GaugeLabel2', 'CL 1.0   0-16', size=0.17, mat=M_WHITE, font=C.FONT_MONO, loc=(0, -1.55, DIAL_Z + 0.004))
lab3 = C.text('GaugeLabel3', 'PUMP', size=0.22, mat=M_AMBER, font=C.FONT_MONO_BOLD, loc=(0, 1.05, DIAL_Z + 0.004))
gparts += [lab, lab2, lab3]
# stop pin just below zero
pin = C.cylinder('GaugeStopPin', 0.05, 0.16, M_CHROME, segments=16, chamfer=0.01,
                 loc=(2.25 * math.cos(bar_to_angle(-0.55)), 2.25 * math.sin(bar_to_angle(-0.55)), DIAL_Z))
gparts.append(pin)
# needle: slim tapered blade with a counterweight tail, on a hub
needle = C.empty('NeedlePivot', (0, 0, DIAL_Z + 0.12), size=0.5)
nv = [(-0.035, -0.75), (0.035, -0.75), (0.07, -0.25), (0.035, 0.0), (0.012, 2.78), (-0.012, 2.78), (-0.035, 0.0),
      (-0.07, -0.25)]
# polygon is not convex at the hub, split into two prisms (tail + blade)
ndl_blade = prism('NeedleBlade', [(0.035, 0.0), (0.011, 2.80), (-0.011, 2.80), (-0.035, 0.0)], 0.0, 0.02, M_NEEDLE,
                  bevel=0.0)
ndl_tail = prism('NeedleTail', [(-0.06, -0.70), (0.06, -0.70), (0.035, 0.0), (-0.035, 0.0)], 0.0, 0.02, M_SCREW,
                 bevel=0.0)
hub = C.lathe('NeedleHub', C.round_corners([(0, 0.0), (0.22, 0.0), (0.22, 0.06), (0.12, 0.12), (0, 0.13)],
                                           [0, 0.02, 0.03, 0.03, 0], 3), 48, M_CHROME)
parent_keep([ndl_blade, ndl_tail, hub], needle)
hub.location = (0, 0, 0.0)
ndl_blade.location = ndl_tail.location = (0, 0, 0.02)
gparts.append(needle)
parent_keep(gparts, gauge)
for o in (ndl_blade, ndl_tail, hub):
    o.parent = needle


def gauge_bar(f):
    """Needle value (bar): rests on its stop pin, damped-spring rise to 9, then pump tremble."""
    t = (f - F_GAUGE0) / C.FPS
    if t <= 0:
        return -0.45
    soft = C.smoothstep(min(1.0, t / 0.35))
    v = 9.0 * C.damped_spring(t, freq=0.85, damping=4.2) * soft
    v = -0.45 + (v + 0.45) * C.smoothstep(min(1.0, t / 0.15)) if t < 0.15 else v
    # pump tremble: 6 Hz main (4 frames / cycle) + 12 Hz partial, amplitude ~0.7 deg -> ~0.04 bar
    trem = C.smoothstep(min(1.0, max(0.0, (t - 0.35) / 0.6)))
    k = BAR_MAX / SWEEP
    v += trem * k * (0.65 * math.sin(2 * math.pi * 6.0 * t) + 0.25 * math.sin(2 * math.pi * 12.0 * t + 1.3))
    return v


C.bake(needle, 'rotation_euler', lambda f: Euler((0, 0, bar_to_angle(gauge_bar(f)) - math.pi / 2)), 1, FRAMES)

# =============================================================================
# PORTAFILTER (shared) + PUCK
# =============================================================================
pf = A.make_portafilter('PF', bottomless=True)
pf_root = pf['root']
puck_prof = []
zs = np.linspace(A.BASKET_FLOOR_Z + 0.003, -0.72, 24)
puck_prof.append((0.0, zs[0]))
for z in zs:
    puck_prof.append((A.basket_inner_radius_at(z) - 0.006, z))
puck_prof.append((0.0, zs[-1]))
puck = C.lathe('Puck', puck_prof, 160, M_PUCK)
parent_keep([puck], pf_root)


def pf_state(f):
    """(z, yaw_deg) of the portafilter root."""
    if f <= F_RISE1:
        u = C.remap(f, F_RISE0 - 5, F_RISE1)          # already moving on frame 1
        u = C.smootherstep(0.5 + 0.5 * u) * 2.0 - 1.0  # decelerating servo, eased into the seat
        z = C.lerp(Z_G - 7.0, Z_G - RAMP - 0.004, u)
        return z, YAW_IN
    if f <= F_ROT0:
        return Z_G - RAMP - 0.004, YAW_IN
    if f < F_LOCK:
        u = (f - F_ROT0) / float(F_LOCK - F_ROT0)
        k = 1.12
        s = C.smootherstep(u / k) / C.smootherstep(1 / k)   # still moving when it hits the stop
        yaw = YAW_IN * (1.0 - s)
        ramp = C.smoothstep(min(1.0, s / 0.45))           # lugs climb the ramps early in the turn
        return Z_G - RAMP - 0.004 + RAMP * ramp, yaw
    tau = (f - F_LOCK) / C.FPS
    bounce = math.exp(-16.0 * tau) * math.sin(2 * math.pi * 9.0 * tau)
    return Z_LOCK - 0.04 * abs(bounce), -1.8 * bounce


C.bake_loc(pf_root, lambda f: (0.0, 0.0, pf_state(f)[0]))
C.bake_rot(pf_root, lambda f: (0.0, 0.0, pf_state(f)[1]))

# =============================================================================
# CUP + LIQUID
# =============================================================================
cup = A.make_glass_cup('Cup', loc=(0, 0, 0), mark_angle=-140)
BASKET_BOTTOM = Z_LOCK + A.BASKET_FLOOR_BOTTOM_Z       # world z of the basket underside (locked)
ML_END = 52.0
FLOW_ML_PER_F = ML_END / (FRAMES - F_STREAM + 4)
DROP_ML = 0.35


def cup_ml(f):
    ml = 0.0
    for fd in F_DRIPS:
        arr = fd + 7
        if f >= arr:
            ml += DROP_ML
    if f > F_STREAM + 6:
        ml += FLOW_ML_PER_F * (f - (F_STREAM + 6))
    return ml


def cup_level(f):
    ml = cup_ml(f)
    return 0.0 if ml <= 0 else cup['level_for_ml'](ml)


def cup_crema(f):
    ml = cup_ml(f)
    return 0.06 + 0.42 * C.smoothstep(min(1.0, ml / 22.0))


liq = A.make_cup_liquid(cup, 0.2, crema=0.3)
A.animate_cup_fill(liq, cup_level, cup_crema)

# =============================================================================
# EXTRACTION: metaball droplets + stream (frame-pure handler)
# =============================================================================
META_K = 0.575     # visible radius / element radius for BALL (stiffness 2, threshold 0.6)
mb = bpy.data.metaballs.new('EspressoMeta')
mb.resolution = 0.05
mb.render_resolution = 0.015
mb.threshold = 0.6
mb.update_method = 'UPDATE_ALWAYS' if hasattr(mb, 'update_method') else None
meta = C.link(bpy.data.objects.new('EspressoMeta', mb))
mb.materials.append(M_STREAM)

rng = random.Random(505)
holes = [(x, y) for (x, y) in A.basket_hole_centers() if math.hypot(x, y) < 2.15]
rng.shuffle(holes)
N_DROP = 34
DROPS = []
for i in range(N_DROP):
    x, y = holes[i]
    r = math.hypot(x, y)
    birth = F_BEAD0 + rng.uniform(0, 20) + 4.0 * (r / 2.15)        # centre beads slightly first
    rmax = rng.uniform(0.06, 0.11)
    grow = rng.uniform(12, 22)
    slide0 = F_MERGE0 + 14.0 * (r / 2.15) ** 0.7 + rng.uniform(0, 8)
    slide_len = 10.0 + 14.0 * r / 2.15
    DROPS.append((x, y, birth, rmax, grow, slide0, slide_len))
for _ in range(N_DROP):
    e = mb.elements.new(type='ELLIPSOID')
    e.stiffness = 2.0
N_STREAM = 80
for _ in range(N_STREAM):
    e = mb.elements.new(type='BALL')
    e.stiffness = 2.0
N_CONE = 3
for _ in range(N_CONE):
    e = mb.elements.new(type='ELLIPSOID')
    e.stiffness = 2.0
N_FALL = len(F_DRIPS)
for _ in range(N_FALL):
    e = mb.elements.new(type='ELLIPSOID')
    e.stiffness = 2.0
FAR = Vector((0, 0, -500))


def cone_size(f):
    """0..1 growth of the central pendant pool."""
    return C.smoothstep(C.remap(f, F_MERGE0 + 2, F_STREAM + 4))


def meta_state(f):
    """List of (type-index, co, radius, size(xyz)) for every element at frame f (pure)."""
    zb = BASKET_BOTTOM
    els = []
    # beading droplets
    for (x, y, birth, rmax, grow, slide0, slide_len) in DROPS:
        if f < birth:
            els.append((FAR, 0.001, (1, 1, 1)))
            continue
        g = C.ease_out_cubic(min(1.0, (f - birth) / grow))
        rv = rmax * g ** 0.8                     # grows from nothing (no pop)
        m = C.ease_in_cubic(C.clamp01((f - slide0) / slide_len))
        # slide toward the centre, getting absorbed into the pool
        p = Vector((x * (1 - m), y * (1 - m), 0))
        rv *= (1.0 - 0.75 * C.smoothstep(C.clamp01((m - 0.6) / 0.4)))
        sz = 1.0 + 0.35 * g                       # heavy droplets sag
        zc = zb - 0.25 * rv
        els.append((Vector((p.x, p.y, zc)), rv / META_K, (1.0, 1.0, sz)))
    # central pool / cone
    cs = cone_size(f)
    if cs <= 0:
        cone = [(FAR, 0.001, (1, 1, 1))] * N_CONE
    else:
        cone = [(Vector((0, 0, zb + 0.05)), (0.22 * cs + 0.04) / META_K, (1.0, 1.0, 0.30)),
                (Vector((0, 0, zb - 0.08 * cs)), (0.08 * cs + 0.03) / META_K, (1.0, 1.0, 1.6)),
                (Vector((0, 0, zb - 0.20 * cs)), (0.06 * cs + 0.02) / META_K, (1.0, 1.0, 2.4))]
    els += cone
    z_tip = zb - 0.20 * cone_size(f) - 0.10
    # stream
    surf = A.CUP_INNER_FLOOR + cup_level(f) * (A.CUP_FILL_TOP - A.CUP_INNER_FLOOR) + cup_crema(f) * 0.5
    surf = max(surf, A.CUP_INNER_FLOOR + 0.05)
    v0, r0 = 10.0, 0.15
    if f >= F_STREAM:
        t = (f - F_STREAM) / C.FPS
        front = z_tip - (v0 * t + 0.5 * G_EFF * t * t)
        z_end = max(front, surf - 0.12)
        L = z_tip - z_end
        for i in range(N_STREAM):
            s = (i + 0.5) / N_STREAM
            dz = L * s
            z = z_tip - dz
            v = math.sqrt(v0 * v0 + 2 * G_EFF * dz)
            rv = r0 * math.sqrt(v0 / v)
            # gentle travelling wobble, growing with distance from the tip
            ph = 2 * math.pi * (dz / 2.3 - f * 0.11)
            amp = 0.025 * C.smoothstep(min(1.0, dz / 3.0))
            x = amp * math.sin(ph)
            y = amp * 0.6 * math.cos(ph * 0.83 + 0.7)
            # leading drop of the stream is a bit fatter
            if front > surf - 0.12 and i == N_STREAM - 1:
                rv *= 1.25
            els.append((Vector((x, y, z)), rv / META_K * 1.15, (1, 1, 1)))
    else:
        els += [(FAR, 0.001, (1, 1, 1))] * N_STREAM
    # single drops shed before the stream
    for fd in F_DRIPS:
        t = (f - fd) / C.FPS
        if t < -0.45 or f >= fd + 8:
            els.append((FAR, 0.001, (1, 1, 1)))
            continue
        if t < 0:      # drop swelling at the tip of the cone
            g = C.smoothstep(1 + t / 0.45)          # the cone tip visibly swells, then lets go
            els.append((Vector((0, 0, z_tip + 0.02 - 0.10 * g)), 0.13 * g / META_K, (1, 1, 1.0 + 0.6 * g)))
            continue
        dz = 0.5 * G_EFF * t * t
        z = z_tip - 0.05 - dz
        if z < surf:
            els.append((FAR, 0.001, (1, 1, 1)))
            continue
        vel = G_EFF * t
        stretch = 1.0 + min(1.6, vel / 60.0)
        els.append((Vector((0, 0, z)), 0.11 / META_K, (1, 1, stretch)))
    return els


def apply_meta(f):
    for e, (co, rad, sz) in zip(mb.elements, meta_state(f)):
        e.co = co
        e.radius = rad
        if e.type == 'ELLIPSOID':
            e.size_x, e.size_y, e.size_z = sz
    mb.update_tag()


def _meta_handler(scn, *_):
    apply_meta(scn.frame_current)


bpy.app.handlers.frame_change_pre.append(_meta_handler)

CREMA_NAME = liq['crema'].name


def _ripple_handler(scn, *_):
    """Runs after A.animate_cup_fill (registered earlier) has rebuilt the crema for this frame:
    adds a small dimple + travelling ripple rings where the stream enters.  Pure function of
    the frame (the fill handler resets every vertex first)."""
    f = scn.frame_current
    if f < F_STREAM + 6:
        return
    ob = bpy.data.objects.get(CREMA_NAME)
    if ob is None or ob.hide_render:
        return
    t = (f - F_STREAM - 6) / C.FPS
    on = C.smoothstep(min(1.0, t / 0.3))
    n = len(ob.data.vertices)
    co = np.empty(n * 3, dtype=np.float64)
    ob.data.vertices.foreach_get('co', co)
    co = co.reshape(-1, 3)
    r = np.hypot(co[:, 0], co[:, 1])
    top = co[:, 2] > co[:, 2].max() - 0.12                # crema top surface only
    dz = (-0.05 * np.exp(-(r / 0.16) ** 2)                # dimple under the stream
          + 0.012 * np.sin(2 * np.pi * (r / 0.34 - 2.2 * t)) * np.exp(-r / 0.55) * np.clip(r / 0.15, 0, 1))
    co[top, 2] += on * dz[top]
    ob.data.vertices.foreach_set('co', co.ravel())
    ob.data.update()


bpy.app.handlers.frame_change_pre.append(_ripple_handler)
apply_meta(scene.frame_current)
C.hide_between(meta, lambda f: f >= F_BEAD0 - 1)


# flow texture scrolls downward with the stream
def _flow_node():
    return [n for n in M_STREAM.node_tree.nodes if n.name == 'S05Flow'][0]


fn = _flow_node()
for f in range(1, FRAMES + 1):
    fn.outputs[0].default_value = f * 0.9
    fn.outputs[0].keyframe_insert('default_value', frame=f)
C._linearize(M_STREAM.node_tree)

# =============================================================================
# CAMERAS
# =============================================================================
# ---- setup A: low angle, portafilter rises and locks ----
camA, tgtA, focA = C.camera_rig(loc=(0, -30, 4), target=(0, 0, Z_G - 1.5), lens=60, fstop=11)
camA.name = 'CamA_Lock'


def camA_pose(f):
    """Low 3/4 from the front-right, looking up into the collar: the handle swings across
    frame-left toward the camera as the bayonet locks; slow arc + rise."""
    u = C.ease_in_out_sine(C.remap(f, 1, F_B))
    az = math.radians(C.lerp(-60.0, -46.0, u))
    el = math.radians(C.lerp(-14.0, -9.0, u))
    dist = C.lerp(30.0, 26.0, u)
    tgt = Vector((-0.8, -1.2, Z_G - C.lerp(2.4, 1.6, u)))
    cam = tgt + Vector((math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el))) * dist
    return cam, tgt


C.bake_loc(camA, lambda f: camA_pose(f)[0], 1, F_B)
C.bake_loc(tgtA, lambda f: camA_pose(f)[1], 1, F_B)
C.bake_loc(focA, lambda f: (2.6, -3.0, Z_G - 0.6), 1, F_B)

# ---- setup B: macro on the gauge ----
GW = Matrix.Translation(GAUGE_C) @ Euler((math.radians(90), 0, 0)).to_matrix().to_4x4()   # gauge local -> world


def gw(x, y, z):
    return GW @ Vector((x, y, z))


camB, tgtB, focB = C.camera_rig(loc=tuple(gw(0, 0, 20)), target=tuple(gw(0, 0, DIAL_Z)), lens=100, fstop=8)
camB.name = 'CamB_Gauge'
NINE = bar_to_angle(9.0)
P9 = (2.3 * math.cos(NINE), 2.3 * math.sin(NINE))


def camB_loc(f):
    u = C.ease_in_out_sine(C.remap(f, F_B, F_C))
    return gw(C.lerp(-8.0, -5.5, u), C.lerp(-5.0, -2.8, u), C.lerp(23.0, 18.5, u))


def camB_tgt(f):
    u = C.ease_in_out_sine(C.remap(f, F_B, F_C))
    return gw(C.lerp(0.35, 0.75, u), C.lerp(0.75, 1.15, u), DIAL_Z)


C.bake_loc(camB, camB_loc, F_B, F_C)
C.bake_loc(tgtB, camB_tgt, F_B, F_C)
C.bake_loc(focB, lambda f: gw(P9[0] * 0.6, P9[1] * 0.6, DIAL_Z + 0.1), F_B, F_C)

# ---- setup C: under the bottomless portafilter, slow push-in ----
camC, tgtC, focC = C.camera_rig(loc=(10, -22, 4), target=(0, 0, 8), lens=58, fstop=8)
camC.name = 'CamC_Extract'


def camC_pose(f):
    """Slow push-in + crane up: from low under the basket (droplets beading on the perforated
    underside) to above the cup rim (stream into the crema)."""
    u = C.ease_in_out_sine(C.remap(f, F_C, FRAMES))
    az = math.radians(C.lerp(-14.0, -24.0, u))
    tgt = Vector((0.0, 0.0, C.lerp(9.6, 7.1, u)))
    cz = C.lerp(5.4, 11.6, u)
    dist_h = C.lerp(27.0, 20.0, u)
    cam = Vector((math.cos(az) * dist_h, math.sin(az) * dist_h, cz))
    return cam, tgt


C.bake_loc(camC, lambda f: camC_pose(f)[0], F_C, FRAMES)
C.bake_loc(tgtC, lambda f: camC_pose(f)[1], F_C, FRAMES)
C.bake_loc(focC, lambda f: (0.0, 0.0, C.lerp(BASKET_BOTTOM - 0.3, 6.0, C.smoothstep(C.remap(f, 160, 215)))), F_C,
           FRAMES)

for nm, fr, cam in (('A_lock', 1, camA), ('B_gauge', F_B, camB), ('C_extract', F_C, camC)):
    mk = scene.timeline_markers.new(nm, frame=fr)
    mk.camera = cam
scene.camera = camA


# =============================================================================
# LIGHTS (per setup, keyed on/off at the cuts)
# =============================================================================
def on_A(f):
    return 1.0 if f < F_B else 0.0


def on_B(f):
    return 1.0 if F_B <= f < F_C else 0.0


def on_C(f):
    return 1.0 if f >= F_C else 0.0


def bake_energy(obj, fn):
    base = obj.data.energy
    C.bake(obj.data, 'energy', lambda f: base * fn(f))
    C.bake(obj, 'hide_render', lambda f: fn(f) <= 0.0)


GC = Vector((0, 0, Z_G - 0.5))
# --- A ---
keyA = C.area_light('KeyA', GC + C.orbit((0, 0, 0), 40, -110, 22), GC, (26, 16), 0.55, 6000)
rimAL = C.area_light('RimAL', GC + C.orbit((0, 0, 0), 30, 165, 8), GC, (1.2, 26), 4.5, 7000, spread_deg=40)
rimAR = C.area_light('RimAR', GC + C.orbit((0, 0, 0), 30, 70, 4), GC, (1.2, 26), 4.0, 7000, spread_deg=40)
# grazing strip along the lug / ear band: the lugs catch a line of light as they slide over the ears
LUG = Vector((0, 0, Z_G - 0.7))
lugA = C.area_light('LugStripA', LUG + C.orbit((0, 0, 0), 22, -10, -6), LUG, (14, 0.6), 2.2, 6500, spread_deg=30)
underA = C.area_light('UnderA', GC + Vector((-16, -10, -20)), GC + Vector((0, 0, -1.5)), (22, 14), 0.6, 5600)
topA = C.area_light('TopA', GC + Vector((0, -4, 30)), GC, (24, 24), 0.12, 6000)
for L in (keyA, rimAL, rimAR, underA, topA, lugA):
    bake_energy(L, on_A)
# --- B ---
GCw = gw(0, 0, DIAL_Z)
keyB = C.area_light('KeyB', GCw + Vector((-6, -26, 14)), GCw, (14, 6), 0.55, 6000)
stripB = C.area_light('StripB', GCw + Vector((14, -22, -2)), GCw, (0.8, 18), 2.5, 7000, spread_deg=30)
glintB = C.area_light('GlintB', GCw + Vector((-14, -18, 12)), GCw, (2.0, 10), 1.2, 6500)
for L in (keyB, stripB, glintB):
    bake_energy(L, on_B)
# --- C ---
SC = Vector((0, 0, 7.5))
AZ_BACK = math.radians(162.0)          # opposite the camera (camera az -14 .. -24), clear of the panel
BDIR = Vector((math.cos(AZ_BACK), math.sin(AZ_BACK), 0.0))


def emissive_card(name, center, size, strength, kelvin_k=4300, facing=None):
    """Emitting plane invisible to the camera: seen only in refraction / reflection
    (the stream and droplets glow against it, the basket underside mirrors it)."""
    me = bpy.data.meshes.new(name)
    w, h = size
    me.from_pydata([(-w / 2, 0, -h / 2), (w / 2, 0, -h / 2), (w / 2, 0, h / 2), (-w / 2, 0, h / 2)], [], [(0, 1, 2, 3)])
    o = C.link(bpy.data.objects.new(name, me))
    o.location = center
    d = (Vector(facing) - Vector(center)) if facing is not None else -Vector(center)
    o.rotation_euler = d.to_track_quat('-Y', 'Z').to_euler()
    m = C.mat_emission(name + 'Mat', color=C.kelvin(kelvin_k), strength=strength)
    C.assign(o, m)
    o.visible_camera = False
    o.visible_shadow = False
    o.visible_diffuse = False
    return o


backCard = emissive_card('BackCardC', SC + BDIR * 16 + Vector((0, 0, -2.0)), (6.0, 19.0), 2.2, 5000,
                         facing=SC + Vector((0, 0, -0.5)))
C.bake(backCard, 'hide_render', lambda f: f < F_C)
# the card must not show up as bright blocks refracted through the double-wall glass
no_glass = bpy.data.collections.new('S05NoCupGlass')
no_glass.objects.link(cup['glass'])
no_glass.objects.link(panel)
no_glass.objects.link(liq['body'])
no_glass.objects.link(pf['basket'])   # underside stays dark steel, not a white plate
no_glass.objects.link(liq['crema'])
for co in no_glass.collection_objects:
    co.light_linking.link_state = 'EXCLUDE'
backCard.light_linking.receiver_collection = no_glass
keyC = C.area_light('KeyC', SC + C.orbit((0, 0, 0), 34, -95, 26), SC, (20, 14), 0.45, 6000)
rimCR = C.area_light('RimCR', SC + C.orbit((0, 0, 0), 26, 115, 12), SC, (1.2, 22), 2.6, 7000, spread_deg=40)
rimCL = C.area_light('RimCL', SC + C.orbit((0, 0, 0), 28, -140, 12), SC, (1.2, 22), 2.0, 7000, spread_deg=40)
spec = C.area_light('DropSpecC', Vector((0, 0, BASKET_BOTTOM)) + C.orbit((0, 0, 0), 20, -45, -25),
                    Vector((0, 0, BASKET_BOTTOM)), (6, 3), 1.6, 6500)
cremaC = C.area_light('CremaC', Vector((0, 0, 4.5)) + C.orbit((0, 0, 0), 16, -60, 58), Vector((0, 0, 4.0)),
                      (6, 6), 0.9, 5600)
crema_rx = bpy.data.collections.new('S05CremaRx')       # rakes the crema surface only
crema_rx.objects.link(liq['crema'])
cremaC.light_linking.receiver_collection = crema_rx
# beading beat: cool grazing source the basket underside mirrors (dark but legible steel + hole field)
UNDER = Vector((0, 0, BASKET_BOTTOM))
_cam150 = camC_pose(150)[0]
_v = UNDER - _cam150
_refl = Vector((_v.x, _v.y, -_v.z)).normalized()
underMirror = C.area_light('UnderMirrorC', UNDER + _refl * 20, UNDER, (12, 5), 0.30, 7200)
under_rx = bpy.data.collections.new('S05UnderRx')
under_rx.objects.link(pf['basket'])
underMirror.light_linking.receiver_collection = under_rx
# warm source behind the beads (seen through them): they glow amber, brightest thing in frame
beadBack = C.area_light('BeadBackC', UNDER + Vector((math.cos(AZ_BACK), math.sin(AZ_BACK), 0)) * 12
                        + Vector((0, 0, -1.6)), UNDER + Vector((0, 0, -0.2)), (7, 2.5), 6.0, 3600)
bead_rx = bpy.data.collections.new('S05BeadRx')
bead_rx.objects.link(meta)
beadBack.light_linking.receiver_collection = bead_rx
# tall glass edge strips behind the cup: the double-wall silhouette reads
CUPC = Vector((0, 0, 3.4))
cupStripL = C.area_light('CupStripL', CUPC + C.orbit((0, 0, 0), 7.0, 98, 6), CUPC, (1.0, 10), 6.0, 7000,
                         spread_deg=35)
cupStripR = C.area_light('CupStripR', CUPC + C.orbit((0, 0, 0), 17, -150, 8), CUPC, (1.8, 14), 5.0, 7000,
                         spread_deg=35)
cup_rx = bpy.data.collections.new('S05CupGlassRx')
cup_rx.objects.link(cup['glass'])
cupStripL.light_linking.receiver_collection = cup_rx
cupStripR.light_linking.receiver_collection = cup_rx
# liquid / crema side light: the rising fill reads through the glass
liqSide = C.area_light('LiquidSideC', CUPC + C.orbit((0, 0, 0), 14, -75, 22), CUPC, (5, 8), 3.0, 5200)
liq_rx = bpy.data.collections.new('S05LiquidRx')
liq_rx.objects.link(liq['body'])
liq_rx.objects.link(liq['crema'])
liqSide.light_linking.receiver_collection = liq_rx
for L in (underMirror, cupStripL, cupStripR, liqSide):
    bake_energy(L, on_C)
# the bead backlight belongs to the beading beat; it fades as the stream forms (keeps the stream amber)
bake_energy(beadBack, lambda f: on_C(f) * (1.0 - C.smoothstep(C.remap(f, F_STREAM - 6, F_STREAM + 12))))
cupStripL.visible_transmission = cupStripR.visible_transmission = False
for L in (keyC, rimCR, rimCL, spec, cremaC):
    bake_energy(L, on_C)
    L.visible_transmission = False     # no hard light shapes refracted through the double-wall glass
spec_rx = bpy.data.collections.new('S05DropSpecRx')     # droplet glints only (it mirrored in the cup)
spec_rx.objects.link(meta)
spec.light_linking.receiver_collection = spec_rx

# the black panel behind should stay near-black: keep the big sources off it
no_panel = bpy.data.collections.new('S05NoPanel')
no_panel.objects.link(panel)
no_panel.collection_objects[0].light_linking.link_state = 'EXCLUDE'
for L in (keyA, rimAL, rimAR, topA, keyC, rimCR, rimCL, keyB, stripB, glintB):
    L.light_linking.receiver_collection = no_panel
no_panel.objects.link(dial)          # B lights hit the ticks / numbers, the black dial face stays black
no_panel.objects.link(neck)
no_panel.objects.link(flange)
for co in no_panel.collection_objects:
    co.light_linking.link_state = 'EXCLUDE'
# the gauge glass keeps only the narrow strip glint (key / glint boxes clipped as a white blob on it)
no_gglass = bpy.data.collections.new('S05NoGaugeGlass')
for o in (panel, dial, gglass):
    no_gglass.objects.link(o)
for co in no_gglass.collection_objects:
    co.light_linking.link_state = 'EXCLUDE'
keyB.light_linking.receiver_collection = no_gglass
glintB.light_linking.receiver_collection = no_gglass
stripB.light_linking.receiver_collection = no_gglass
# the A key only shapes the portafilter + collar; the mirror-turned group body takes it as a clipped stripe
no_body = bpy.data.collections.new('S05NoBody')
for o in (panel, gbody, neck, flange):
    no_body.objects.link(o)
for co in no_body.collection_objects:
    co.light_linking.link_state = 'EXCLUDE'
keyA.light_linking.receiver_collection = no_body

# =============================================================================
# EVENTS
# =============================================================================
EVENTS = [
    {"t": 1, "kind": "servo", "end": F_RISE1, "desc": "portafilter rises into the group head", "intensity": 0.45},
    {"t": F_RISE1, "kind": "click", "desc": "lift stops: lugs aligned in the collar, rim just under the gasket", "intensity": 0.3},
    {"t": F_ROT0, "kind": "servo", "end": F_LOCK, "desc": "bayonet turn: lugs climb the collar ramps",
     "intensity": 0.55},
    {"t": F_LOCK, "kind": "clack", "desc": "lugs hit the ear stops: portafilter locked", "intensity": 1.0},
    {"t": F_PUMP - 1, "kind": "click", "desc": "brew solenoid opens", "intensity": 0.35},
    {"t": F_PUMP, "kind": "pump", "end": FRAMES, "desc": "vibratory pump builds and holds 9 bar", "intensity": 0.6},
    {"t": F_GAUGE0 + 4, "kind": "hiss", "end": FRAMES, "desc": "soft pressure hiss in the group", "intensity": 0.2},
]
for fd in F_DRIPS:
    EVENTS.append({"t": fd + 6, "kind": "drip", "desc": "single drop lands in the cup", "intensity": 0.4})
EVENTS.append({"t": F_STREAM + 5, "kind": "pour_liquid", "end": FRAMES, "desc": "mouse-tail stream into the cup",
               "intensity": 0.5})

key_final_samples()
C.finalize(SHOT, args, events=EVENTS)
