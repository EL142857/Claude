"""S02 · ROAST · 烘焙  (216 frames, 9.0 s)

Heat, rotation, transformation: a lab sample drum roaster shown as an engineering
cut-away.  Setup A is a macro on the bean-temperature dial on the machine's console
(the burner ignites at f6 and its glow spills onto the dial glass, the needle ticks up).
Setup B shows the whole roaster with a 140 deg wedge cut out of every stationary part
(orange section faces) and slowly pushes in on ~400 beans tumbling in the perforated
drum while they turn from green to brown; late in the shot ("first crack") a few
beans pop out of the bed.

    blender -b --factory-startup --python shots/s02_roast.py -- --stills 1,36,72,100,150,200,216

Mechanism logic
---------------
* Drum (perforated stainless, R 6.5, L 10.6) is cantilevered from a drive shaft in the
  far (drive-side) end plate; its back disc carries the hub, its near end is an open lip
  that runs 0.15 clear of the stationary door spigot.  Four helical lifting vanes
  (alternating +-20 deg twist, so there is no net axial drift) are welded to the shell.
  Rotation 0.5 rev/s about +X (the bed rides up the back wall, the vanes lift beans over
  the top and they cascade down through the middle).
* Double-wall jacket (steel / mineral wool / powder-coated steel) is bolted between the two
  end plates, which stand on a console plinth.  A ribbon burner on a gas manifold runs under
  the drum; the manifold exits through the near plate to a brass valve train.
* The cut-away wedge is the region theta in [90, 230] deg (theta measured from +Y toward +Z
  around the drum axis), x > -5.62.  Static parts are cut with real geometry (lathe
  sections / Boolean with an orange cutter); rotating parts (drum, vanes) are cut in the
  shader in world space, so the cut planes stay fixed while the drum turns, and back faces
  seen through the cut plane render as section colour.
* Beans: baked Bullet rigid-body sim (convex-hull proxies of the roasted shape, kinematic
  box colliders rebuilding the closed drum + vanes), converted to per-frame keyframes.
  The sim is deterministic and cached in renders/s02_roast/cache (delete or set
  S02_RESIM=1 to recompute).
"""
import hashlib
import math
import os
import random
import sys
import time

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Quaternion, Vector, noise

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib'))
import common as C  # noqa: E402

SHOT, FRAMES = 's02_roast', 216
args = C.parse_args()
C.reset_scene()
scene = C.setup_scene(FRAMES, args.quality, args.samples, args.res)
C.setup_world(strength=0.5)
# render budget (measured on the 4-core box, f200 1080p): metal-on-metal interior -> cap glossy
# depth; perforations need transparency.  World importance sampling and the light tree cost
# ~35% of the path time here for no visible gain (the world is a dim reflection source and the
# light rig is a handful of area lights), and 10 spp + OIDN (albedo/normal) is indistinguishable
# from 32 spp on these low-key frames (A/B checked at f36 / f200), so 'final' is trimmed for this
# shot (32 spp would be ~95 s/frame on the 4-core box).
scene.cycles.max_bounces = 8
scene.cycles.glossy_bounces = 3
scene.cycles.transparent_max_bounces = 8
scene.cycles.use_light_tree = False
scene.world.cycles.sampling_method = 'NONE'
if args.quality == 'final' and args.samples is None:
    scene.cycles.samples = 10
    scene.cycles.adaptive_threshold = 0.05

# =============================================================================
# TIMING
# =============================================================================
F_SPARK = (3, 5)          # igniter sparks
F_IGNITE = 6              # burner lights
F_CUT = 73                # setup A (dial macro) -> setup B (cut-away drum)
F_VIS0 = F_CUT - 1        # beans keyed / visible from here on
F_SIM0 = 12               # shot frame at which the rigid-body sim starts (beans drop in)
F_CRACK0, F_CRACK1 = 150, 214
RPS = 0.5
OMEGA = 2 * math.pi * RPS


def drum_angle(f):
    """Drum rotation about +X (radians) at shot frame f."""
    return OMEGA * (f - 1) / C.FPS


# =============================================================================
# DIMENSIONS (cm)
# =============================================================================
R_IN, T_SH = 6.5, 0.15            # drum shell
R_OUT = R_IN + T_SH
X0, X1 = -5.3, 5.3                # drum inner end faces (collision planes)
L = X1 - X0
VANE_H, VANE_T, N_VANE, VANE_TW = 1.25, 0.16, 4, 20.0
J_IN0, J_IN1, J_OUT0, J_OUT1 = 8.0, 8.2, 9.2, 9.4     # jacket layers
JX0, JX1 = -5.9, 5.9
PX0, PX1 = 5.6, 7.0               # near end plate (far plate is mirrored)
PLATE_HY, PLATE_Z0, PLATE_Z1 = 10.4, -10.6, 10.6
PL_Z0, PL_Z1 = -19.0, PLATE_Z0    # plinth
PL_YF0, PL_YF1, PL_YB, PL_HX = -12.6, -10.9, 11.2, 8.6
CUT_A0, CUT_A1 = 90.0, 230.0      # removed wedge (theta from +Y toward +Z)
CUT_X0 = -5.62
LATHE_START, LATHE_ANGLE = CUT_A1 + 90.0, 360.0 - (CUT_A1 - CUT_A0)   # kept part, lathe coords
BURNER_Y, BURNER_Z = -1.4, -7.55  # manifold axis
N_BEANS = 400


def theta_kept(th, margin=0.0):
    t = th % 360.0
    return not (CUT_A0 - margin <= t <= CUT_A1 + margin)


def in_wedge(x, y, z):
    a0, a1 = math.radians(CUT_A0), math.radians(CUT_A1)
    h1 = math.cos(a0) * z - math.sin(a0) * y
    h2 = math.sin(a1) * y - math.cos(a1) * z
    return x > CUT_X0 and h1 > 0 and h2 > 0


def yz(theta_deg, r):
    a = math.radians(theta_deg)
    return r * math.cos(a), r * math.sin(a)


# =============================================================================
# KEYFRAME HELPERS (bulk fcurve writing)
# =============================================================================
def write_keys(idb, path, frames, values, index=0, interp=1):
    """Write keyframes directly (fast).  interp: 0 constant, 1 linear."""
    if idb.animation_data is None:
        idb.animation_data_create()
    if idb.animation_data.action is None:
        idb.animation_data.action = bpy.data.actions.new(idb.name + 'Act')
    fc = idb.animation_data.action.fcurve_ensure_for_datablock(idb, path, index=index)
    n = len(frames)
    fc.keyframe_points.add(n)
    co = np.empty(2 * n, np.float32)
    co[0::2] = frames
    co[1::2] = values
    fc.keyframe_points.foreach_set('co', co)
    fc.keyframe_points.foreach_set('interpolation', [interp] * n)
    fc.update()
    return fc


def aim_euler(src, dst):
    return (Vector(dst) - Vector(src)).to_track_quat('-Z', 'Y').to_euler()


# =============================================================================
# MATERIALS
# =============================================================================
# same section orange as the rest of the film, a touch lower in albedo: the cut planes face the
# key light square-on here and the stock value compresses to peach under AgX
SEC_COL = (0.62, 0.205, 0.028)
M_SEC = C.mat_section('SectionCutS02', color=SEC_COL)


def cut_wrap(m, backface=True):
    """Make material m vanish inside the cut-away wedge (world space test, so the cut stays
    fixed while the drum rotates).  Back faces seen through the cut plane show the section
    colour, which caps closed meshes exactly like a real section."""
    if m.get('cut_wrapped'):
        return m
    nt = m.node_tree
    out = [n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL'][0]
    src = out.inputs['Surface'].links[0].from_socket
    nb = C.NB(nt, clear=False)
    nb.x = 1600
    geo = nb.n('ShaderNodeNewGeometry')
    sep = nb.n('ShaderNodeSeparateXYZ')
    nb.link(geo, 'Position', sep, 'Vector')
    x, y, z = nb.out(sep, 'X'), nb.out(sep, 'Y'), nb.out(sep, 'Z')
    a0, a1 = math.radians(CUT_A0), math.radians(CUT_A1)
    h1 = nb.math('SUBTRACT', nb.math('MULTIPLY', z, math.cos(a0)), nb.math('MULTIPLY', y, math.sin(a0)))
    h2 = nb.math('SUBTRACT', nb.math('MULTIPLY', y, math.sin(a1)), nb.math('MULTIPLY', z, math.cos(a1)))
    ins = nb.math('MULTIPLY', nb.math('GREATER_THAN', h1, 0.0), nb.math('GREATER_THAN', h2, 0.0))
    ins = nb.math('MULTIPLY', ins, nb.math('GREATER_THAN', x, CUT_X0))
    shader = src
    if backface:
        sec = nb.n('ShaderNodeBsdfPrincipled', Roughness=0.55)
        C.sock(sec, 'Base Color').default_value = (*SEC_COL, 1.0)
        mx = nb.n('ShaderNodeMixShader')
        nb.link(geo, 'Backfacing', mx, 0)
        nt.links.new(src, mx.inputs[1])
        nb.link(sec, 0, mx, 2)
        shader = mx.outputs[0]
    tr = nb.n('ShaderNodeBsdfTransparent')
    mx2 = nb.n('ShaderNodeMixShader')
    nt.links.new(ins, mx2.inputs[0])
    nt.links.new(shader, mx2.inputs[1])
    nb.link(tr, 0, mx2, 2)
    nt.links.new(mx2.outputs[0], out.inputs['Surface'])
    m['cut_wrapped'] = True
    return m


HOLE_NU = 140                         # holes around the circumference (integer -> no seam)
HOLE_R = 0.082


def mat_perforated(name='DrumPerf'):
    """Perforated stainless sheet for a cylinder whose axis is object X: staggered round holes
    (true see-through via Transparent BSDF), circumferential polish, faint heat tint."""
    m, new = C._new_material(name)
    if not new:
        return m
    nb = C.NB(m.node_tree)
    tc = nb.n('ShaderNodeTexCoord')
    sep = nb.n('ShaderNodeSeparateXYZ')
    nb.link(tc, 'Object', sep, 'Vector')
    X, Y, Z = nb.out(sep, 'X'), nb.out(sep, 'Y'), nb.out(sep, 'Z')
    pu = 2 * math.pi * R_IN / HOLE_NU
    pv = pu * math.sqrt(3) / 2
    ang = nb.math('ARCTAN2', Z, Y)
    row = nb.math('FLOOR', nb.math('ADD', nb.math('DIVIDE', X, pv), 0.5))
    u = nb.math('ADD', nb.math('MULTIPLY', ang, HOLE_NU / (2 * math.pi)), nb.math('MULTIPLY', row, 0.5))
    du = nb.math('MULTIPLY', nb.math('SUBTRACT', nb.math('FRACT', u), 0.5), pu)
    dv = nb.math('SUBTRACT', X, nb.math('MULTIPLY', row, pv))
    d = nb.math('SQRT', nb.math('ADD', nb.math('MULTIPLY', du, du), nb.math('MULTIPLY', dv, dv)))
    hole = nb.maprange(d, HOLE_R + 0.004, HOLE_R - 0.004, 0.0, 1.0, interp='LINEAR')
    # plain (unperforated) bands at both ends and under the vane roots
    band = nb.maprange(nb.math('ABSOLUTE', X), L / 2 - 0.62, L / 2 - 0.55, 1.0, 0.0, interp='LINEAR')
    hole = nb.math('MULTIPLY', hole, band)
    # steel: circumferential polish + faint straw/bronze heat tint mottling
    nz = nb.n('ShaderNodeTexNoise', Scale=0.35, Detail=4.0, Roughness=0.6)
    nb.link(tc, 'Object', nz, 'Vector')
    col = nb.mix_rgb(nb.maprange(nb.out(nz, 'Factor'), 0.3, 0.75, 0.0, 1.0),
                     (0.40, 0.385, 0.37), (0.42, 0.33, 0.24))      # heat-tinted, oil-seasoned stainless
    bsdf = nb.n('ShaderNodeBsdfPrincipled', Metallic=1.0, Roughness=0.36)
    nb.t.links.new(col, C.sock(bsdf, 'Base Color'))
    tr = nb.n('ShaderNodeBsdfTransparent')
    mx = nb.n('ShaderNodeMixShader')
    nb.t.links.new(hole, mx.inputs[0])
    nb.link(bsdf, 0, mx, 1)
    nb.link(tr, 0, mx, 2)
    out = nb.n('ShaderNodeOutputMaterial', target='ALL')
    nb.link(mx, 0, out, 'Surface')
    return m


def mat_burner(name='BurnerPorts', strength=26.0):
    """Ribbon-burner face: two staggered rows of glowing ports in a dull red-hot face.
    Object property 'heat' (0..1+) scales the glow."""
    m, new = C._new_material(name)
    if not new:
        return m
    nb = C.NB(m.node_tree)
    tc = nb.n('ShaderNodeTexCoord')
    sep = nb.n('ShaderNodeSeparateXYZ')
    nb.link(tc, 'Object', sep, 'Vector')
    X, Y = nb.out(sep, 'X'), nb.out(sep, 'Y')
    heat = nb.out(nb.n('ShaderNodeAttribute', attribute_type='OBJECT', attribute_name='heat'), 'Factor')
    pitch = 0.16
    row = nb.math('GREATER_THAN', Y, 0.0)
    u = nb.math('ADD', nb.math('DIVIDE', X, pitch), nb.math('MULTIPLY', row, 0.5))
    du = nb.math('MULTIPLY', nb.math('SUBTRACT', nb.math('FRACT', u), 0.5), pitch)
    dv = nb.math('SUBTRACT', nb.math('ABSOLUTE', Y), 0.09)
    d = nb.math('SQRT', nb.math('ADD', nb.math('MULTIPLY', du, du), nb.math('MULTIPLY', dv, dv)))
    port = nb.maprange(d, 0.05, 0.03, 0.0, 1.0)
    fl = nb.n('ShaderNodeTexNoise', Scale=2.5, Detail=2.0)
    nb.link(tc, 'Object', fl, 'Vector')
    glow = nb.math('ADD', port, nb.math('MULTIPLY', nb.out(fl, 'Factor'), 0.10))
    bb = nb.n('ShaderNodeBlackbody', Temperature=1450.0)
    bsdf = nb.n('ShaderNodeBsdfPrincipled', Metallic=0.6, Roughness=0.5)
    C.sock(bsdf, 'Base Color').default_value = (0.06, 0.045, 0.035, 1.0)
    nb.link(bb, 'Color', bsdf, 'Emission Color')
    st = nb.math('MULTIPLY', nb.math('MULTIPLY', glow, heat), strength)
    nb.t.links.new(st, C.sock(bsdf, 'Emission Strength'))
    C._finish(nb, bsdf)
    return m


def mat_bean_crowd(name='BeanCrowd'):
    """Lean variant of C.mat_bean for the 400-bean crowd (render budget): same roast ramp, per-bean
    variation, green hue drift, crease silverskin and gloss behaviour, but three noise lookups
    instead of ~12 and no subsurface / sheen (invisible at crowd scale, expensive)."""
    m, new = C._new_material(name)
    if not new:
        return m
    nb = C.NB(m.node_tree)
    # per-bean data arrives as geometry attributes from the BeanCloud point cloud (see below)
    roast = nb.out(nb.n('ShaderNodeAttribute', attribute_type='GEOMETRY', attribute_name='roast'), 'Factor')
    crease = nb.out(nb.n('ShaderNodeAttribute', attribute_type='GEOMETRY', attribute_name='crease'), 'Factor')
    brnd = nb.out(nb.n('ShaderNodeAttribute', attribute_type='GEOMETRY', attribute_name='bean_rnd'), 'Factor')
    lpos = nb.out(nb.n('ShaderNodeAttribute', attribute_type='GEOMETRY', attribute_name='lpos'), 'Vector')
    rnd = nb.math('MULTIPLY', nb.math('SUBTRACT', brnd, 0.5), 0.1)
    ofs = nb.n('ShaderNodeVectorMath', operation='SCALE')
    nb.t.links.new(brnd, C.sock(ofs, 'Scale'))
    C.sock(ofs, 'Vector').default_value = (37.0, 11.0, 23.0)
    co = nb.n('ShaderNodeVectorMath', operation='ADD')
    nb.t.links.new(lpos, co.inputs[0])
    nb.link(ofs, 'Vector', co, 1)
    co = nb.out(co, 'Vector')
    green = nb.maprange(roast, 0.02, 0.2, 1.0, 0.0)
    n1 = nb.n('ShaderNodeTexNoise', Scale=2.4, Detail=3.0, Roughness=0.6)
    nb.t.links.new(co, n1.inputs['Vector'])
    mot = nb.out(n1, 'Factor')
    r_eff = nb.math('ADD', nb.math('ADD', roast, rnd), nb.math('MULTIPLY', nb.math('SUBTRACT', mot, 0.5), 0.12),
                    clamp=True)
    base = nb.ramp(r_eff, C.BEAN_RAMP)
    gcol = nb.mix_rgb(nb.maprange(mot, 0.32, 0.68, 0.0, 1.0), (0.070, 0.150, 0.098), (0.170, 0.185, 0.072))
    base = nb.mix_rgb(nb.math('MULTIPLY', green, 0.75), base, gcol)
    ss = nb.math('MULTIPLY', nb.maprange(crease, 0.04, 0.30, 0.0, 1.0),
                 nb.maprange(roast, 0.0, 0.6, 0.9, 0.5, interp='LINEAR'))
    ss_col = nb.mix_rgb(nb.maprange(roast, 0.05, 0.5, 0.0, 1.0), (0.70, 0.70, 0.62), (0.55, 0.42, 0.25))
    base = nb.mix_rgb(ss, base, ss_col)
    # relief: lumpy undulation + longitudinal wrinkles (stronger while green)
    n2 = nb.n('ShaderNodeTexNoise', Scale=6.0, Detail=2.0, Roughness=0.5)
    nb.t.links.new(co, n2.inputs['Vector'])
    mp = nb.n('ShaderNodeMapping', Scale=(0.35, 2.2, 2.2))
    nb.t.links.new(co, mp.inputs['Vector'])
    n3 = nb.n('ShaderNodeTexNoise', Scale=7.0, Detail=1.0, Roughness=0.5, Distortion=0.8)
    nb.link(mp, 'Vector', n3, 'Vector')
    wr = nb.math('SUBTRACT', 1.0, nb.math('ABSOLUTE', nb.math('SUBTRACT', nb.math('MULTIPLY', nb.out(n3, 'Factor'), 2.0),
                                                              1.0)))
    h = nb.math('ADD', nb.math('MULTIPLY', nb.out(n2, 'Factor'), 0.45),
                nb.math('MULTIPLY', wr, nb.maprange(green, 0.0, 1.0, 0.08, 0.16, interp='LINEAR')))
    bsdf = nb.n('ShaderNodeBsdfPrincipled')
    nb.t.links.new(base, C.sock(bsdf, 'Base Color'))
    rough = nb.n('ShaderNodeMix', data_type='FLOAT')
    nb.t.links.new(green, C.sock(rough, 'Factor'))
    nb.t.links.new(nb.maprange(r_eff, 0.0, 1.0, 0.50, 0.30, interp='LINEAR'), C.sock(rough, 'A'))
    C.sock(rough, 'B').default_value = 0.45
    nb.t.links.new(C.sock(rough, 'Result', output=True), C.sock(bsdf, 'Roughness'))
    coat = nb.math('MAXIMUM', nb.maprange(r_eff, 0.7, 1.0, 0.0, 0.15), nb.math('MULTIPLY', green, 0.32))
    nb.t.links.new(coat, C.sock(bsdf, 'Coat Weight'))
    C.sock(bsdf, 'Coat Roughness').default_value = 0.12
    C.sock(bsdf, 'Specular IOR Level').default_value = 0.45
    nb.t.links.new(C._bump(nb, h, 0.32, 0.02), C.sock(bsdf, 'Normal'))
    C._finish(nb, bsdf)
    return m


M_POWDER = C.mat_powdercoat()
M_POWDER_FINE = C.mat_powdercoat('PowderFine', color=(0.016, 0.016, 0.017), rough=0.42)
M_STEEL_BR = C.mat_brushed_steel('PlateSteel', scale=0.6)
M_TURNED = C.mat_metal('DoorTurned', (0.46, 0.46, 0.47), 0.38, 'turned', scale=0.8, axis='X')
M_CHROME = C.mat_chrome()
M_BRASS = C.mat_brass('BrassX', finish='turned')
M_BRASS_Z = C.mat_brass('BrassZ', finish='turned')
M_GLASS = C.mat_glass('SightGlass', tint=(0.96, 0.98, 0.97))
M_GUN = C.mat_gunmetal()
M_RUBBER = C.mat_rubber()
M_JIN = C.mat_paint('JacketLining', color=(0.16, 0.135, 0.115), rough=0.75, coat=0.0)   # scaled, heat-darkened
M_INSUL = C.mat_paint('SectionInsul', color=(0.13, 0.125, 0.115), rough=0.9, coat=0.0)
M_DRUM_STEEL = cut_wrap(C.mat_metal('DrumSteel', color=(0.36, 0.345, 0.33), rough=0.4, finish='brushed',
                                    aniso=0.4))
M_DRUM_TURN = cut_wrap(C.mat_metal('DrumTurned', color=(0.44, 0.43, 0.42), rough=0.3, finish='turned', axis='X'))
M_PERF = cut_wrap(mat_perforated(), backface=False)
M_BEAN = mat_bean_crowd()
M_WHITE = C.mat_paint('DialWhite', color=(0.86, 0.86, 0.84), rough=0.45, coat=0.0)
M_NEEDLE = C.mat_paint('NeedleOrange', color=(0.95, 0.30, 0.04), rough=0.3, coat=0.4)
M_DIALFACE = C.mat_paint('DialFace', color=(0.008, 0.008, 0.009), rough=0.62, coat=0.0)
M_FLOOR = C.mat_backdrop('FloorDark', color=(0.030, 0.030, 0.032), rough=0.38)


# =============================================================================
# GEOMETRY HELPERS
# =============================================================================
def lathe_x(name, prof, mat, cap=None, cut=True, segments=160, loc=(0, 0, 0)):
    """Lathe about world X (profile = [(r, x), ...] closed loop).  cut=True removes the wedge."""
    if cut:
        o = C.lathe(name, prof, segments, mat, cap or M_SEC, closed=True, angle=LATHE_ANGLE,
                    start_angle=LATHE_START, rot=(0, 90, 0), loc=loc)
    else:
        o = C.lathe(name, prof, segments, mat, closed=True, rot=(0, 90, 0), loc=loc)
    return o


def ring_prof(r0, r1, x0, x1, ch=0.04):
    if ch <= 0:
        return [(r0, x0), (r1, x0), (r1, x1), (r0, x1)]
    return [(r0 + ch, x0), (r1 - ch, x0), (r1, x0 + ch), (r1, x1 - ch), (r1 - ch, x1), (r0 + ch, x1),
            (r0, x1 - ch), (r0, x0 + ch)]


def prism_x(name, poly, x0, x1, mat, bevel=0.1, segs=2):
    """Extrude a 2D polygon [(y, z), ...] along X from x0 to x1 (chamfered by a bevel modifier)."""
    bm = bmesh.new()
    a = [bm.verts.new((x0, p[0], p[1])) for p in poly]
    b = [bm.verts.new((x1, p[0], p[1])) for p in poly]
    n = len(poly)
    bm.faces.new(a[::-1])
    bm.faces.new(b)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    o = C.link(bpy.data.objects.new(name, me))
    C.assign(o, mat)
    if bevel:
        bv = o.modifiers.new('Bevel', 'BEVEL')
        bv.width = bevel
        bv.segments = segs
        bv.limit_method = 'ANGLE'
        bv.angle_limit = math.radians(30)
        bv.harden_normals = True
    return o


def rounded_rect(hy, z0, z1, r, seg=10):
    pts = [(-hy, z0), (hy, z0), (hy, z1), (-hy, z1)]
    return C.round_corners(pts, r, seg, closed=True)


# --- the wedge cutter (for Boolean cuts of non-round static parts) ---
def make_cutter():
    t = 15.0
    a1 = math.radians(CUT_A1)
    poly = [(0.0, 0.0), (0.0, 14.0), (-14.0, 14.0), (-14.0, t * math.sin(a1)), (t * math.cos(a1), t * math.sin(a1))]
    o = prism_x('WedgeCutter', poly, CUT_X0, 12.0, M_SEC, bevel=0)
    o.hide_render = True
    o.display_type = 'WIRE'
    return o


CUTTER = make_cutter()


def bool_cut(o, cutter=CUTTER, name='Cut'):
    m = o.modifiers.new(name, 'BOOLEAN')
    m.object = cutter
    m.operation = 'DIFFERENCE'
    m.solver = 'EXACT'
    m.material_mode = 'TRANSFER'
    return m


# =============================================================================
# BEANS: templates + rigid-body simulation (cached)
# =============================================================================
TEMPL = [C.make_bean(f'BeanV{v}', seed=31 + v, detail='low', mat=M_BEAN) for v in range(5)]
HERO = C.make_bean('HeroBean', seed=7, detail='high', mat=M_BEAN)
TEMPLATES = [HERO] + TEMPL

NSIM = FRAMES - F_SIM0 + 1
SIM_PARAMS = dict(v=3, n=N_BEANS, nsim=NSIM, R=R_IN, X=(X0, X1), vane=(VANE_H, VANE_T, N_VANE, VANE_TW),
                  rps=RPS, f0=F_SIM0, sub=10, it=15, fr=0.6, rest=0.15)


def proxy_mesh(t, name):
    sk = t.data.shape_keys.key_blocks['Roasted']
    n = len(sk.data)
    step = max(1, n // 64)
    bm = bmesh.new()
    for i in range(0, n, step):
        bm.verts.new(sk.data[i].co)
    bmesh.ops.convex_hull(bm, input=bm.verts)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return me


def simulate():
    key = hashlib.md5(repr(sorted(SIM_PARAMS.items())).encode()).hexdigest()[:10]
    cdir = os.path.join(C.ROOT, 'renders', SHOT, 'cache')
    path = os.path.join(cdir, f'sim_{key}.npz')
    if os.path.exists(path) and not os.environ.get('S02_RESIM'):
        d = np.load(path)
        print(f'[s02] sim cache hit {path}')
        return d['loc'], d['quat'], d['var']
    t0 = time.time()
    rnd = random.Random(1234)
    # ---- kinematic colliders: closed drum + vanes as boxes parented to a rotating empty
    rot = C.empty('SimDrumRot')
    cols = []

    def cbox(name, size, loc, rx):
        me = bpy.data.meshes.new(name)
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        for v in bm.verts:
            v.co = Vector((v.co.x * size[0], v.co.y * size[1], v.co.z * size[2]))
        bm.to_mesh(me)
        bm.free()
        o = C.link(bpy.data.objects.new(name, me))
        o.location = loc
        o.rotation_euler = Euler((rx, 0, 0))
        o.parent = rot
        cols.append(o)

    nw = 72
    for j in range(nw):
        a = 2 * math.pi * (j + 0.5) / nw
        w = 2 * (R_IN + 1.0) * math.tan(math.pi / nw) * 1.03
        cbox(f'SimW{j}', (L + 2.0, w, 1.0), (0, (R_IN + 0.5) * math.cos(a), (R_IN + 0.5) * math.sin(a)),
             a - math.pi / 2)
    cbox('SimE0', (1.0, 2 * R_IN + 3, 2 * R_IN + 3), (X0 - 0.5, 0, 0), 0)
    cbox('SimE1', (1.0, 2 * R_IN + 3, 2 * R_IN + 3), (X1 + 0.5, 0, 0), 0)
    nseg = 10
    for k in range(N_VANE):
        tw = math.radians(VANE_TW * (1 if k % 2 == 0 else -1))
        a0 = 2 * math.pi * k / N_VANE
        for i in range(nseg):
            xm = X0 + L * (i + 0.5) / nseg
            a = a0 + tw * (xm / L)
            rm = R_IN - VANE_H / 2 + 0.05
            cbox(f'SimV{k}_{i}', (L / nseg + 0.04, VANE_T, VANE_H + 0.1), (xm, rm * math.cos(a), rm * math.sin(a)),
                 a - math.pi / 2)
    # ---- proxies
    pms = [proxy_mesh(t, f'Proxy{i}') for i, t in enumerate(TEMPLATES)]
    cands = []
    for ix in range(9):
        for iy in range(-6, 7):
            for iz in range(14):
                p = Vector((X0 + 0.75 + ix * (L - 1.5) / 8, iy * 1.0, -4.7 + iz * 0.85))
                if math.hypot(p.y, p.z) < 4.75:
                    cands.append(p)
    cands.sort(key=lambda p: (p.z, p.x, p.y))
    assert len(cands) >= N_BEANS, len(cands)
    var = np.array([0] + [1 + (i % 5) for i in range(1, N_BEANS)], np.int32)
    prox = []
    for i in range(N_BEANS):
        o = C.link(bpy.data.objects.new(f'SimBean{i}', pms[var[i]]))
        o.location = cands[i] + Vector((rnd.uniform(-.06, .06), rnd.uniform(-.06, .06), 0))
        o.rotation_euler = Euler((rnd.uniform(0, 6.28), rnd.uniform(0, 6.28), rnd.uniform(0, 6.28)))
        prox.append(o)
    bpy.ops.rigidbody.world_add()
    rw = scene.rigidbody_world
    rw.substeps_per_frame = SIM_PARAMS['sub']
    rw.solver_iterations = SIM_PARAMS['it']
    rw.point_cache.frame_start = 1
    rw.point_cache.frame_end = NSIM
    with bpy.context.temp_override(object=cols[0], active_object=cols[0], selected_objects=cols,
                                   selected_editable_objects=cols):
        bpy.ops.rigidbody.objects_add(type='PASSIVE')
    for o in cols:
        rb = o.rigid_body
        rb.kinematic = True
        rb.collision_shape = 'BOX'
        rb.friction = SIM_PARAMS['fr']
        rb.restitution = SIM_PARAMS['rest']
        rb.collision_margin = 0.0
    # sim frame s  <->  shot frame s + F_SIM0 - 1
    C.bake(rot, 'rotation_euler', lambda s: Euler((drum_angle(s + F_SIM0 - 1), 0, 0)), 1, NSIM)
    with bpy.context.temp_override(object=prox[0], active_object=prox[0], selected_objects=prox,
                                   selected_editable_objects=prox):
        bpy.ops.rigidbody.objects_add(type='ACTIVE')
    for o in prox:
        r = o.rigid_body
        r.collision_shape = 'CONVEX_HULL'
        r.friction = SIM_PARAMS['fr']
        r.restitution = SIM_PARAMS['rest']
        r.mass = 0.15
        r.use_deactivation = False
        r.collision_margin = 0.015
        r.linear_damping = 0.04
        r.angular_damping = 0.1
    loc = np.zeros((NSIM, N_BEANS, 3), np.float32)
    quat = np.zeros((NSIM, N_BEANS, 4), np.float32)
    for s in range(1, NSIM + 1):
        scene.frame_set(s)
        for i, o in enumerate(prox):
            mw = o.matrix_world
            loc[s - 1, i] = mw.translation
            quat[s - 1, i] = mw.to_quaternion()
        if s % 40 == 0:
            print(f'[s02] sim frame {s}/{NSIM}  {time.time() - t0:.0f}s', flush=True)
    # ---- clean up the sim scene
    bpy.ops.rigidbody.world_remove()
    for o in prox + cols + [rot]:
        bpy.data.objects.remove(o, do_unlink=True)
    for me in pms:
        bpy.data.meshes.remove(me)
    for me in [m for m in bpy.data.meshes if m.users == 0]:
        bpy.data.meshes.remove(me)
    scene.frame_set(1)
    os.makedirs(cdir, exist_ok=True)
    # atomic write: parallel render processes may start without a cache at the same time
    tmp = f'{path}.{os.getpid()}.tmp.npz'
    np.savez(tmp, loc=loc, quat=quat, var=var)
    os.replace(tmp, path)
    print(f'[s02] sim done in {time.time() - t0:.0f}s -> {path}')
    return loc, quat, var


SIM_LOC, SIM_QUAT, SIM_VAR = simulate()


def sim_index(f):
    return min(max(f - F_SIM0, 0), NSIM - 1)


# sanity report: beans outside the drum / resting in the cut-away wedge
_p = SIM_LOC[sim_index(F_VIS0):]
_r = np.hypot(_p[..., 1], _p[..., 2])
print(f'[s02] max bean radius {_r.max():.2f} (R_IN {R_IN}); x range {_p[..., 0].min():.2f}..{_p[..., 0].max():.2f}')
_th = np.degrees(np.arctan2(_p[..., 2], _p[..., 1])) % 360
_wall = (_r > R_IN - 0.45) & (_th > CUT_A0) & (_th < CUT_A1)
print(f'[s02] bean-frames touching shell inside wedge: {_wall.sum()} of {_wall.size}')

# =============================================================================
# FIRST CRACK: a few surface beans pop out of the bed (additive hop on the sim path)
# =============================================================================


def pick_hops(n_hops=14, seed=77):
    rnd = random.Random(seed)
    hops = []
    used = set()
    tries = 0
    while len(hops) < n_hops and tries < 4000:
        tries += 1
        f = rnd.randint(F_CRACK0, F_CRACK1 - 14)
        p = SIM_LOC[sim_index(f)]
        i = rnd.randrange(1, N_BEANS)
        if i in used:
            continue
        pi = p[i]
        r = math.hypot(pi[1], pi[2])
        th = math.degrees(math.atan2(pi[2], pi[1])) % 360
        if not (4.4 < r < 6.1 and 255 < th < 335 and X0 + 1.2 < pi[0] < X1 - 1.0):
            continue
        # must be on top of the bed: nobody above it (toward the axis)
        u = -np.array([0.0, pi[1], pi[2]]) / r
        d = p - pi
        along = d @ u
        lat = np.linalg.norm(d - np.outer(along, u), axis=1)
        if np.any((along > 0.25) & (lat < 0.75)):
            continue
        # and moving slowly (resting in the bed, not mid-cascade)
        v = SIM_LOC[sim_index(f + 1)][i] - pi
        if np.linalg.norm(v) > 0.35:
            continue
        if any(abs(f - h[1]) < 3 for h in hops):
            continue
        dur = rnd.randint(9, 13)
        hops.append((i, f, dur, rnd.uniform(0.55, 1.05), Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1),
                                                                   rnd.uniform(-1, 1))).normalized(),
                     rnd.choice((-1, 1))))
        used.add(i)
    hops.sort(key=lambda h: h[1])
    return hops


HOPS = pick_hops()
print('[s02] first-crack hops (bean, frame):', [(h[0], h[1]) for h in HOPS])


def hop_offset(i, f):
    """(dloc Vector, dquat Quaternion) for bean i at frame f."""
    for (bi, f0, dur, h, axis, sgn) in HOPS:
        if bi == i and f0 <= f <= f0 + dur:
            t = (f - f0) / dur
            p = SIM_LOC[sim_index(f)][i]
            r = math.hypot(p[1], p[2])
            up = Vector((0.0, -p[1] / r, -p[2] / r))
            up = (up + Vector((0, 0, 1.0))).normalized()
            dl = up * (4 * h * t * (1 - t))
            dq = Quaternion(axis, sgn * 2 * math.pi * C.smoothstep(t))
            return dl, dq
    return Vector((0, 0, 0)), Quaternion()


# =============================================================================
# ROAST
# =============================================================================


def roast_at(f):
    u = C.remap(f, F_VIS0, FRAMES)
    return 0.06 + 0.74 * (0.5 * u + 0.5 * C.ease_in_out_sine(u))


# The crowd is ONE object: a point cloud holding every bean's baked pose for every frame
# (attributes frame / rot / var / roast / bean_rnd).  Geometry Nodes keeps the points of the
# current frame, instances the (shape-keyed, evaluated) variant templates on them and realizes
# the result, so Cycles traces a single BVH instead of 400 overlapping objects.  Pure function
# of the frame number -> any frame renders correctly in isolation.
TRACK_FRAMES = list(range(F_VIS0, FRAMES + 1))
rnd_b = random.Random(99)
_bean_off = np.array([rnd_b.uniform(-0.035, 0.035) for _ in range(N_BEANS)], np.float32)
_bean_rnd = np.array([rnd_b.random() for _ in range(N_BEANS)], np.float32)
nT = len(TRACK_FRAMES)
T_POS = np.zeros((nT, N_BEANS, 3), np.float32)
T_ROT = np.zeros((nT, N_BEANS, 4), np.float32)
for i in range(N_BEANS):
    qprev = None
    for k, f in enumerate(TRACK_FRAMES):
        s_ = sim_index(f)
        p = Vector(SIM_LOC[s_, i])
        q = Quaternion(SIM_QUAT[s_, i])
        dl, dq = hop_offset(i, f)
        p = p + dl
        q = q @ dq
        if qprev is not None and q.dot(qprev) < 0:
            q.negate()
        qprev = q
        T_POS[k, i] = p
        T_ROT[k, i] = (q.w, q.x, q.y, q.z)


def _qmat(q):
    """(..., 4) quaternions (w, x, y, z) -> (..., 3, 3) rotation matrices."""
    w, x, y, z = q[..., 0], q[..., 1], q[..., 2], q[..., 3]
    return np.stack([np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], -1),
                     np.stack([2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], -1),
                     np.stack([2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], -1)], -2)


def _contact_correct():
    """Bullet lets resting hulls sink up to ~0.2-0.4 into the kinematic walls (collision margin).
    Push every bean (using its real roasted-shape vertices) back inside the shell / end discs,
    so no bean pokes through the perforated sheet, the back disc or the door spigot.  The
    correction is a continuous function of the pose -> no pops."""
    worst = [0.0, 0.0]
    for k, t in enumerate(TEMPLATES):
        idx = np.where(SIM_VAR == k)[0]
        if not len(idx):
            continue
        kb = t.data.shape_keys.key_blocks['Roasted']
        co = np.empty(len(kb.data) * 3, np.float32)
        kb.data.foreach_get('co', co)
        V = co.reshape(-1, 3)[::5]          # ~500 surface points per bean: extremes good to ~0.04
        P = np.einsum('tbij,vj->tbvi', _qmat(T_ROT[:, idx]), V)
        x = T_POS[:, idx, 0]
        lo, hi = P[..., 0].min(-1) + x, P[..., 0].max(-1) + x
        worst[0] = max(worst[0], float((X0 - lo).max()), float((hi - X1).max()))
        T_POS[:, idx, 0] += np.maximum(0.0, X0 + 0.06 - lo) - np.maximum(0.0, hi - (X1 - 0.06))
        for _ in range(2):
            c = T_POS[:, idx, 1:]
            r = np.linalg.norm(P[..., 1:] + c[:, :, None, :], axis=-1).max(-1)
            worst[1] = max(worst[1], float((r - R_IN).max()))
            ex = np.maximum(0.0, r - (R_IN - 0.06))
            T_POS[:, idx, 1:] = c - c / np.linalg.norm(c, axis=-1)[..., None] * ex[..., None]
    print(f'[s02] contact correction: max axial overlap {worst[0]:.3f}, max radial overlap {worst[1]:.3f} '
          f'(before) -> clamped inside')


_contact_correct()
T_FRAME = np.repeat(np.array(TRACK_FRAMES, np.float32), N_BEANS)
T_ROAST = np.clip(np.array([[roast_at(f)] for f in TRACK_FRAMES], np.float32) + _bean_off[None, :], 0.0, 1.0)

tcoll = bpy.data.collections.new('BeanTemplates')          # not linked to the scene: never rendered itself
for k, t in enumerate(TEMPLATES):
    for c in list(t.users_collection):
        c.objects.unlink(t)
    t.name = f'BT{k}'
    tcoll.objects.link(t)
    t.location = (0, 0, 0)
    t.hide_render = False
    t.hide_viewport = False
    me = t.data
    co = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get('co', co)
    me.attributes.new('lpos', 'FLOAT_VECTOR', 'POINT').data.foreach_set('vector', co)   # bean-local texture space
    write_keys(me.shape_keys, 'key_blocks["Roasted"].value', TRACK_FRAMES,
               [min(1.0, roast_at(f) / 0.7) for f in TRACK_FRAMES])

tme = bpy.data.meshes.new('BeanTracks')
tme.vertices.add(nT * N_BEANS)
tme.vertices.foreach_set('co', T_POS.ravel())
for nm, typ, data, key in (('frame', 'FLOAT', T_FRAME, 'value'),
                           ('var', 'INT', np.tile(SIM_VAR.astype(np.int32), nT), 'value'),
                           ('roast', 'FLOAT', T_ROAST.ravel(), 'value'),
                           ('bean_rnd', 'FLOAT', np.tile(_bean_rnd, nT), 'value'),
                           ('rot', 'QUATERNION', T_ROT.ravel(), 'value')):
    tme.attributes.new(nm, typ, 'POINT').data.foreach_set(key, data)
BEAN_CLOUD = C.link(bpy.data.objects.new('BeanCloud', tme))


def bean_cloud_nodes():
    ng = bpy.data.node_groups.new('BeanCloudGN', 'GeometryNodeTree')
    ng.interface.new_socket(name='Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
    ng.interface.new_socket(name='Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    N = ng.nodes
    Lk = ng.links.new
    gin, gout = N.new('NodeGroupInput'), N.new('NodeGroupOutput')

    def named(name, dtype):
        n = N.new('GeometryNodeInputNamedAttribute')
        n.data_type = dtype
        n.inputs['Name'].default_value = name
        return n.outputs['Attribute']

    st = N.new('GeometryNodeInputSceneTime')
    d = N.new('ShaderNodeMath')
    d.operation = 'SUBTRACT'
    Lk(named('frame', 'FLOAT'), d.inputs[0])
    Lk(st.outputs['Frame'], d.inputs[1])
    ab = N.new('ShaderNodeMath')
    ab.operation = 'ABSOLUTE'
    Lk(d.outputs[0], ab.inputs[0])
    lt = N.new('ShaderNodeMath')
    lt.operation = 'LESS_THAN'
    Lk(ab.outputs[0], lt.inputs[0])
    lt.inputs[1].default_value = 0.5
    sep = N.new('GeometryNodeSeparateGeometry')
    sep.domain = 'POINT'
    Lk(gin.outputs[0], sep.inputs['Geometry'])
    Lk(lt.outputs[0], sep.inputs['Selection'])
    ci = N.new('GeometryNodeCollectionInfo')
    ci.transform_space = 'ORIGINAL'
    ci.inputs['Collection'].default_value = tcoll
    ci.inputs['Separate Children'].default_value = True
    ci.inputs['Reset Children'].default_value = True
    iop = N.new('GeometryNodeInstanceOnPoints')
    Lk(sep.outputs['Selection'], iop.inputs['Points'])
    Lk(ci.outputs[0], iop.inputs['Instance'])
    iop.inputs['Pick Instance'].default_value = True
    Lk(named('var', 'INT'), iop.inputs['Instance Index'])
    Lk(named('rot', 'QUATERNION'), iop.inputs['Rotation'])
    rl = N.new('GeometryNodeRealizeInstances')
    Lk(iop.outputs['Instances'], rl.inputs['Geometry'])
    Lk(rl.outputs['Geometry'], gout.inputs[0])
    return ng


_mod = BEAN_CLOUD.modifiers.new('BeanCloud', 'NODES')
_mod.node_group = bean_cloud_nodes()

# =============================================================================
# DRUM (rotating; cut in the shader)
# =============================================================================
DRUM = C.empty('DrumRoot')
C.bake(DRUM, 'rotation_euler', lambda f: Euler((drum_angle(f), 0, 0)))


def drum_part(o):
    o.parent = DRUM
    return o


# perforated shell: single surface at R_IN (beans rest on it), plain ends
shell = C.lathe('DrumShell', [(R_IN, X0 + 0.4), (R_IN, X1 - 0.4)], 280, M_PERF, rot=(0, 90, 0))
drum_part(shell)
# outer stiffening rings at both ends (turned) + near-end lip retaining the beans
drum_part(lathe_x('DrumRingNear', C.round_corners([(R_IN, X1 - 0.4), (R_OUT + 0.22, X1 - 0.4), (R_OUT + 0.22, X1 + 0.15),
                                                   (5.62, X1 + 0.15), (5.62, X1), (R_IN, X1)], 0.03, 1, closed=True),
                  M_DRUM_TURN, cut=False, segments=200))
drum_part(lathe_x('DrumRingFar', C.round_corners([(R_IN, X0 + 0.4), (R_OUT + 0.22, X0 + 0.4), (R_OUT + 0.22, X0 - 0.15),
                                                  (R_IN, X0 - 0.15)], 0.03, 1, closed=True), M_DRUM_TURN, cut=False,
                  segments=200))
# back disc with hub (inner face = X0)
M_DRUM_DARK = cut_wrap(C.mat_metal('DrumBlued', color=(0.10, 0.10, 0.11), rough=0.34, finish='turned', axis='X'))
drum_part(lathe_x('DrumBackDisc', C.round_corners([(0.0, X0 - 0.15), (R_IN, X0 - 0.15), (R_IN, X0),
                                                   (1.6, X0), (1.45, X0 + 0.22), (0.0, X0 + 0.22)], 0.03, 1, closed=True),
                  M_DRUM_DARK, cut=False, segments=200))
drum_part(lathe_x('DrumShaft', [(0.0, X0 - 0.5), (0.75, X0 - 0.5), (0.75, X0 - 0.15), (0.0, X0 - 0.15)],
                  M_DRUM_TURN, cut=False, segments=64))
# hub bolts on the back disc (inner face)
for k in range(6):
    a = 2 * math.pi * k / 6
    b = C.socket_screw(f'HubBolt{k}', 0.32, M_GUN, loc=(X0 + 0.22, 1.05 * math.cos(a), 1.05 * math.sin(a)),
                       rot=(0, 90, 0))
    b.data.materials[0] = cut_wrap(C.mat_gunmetal('GunCut'))
    drum_part(b)


def make_vane(k):
    tw = math.radians(VANE_TW * (1 if k % 2 == 0 else -1))
    a0 = 2 * math.pi * k / N_VANE
    r0, r1 = R_IN + 0.04, R_IN - VANE_H
    ht = VANE_T / 2
    sec = [(r0, -ht), (r1 + 0.07, -ht), (r1, -ht + 0.05), (r1, ht - 0.05), (r1 + 0.07, ht), (r0, ht)]
    nx = 28
    verts, faces = [], []
    xa, xb = X0 + 0.02, X1 - 0.02
    for i in range(nx + 1):
        x = xa + (xb - xa) * i / nx
        a = a0 + tw * (x / L)
        ca, sa = math.cos(a), math.sin(a)
        for (r, t) in sec:
            # radial dir (0, ca, sa), tangential (0, -sa, ca)
            verts.append((x, r * ca - t * sa, r * sa + t * ca))
    ns = len(sec)
    for i in range(nx):
        for j in range(ns):
            j2 = (j + 1) % ns
            faces.append((i * ns + j, i * ns + j2, (i + 1) * ns + j2, (i + 1) * ns + j))
    faces.append(tuple(range(ns))[::-1])
    faces.append(tuple(nx * ns + j for j in range(ns)))
    o = C.mesh_object(f'Vane{k}', verts, faces, M_DRUM_STEEL, smooth=True, sharp_angle=40)
    return drum_part(o)


for k in range(N_VANE):
    make_vane(k)

# static section strips where the shell crosses the two cut planes
for nm, th in (('ShellSecTop', CUT_A0), ('ShellSecLow', CUT_A1)):
    (ya, za), (yb, zb) = yz(th, R_IN - 0.002), yz(th, R_OUT)
    C.mesh_object(nm, [(X0, ya, za), (X1, ya, za), (X1, yb, zb), (X0, yb, zb)], [(0, 1, 2, 3)], M_SEC, smooth=False)

# =============================================================================
# JACKET (double wall), END PLATES, DOOR, PLINTH
# =============================================================================
lathe_x('JacketInner', ring_prof(J_IN0, J_IN1, JX0, JX1, 0.0), M_JIN)
lathe_x('JacketInsul', [(J_IN1 + 0.005, JX0 + 0.01), (J_OUT0 - 0.005, JX0 + 0.01), (J_OUT0 - 0.005, JX1 - 0.01),
                        (J_IN1 + 0.005, JX1 - 0.01)], M_INSUL, M_INSUL)
lathe_x('JacketOuter', ring_prof(J_OUT0, J_OUT1, JX0, JX1, 0.0), M_POWDER)
for k, xb in enumerate((-3.1, 3.1)):
    lathe_x(f'JacketBand{k}', ring_prof(J_OUT1 - 0.02, J_OUT1 + 0.12, xb - 0.45, xb + 0.45, 0.03),
            C.mat_brushed_steel('BandSteel', scale=0.8))

plate_poly = rounded_rect(PLATE_HY, PLATE_Z0, PLATE_Z1, 2.4, 10)
near = prism_x('NearPlate', plate_poly, PX0, PX1, M_POWDER, bevel=0.14)
hole_cut = C.cylinder('NearPlateHoleCutter', 5.56, 4.0, C.mat_metal('BoreSteel', color=(0.5, 0.5, 0.5), rough=0.35),
                      segments=160, chamfer=0.0, z0=-2.0, loc=(PX0 + 0.7, 0, 0), rot=(0, 90, 0))
hole_cut.hide_render = True
hole_cut.display_type = 'WIRE'
bool_cut(near, hole_cut, 'Hole')
bool_cut(near)
far = prism_x('FarPlate', plate_poly, -PX1, -PX0, M_POWDER, bevel=0.14)
# bearing boss on the far plate's inner face (drive shaft enters here)
lathe_x('FarBoss', C.round_corners([(0.78, -PX0 - 0.01), (1.35, -PX0 - 0.01), (1.35, -PX0 + 0.06), (0.78, -PX0 + 0.06)],
                                   0.02, 1, closed=True), M_TURNED, cut=False, segments=96)

# door: turned stainless spigot + flange, glass window, brass bezel (all cut by the wedge)
lathe_x('DoorBody', C.round_corners([(2.62, X1 + 0.02), (5.5, X1 + 0.02), (5.5, PX1), (6.2, PX1), (6.2, PX1 + 0.62),
                                     (2.95, PX1 + 0.62), (2.62, PX1 + 0.3)], [0, 0.04, 0, 0, 0.1, 0.06, 0],
                                    2, closed=True), M_TURNED)
lathe_x('DoorGlass', [(0.0, PX1 - 0.05), (2.63, PX1 - 0.05), (2.63, PX1 + 0.45), (0.0, PX1 + 0.45)], M_GLASS, M_GLASS)
lathe_x('DoorBezel', C.round_corners([(2.45, PX1 + 0.45), (3.35, PX1 + 0.62), (3.35, PX1 + 0.98), (2.45, PX1 + 0.98)],
                                     0.06, 2, closed=True), M_BRASS)
for k in range(8):
    th = 22.5 + 45 * k
    if not theta_kept(th, 6):
        continue
    y, z = yz(th, 2.9)
    C.socket_screw(f'BezelScrew{k}', 0.3, M_GUN, loc=(PX1 + 0.98, y, z), rot=(0, 90, 0))
# flange screws of the door + plate/jacket bolt circle
for k in range(12):
    th = 15 + 30 * k
    if theta_kept(th, 5):
        y, z = yz(th, 5.85)
        C.socket_screw(f'DoorScrew{k}', 0.36, M_GUN, loc=(PX1 + 0.62, y, z), rot=(0, 90, 0))
for k in range(20):
    th = 9 + 18 * k
    if theta_kept(th, 4):
        y, z = yz(th, 9.85)
        C.socket_screw(f'PlateScrew{k}', 0.5, M_GUN, loc=(PX1, y, z), rot=(0, 90, 0))
# door hinge (back) and clamp handle (front-bottom)
hy, hz = yz(0, 6.55)
C.box('HingeLeaf', (0.5, 1.1, 2.2), M_TURNED, bevel=0.06, loc=(PX1 + 0.32, 6.25, 0))
C.cylinder('HingeKnuckle', 0.34, 3.0, M_TURNED, chamfer=0.05, segments=48, loc=(PX1 + 0.62, 6.85, -1.5))
C.cylinder('HingePin', 0.14, 3.3, M_CHROME, chamfer=0.03, segments=24, loc=(PX1 + 0.62, 6.85, -1.65))
hy, hz = yz(262, 5.8)
C.box('LatchBlock', (0.55, 0.9, 0.9), M_TURNED, bevel=0.06, loc=(PX1 + 0.35, hy, hz - 0.2))
C.cylinder('LatchStem', 0.16, 0.9, M_CHROME, chamfer=0.03, segments=24, loc=(PX1 + 0.6, hy, hz - 0.2), rot=(0, 90, 0))
C.cylinder('LatchKnob', 0.42, 0.75, C.mat_knurled('KnurlX', color=(0.93, 0.72, 0.40), around=40, pitch=4.0),
           chamfer=0.08, segments=48, loc=(PX1 + 1.4, hy, hz - 0.2), rot=(0, 90, 0))

# plinth (console) with a sloped front face for the instruments
PL_ZB = PL_Z0 + 0.49              # plinth body bottom (sits on a recessed rubber foot)
plinth_poly = [(PL_YF0, PL_ZB), (PL_YB, PL_ZB), (PL_YB, PL_Z1), (PL_YF1, PL_Z1)]
plinth = prism_x('Plinth', plinth_poly, -PL_HX, PL_HX, M_POWDER_FINE, bevel=0.3, segs=3)
C.box('PlinthFoot', (2 * PL_HX - 0.8, PL_YB - PL_YF0 - 0.8, 0.52), M_RUBBER, bevel=0.08,
      loc=(0, (PL_YB + PL_YF0) / 2 + 0.2, PL_Z0 + 0.25))
# saddle blocks under the jacket (bolted to the plinth top, seat machined to the jacket radius)
saddle_cut = C.cylinder('SaddleCutter', J_OUT1, 30.0, M_POWDER, segments=160, chamfer=0.0, z0=-15.0, rot=(0, 90, 0))
saddle_cut.hide_render = True
saddle_cut.display_type = 'WIRE'
for k, xs in enumerate((-4.4, 4.4)):
    sd = C.box(f'Saddle{k}', (1.0, 5.6, 1.75), M_POWDER, bevel=0.08, loc=(xs, 0, PL_Z1 + 0.875))
    mm = sd.modifiers.new('Seat', 'BOOLEAN')
    mm.object = saddle_cut
    mm.operation = 'DIFFERENCE'
    mm.solver = 'EXACT'

# floor + far backdrop
C.backdrop('Floor', width=700, depth=400, height=300, curve_r=90, mat=M_FLOOR, loc=(0, 150, PL_Z0))

# =============================================================================
# BURNER (ribbon burner on a gas manifold under the drum)
# =============================================================================
man = C.cylinder('Manifold', 0.3, (PX1 + 1.6) - (-PX0), M_STEEL_BR, chamfer=0.04, segments=48,
                 loc=(-PX0, BURNER_Y, BURNER_Z), rot=(0, 90, 0))
burner_body = C.box('BurnerBody', (9.6, 0.72, 0.34), M_GUN, bevel=0.05, loc=(0, BURNER_Y, BURNER_Z + 0.36))
burner_face = C.box('BurnerFace', (9.3, 0.46, 0.04), mat_burner(), bevel=0.0, loc=(0, BURNER_Y, BURNER_Z + 0.535))
for k, xb in enumerate((-3.6, 0.0, 3.6)):
    C.box(f'BurnerBracket{k}', (0.35, 0.5, 0.42), M_GUN, bevel=0.04, loc=(xb, BURNER_Y, BURNER_Z - 0.38))
# valve train outside the near plate: elbow down into the plinth + brass ball valve
vx = PX1 + 1.6
C.cylinder('GasElbow', 0.36, 0.72, M_BRASS_Z, chamfer=0.05, segments=48, loc=(vx, BURNER_Y, BURNER_Z - 0.36))
C.cylinder('GasDown', 0.24, (BURNER_Z - 0.3) - PL_Z1, M_BRASS_Z, chamfer=0.03, segments=48,
           loc=(vx, BURNER_Y, PL_Z1))
C.box('GasValve', (0.9, 0.9, 1.1), M_BRASS, bevel=0.12, loc=(vx, BURNER_Y, -9.1))
C.box('GasValveLever', (0.18, 2.6, 0.22), C.mat_paint('LeverBlack', (0.02, 0.02, 0.02), 0.4, 0.3), bevel=0.06,
      loc=(vx + 0.62, BURNER_Y - 1.0, -9.1))

# =============================================================================
# CONSOLE: bean-temperature dial + gas knob on the sloped plinth face
# =============================================================================
TILT = math.degrees(math.atan2(PL_YF1 - PL_YF0, PL_Z1 - PL_ZB))   # face lean-back angle


def console_point(x, z):
    z_rel = (z - PL_ZB) / (PL_Z1 - PL_ZB)
    return Vector((x, PL_YF0 + (PL_YF1 - PL_YF0) * z_rel, z + 0.0))


N_CON = Vector((0, -math.cos(math.radians(TILT)), math.sin(math.radians(TILT))))
U_CON = Vector((0, math.sin(math.radians(TILT)), math.cos(math.radians(TILT))))
DIAL_C = console_point(2.0, -14.7)
DIAL_R = 2.62
T_MIN, T_MAX, SWEEP = 0.0, 250.0, 270.0


def t_angle(T):
    """Needle angle (deg, clockwise from 12 o'clock)."""
    return -SWEEP / 2 + SWEEP * (T - T_MIN) / (T_MAX - T_MIN)


dial = C.empty('DialRoot')
dial.location = DIAL_C + N_CON * 0.55
dial.rotation_euler = Euler((math.radians(90 - TILT), 0, 0))


def dpart(o):
    o.parent = dial
    return o


# case + flange + bezel + face (local Z = dial normal, face plane at z = 0)
dpart(C.lathe('DialFlange', C.round_corners([(0, -0.55), (3.55, -0.55), (3.55, -0.43), (3.3, -0.38), (0, -0.38)],
                                            0.03, 1), 128, M_TURNED))
dpart(C.lathe('DialCase', C.round_corners([(0, -0.45), (3.05, -0.45), (3.05, 0.02), (0, 0.02)], 0.04, 2), 160,
              C.mat_brushed_steel('CaseSteel')))
dpart(C.lathe('DialFace', [(0, 0.0), (DIAL_R + 0.05, 0.0), (DIAL_R + 0.05, 0.03), (0, 0.03)], 160, M_DIALFACE))
bez = C.round_corners([(2.66, 0.0), (3.18, 0.0), (3.24, 0.18), (3.2, 0.55), (3.02, 0.68), (2.78, 0.68), (2.7, 0.6),
                       (2.66, 0.45)], [0.0, 0.04, 0.05, 0.08, 0.06, 0.04, 0.03, 0.0], 3, closed=True)
dpart(C.lathe('DialBezel', bez, 192, M_CHROME, closed=True))
# glass: slightly domed thin shell
gl_out = [(0.0, 0.66), (1.0, 0.65), (2.0, 0.61), (2.72, 0.56)]
gl_in = [(2.72, 0.50), (2.0, 0.555), (1.0, 0.595), (0.0, 0.605)]
glass = dpart(C.lathe('DialGlass', gl_out + gl_in, 160, C.mat_glass('DialGlassM', rough=0.0), closed=True))
glass.visible_shadow = False


def tick_mesh():
    verts, faces = [], []
    for T in range(0, 251, 5):
        a = math.radians(t_angle(T))
        major, mid = T % 50 == 0, T % 25 == 0
        ln = 0.42 if major else (0.30 if mid else 0.17)
        w = 0.055 if major else (0.038 if mid else 0.022)
        r1, r0 = 2.46, 2.46 - ln
        dx, dy = math.sin(a), math.cos(a)
        px, py = dy, -dx
        n0 = len(verts)
        for (r, s) in ((r0, -1), (r1, -1), (r1, 1), (r0, 1)):
            verts.append((dx * r + px * s * w / 2, dy * r + py * s * w / 2, 0.034))
        faces.append((n0, n0 + 1, n0 + 2, n0 + 3))
    # outer thin ring
    n = 180
    ra, rb = 2.50, 2.53
    a0, a1 = math.radians(t_angle(0)), math.radians(t_angle(250))
    base = len(verts)
    for i in range(n + 1):
        a = a0 + (a1 - a0) * i / n
        verts.append((math.sin(a) * ra, math.cos(a) * ra, 0.034))
        verts.append((math.sin(a) * rb, math.cos(a) * rb, 0.034))
    for i in range(n):
        k = base + 2 * i
        faces.append((k, k + 2, k + 3, k + 1))
    return verts, faces


tv, tf = tick_mesh()
dpart(C.mesh_object('DialTicks', tv, tf, M_WHITE, smooth=False))
# first-crack zone arc (195-225 C), thin orange
verts, faces = [], []
n = 40
for i in range(n + 1):
    a = math.radians(t_angle(195 + 30 * i / n))
    for r in (2.56, 2.61):
        verts.append((math.sin(a) * r, math.cos(a) * r, 0.034))
for i in range(n):
    k = 2 * i
    faces.append((k, k + 2, k + 3, k + 1))
dpart(C.mesh_object('DialZone', verts, faces, M_NEEDLE, smooth=False))
for T in range(0, 251, 50):
    a = math.radians(t_angle(T))
    o = C.text(f'DialNum{T}', str(T), 0.36, M_WHITE, font=C.FONT_SANS, loc=(math.sin(a) * 1.68, math.cos(a) * 1.68, 0.034))
    dpart(o)
dpart(C.text('DialUnit', '°C', 0.34, M_WHITE, font=C.FONT_SANS, loc=(0, -0.95, 0.034)))
dpart(C.text('DialLabel', 'BEAN TEMP', 0.15, M_WHITE, font=C.FONT_MONO, loc=(0, -1.38, 0.034)))
dpart(C.text('DialMaker', 'BIMETAL  CL 1.0', 0.11, C.mat_paint('DialGrey', (0.25, 0.25, 0.25), 0.5, 0.0),
             font=C.FONT_MONO, loc=(0, 0.9, 0.034)))
# needle (pivot empty rotates about local Z)
npiv = dpart(C.empty('NeedlePivot', (0, 0, 0)))
nd = [(0.0, 2.40), (0.022, 2.2), (0.045, 0.0), (0.06, -0.35), (0.0, -0.62), (-0.06, -0.35), (-0.045, 0.0),
      (-0.022, 2.2)]
nv = [(x, y, 0.12) for x, y in nd] + [(x, y, 0.145) for x, y in nd]
nn = len(nd)
nf = [tuple(range(nn))[::-1], tuple(range(nn, 2 * nn))] + [(i, (i + 1) % nn, nn + (i + 1) % nn, nn + i) for i in range(nn)]
needle = C.mesh_object('Needle', nv, nf, M_NEEDLE, smooth=False)
needle.parent = npiv
cw = C.lathe('NeedleWeight', C.round_corners([(0, 0.11), (0.14, 0.11), (0.14, 0.15), (0, 0.15)], 0.02, 1), 48,
             M_NEEDLE, loc=(0, -0.44, 0))
cw.parent = npiv
cap = C.lathe('NeedleCap', C.round_corners([(0, 0.03), (0.22, 0.03), (0.22, 0.17), (0.12, 0.24), (0, 0.25)],
                                           0.03, 2), 48, M_CHROME)
dpart(cap)
# flange screws
for k in range(3):
    a = math.radians(90 + 120 * k)
    dpart(C.socket_screw(f'DialScrew{k}', 0.32, M_GUN, loc=(3.33 * math.cos(a), 3.33 * math.sin(a), -0.38)))

# gas knob with engraved 0-10 scale
KNOB_C = console_point(-4.6, -14.7)
knob_root = C.empty('KnobRoot')
knob_root.location = KNOB_C
knob_root.rotation_euler = Euler((math.radians(90 - TILT), 0, 0))
kp = C.lathe('KnobPlate', C.round_corners([(0, 0.0), (2.2, 0.0), (2.2, 0.1), (2.05, 0.14), (0, 0.14)], 0.02, 1),
             128, C.mat_brushed_steel('ScaleSteel', scale=1.4))
kp.parent = knob_root
for i in range(11):
    a = math.radians(-135 + 27 * i)
    w, ln = (0.05, 0.32) if i % 5 == 0 else (0.03, 0.2)
    r1 = 2.0
    o = C.box(f'KnobTick{i}', (w, ln, 0.02), C.mat_engrave(), bevel=0,
              loc=(math.sin(a) * (r1 - ln / 2), math.cos(a) * (r1 - ln / 2), 0.145), rot=(0, 0, -math.degrees(a)))
    o.parent = knob_root
for i, lab in ((0, '0'), (5, '5'), (10, '10')):
    a = math.radians(-135 + 27 * i)
    o = C.text(f'KnobNum{i}', lab, 0.26, C.mat_engrave(), font=C.FONT_MONO, loc=(math.sin(a) * 1.4, math.cos(a) * 1.4, 0.145))
    o.parent = knob_root
o = C.text('KnobLabel', 'GAS', 0.2, C.mat_engrave(), font=C.FONT_MONO, loc=(0, -1.35, 0.145))
o.parent = knob_root
knob = C.lathe('Knob', C.round_corners([(0, 0.14), (1.05, 0.14), (1.05, 1.3), (0.85, 1.55), (0, 1.55)],
                                       [0, 0.04, 0.08, 0.1, 0], 3), 96,
               C.mat_knurled('KnobKnurl', color=(0.06, 0.06, 0.065), rough=0.35, around=48, pitch=2.0))
knob.parent = knob_root
kpt = C.box('KnobPointer', (0.08, 0.7, 0.03), M_WHITE, bevel=0, loc=(0, 0.45, 1.56))
kpt.parent = knob
# knob turns to ~7 when the burner is lit
C.bake(knob, 'rotation_euler', lambda f: Euler((0, 0, -math.radians(-135 + 27 * (2.0 + 5.0 * C.smootherstep(
    C.remap(f, 1, F_IGNITE - 1)))))), 1, FRAMES)
# amber 'BURNER ON' pilot lamp (faceted jewel in a brass bezel) between knob and dial
LAMP_C = console_point(DIAL_C.x + 3.0, -14.7 + 2.95)
lamp_root = C.empty('LampRoot')
lamp_root.location = LAMP_C
lamp_root.rotation_euler = Euler((math.radians(90 - TILT), 0, 0))
lb = C.lathe('LampBezel', C.round_corners([(0, 0.0), (0.62, 0.0), (0.62, 0.32), (0.5, 0.42), (0.38, 0.42),
                                            (0.38, 0.2), (0, 0.2)], [0, 0.02, 0.05, 0.04, 0.02, 0, 0], 2), 64, M_BRASS_Z)
lb.parent = lamp_root


def mat_jewel(name='PilotJewel'):
    m, new = C._new_material(name)
    if not new:
        return m
    nb = C.NB(m.node_tree)
    at = nb.n('ShaderNodeAttribute', attribute_type='OBJECT', attribute_name='heat')
    bsdf = nb.n('ShaderNodeBsdfPrincipled', Roughness=0.08, IOR=1.55)
    C.sock(bsdf, 'Base Color').default_value = (0.9, 0.35, 0.05, 1.0)
    C.sock(bsdf, 'Transmission Weight').default_value = 0.6
    C.sock(bsdf, 'Emission Color').default_value = (1.0, 0.30, 0.03, 1.0)
    nb.t.links.new(nb.math('ADD', nb.math('MULTIPLY', nb.out(at, 'Factor'), 3.5), 0.02),
                   C.sock(bsdf, 'Emission Strength'))
    C._finish(nb, bsdf)
    return m


jw = C.lathe('LampJewel', [(0, 0.2), (0.36, 0.2), (0.36, 0.42), (0.27, 0.6), (0, 0.66)], 10, mat_jewel(),
             sharp_angle=20)
jw.parent = lamp_root
jw['heat'] = 0.0
# small engraved plate
C.text('ConsolePlate', 'SR-1  SAMPLE ROASTER', 0.3, C.mat_paint('PlateText', (0.32, 0.32, 0.33), 0.45, 0.0),
       font=C.FONT_MONO, loc=console_point(-4.0, -11.9) + N_CON * 0.002, rot=(90 - TILT, 0, 0))

# =============================================================================
# ANIMATION: burner heat, needle
# =============================================================================


def heat_at(f):
    if f < F_IGNITE:
        return 0.0
    t = f - F_IGNITE
    ramp = C.ease_out_cubic(t / 5.0)
    flash = 0.45 * math.exp(-max(0.0, t - 2) / 3.0) * C.clamp01(t / 2.0)
    flick = 0.035 * noise.noise(Vector((f * 0.37, 1.7, 0.3)))
    return ramp * (0.92 + 0.08 * C.remap(f, F_IGNITE, FRAMES)) + flash + flick


burner_face['heat'] = 0.0
C.bake_prop(burner_face, 'heat', heat_at)


def lamp_at(f):
    # pilot lamp comes on with ignition (incandescent warm-up, no flicker)
    return C.smoothstep(C.remap(f, F_IGNITE - 0.5, F_IGNITE + 3))


C.bake_prop(jw, 'heat', lamp_at)

TAU = 6.0


T_START, T_END = 141.0, 205.0


def temp_at(f):
    if f <= F_IGNITE:
        return T_START
    t = (f - F_IGNITE) / C.FPS
    tt = (FRAMES - F_IGNITE) / C.FPS
    return T_START + (T_END - T_START) * (1 - math.exp(-t / TAU)) / (1 - math.exp(-tt / TAU))


STEP = 2.5
STEP_FRAMES = []
_k = 1
for f in range(1, FRAMES + 1):
    while temp_at(f) >= T_START + STEP * _k:
        STEP_FRAMES.append(f)
        _k += 1


def needle_T(f):
    T = T_START
    for fs in STEP_FRAMES:
        if f >= fs:
            T += STEP * C.damped_spring((f - fs) / C.FPS, freq=6.0, damping=11.0)
    # ignition jolt + drum vibration tremble
    if f >= F_IGNITE:
        T += 1.4 * math.exp(-(f - F_IGNITE) / 4.0) * math.sin((f - F_IGNITE) * 1.9)
    T += 0.22 * noise.noise(Vector((f * 0.71, 3.3, 0.0))) + 0.12 * math.sin(f * 2.6)
    return T


C.bake(npiv, 'rotation_euler', lambda f: Euler((0, 0, -math.radians(t_angle(needle_T(f))))))

# =============================================================================
# LIGHTS
# =============================================================================


def on_A(f):
    return 1.0 if f < F_CUT else 0.0


def on_B(f):
    return 0.0 if f < F_CUT else 1.0


def bake_energy(obj, fn):
    base = obj.data.energy
    C.bake(obj.data, 'energy', lambda f: base * fn(f))


# burner glow (both setups): warm area light just above the ribbon burner, aimed up at the drum
WARM = C.kelvin(1500)
bl = C.area_light('BurnerLight', (0, BURNER_Y, BURNER_Z + 0.75), (0, BURNER_Y, 0), (9.0, 0.5), 1.0, color=WARM,
                  visible_glossy=True)
bl.data.energy = 120.0
bake_energy(bl, heat_at)
# spill: the glow escaping through the cut-away onto the console / dial (setup A + B)
sp = C.area_light('BurnerSpill', (0.5, -5.2, -8.4), DIAL_C, (6.0, 1.2), 1.0, color=WARM, spread_deg=120)
bake_energy(sp, lambda f: heat_at(f) * (1.0 if f < F_CUT else 0.55))
# light from the pilot lamp (warms the dial bezel and reflects in the dome glass)
lampL = C.point_light('PilotLampLight', LAMP_C + N_CON * 0.75, 0.0, color=(1.0, 0.45, 0.12), radius=0.3)
C.bake(lampL.data, 'energy', lambda f: 70.0 * lamp_at(f))
# igniter spark: brief blue-white flash at the burner end
spk = C.point_light('Spark', (4.9, BURNER_Y - 0.4, BURNER_Z + 0.7), 0.0, 9000, radius=0.05)
C.bake(spk.data, 'energy', lambda f: 260.0 if f in F_SPARK else 0.0)

# ---- setup A (dial macro): narrow strip key above (streak on the dome glass), grazing rims for the
# bezel chamfers; the dial face itself is matte black and only catches falloff.
A_key = C.area_light('A_Key', dial.location + N_CON * 9 + U_CON * 14 + Vector((-3, 0, 0)), dial.location,
                     (16.0, 1.2), 0.9, 6000)
bake_energy(A_key, on_A)
A_fill = C.area_light('A_Fill', dial.location + N_CON * 16 + U_CON * -6 + Vector((8, 0, 0)), dial.location,
                      (6.0, 6.0), 0.05, 5600)
bake_energy(A_fill, on_A)
A_rim = C.area_light('A_Rim', dial.location + N_CON * 1.2 + U_CON * 3 + Vector((10, 0, 0)), dial.location,
                     (0.3, 7.0), 2.2, 7000, spread_deg=40)
bake_energy(A_rim, on_A)
A_rim2 = C.area_light('A_RimL', dial.location + N_CON * 1.5 + U_CON * -3 + Vector((-10, 0, 0)), dial.location,
                      (0.3, 7.0), 1.0, 7000, spread_deg=40)
bake_energy(A_rim2, on_A)
# long thin strip above the camera axis: a crisp streak travelling over the dome glass
A_glint = C.area_light('A_Glint', dial.location + N_CON * 15 + U_CON * 10.5 + Vector((2.5, 0, 0)), dial.location,
                       (18.0, 0.5), 0.05, 6500)
bake_energy(A_glint, on_A)

# ---- setup B (cut-away)
BED = Vector((-0.3, 1.6, -3.4))
B_key = C.area_light('B_Key', C.orbit(BED, 45, -100, 70), BED, (16.0, 10.0), 0.42, 5600, spread_deg=60)
bake_energy(B_key, on_B)
B_in = C.area_light('B_Inner', C.orbit(BED, 30, -72, 28), BED + Vector((0, 1.0, 1.0)), (8.0, 5.0), 0.22, 6000,
                    spread_deg=60)
bake_energy(B_in, on_B)
B_rimL = C.area_light('B_RimL', C.orbit((0, 0, 0), 60, 140, 18), (0, 0, -2), (2.0, 40.0), 3.0, 7000, spread_deg=50)
bake_energy(B_rimL, on_B)
B_rimR = C.area_light('B_RimR', C.orbit((0, 0, 0), 60, 35, 22), (0, 0, -2), (2.0, 40.0), 2.5, 7000, spread_deg=50)
bake_energy(B_rimR, on_B)
B_top = C.area_light('B_Top', (0, -4, 60), (0, 0, 0), (40.0, 30.0), 0.12, 6000, spread_deg=60)
bake_energy(B_top, on_B)
B_kick = C.area_light('B_Console', DIAL_C + Vector((-14, -24, 8)), DIAL_C, (16.0, 10.0), 0.3, 5600, spread_deg=50)
bake_energy(B_kick, on_B)
# drum lamp behind the door's sight glass: cool side light raking along the cascade
B_lamp = C.area_light('B_DrumLamp', (X1 - 0.3, -0.6, 2.8), (-3.0, 2.6, -2.0), (1.6, 1.6), 1.3, 6000, spread_deg=80)
bake_energy(B_lamp, on_B)
FLOOR_EXCL = bpy.data.collections.new('FloorOnly')
FLOOR_EXCL.objects.link(bpy.data.objects['Floor'])
for _L in (B_rimR, B_key, B_in):
    _L.light_linking.receiver_collection = FLOOR_EXCL
    FLOOR_EXCL.collection_objects[0].light_linking.link_state = 'EXCLUDE'
# the left rim sits near the mirror direction of the plinth's top deck -> it would flare white in
# the title-safe corner; it only needs to trace the housing's left edges
RIML_EXCL = bpy.data.collections.new('RimLExcl')
for _n in ('Floor', 'Plinth'):
    RIML_EXCL.objects.link(bpy.data.objects[_n])
B_rimL.light_linking.receiver_collection = RIML_EXCL
for _co in RIML_EXCL.collection_objects:
    _co.light_linking.link_state = 'EXCLUDE'
# hot air rising in the gap behind the drum: warm light washing the jacket's inner wall, seen
# glowing through the perforations of the drum's back wall
hb = C.area_light('BackGapGlow', (0, 6.35, -3.6), (0, 8.2, 2.5), (10.0, 0.6), 1.0, color=C.kelvin(1600),
                  spread_deg=70)
hb.data.energy = 220.0
bake_energy(hb, heat_at)

# =============================================================================
# CAMERAS
# =============================================================================
# ---- setup A: macro on the dial, pull back from the "150" numerals to the whole dial
camA, tgtA, focA = C.camera_rig(loc=(0, -40, -10), target=dial.location, lens=100, fstop=22)
camA.name = 'CamA_Dial'
R_CON = Vector((1, 0, 0))


def dial_pt(lx, ly, lz=0.0):
    return dial.location + R_CON * lx + U_CON * ly + N_CON * lz


def camA_pose(f):
    u = C.ease_in_out_sine(C.remap(f, 1, F_CUT - 1))
    tgt = dial_pt(C.lerp(1.25, 0.75, u), C.lerp(1.75, 0.55, u), 0.05)
    off = Vector(C.lerp((-3.8, -3.2, 9.5), (1.4, -1.8, 22.0), u))
    cam = dial_pt(0, 0, 0) + R_CON * off.x + U_CON * off.y + N_CON * off.z + (tgt - dial.location)
    return cam, tgt


C.bake_loc(camA, lambda f: camA_pose(f)[0], 1, F_CUT)
C.bake_loc(tgtA, lambda f: camA_pose(f)[1], 1, F_CUT)
C.bake_loc(focA, lambda f: camA_pose(f)[1], 1, F_CUT)
C.bake(camA.data.dof, 'aperture_fstop', lambda f: C.lerp(22.0, 16.0, C.smoothstep(C.remap(f, 1, F_CUT))) / 100.0,
       1, F_CUT)

# ---- setup B: wide on the cut-away, slow push-in to the cascading bed
camB, tgtB, focB = C.camera_rig(loc=(30, -60, 20), target=(0, 0, -3), lens=65, fstop=8)
camB.name = 'CamB_Drum'
T0, T1 = Vector((0.6, -1.0, -5.8)), Vector((-0.8, 1.6, -2.6))


def camB_u(f):
    x = C.remap(f, F_CUT, FRAMES)
    return 0.10 * x + 0.90 * C.ease_in_out_sine(C.remap(f, F_CUT + 10, FRAMES))


def camB_pose(f):
    u = camB_u(f)
    tgt = T0.lerp(T1, u)
    az = C.lerp(-66.0, -76.0, u)
    el = C.lerp(19.0, 27.0, u)
    dist = math.exp(C.lerp(math.log(122.0), math.log(43.0), u))
    return C.orbit(tgt, dist, az, el), tgt


C.bake_loc(camB, lambda f: camB_pose(f)[0], F_CUT, FRAMES)
C.bake_loc(tgtB, lambda f: camB_pose(f)[1], F_CUT, FRAMES)
C.bake_loc(focB, lambda f: Vector((0.0, -1.0, -4.0)).lerp(Vector((-0.4, 1.6, -3.2)), C.smoothstep(camB_u(f))),
           F_CUT, FRAMES)
C.bake(camB.data.dof, 'aperture_fstop', lambda f: C.lerp(11.0, 8.0, camB_u(f)) / 100.0, F_CUT, FRAMES)

mA = scene.timeline_markers.new('A_dial', frame=1)
mA.camera = camA
mB = scene.timeline_markers.new('B_drum', frame=F_CUT)
mB.camera = camB
scene.camera = camA

# =============================================================================
# EVENTS
# =============================================================================
EVENTS = [
    {"t": F_SPARK[0], "kind": "click", "desc": "igniter spark", "intensity": 0.35},
    {"t": F_SPARK[1], "kind": "click", "desc": "igniter spark", "intensity": 0.3},
    {"t": F_IGNITE, "kind": "whoosh", "end": F_IGNITE + 14, "desc": "burner ignites (gas whoomp)", "intensity": 0.8},
    {"t": F_IGNITE, "kind": "impact", "desc": "low thump of ignition", "intensity": 0.45},
    {"t": 1, "kind": "rumble", "end": FRAMES, "desc": "drum turning, beans tumbling (louder in setup B)",
     "intensity": 0.5},
    {"t": F_IGNITE + 2, "kind": "hiss", "end": FRAMES, "desc": "burner roar (soft)", "intensity": 0.2},
]
for fs in STEP_FRAMES:
    EVENTS.append({"t": fs, "kind": "tick", "desc": "thermometer needle step", "intensity": 0.3 if fs < F_CUT else 0.15})
EVENTS += [
    {"t": F_CRACK0, "kind": "crackle", "end": 178, "desc": "first crack begins", "intensity": 0.35},
    {"t": 178, "kind": "crackle", "end": 200, "desc": "first crack builds", "intensity": 0.6},
    {"t": 200, "kind": "crackle", "end": FRAMES, "desc": "first crack rolling", "intensity": 0.85},
]
for (bi, f0, dur, h, ax, sg) in HOPS:
    EVENTS.append({"t": f0, "kind": "tick", "desc": f"bean {bi} pops (first crack)", "intensity": 0.5})
EVENTS.sort(key=lambda e: e['t'])

C.finalize(SHOT, args, events=EVENTS)
