"""S03 · GRIND · 研磨  (216 frames, 9.0 s)

Precision conical burrs turn a bean into powder.  A single-dose conical-burr grinder:
bead-blasted aluminium hopper funnel on top of a knurled grind-adjust collar (engraved 0-40
scale, fixed orange index), a burr chamber shown as an engineering cut-away (90 deg wedge
removed from every stationary part, orange section faces), the rotating conical inner burr
inside a static ring burr, a drive shaft and a 40-tooth involute spur gear driven by a
12-tooth pinion on the motor, and a polished U-chute that drops the grounds into the shared
58 mm portafilter (lib/assets.py) held in a fork.

    blender -b --factory-startup --python shots/s03_grind.py -- --stills 1,30,60,90,120,160,210

Setups (timeline markers)
-------------------------
A  f1-60    hopper.  The roasted hero bean (seed 7, roast 0.85) falls in from above in slight
            slow motion, hits the far funnel wall (tick), hops, then rolls and spirals down
            into the throat.  The camera tilts down with it; the collar clicks two notches.
B  f61-140  cut-away.  Push-in from the whole mechanism (gear / shaft / burrs) to the burr
            gap while the motor spins up.  The bean drops out of the throat onto the burr
            crown, is caught in a feeder flute, carried into the ring burr and crushed
            against it at the right-hand section plane: Voronoi fragments (light roasted
            interior on the fracture faces) and powder are carried down the teeth and spill
            out of the bottom of the gap into the discharge ring.
C  f141-216 chute exit.  A continuous stream of ~thousands of instanced granules (streaked
            along their velocity) slides off the polished chute lip and builds a mound in the
            basket.  Slow push-in.

Mechanism logic
---------------
* Axis Z through the origin.  Inner burr (r 2.55 -> 1.16 over z 0..3.4) on a 0.4 shaft; six
  helical feeder flutes (deep at the top) + 36 fine helical cutting teeth (bottom 1.6 cm).
  Ring burr (static) teeth run the opposite helix; the radial gap closes from ~0.55 at the
  top to 0.035 at the exit (z = 0), always checked numerically (no interpenetration).
* The housing ring seats the ring burr on a 0.24 lip; the lid (with the throat) sits on the
  ring burr; the collar turns on the hopper neck (ball detent, 40 notches = 9 deg each).
* Below: discharge chamber (two sweeper fins on the burr carrier push grounds to the outlet
  at +X), floor plate with bearing boss, gear chamber (spur 40T m0.12 on the shaft, pinion
  12T on the motor shaft, centre distance 3.12), bottom plate, motor can, base column.
* Deterministic: every motion is baked to keyframes or computed by frame_change_pre
  handlers that are pure functions of the frame number (bean / fragment simulations run
  once at build time with fixed seeds).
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

SHOT, FRAMES = 's03_grind', 216
args = C.parse_args()
C.reset_scene()
scene = C.setup_scene(FRAMES, args.quality, args.samples, args.res)
WORLD = C.setup_world(strength=0.5)
_env = [n for n in WORLD.node_tree.nodes if n.type == 'BACKGROUND' and n.inputs['Color'].is_linked][0]
SPP_FINAL = 11
if args.quality == 'final' and args.samples is None:
    # render budget: OIDN at 1080p is clean at 14 spp here (checked against 32)
    # keyed per setup (constant) so any frame rendered alone gets its own count; the cut-away
    # close-up (all metal, 8 lights) is the expensive one and denoises cleanly at 8
    scene.cycles.adaptive_threshold = 0.06
    for f_, n_ in ((1, 9), (61, 7), (141, SPP_FINAL)):
        scene.cycles.samples = n_
        scene.keyframe_insert('cycles.samples', frame=f_)
    # B only: one glossy bounce less (steel-on-steel inter-reflections), keyed at the cuts
    for f_, n_ in ((1, 3), (61, 2), (141, 3)):
        scene.cycles.glossy_bounces = n_
        scene.keyframe_insert('cycles.glossy_bounces', frame=f_)
    scene.cycles.glossy_bounces = 3
    for fc in C.fcurves_of(scene):
        if fc.data_path in ('cycles.samples', 'cycles.glossy_bounces'):
            for kp in fc.keyframe_points:
                kp.interpolation = 'CONSTANT'
# same studio panels as C.setup_world()'s default (az0, half-width, el_min, el_max, strength)
_STUDIO_PANELS = [(0, 180, 72, 90, 0.55), (-130, 22, 8, 42, 1.1), (-50, 14, 5, 30, 0.35),
                  (35, 3.0, -5, 55, 3.0), (145, 3.0, -5, 55, 3.0), (90, 30, -8, 4, 0.12)]


def world_to_image(world, res=(2048, 1024)):
    """Render budget: the procedural studio world (~80 math nodes) is evaluated for every
    world hit and every world light sample, ~30% of the path-tracing time here.  Evaluate
    the identical panel formula once in numpy into an equirect image and look that up
    instead (the camera-ray backdrop branch is kept as is)."""
    w, h = res
    az = ((np.arange(w) + 0.5) / w - 0.5) * 360.0
    el = ((np.arange(h) + 0.5) / h - 0.5) * 180.0
    AZ, EL = np.meshgrid(az, el)

    def smooth_falloff(d, edge, soft):            # == NB.maprange(d, edge, edge - soft, 0, 1) SMOOTHSTEP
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
    img = bpy.data.images.new('S03StudioEnv', w, h, alpha=True, float_buffer=True)
    img.colorspace_settings.name = 'Linear Rec.709'
    img.pixels.foreach_set(px.ravel())
    img.pack()
    nt = world.node_tree
    env = [n for n in nt.nodes if n.type == 'BACKGROUND' and n.inputs['Color'].is_linked][0]
    for l in list(env.inputs['Color'].links):
        nt.links.remove(l)
    nb = C.NB(nt, clear=False)
    tc = nb.n('ShaderNodeTexCoord')
    nrm = nb.n('ShaderNodeVectorMath', operation='NORMALIZE')
    nb.link(tc, 'Generated', nrm, 0)
    sep = nb.n('ShaderNodeSeparateXYZ')
    nb.link(nrm, 'Vector', sep, 'Vector')
    u = nb.math('ADD', nb.math('MULTIPLY', nb.math('ARCTAN2', nb.out(sep, 'Y'), nb.out(sep, 'X')), 0.5 / math.pi), 0.5)
    v = nb.math('ADD', nb.math('MULTIPLY', nb.math('ARCSINE', nb.out(sep, 'Z')), 1.0 / math.pi), 0.5)
    uv = nb.n('ShaderNodeCombineXYZ')
    nb.t.links.new(u, uv.inputs[0])
    nb.t.links.new(v, uv.inputs[1])
    it = nb.n('ShaderNodeTexImage', interpolation='Linear', extension='REPEAT')
    it.image = img
    nb.link(uv, 'Vector', it, 'Vector')
    nb.link(it, 'Color', env, 'Color')
    # drop the now-unused procedural panel nodes
    used, stack = set(), [n for n in nt.nodes if n.type == 'OUTPUT_WORLD']
    while stack:
        n = stack.pop()
        if n.name in used:
            continue
        used.add(n.name)
        stack += [l.from_node for sk in n.inputs for l in sk.links]
    for n in [n for n in nt.nodes if n.name not in used]:
        nt.nodes.remove(n)


world_to_image(scene.world)
scene.cycles.max_bounces = 6
scene.cycles.glossy_bounces = 3
scene.cycles.diffuse_bounces = 1
scene.cycles.transmission_bounces = 2
scene.cycles.transparent_max_bounces = 8

# =============================================================================
# TIMING
# =============================================================================
F_AB, F_BC = 61, 141          # camera cuts
F_CLICK = (22, 32)            # collar detent clicks
F_MOT0, F_MOT1 = 64, 92       # motor spin-up (servo ramp)
F_SH = 86                     # the bean jams against the ring burr and shatters
W_MAX = math.radians(4.0)     # burr rad / frame at full speed (0.27 rev/s: a high-speed-camera look,
                              # slow enough that the 10 deg fine-tooth pitch never strobes)
GEAR_RATIO = 40.0 / 12.0
G_SLOW = 981.0 * 0.36 ** 2    # slow motion for the bean in setups A / B (cm/s^2)
G_C = 981.0 * 0.5 ** 2        # grounds stream in setup C (cm/s^2)
CUT0, CUT1 = -130.0, -40.0    # cut-away wedge (deg), centred on the B camera side
CUT0_B, CUT1_B = -160.0, -40.0  # setup B only: wider wedge (B-only copies of the cut parts) so the
                                # section faces become thin bands at the frame edges


def ss(e0, e1, x):
    t = min(1.0, max(0.0, (x - e0) / (e1 - e0)))
    return t * t * (3 - 2 * t)


def np_ss(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def burr_omega(f):
    """rad / frame (servo-like S ramp)."""
    w = W_MAX * C.smootherstep(C.remap(f, F_MOT0, F_MOT1))
    # the motor labours for a moment while the bean jams and cracks
    return w * (1.0 - 0.55 * math.exp(-((f - (F_SH + 0.5)) / 2.6) ** 2))


_PHI = [0.0]
for _f in range(1, FRAMES + 3):
    _PHI.append(_PHI[-1] + 0.5 * (burr_omega(_f) + burr_omega(_f + 1)))


def burr_angle(f):
    """Integrated burr angle (rad) at (fractional) frame f, phi(1) = 0."""
    f = max(1.0, min(float(FRAMES + 1), f))
    i = int(math.floor(f))
    t = f - i
    return _PHI[i - 1] * (1 - t) + _PHI[i] * t


# =============================================================================
# MATERIALS
# =============================================================================
M_SEC = C.mat_section()
M_BURR = C.mat_metal('S03BurrSteel', (0.60, 0.60, 0.62), 0.24, 'blasted', scale=2.0, bump=0.03)
M_BURR_FACE = C.mat_metal('S03BurrGround', (0.70, 0.70, 0.72), 0.16, 'turned', scale=2.5)
M_HOUSING = C.mat_powdercoat('S03HousingPC', color=(0.018, 0.018, 0.02), rough=0.42)
M_PLATE = C.mat_metal('S03Plate', (0.42, 0.42, 0.44), 0.38, 'blasted', scale=1.2)
M_HOPPER = C.mat_metal('S03Hopper', (0.66, 0.67, 0.68), 0.50, 'blasted', scale=1.2)
M_POLISH = C.mat_metal('S03Polished', (0.90, 0.90, 0.91), 0.06, 'turned', scale=3.0)
M_CHUTE = C.mat_metal('S03Chute', (0.88, 0.88, 0.89), 0.08, 'brushed', aniso=0.5, scale=1.5)
M_ANOD = C.mat_anodized('S03Anod', color=(0.035, 0.037, 0.042), rough=0.32)
M_KNURL = C.mat_knurled('S03Knurl', color=(0.06, 0.062, 0.068), rough=0.3, around=180, pitch=3.0, strength=0.5)
M_ENGRAVE = C.mat_paint('S03EngraveFill', color=(0.62, 0.62, 0.60), rough=0.5, coat=0.0)
M_INDEX = C.mat_section('S03IndexOrange')
M_SCREW = C.mat_metal('S03ScrewBlack', (0.06, 0.062, 0.066), 0.28, 'turned', scale=4.0)
M_SHAFT = C.mat_turned_steel('S03Shaft', scale=4.0, rough=0.12)
M_GEAR = C.mat_metal('S03Gear', (0.74, 0.74, 0.76), 0.2, 'turned', scale=2.0)
M_PINION = C.mat_brass('S03Pinion', rough=0.22)
M_POWDER = C.mat_powdercoat('S03Powder', color=(0.010, 0.010, 0.011), rough=0.75)
M_RUBBER = C.mat_rubber('S03Rubber')


def mat_grounds_dark(name='S03Grounds'):
    """Freshly ground medium-dark roast (darker than C.mat_grounds), per-instance tone variation."""
    m, new = C._new_material(name)
    if not new:
        return m
    nb = C.NB(m.node_tree)
    tc = nb.n('ShaderNodeTexCoord')
    oi = nb.n('ShaderNodeObjectInfo')
    nz = nb.n('ShaderNodeTexNoise', Scale=30.0, Detail=4.0)
    nb.link(tc, 'Object', nz, 'Vector')
    f = nb.math('ADD', nb.math('MULTIPLY', nb.out(nz, 'Factor'), 0.5), nb.math('MULTIPLY', nb.out(oi, 'Random'), 0.5))
    col = nb.ramp(f, [(0.2, (0.028, 0.013, 0.006)), (0.6, (0.075, 0.036, 0.016)), (0.95, (0.15, 0.078, 0.036))])
    vo = nb.n('ShaderNodeTexVoronoi', Scale=60.0)
    nb.link(tc, 'Object', vo, 'Vector')
    bsdf = nb.n('ShaderNodeBsdfPrincipled', Roughness=0.62)
    nb.t.links.new(col, C.sock(bsdf, 'Base Color'))
    nb.t.links.new(C._bump(nb, nb.out(vo, 'Distance'), 0.5, 0.02), C.sock(bsdf, 'Normal'))
    C._finish(nb, bsdf)
    return m


M_GROUNDS = mat_grounds_dark()


def mat_bean_interior(name='S03BeanInside'):
    """Fracture faces of a roasted bean: lighter, dry, porous cell structure."""
    m, new = C._new_material(name)
    if not new:
        return m
    nb = C.NB(m.node_tree)
    tc = nb.n('ShaderNodeTexCoord')
    vo = nb.n('ShaderNodeTexVoronoi', Scale=90.0, Randomness=1.0)
    nb.link(tc, 'Object', vo, 'Vector')
    nz = nb.n('ShaderNodeTexNoise', Scale=14.0, Detail=3.0)
    nb.link(tc, 'Object', nz, 'Vector')
    col = nb.ramp(nb.out(nz, 'Factor'), [(0.3, (0.06, 0.026, 0.010)), (0.7, (0.12, 0.055, 0.022))])
    bsdf = nb.n('ShaderNodeBsdfPrincipled', Roughness=0.75)
    nb.t.links.new(col, C.sock(bsdf, 'Base Color'))
    nb.t.links.new(C._bump(nb, nb.out(vo, 'Distance'), 0.5, 0.01), C.sock(bsdf, 'Normal'))
    C._finish(nb, bsdf)
    return m


M_BEAN_IN = mat_bean_interior()


# =============================================================================
# MESH HELPERS
# =============================================================================
def mesh_np(name, V, quads=None, polys=(), mats=None, poly_mat=None, smooth_angle=40.0):
    """Fast mesh from numpy verts + (N,4) quad index array + optional list of n-gons.
    poly_mat: material index for every face (quads first, then n-gons)."""
    V = np.asarray(V, dtype=np.float32)
    faces_sizes, loops = [], []
    if quads is not None and len(quads):
        q = np.asarray(quads, dtype=np.int64)
        faces_sizes.append(np.full(len(q), 4, np.int64))
        loops.append(q.ravel())
    for p in polys:
        faces_sizes.append(np.array([len(p)], np.int64))
        loops.append(np.asarray(p, np.int64))
    sizes = np.concatenate(faces_sizes)
    lp = np.concatenate(loops)
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(V))
    me.vertices.foreach_set('co', V.ravel())
    me.loops.add(len(lp))
    me.loops.foreach_set('vertex_index', lp.astype(np.int32))
    me.polygons.add(len(sizes))
    starts = np.concatenate([[0], np.cumsum(sizes)[:-1]]).astype(np.int32)
    me.polygons.foreach_set('loop_start', starts)
    me.update(calc_edges=True)
    me.validate()
    if poly_mat is not None:
        me.polygons.foreach_set('material_index', np.asarray(poly_mat, np.int32))
    me.shade_smooth()
    try:
        me.set_sharp_from_angle(angle=math.radians(smooth_angle))
    except Exception:
        pass
    obj = C.link(bpy.data.objects.new(name, me))
    if mats:
        C.assign(obj, *mats)
        if poly_mat is not None:
            me.polygons.foreach_set('material_index', np.asarray(poly_mat, np.int32))
    return obj


def grid_quads(nr, nc, wrap_c=False):
    """Quads of an nr x nc vertex grid (row-major), optionally wrapping columns."""
    r = np.arange(nr - 1)[:, None]
    cc = nc if wrap_c else nc - 1
    c = np.arange(cc)[None, :]
    c2 = (c + 1) % nc
    a = r * nc + c
    b = r * nc + c2
    d = (r + 1) * nc + c2
    e = (r + 1) * nc + c
    return np.stack([a, b, d, e], -1).reshape(-1, 4)


def prism(name, pts2d, z0, z1, mat, bevel=0.01, segs=2, loc=(0, 0, 0), rot=(0, 0, 0), parent=None,
          holes=None):
    """Extrude a CCW 2D polygon from z0 to z1 (with angle-limited bevel)."""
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


def cut_lathe(name, prof, mat, segments=256, sharp=35.0, c0=None, c1=None, cap=None):
    """Stationary turned part with the cut-away wedge [c0, c1] removed (orange section caps)."""
    c0 = CUT0 if c0 is None else c0
    c1 = CUT1 if c1 is None else c1
    return C.lathe(name, prof, segments, mat, cap or M_SEC, closed=True, angle=360.0 - (c1 - c0),
                   start_angle=c1, sharp_angle=sharp)


def rc(pts, r, seg=2):
    return C.round_corners(pts, r, seg, closed=True)


# =============================================================================
# BURR GEOMETRY (pure numpy functions, shared by meshes and the simulations)
# =============================================================================
ZB0, ZB1 = 0.0, 3.4            # inner burr toothed cone
N_F, K_F, D_F = 36, 0.55, 0.085   # fine teeth: count, helix (pitches / cm), depth
N_FL, K_FL = 6, 0.20              # feeder flutes
ZO0, ZO1 = 0.0, 2.35           # ring burr
R_RING_OUT = 3.35
N_O, K_O, D_O = 44, 0.45, 0.11    # ring burr fine teeth
N_OB, K_OB, D_OB = 14, 0.30, 0.26  # ring burr breaker teeth (upper zone)


def r_core(z):
    return 2.55 - 0.41 * z


def w_fine(z):
    return np_ss(0.02, 0.14, z) * (1.0 - np_ss(1.3, 1.85, z))


def d_flute(z):
    return 0.40 * np_ss(0.35, 2.0, z) * (1.0 - np_ss(3.12, 3.4, z))


def tooth_saw(u, rise=0.70, land=0.78, drop=0.83):
    """Cutting tooth over one pitch: slow ramp, short land, steep face."""
    u = np.mod(u, 1.0)
    h = np.where(u < rise, u / rise, 1.0)
    h = np.where(u > land, 1.0 - np.clip((u - land) / (drop - land), 0, 1), h)
    return h


def flute_prof(u):
    """Feeder flute: thick blade -- 0 for u<0.45, ramp to 1 at 0.78, land, steep face at 0.9."""
    u = np.mod(u, 1.0)
    h = np.clip((u - 0.45) / 0.33, 0.0, 1.0)      # ground flat flank
    h = np.where(u > 0.86, 1.0 - np.clip((u - 0.86) / 0.04, 0, 1), h)
    return h


def h_inner(theta, z):
    """Tooth height above the core cone (inner burr local frame)."""
    pf = N_F * theta / (2 * math.pi) - K_F * z
    pfl = N_FL * theta / (2 * math.pi) - K_FL * z
    return np.maximum(D_F * w_fine(z) * tooth_saw(pf), d_flute(z) * flute_prof(pfl))


def h_inner_max(z):
    return np.maximum(D_F * w_fine(z), d_flute(z))


def gap(z):
    return 0.035 + 0.55 * np.clip(z / ZO1, 0, 1) ** 1.5


def r_ring_tip(z):
    return r_core(z) + h_inner_max(z) + gap(z)


def ring_groove(theta, z):
    wl = 1.0 - np_ss(1.15, 1.55, z)
    p1 = N_O * theta / (2 * math.pi) + K_O * z
    p2 = N_OB * theta / (2 * math.pi) + K_OB * z
    # mirror of the inner tooth: steep face meets the inner burr's steep face (scissor action)
    g1 = D_O * (1.0 - tooth_saw(-p1))
    g2 = D_OB * (1.0 - tooth_saw(-p2, 0.6, 0.7, 0.76)) * np_ss(1.15, 1.6, z)
    return wl * g1 + (1 - wl) * np.maximum(g2, 0.35 * g1)


def pocket_theta(z, k):
    """Centre angle (inner-burr local, rad) of feeder pocket k at height z."""
    return 2 * math.pi * (k + 0.30 + K_FL * z) / N_FL


# ---- inner burr (rotating) ----
SPIN = C.empty('BurrSpin')       # rotates about Z (burr, carrier, shaft, gear)
NTH_IN, NZ_IN = 1440, 110
th = np.linspace(0, 2 * math.pi, NTH_IN, endpoint=False)
zz = np.linspace(ZB0, ZB1, NZ_IN)
TH, ZZ = np.meshgrid(th, zz)
RR = r_core(ZZ) + h_inner(TH, ZZ)
V = np.stack([RR * np.cos(TH), RR * np.sin(TH), ZZ], -1).reshape(-1, 3)
inner_burr = mesh_np('InnerBurr', V, grid_quads(NZ_IN, NTH_IN, wrap_c=True), mats=[M_BURR], smooth_angle=24)
inner_burr.parent = SPIN
# crown + nut on top, carrier below (turned, rotating)
crown = C.lathe('BurrCrown', C.round_corners([(r_core(ZB1), ZB1), (1.05, ZB1 + 0.06), (0.78, ZB1 + 0.10),
                                              (0.78, ZB1 + 0.16), (0.0, ZB1 + 0.16)], 0.03, 2),
                192, M_BURR_FACE)
crown.parent = SPIN
nut = C.hex_prism('BurrNut', 0.95, 0.32, M_SHAFT, chamfer=0.04, loc=(0, 0, ZB1 + 0.16))
nut.parent = SPIN
carrier = C.lathe('BurrCarrier', C.round_corners([(0.0, -0.62), (2.40, -0.62), (2.55, -0.50), (2.55, 0.0)],
                                                 [0, 0.04, 0.03, 0], 2), 192, M_BURR_FACE)
carrier.parent = SPIN
for k in range(2):     # sweeper fins (push grounds round to the outlet)
    a = math.radians(90 + 180 * k)
    fin = C.box(f'SweeperFin{k}', (0.62, 0.22, 0.9), M_BURR, bevel=0.04,
                loc=(2.78 * math.cos(a), 2.78 * math.sin(a), -0.78), rot=(0, 0, math.degrees(a)))
    fin.parent = SPIN
shaft = C.lathe('Shaft', C.round_corners([(0.0, -6.15), (0.40, -6.15), (0.40, ZB1 + 0.2), (0.25, ZB1 + 0.62),
                                          (0.0, ZB1 + 0.62)], 0.03, 2), 64, M_SHAFT)
shaft.parent = SPIN

# ---- ring burr (static, cut-away) ----
def build_ring_burr(c0=None, c1=None, name='RingBurr', mats=None, nth=1040, sharp=10):
    c0 = CUT0 if c0 is None else c0
    c1 = CUT1 if c1 is None else c1
    nz = 96
    a0, a1 = math.radians(c1), math.radians(c0 + 360.0)
    th = np.linspace(a0, a1, nth)
    zr = np.linspace(ZO0, ZO1, nz)
    TH, ZZ = np.meshgrid(th, zr)
    R = r_ring_tip(ZZ) + ring_groove(TH, ZZ)
    inner = np.stack([R * np.cos(TH), R * np.sin(TH), ZZ], -1).reshape(-1, 3)
    # outer cylinder: two rows (bottom, top)
    ob = np.stack([R_RING_OUT * np.cos(th), R_RING_OUT * np.sin(th), np.full(nth, ZO0)], -1)
    ot = np.stack([R_RING_OUT * np.cos(th), R_RING_OUT * np.sin(th), np.full(nth, ZO1)], -1)
    V = np.concatenate([inner, ob, ot])
    n_in = nz * nth
    iob, iot = n_in, n_in + nth
    quads = [grid_quads(nz, nth)[:, ::-1]]          # inner surface faces the axis
    c = np.arange(nth - 1)
    quads.append(np.stack([iob + c, iob + c + 1, iot + c + 1, iot + c], -1))          # outer
    top = (nz - 1) * nth
    quads.append(np.stack([top + c, top + c + 1, iot + c + 1, iot + c], -1)[:, ::-1])  # top annulus
    quads.append(np.stack([c, c + 1, iob + c + 1, iob + c], -1))                       # bottom annulus
    Q = np.concatenate(quads)
    # section caps (n-gons in the two cut planes)
    cap0 = [i * nth for i in range(nz)] + [iot, iob]
    cap1 = [i * nth + nth - 1 for i in range(nz)][::-1] + [iob + nth - 1, iot + nth - 1]
    polys = [cap0, cap1[::-1][::-1]]
    pm = np.concatenate([np.zeros(len(Q), np.int32), np.ones(2, np.int32)])
    ob_ = mesh_np(name, V, Q, polys, mats=mats or [M_BURR, M_SEC], poly_mat=pm, smooth_angle=sharp)
    # make normals consistent
    bm = bmesh.new()
    bm.from_mesh(ob_.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(ob_.data)
    bm.free()
    return ob_


ring_burr = build_ring_burr()

# clearance check (inner tooth envelope vs ring tips)
_zc = np.linspace(0.0, ZO1, 400)
_clr = (r_ring_tip(_zc) - (r_core(_zc) + h_inner_max(_zc))).min()
print(f'[s03] min burr clearance {_clr:.4f} cm')
assert _clr > 0.02

# =============================================================================
# STATIONARY HOUSING (cut-away)
# =============================================================================
H_OUT = 4.4
Z_BOT = -6.3
Z_FLOOR = -1.30              # discharge floor (top face)
PROF_HOUSING = (rc([(4.0, Z_BOT + 0.31), (H_OUT, Z_BOT + 0.31), (H_OUT, ZO1 - 0.01),
                                   (3.36, ZO1 - 0.01), (3.36, ZO0), (3.13, ZO0), (3.13, ZO0 - 0.24),
                                   (3.36, ZO0 - 0.24), (3.36, Z_FLOOR), (4.0, Z_FLOOR)],
                                  [0.0, 0.03, 0.05, 0.01, 0.01, 0.01, 0.01, 0.01, 0.0, 0.0]))
housing = cut_lathe('Housing', PROF_HOUSING, M_HOUSING)
# lid with conical feed throat (sits on the ring burr)
Z_LID0, Z_LID1 = ZO1 + 0.01, 3.62
PROF_LID = (rc([(2.95, Z_LID0), (H_OUT, Z_LID0), (H_OUT, Z_LID1), (1.30, Z_LID1), (1.30, 3.55),
                           (2.30, 3.0), (2.95, 2.62)], [0.01, 0.01, 0.05, 0.02, 0.05, 0.08, 0.05]))
lid = cut_lathe('Lid', PROF_LID, M_HOUSING)
# discharge floor plate with bearing boss
PROF_FLOOR = (rc([(0.42, Z_FLOOR - 0.40), (4.0, Z_FLOOR - 0.40), (4.0, Z_FLOOR),
                                    (1.25, Z_FLOOR), (1.05, Z_FLOOR + 0.55), (0.42, Z_FLOOR + 0.55)],
                                   [0.0, 0.0, 0.0, 0.05, 0.04, 0.01]))
floor = cut_lathe('FloorPlate', PROF_FLOOR, M_PLATE)
PROF_BOTTOM = (rc([(0.42, Z_BOT), (H_OUT, Z_BOT), (H_OUT, Z_BOT + 0.30), (4.0, Z_BOT + 0.30),
                                      (4.0, Z_BOT + 0.62), (1.1, Z_BOT + 0.62), (0.9, Z_BOT + 1.0),
                                      (0.42, Z_BOT + 1.0)], [0, 0.03, 0.0, 0.0, 0.0, 0.04, 0.03, 0.0]))
bottom = cut_lathe('BottomPlate', PROF_BOTTOM, M_HOUSING)
# radial socket screws fixing the lid (split line at z = ZO1) and the floor plate
for k in range(6):
    a = CUT1 + 20.0 + k * (360.0 - (CUT1 - CUT0) - 40.0) / 5.0
    for zz_, nm in ((Z_LID1 - 0.55, 'Lid'), (Z_FLOOR - 0.2, 'Floor')):
        ar = math.radians(a)
        C.socket_screw(f'{nm}Screw{k}', d=0.30, mat=M_SCREW, loc=(H_OUT * math.cos(ar), H_OUT * math.sin(ar), zz_),
                       rot=(0, 90, a))
# housing outlet (Boolean slot at +X) for the chute
out_cut = C.box('OutletCutter', (2.0, 1.6, 1.0), None, bevel=0.0, loc=(3.9, 0, -0.68))
out_cut.hide_render = True
out_cut.display_type = 'WIRE'
bo = housing.modifiers.new('Outlet', 'BOOLEAN')
bo.operation = 'DIFFERENCE'
bo.object = out_cut
bo.solver = 'EXACT'

# =============================================================================
# GEARS (spur 40T on the shaft, pinion 12T on the motor)
# =============================================================================
MOD = 0.12


def gear_outline(z, m=MOD, pa=20.0, n_inv=7):
    rp = m * z / 2.0
    ra = rp + m
    rf = rp - 1.25 * m
    rb = rp * math.cos(math.radians(pa))
    inv = lambda a: math.tan(a) - a  # noqa: E731
    # half tooth angle at the base circle
    half_p = math.pi / (2 * z) + inv(math.radians(pa))
    t_max = math.sqrt(max(ra * ra / (rb * rb) - 1.0, 0.0))
    flank = []
    for i in range(n_inv + 1):
        t = t_max * i / n_inv
        r = rb * math.sqrt(1 + t * t)
        a = t - math.atan(t)
        flank.append((r, a))
    pts = []
    for k in range(z):
        c = 2 * math.pi * k / z
        # root on the left of tooth k
        r0 = max(rf, 0.0)
        pts.append((r0 * math.cos(c - half_p - 0.06 * math.pi / z), r0 * math.sin(c - half_p - 0.06 * math.pi / z)))
        for r, a in flank:                       # left flank (rising)
            ang = c - half_p + a
            rr = max(r, rf)
            pts.append((rr * math.cos(ang), rr * math.sin(ang)))
        for r, a in reversed(flank):             # right flank (falling)
            ang = c + half_p - a
            rr = max(r, rf)
            pts.append((rr * math.cos(ang), rr * math.sin(ang)))
        pts.append((r0 * math.cos(c + half_p + 0.06 * math.pi / z), r0 * math.sin(c + half_p + 0.06 * math.pi / z)))
        # root arc to next tooth
        nxt = c + 2 * math.pi / z - half_p - 0.06 * math.pi / z
        cur = c + half_p + 0.06 * math.pi / z
        for j in range(1, 3):
            ang = cur + (nxt - cur) * j / 3
            pts.append((r0 * math.cos(ang), r0 * math.sin(ang)))
    return pts


Z_GEAR = -4.55
GEAR_W = 0.55
gear = prism('SpurGear', gear_outline(40), Z_GEAR, Z_GEAR + GEAR_W, M_GEAR, bevel=0.025, segs=2)
gear.parent = SPIN
# lightening holes + hub
for k in range(6):
    a = 2 * math.pi * k / 6 + math.pi / 6
    hc = C.cylinder(f'GearHoleCut{k}', 0.42, GEAR_W + 0.4, None, 48, 0.0,
                    loc=(1.45 * math.cos(a), 1.45 * math.sin(a), Z_GEAR - 0.2))
    hc.hide_render = True
    hc.display_type = 'WIRE'
    hc.parent = SPIN
    b = gear.modifiers.new(f'Hole{k}', 'BOOLEAN')
    b.operation = 'DIFFERENCE'
    b.object = hc
    b.solver = 'EXACT'
    gear.modifiers.move(len(gear.modifiers) - 1, 0)
hub = C.lathe('GearHub', C.round_corners([(0.0, Z_GEAR - 0.25), (0.85, Z_GEAR - 0.25), (0.85, Z_GEAR + GEAR_W + 0.25),
                                          (0.0, Z_GEAR + GEAR_W + 0.25)], 0.04, 2), 96, M_GEAR)
hub.parent = SPIN
for k in range(3):
    a = math.radians(120 * k + 30)
    s = C.socket_screw(f'HubScrew{k}', d=0.24, mat=M_SCREW,
                       loc=(0.58 * math.cos(a), 0.58 * math.sin(a), Z_GEAR + GEAR_W + 0.25))
    s.parent = SPIN

PIN_X = -(MOD * 40 / 2 + MOD * 12 / 2)
PINION = C.empty('PinionSpin', (PIN_X, 0, 0))
pinion = prism('Pinion', gear_outline(12), Z_GEAR - 0.05, Z_GEAR + GEAR_W + 0.05, M_PINION, bevel=0.02, segs=2,
               rot=(0, 0, 15.0))
pinion.parent = PINION
mshaft = C.lathe('MotorShaft', C.round_corners([(0.0, Z_BOT - 0.5), (0.25, Z_BOT - 0.5), (0.25, Z_GEAR + GEAR_W + 0.3),
                                               (0.0, Z_GEAR + GEAR_W + 0.3)], 0.03, 2), 48, M_SHAFT)
mshaft.parent = PINION
pcap = C.lathe('PinionCollar', C.round_corners([(0.0, Z_GEAR - 0.4), (0.42, Z_GEAR - 0.4), (0.42, Z_GEAR - 0.05),
                                               (0.0, Z_GEAR - 0.05)], 0.03, 2), 48, M_PINION)
pcap.parent = PINION

# base column (dark powder coat) under the grinder
column = C.box('Column', (12.5, 12.0, 30.0), M_POWDER, bevel=0.3, loc=(-1.25, 0, Z_BOT - 15.0 - 0.02))

# =============================================================================
# COLLAR (grind adjust) + HOPPER
# =============================================================================
Z_COL0, Z_COL1 = Z_LID1 + 0.03, 5.0
R_COL = 4.62
COLLAR = C.empty('CollarRot')
col_body = C.lathe('Collar', rc([(1.50, Z_COL0), (R_COL, Z_COL0), (R_COL, 4.36), (R_COL - 0.07, 4.41),
                                 (R_COL - 0.07, 4.45), (1.50, 4.45)], [0.01, 0.04, 0.02, 0.01, 0.0, 0.0]),
                   256, M_ANOD)
col_body.parent = COLLAR
col_grip = C.lathe('CollarGrip', rc([(1.50, 4.47), (R_COL - 0.07, 4.47), (R_COL + 0.08, 4.54),
                                     (R_COL + 0.08, Z_COL1 - 0.07), (R_COL, Z_COL1), (1.50, Z_COL1)],
                                    [0.0, 0.01, 0.02, 0.02, 0.02, 0.0]), 256, M_KNURL)
col_grip.parent = COLLAR
C.assign(col_grip, M_KNURL, M_ANOD)
for p_ in col_grip.data.polygons:      # knurl only on the cylindrical grip band
    p_.material_index = 0 if abs(p_.normal.z) < 0.3 else 1
# engraved scale on the lower band: tick per notch (9 deg), numbers every 5 notches
bm = bmesh.new()


def add_tick(bm, ang, z0, z1, w, r):
    ca, sa = math.cos(ang), math.sin(ang)
    tx, ty = -sa, ca
    pts = []
    for (s, z) in ((-w / 2, z0), (w / 2, z0), (w / 2, z1), (-w / 2, z1)):
        pts.append(bm.verts.new((r * ca + s * tx, r * sa + s * ty, z)))
    bm.faces.new(pts)


for k in range(40):
    ang = math.radians(-90.0 + 9.0 * k)
    major = k % 5 == 0
    add_tick(bm, ang, Z_COL0 + 0.06, Z_COL0 + (0.30 if major else 0.18), 0.04 if major else 0.028, R_COL + 0.004)
me = bpy.data.meshes.new('CollarTicks')
bm.to_mesh(me)
bm.free()
ticks = C.link(bpy.data.objects.new('CollarTicks', me))
C.assign(ticks, M_ENGRAVE)
ticks.parent = COLLAR
for k in range(8):
    ang = -90.0 + 45.0 * k
    a = math.radians(ang)
    t = C.text(f'CollarNum{k}', str(5 * k), size=0.30, mat=M_ENGRAVE, font=C.FONT_SANS, extrude=0.0,
               loc=((R_COL + 0.005) * math.cos(a), (R_COL + 0.005) * math.sin(a), Z_COL0 + 0.52),
               rot=(90, 0, ang + 90), parent=COLLAR)
# fixed orange index on the lid rim (pointing up at the scale)
IDX_AZ = -100.0
idx = prism('IndexMark', [(-0.09, 0.0), (0.09, 0.0), (0.0, 0.16)], -0.01, 0.012, M_INDEX, bevel=0.0,
            loc=(H_OUT * math.cos(math.radians(IDX_AZ)), H_OUT * math.sin(math.radians(IDX_AZ)), Z_LID1 - 0.17),
            rot=(90, 0, IDX_AZ + 90))
# hopper (fixed: neck through the collar bore into the lid)
Z_H0, Z_H1, R_THROAT, R_TOP = 5.30, 9.60, 1.25, 6.45
K_HOP = (R_TOP - R_THROAT) / (Z_H1 - Z_H0)
hop_prof = [(R_THROAT, Z_LID1 + 0.005), (R_THROAT + 0.22, Z_LID1 + 0.005), (R_THROAT + 0.22, Z_COL1 + 0.04),
            (2.2, Z_COL1 + 0.04), (2.2, Z_H0 - 0.05), (R_TOP + 0.30, Z_H1), (R_TOP, Z_H1), (R_THROAT, Z_H0)]
hopper = C.lathe('Hopper', rc(hop_prof, [0.01, 0.01, 0.02, 0.05, 0.3, 0.0, 0.0, 0.25]), 256, M_HOPPER)
rim = C.lathe('HopperRim', rc([(R_TOP - 0.03, Z_H1 + 0.005), (R_TOP + 0.30, Z_H1 + 0.005), (R_TOP + 0.30, Z_H1 + 0.22),
                               (R_TOP + 0.06, Z_H1 + 0.22), (R_TOP - 0.03, Z_H1 + 0.12)],
                              [0.0, 0.0, 0.05, 0.03, 0.0]), 256, M_POLISH)


def hopper_surface_r(z):
    """Inner funnel radius at height z (cone between throat and rim)."""
    return R_THROAT + K_HOP * (z - Z_H0)


# =============================================================================
# CHUTE (polished U-channel) + mounting flange
# =============================================================================
CH_ANG = math.radians(32.0)
CH_DIR = Vector((math.cos(CH_ANG), 0.0, -math.sin(CH_ANG)))
CH_UP = Vector((math.sin(CH_ANG), 0.0, math.cos(CH_ANG)))
CH_START = Vector((3.55, 0.0, -1.05))          # floor centre inside the outlet
CH_LEN = 5.6
CH_W, CH_H, CH_T = 1.30, 0.55, 0.10
CH_LIP = CH_START + CH_DIR * CH_LEN


def chute_section():
    """U cross-section in (y, h) (h along CH_UP), CCW."""
    w, h, t = CH_W / 2, CH_H, CH_T
    return [(-w - t, -t), (w + t, -t), (w + t, h), (w, h), (w, 0.0), (-w, 0.0), (-w, h), (-w - t, h)]


def build_chute():
    sec = chute_section()
    bm = bmesh.new()
    rows = []
    for s in (0.0, CH_LEN):
        o = CH_START + CH_DIR * s
        rows.append([bm.verts.new(o + Vector((0, y, 0)) + CH_UP * h) for (y, h) in sec])
    n = len(sec)
    bm.faces.new(rows[0][::-1])
    bm.faces.new(rows[1])
    for k in range(n):
        k2 = (k + 1) % n
        bm.faces.new((rows[0][k], rows[0][k2], rows[1][k2], rows[1][k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new('Chute')
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    ob = C.link(bpy.data.objects.new('Chute', me))
    bv = ob.modifiers.new('Bevel', 'BEVEL')
    bv.width = 0.035
    bv.segments = 3
    bv.limit_method = 'ANGLE'
    bv.angle_limit = math.radians(30)
    bv.harden_normals = True
    C.assign(ob, M_CHUTE)
    return ob


chute = build_chute()
flange = C.box('ChuteFlange', (0.43, 2.3, 1.7), M_POLISH, bevel=0.04, loc=(H_OUT - 0.035, 0, -0.62))
bo = flange.modifiers.new('Outlet', 'BOOLEAN')
bo.operation = 'DIFFERENCE'
bo.object = out_cut
bo.solver = 'EXACT'
flange.modifiers.move(1, 0)
for sy in (-0.85, 0.85):
    for sz in (-0.62 - 0.6, -0.62 + 0.6):
        C.socket_screw(f'FlangeScrew{sy}{sz}', d=0.22, mat=M_SCREW, loc=(H_OUT + 0.18, sy, sz), rot=(0, 90, 0))

# =============================================================================
# PORTAFILTER (shared prop) in a fork under the chute
# =============================================================================
PF_C = Vector((CH_LIP.x + 2.55, 0.0, CH_LIP.z - 4.2))
pf = A.make_portafilter('PF', bottomless=True, loc=tuple(PF_C), rot=(0, 0, 90))
FORK_Z = PF_C.z - 0.70
for sy in (-1, 1):
    C.lathe(f'ForkProng{sy}', C.round_corners([(0.0, 0.0), (0.26, 0.0), (0.26, 8.4), (0.0, 8.4)], 0.06, 3), 48,
            M_POLISH, loc=(5.0, sy * 4.0, FORK_Z - 0.26), rot=(0, 90, 0))
    C.lathe(f'ForkTip{sy}', [(0.0, 0.0), (0.27, 0.0), (0.27, 0.35), (0.20, 0.45), (0.0, 0.45)], 32, M_RUBBER,
            loc=(13.4, sy * 4.0, FORK_Z - 0.26), rot=(0, 90, 0))
fork_block = C.box('ForkBlock', (1.2, 9.6, 1.4), M_ANOD, bevel=0.08, loc=(5.6, 0, FORK_Z - 0.26))


# =============================================================================
# HERO BEAN (seed 7, roast 0.85)
# =============================================================================
ROAST = 0.85
bean = C.make_bean('HeroBean', seed=7, detail='hero', roast=ROAST)
C.set_roast(bean, ROAST)
_kb = bean.data.shape_keys.key_blocks['Roasted']
BEAN_CO = np.empty(len(_kb.data) * 3, np.float32)
_kb.data.foreach_get('co', BEAN_CO)
BEAN_CO = BEAN_CO.reshape(-1, 3).astype(np.float64)
BEAN_SAMP = BEAN_CO[::7]
print(f'[s03] bean extents {BEAN_CO.min(0)} {BEAN_CO.max(0)}')


def support(R, n):
    """Distance from the bean origin to its extreme point along -n (bean rotated by R)."""
    d = -(R.T @ np.asarray(n))
    return float((BEAN_SAMP @ d).max())


def rot_axis(axis, ang):
    axis = np.asarray(axis, float)
    axis = axis / (np.linalg.norm(axis) + 1e-12)
    x, y, z = axis
    c, s_ = math.cos(ang), math.sin(ang)
    C1 = 1 - c
    return np.array([[c + x * x * C1, x * y * C1 - z * s_, x * z * C1 + y * s_],
                     [y * x * C1 + z * s_, c + y * y * C1, y * z * C1 - x * s_],
                     [z * x * C1 - y * s_, z * y * C1 + x * s_, c + z * z * C1]])


def frame_from(xa, za):
    """Orthonormal rotation matrix with columns (X, Y, Z): X ~ xa, Z ~ za (Gram-Schmidt on Z first)."""
    z = np.asarray(za, float)
    z = z / np.linalg.norm(z)
    x = np.asarray(xa, float) - z * np.dot(xa, z)
    x = x / np.linalg.norm(x)
    y = np.cross(z, x)
    return np.column_stack([x, y, z])


def to_matrix(p, R, scale=1.0):
    M = Matrix(((R[0, 0], R[0, 1], R[0, 2]), (R[1, 0], R[1, 1], R[1, 2]), (R[2, 0], R[2, 1], R[2, 2]))).to_4x4()
    M = Matrix.Translation(Vector(p)) @ M
    if scale != 1.0:
        M = M @ Matrix.Diagonal((scale, scale, scale, 1.0))
    return M


# ---- setup A: physical spiral in the funnel (point on a cone + rolling bean) ----
F_IMP = 7
IMP_R, IMP_AZ = 4.6, 75.0
IMP_VZ, IMP_VT, IMP_KICK = -50.0, 4.0, 19.0
MU, E_REST, C_ROLL, MU_IMP = 0.16, 0.20, 0.37, 0.6
SQK = math.sqrt(1 + K_HOP * K_HOP)
EZ = np.array([0.0, 0.0, 1.0])


def cone_normal(p):
    r = math.hypot(p[0], p[1])
    er = np.array([p[0] / r, p[1] / r, 0.0])
    return (-er + K_HOP * EZ) / SQK, r


def simulate_hopper():
    sub = 40
    dt = 1.0 / (C.FPS * sub)
    a = math.radians(IMP_AZ)
    er = np.array([math.cos(a), math.sin(a), 0.0])
    et = np.array([-math.sin(a), math.cos(a), 0.0])
    z_imp = Z_H0 + (IMP_R - R_THROAT) / K_HOP
    n_imp = (-er + K_HOP * EZ) / SQK
    v_imp = np.array([0.0, 0.0, IMP_VZ]) + et * IMP_VT
    # orientation at impact: rolling frame (axis a = n x v after impact), flat side toward the wall
    vn0 = v_imp @ n_imp
    v_after = v_imp - (1 + E_REST) * vn0 * n_imp
    _vt = v_after - (v_after @ n_imp) * n_imp           # impulsive Coulomb friction at the impact
    _sp = np.linalg.norm(_vt)
    v_after -= _vt / _sp * min(_sp, MU_IMP * (1 + E_REST) * abs(vn0))
    v_after += et * IMP_KICK                            # tumbling spin converted to sideways roll
    vt = v_after - (v_after @ n_imp) * n_imp
    ax = np.cross(n_imp, vt)
    ax /= np.linalg.norm(ax)
    psi0 = 0.6
    out, events = {}, []
    # pre-impact: falling + tumbling into the impact orientation
    tumble_ax = np.array([0.3, 1.0, 0.2])

    def roll_R(ax, n, psi):
        ev = np.cross(n, ax)
        Y = math.cos(psi) * ev + math.sin(psi) * n
        Z = -math.sin(psi) * ev + math.cos(psi) * n
        return np.column_stack([ax, Y, Z])

    R_imp = roll_R(ax, n_imp, psi0)
    c_imp = support(R_imp, n_imp)
    p_imp = er * IMP_R + EZ * z_imp + n_imp * c_imp
    for f in range(1, F_IMP + 1):
        t = (f - F_IMP) / C.FPS
        P = p_imp + v_imp * t + 0.5 * np.array([0, 0, -G_SLOW]) * t * t
        R = rot_axis(tumble_ax, 9.0 * t) @ R_imp
        out[f] = (P, R)
    events.append((F_IMP, abs(v_imp @ n_imp)))
    p = er * IMP_R + EZ * z_imp + n_imp * C_ROLL   # dynamic centre (nominal radius)
    v = v_after.copy()
    psi, wpsi = psi0, np.linalg.norm(vt) / C_ROLL
    f_throat = None
    last_contact = True
    for f in range(F_IMP + 1, F_AB + 25):
        for _ in range(sub):
            v[2] -= G_SLOW * dt
            if f_throat is None:
                n, r = cone_normal(p)
                dist = -(r - (R_THROAT + K_HOP * (p[2] - Z_H0))) / SQK
                contact = dist < C_ROLL + 1e-4
                if contact:
                    vn = v @ n
                    if vn < 0:
                        if vn < -10 and not last_contact:
                            events.append((f, -vn))
                        v -= (1 + (E_REST if vn < -10 else 0.0)) * vn * n
                    vtt = v - (v @ n) * n
                    sp = np.linalg.norm(vtt)
                    if sp > 1e-6:
                        v -= vtt / sp * min(sp, MU * G_SLOW * n[2] * dt)
                        a_new = np.cross(n, vtt / sp)
                        ax = ax + (a_new - ax) * 0.02          # smooth roll axis
                        ax = ax - n * (ax @ n)
                        ax /= np.linalg.norm(ax)
                        wpsi = sp / C_ROLL
                    p += n * (C_ROLL - dist)
                last_contact = contact
                psi += wpsi * dt
                p += v * dt
                if p[2] < Z_H0 + 0.30:
                    f_throat = f
            else:
                rr = math.hypot(p[0], p[1])
                if rr > 0.72:                     # slides down the throat wall
                    p[0] *= 0.72 / rr
                    p[1] *= 0.72 / rr
                v[0] *= 0.96
                v[1] *= 0.96
                psi += wpsi * dt
                wpsi *= 0.995
                p += v * dt
        n, r = cone_normal(p)
        R = roll_R(ax, n, psi)
        if f_throat is None:
            dist = -(r - (R_THROAT + K_HOP * (p[2] - Z_H0))) / SQK
            w = 1.0 - min(1.0, max(0.0, (dist - C_ROLL) / 0.25))
            P = p + n * (support(R, n) - C_ROLL) * w
        else:
            P = p.copy()
        out[f] = (P.copy(), R, v.copy())
    return out, events, f_throat


HOP, HOP_EVENTS, F_THROAT = simulate_hopper()
print(f'[s03] hopper: throat at f{F_THROAT}, contacts {[(f, round(x, 1)) for f, x in HOP_EVENTS]}')

# ---- setup B: drop onto the burr, ride a feeder pocket into the ring burr ----
POCKET_U = 0.22
Z_REST, Z_WEDGE = 2.95, 1.62


def pocket_theta_b(z, k=0):
    return 2 * math.pi * (k + POCKET_U + K_FL * z) / N_FL


def cone_n(z, theta):
    """Outward unit normal of the core cone (slope dr/dz = -0.41) at azimuth theta."""
    nr, nz_ = 1.0, 0.41
    L = math.hypot(nr, nz_)
    return np.array([nr * math.cos(theta) / L, nr * math.sin(theta) / L, nz_ / L])


def wedge_z(f):
    u = C.remap(f, F_MOT0 + 2, F_SH)
    return Z_REST + (Z_WEDGE - Z_REST) * (u * u * (3 - 2 * u)) ** 1.0


# burr phase offset: pocket 0 centre sits CUT_LEAD deg before the right section plane at the crush
CUT_LEAD = 11.0
PHI0 = math.radians(CUT1 - CUT_LEAD) - burr_angle(F_SH) - pocket_theta_b(Z_WEDGE)


def burr_world(f):
    return PHI0 + burr_angle(f)


def pocket_pose(f, z=None, wobble=0.0):
    z = wedge_z(f) if z is None else z
    th = burr_world(f) + pocket_theta_b(z)
    n = cone_n(z, th)
    # pocket tangent (down the helix)
    dz = -0.01
    th2 = burr_world(f) + pocket_theta_b(z + dz)
    p1 = np.array([r_core(z) * math.cos(th), r_core(z) * math.sin(th), z])
    p2 = np.array([r_core(z + dz) * math.cos(th2), r_core(z + dz) * math.sin(th2), z + dz])
    R = frame_from(p2 - p1, n)
    if wobble:
        R = rot_axis(R[:, 1], wobble) @ R
    sup = support(R, n)
    P = p1 + n * sup
    return P, R


F_LAND = F_THROAT + 6
P_land, R_land = pocket_pose(F_LAND, Z_REST)


def bean_B(f):
    """Hero bean world (P, R) for f > F_THROAT."""
    if f <= F_THROAT + 1:
        return HOP[f][0], HOP[f][1]
    if f < F_LAND:
        f0 = F_THROAT + 1
        P0, R0, v0 = HOP[f0]
        u = (f - f0) / (F_LAND - f0)
        # Hermite: fall out of the throat (initial velocity) -> rest in the pocket
        m0 = v0 / C.FPS * (F_LAND - f0)
        h00, h10, h01 = 2 * u ** 3 - 3 * u ** 2 + 1, u ** 3 - 2 * u ** 2 + u, -2 * u ** 3 + 3 * u ** 2
        P = h00 * P0 + h10 * m0 + h01 * P_land
        q0 = Matrix(R0.tolist()).to_quaternion()
        q1 = Matrix(R_land.tolist()).to_quaternion()
        q = q0.slerp(q1, C.ease_out_cubic(u))
        return P, np.array(q.to_matrix())
    # resting (settle wobble), then carried by the burr down the pocket
    tau = (f - F_LAND) / C.FPS
    wob = 0.16 * math.exp(-9.0 * tau) * math.sin(2 * math.pi * 4.0 * tau)
    wob += 0.05 * math.sin(f * 1.7) * C.smoothstep(C.remap(f, F_MOT0, F_MOT0 + 8))
    return pocket_pose(f, wedge_z(f), wob)


def bean_pose(f):
    if f <= F_THROAT + 1:
        return HOP[f][0], HOP[f][1]
    return bean_B(f)


C.bake_matrix(bean, lambda f: to_matrix(*bean_pose(min(f, F_SH))), 1, FRAMES)
C.hide_between(bean, lambda f: f < F_SH)
print(f'[s03] bean lands in pocket at f{F_LAND}, crush at f{F_SH}, land az '
      f'{math.degrees(math.atan2(P_land[1], P_land[0])):.1f}')

C.bake(SPIN, 'rotation_euler', lambda f: Euler((0, 0, burr_world(f))))
C.bake(PINION, 'rotation_euler', lambda f: Euler((0, 0, -burr_world(f) * GEAR_RATIO)))

# =============================================================================
# FRACTURE: Voronoi cells of the roasted bean (fracture faces = lighter interior)
# =============================================================================
N_FRAG = 16


def fracture_bean(seed=7):
    rng = np.random.default_rng(seed)
    src = C.make_bean('FracSrc', seed=7, detail='high', roast=ROAST)
    kb = src.data.shape_keys.key_blocks['Roasted']
    co = np.empty(len(kb.data) * 3, np.float32)
    kb.data.foreach_get('co', co)
    co = co.reshape(-1, 3)
    src.shape_key_clear()
    src.data.vertices.foreach_set('co', co.ravel())
    src.data.update()
    ext = co.max(0) - co.min(0)
    # seeds: clustered toward the crush side (+X end enters the ring burr first) -> small chips there
    pts = []
    while len(pts) < N_FRAG:
        q = rng.uniform(-0.5, 0.5, 3) * ext * 0.92
        if (q[0] / (ext[0] * 0.5)) ** 2 + (q[1] / (ext[1] * 0.5)) ** 2 + (q[2] / (ext[2] * 0.5)) ** 2 < 0.8:
            if q[0] > -0.1 or rng.random() < 0.55:
                pts.append(q)
    pts = np.array(pts)
    frags = []
    for i in range(N_FRAG):
        bm = bmesh.new()
        bm.from_mesh(src.data)
        for j in range(N_FRAG):
            if j == i:
                continue
            nrm = pts[j] - pts[i]
            nrm /= np.linalg.norm(nrm)
            mid = 0.5 * (pts[i] + pts[j])
            geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
            bmesh.ops.bisect_plane(bm, geom=geom, plane_co=Vector(mid), plane_no=Vector(nrm),
                                   clear_outer=True, dist=1e-5)
            bnd = [e for e in bm.edges if e.is_boundary]
            if bnd:
                res = bmesh.ops.holes_fill(bm, edges=bnd, sides=0)
                for fc in res['faces']:
                    fc.material_index = 1
                    fc.smooth = False
            if len(bm.verts) < 4:
                break
        if len(bm.faces) < 4:
            bm.free()
            continue
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if f.material_index == 1 and len(f.verts) > 4])
        me = bpy.data.meshes.new(f'Frag{i}')
        bm.to_mesh(me)
        bm.free()
        vv = np.empty(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get('co', vv)
        vv = vv.reshape(-1, 3)
        cen = vv.mean(0)
        me.vertices.foreach_set('co', (vv - cen).ravel())
        me.update()
        ob = C.link(bpy.data.objects.new(f'Frag{i}', me))
        C.assign(ob, bean.active_material, M_BEAN_IN)
        for p_, mi in zip(me.polygons, [p.material_index for p in me.polygons]):
            p_.material_index = mi
        ob['roast'] = ROAST
        vol = float(np.prod(vv.max(0) - vv.min(0)))
        frags.append(dict(obj=ob, cen=cen.astype(np.float64), size=vol ** (1 / 3)))
    bpy.data.objects.remove(src)
    return frags


FRAGS = fracture_bean()
print(f'[s03] {len(FRAGS)} fragments, sizes {[round(fr["size"], 2) for fr in FRAGS]}')
P_SH, R_SH = bean_pose(F_SH)
_rng = random.Random(303)
_sizes = sorted(fr['size'] for fr in FRAGS)
G_FR = G_SLOW / (C.FPS ** 2)    # cm / frame^2
_wedge = sorted([fr for fr in FRAGS], key=lambda fr: fr['size'])
for i, fr in enumerate(FRAGS):
    p0 = P_SH + R_SH @ fr['cen']
    fr['p0'] = p0
    fr['r0'] = math.hypot(p0[0], p0[1])
    fr['th0'] = math.atan2(p0[1], p0[0])
    fr['z0'] = p0[2]
    fr['k'] = _rng.uniform(0.55, 0.85)
    fr['vd'] = _rng.uniform(0.03, 0.06) * (1.4 - fr['size'])
    fr['w'] = _rng.uniform(0.3, 0.7)
    fr['zend'] = _rng.uniform(0.35, 1.0)
    fr['spin_ax'] = np.array([_rng.uniform(-1, 1) for _ in range(3)])
    fr['spin'] = _rng.uniform(0.06, 0.2) * _rng.choice((-1, 1))
    fr['chip'] = False
# chips: the smaller pieces still in front of the section plane spring out of the jam
_cands = [fr for fr in sorted(FRAGS, key=lambda fr: fr['size']) if fr['th0'] < math.radians(CUT1) - 0.03]
for fr in _cands[:4]:
    th = fr['th0']
    t_ = np.array([-math.sin(th), math.cos(th), 0.0])
    r_ = np.array([math.cos(th), math.sin(th), 0.0])
    d = -t_ * _rng.uniform(0.7, 1.0) + r_ * _rng.uniform(-0.1, 0.15) + EZ * _rng.uniform(0.6, 1.0)
    v = d / np.linalg.norm(d) * _rng.uniform(7.0, 11.0) / C.FPS
    fr['chip'] = True
    fr['v'] = v
    fr['tfl'] = 2.0 * v[2] / G_FR
    fr['spin'] = _rng.uniform(0.25, 0.45) * _rng.choice((-1, 1))
    land = fr['p0'] + v * fr['tfl'] + np.array([0.0, 0.0, -0.5 * G_FR * fr['tfl'] ** 2])
    fr['land'] = land


def frag_state(fr, f):
    tau = f - F_SH
    if fr['chip'] and tau < fr['tfl']:
        P = fr['p0'] + fr['v'] * tau + np.array([0, 0, -0.5 * G_FR * tau * tau])
        R = rot_axis(fr['spin_ax'], fr['spin'] * tau) @ R_SH
        return P, R, 1.0
    if fr['chip']:
        t0 = fr['tfl']
        ps = fr['land']
    else:
        t0 = 0.0
        ps = fr['p0']
    tg = tau - t0
    th_s, r_s, z_s = math.atan2(ps[1], ps[0]), math.hypot(ps[0], ps[1]), ps[2]
    dphi = burr_angle(f) - burr_angle(F_SH + t0)
    kk = 0.15 + (fr['k'] - 0.15) * C.smoothstep(tg / 10.0)
    th = th_s + kk * dphi
    z = z_s - fr['vd'] * max(0.0, tg - 1.0)
    z_g = max(z, fr['zend'] - 0.05)
    hin = float(h_inner(np.array(th - burr_world(f)), np.array(z_g)))
    r_target = float(r_core(z_g) + hin + (r_ring_tip(z_g) - r_core(z_g) - hin) * fr['w'])
    r = r_s + (r_target - r_s) * C.smoothstep(tg / 6.0)
    zs0 = fr['z0'] if not fr['chip'] else z_s
    sc = (z - fr['zend']) / max(0.2, zs0 - fr['zend'])
    sc = max(0.0, min(1.0, sc)) ** 0.6
    R = rot_axis([0, 0, 1], th - th_s) @ rot_axis(fr['spin_ax'], fr['spin'] * tau) @ R_SH
    P = np.array([r * math.cos(th), r * math.sin(th), z])
    return P, R, sc


for fr in FRAGS:
    ob = fr['obj']

    def mfn(f, fr=fr):
        if f < F_SH:
            return to_matrix(fr['p0'], R_SH)
        P, R, s_ = frag_state(fr, f)
        return to_matrix(P, R, max(s_, 1e-3))

    C.bake_matrix(ob, mfn, F_SH - 1, F_BC)
    C.hide_between(ob, lambda f, fr=fr: F_SH <= f < F_BC and frag_state(fr, f)[2] > 0.04)

# =============================================================================
# GRANULES: instanced irregular grains on per-frame point clouds (pure functions of frame)
# =============================================================================
GRAIN_COLL = bpy.data.collections.new('S03Grains')
scene.collection.children.link(GRAIN_COLL)
GRAIN_COLL.hide_render = True
GRAIN_COLL.hide_viewport = True
_grng = np.random.default_rng(11)
for gi in range(5):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0)
    sc = np.array([_grng.uniform(0.8, 1.2), _grng.uniform(0.7, 1.05), _grng.uniform(0.45, 0.75)])
    for v in bm.verts:
        v.co = Vector(np.array(v.co) * sc * _grng.uniform(0.82, 1.15))
    me = bpy.data.meshes.new(f'Grain{gi}')
    bm.to_mesh(me)
    bm.free()
    for p_ in me.polygons:
        p_.use_smooth = False
    gob = bpy.data.objects.new(f'Grain{gi}', me)
    C.assign(gob, M_GROUNDS)
    GRAIN_COLL.objects.link(gob)


def grain_nodes():
    ng = bpy.data.node_groups.new('S03GrainGN', 'GeometryNodeTree')
    ng.interface.new_socket(name='Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
    ng.interface.new_socket(name='Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    N, L = ng.nodes, ng.links.new
    gin, gout = N.new('NodeGroupInput'), N.new('NodeGroupOutput')

    def named(name, dtype):
        n = N.new('GeometryNodeInputNamedAttribute')
        n.data_type = dtype
        n.inputs['Name'].default_value = name
        return n.outputs['Attribute']

    ci = N.new('GeometryNodeCollectionInfo')
    ci.transform_space = 'ORIGINAL'
    ci.inputs['Collection'].default_value = GRAIN_COLL
    ci.inputs['Separate Children'].default_value = True
    ci.inputs['Reset Children'].default_value = True
    iop = N.new('GeometryNodeInstanceOnPoints')
    L(gin.outputs[0], iop.inputs['Points'])
    L(ci.outputs[0], iop.inputs['Instance'])
    iop.inputs['Pick Instance'].default_value = True
    L(named('var', 'INT'), iop.inputs['Instance Index'])
    e2r = N.new('FunctionNodeEulerToRotation')
    L(named('rot', 'FLOAT_VECTOR'), e2r.inputs[0])
    L(e2r.outputs[0], iop.inputs['Rotation'])
    L(named('scl', 'FLOAT_VECTOR'), iop.inputs['Scale'])
    L(iop.outputs['Instances'], gout.inputs[0])
    return ng


GRAIN_GN = grain_nodes()


def mat_to_euler_xyz(M):
    """(N,3,3) rotation matrices -> (N,3) Blender XYZ Euler."""
    cy = np.sqrt(M[:, 0, 0] ** 2 + M[:, 1, 0] ** 2)
    x = np.arctan2(M[:, 2, 1], M[:, 2, 2])
    y = np.arctan2(-M[:, 2, 0], cy)
    z = np.arctan2(M[:, 1, 0], M[:, 0, 0])
    return np.stack([x, y, z], -1)


def streak_rot_scale(vel, size, spin, stretch_max=7.0):
    """Instance rotation (local Z along velocity) and scale (stretched by the 0.5-frame shutter)."""
    n = len(vel)
    sp = np.linalg.norm(vel, axis=1)
    d = np.where(sp[:, None] > 1e-6, vel / np.maximum(sp, 1e-9)[:, None], np.array([0, 0, 1.0]))
    ref = np.where(np.abs(d[:, 2:3]) < 0.9, np.array([0, 0, 1.0]), np.array([1.0, 0, 0]))
    x = np.cross(ref, d)
    x /= np.linalg.norm(x, axis=1)[:, None]
    y = np.cross(d, x)
    cs, sn = np.cos(spin)[:, None], np.sin(spin)[:, None]
    x2 = cs * x + sn * y
    y2 = -sn * x + cs * y
    M = np.stack([x2, y2, d], -1)
    rot = mat_to_euler_xyz(M)
    stretch = np.clip(1.0 + sp / (2.0 * size), 1.0, stretch_max)
    scl = np.stack([size, size, size * stretch], -1) if n else np.zeros((0, 3))
    return rot, scl


def make_cloud(name):
    me = bpy.data.meshes.new(name)
    ob = C.link(bpy.data.objects.new(name, me))
    mod = ob.modifiers.new('Grains', 'NODES')
    mod.node_group = GRAIN_GN
    ob.cycles.use_motion_blur = False
    return ob


def set_cloud(ob, P, rot, scl, var):
    me = ob.data
    me.clear_geometry()
    n = len(P)
    if n == 0:
        me.update()
        return
    me.vertices.add(n)
    me.vertices.foreach_set('co', np.asarray(P, np.float32).ravel())
    for nm, typ, data in (('rot', 'FLOAT_VECTOR', rot), ('scl', 'FLOAT_VECTOR', scl), ('var', 'INT', var)):
        at = me.attributes.get(nm) or me.attributes.new(nm, typ, 'POINT')
        at.data.foreach_set('vector' if typ == 'FLOAT_VECTOR' else 'value',
                            np.asarray(data, np.float32 if typ != 'INT' else np.int32).ravel())
    me.update()


# ---- B: powder inside the burr gap -> discharge ring ----
N_PB = 120000
_r = np.random.default_rng(5)
nb_burst = int(N_PB * 0.12)
PB_TS = np.concatenate([F_SH + _r.exponential(5.0, nb_burst), _r.uniform(F_SH + 4, F_BC + 2, N_PB - nb_burst)])
PB_TH = np.concatenate([math.radians(CUT1) + _r.normal(0, 0.10, nb_burst), _r.uniform(0, 2 * math.pi, N_PB - nb_burst)])
PB_Z = np.concatenate([_r.normal(Z_WEDGE, 0.18, nb_burst), 0.12 + 1.45 * _r.uniform(0, 1, N_PB - nb_burst) ** 1.6]).clip(0.1, 2.2)
PB_K = _r.uniform(0.35, 0.8, N_PB)
PB_VD = _r.uniform(0.03, 0.08, N_PB)
PB_W = _r.uniform(0.05, 0.55, N_PB)
PB_SIZE = np.clip(_r.lognormal(math.log(0.0068), 0.4, N_PB), 0.0035, 0.025)
PB_VR = _r.uniform(0.01, 0.03, N_PB)
PB_K2 = _r.uniform(0.04, 0.12, N_PB)
PB_LIFE = _r.uniform(4.0, 9.0, N_PB)
PB_SPIN = _r.uniform(0, 2 * math.pi, N_PB)
PB_VAR = _r.integers(0, 5, N_PB)
PB_SPRAY = np.zeros(N_PB)
PB_SPRAY[:nb_burst] = np.where(PB_TS[:nb_burst] < F_SH + 4, _r.uniform(4.0, 12.0, nb_burst), 0.0)
_d = np.stack([np.full(N_PB, -1.0), _r.uniform(-0.2, 0.35, N_PB), _r.uniform(0.2, 1.3, N_PB)], -1)   # (t, r, z)
_d += _r.normal(0, 0.35, (N_PB, 3))
_spd = _r.uniform(0.15, 0.7, N_PB)                     # cm / frame
_thc = math.radians(CUT1) - 0.06
_T = np.array([-math.sin(_thc), math.cos(_thc), 0.0])
_RR = np.array([math.cos(_thc), math.sin(_thc), 0.0])
PB_SV = (_d[:, 0:1] * _T + _d[:, 1:2] * _RR + _d[:, 2:3] * EZ)
PB_SV = PB_SV / np.linalg.norm(PB_SV, axis=1)[:, None] * _spd[:, None]
CRUSH_W = np.array([2.2 * math.cos(_thc), 2.2 * math.sin(_thc), Z_WEDGE])
G_F = G_SLOW / C.FPS ** 2
_PHI_ARR = np.array(_PHI)


def phi_np(f):
    f = np.clip(f, 1.0, FRAMES + 1.0)
    i = np.floor(f).astype(int)
    t = f - i
    return _PHI_ARR[i - 1] * (1 - t) + _PHI_ARR[i] * t


def powderB_pos(f):
    """World positions of all B powder grains at (fractional) frame f, and alive mask."""
    tau = f - PB_TS
    alive = tau >= 0
    tau = np.maximum(tau, 0)
    phi_s = phi_np(PB_TS)
    z = PB_Z - PB_VD * tau
    t_exit = PB_Z / PB_VD
    in_gap = tau < t_exit
    zg = np.maximum(z, 0.0)
    th = PB_TH + PB_K * (phi_np(f) - phi_s)
    hin = h_inner(th - PHI0 - phi_np(f), zg)
    r = r_core(zg) + hin + (r_ring_tip(zg) - r_core(zg) - hin) * PB_W
    # exit: fall into the discharge ring, swept round by the fins
    t2 = np.maximum(tau - t_exit, 0)
    phi_e = phi_np(PB_TS + t_exit)
    th2 = PB_TH + PB_K * (phi_e - phi_s) + PB_K2 * (phi_np(f) - phi_e)
    r2 = np.minimum(r_core(0.0) + gap(0.0) + PB_VR * t2, 2.95)
    z2 = np.maximum(-0.5 * G_F * t2 * t2, Z_FLOOR - 0.0) + PB_SIZE * 0.6
    th = np.where(in_gap, th, th2)
    r = np.where(in_gap, r, r2)
    z = np.where(in_gap, z, z2)
    alive &= (tau < t_exit + PB_LIFE)
    P = np.stack([r * np.cos(th), r * np.sin(th), z], -1)
    # burst grains: a dust puff out of the jam first, then they settle into the flow
    sp = PB_SPRAY[:, None]
    w = np_ss(0.0, 1.0, tau / np.maximum(PB_SPRAY, 1e-3))[:, None]
    Ps = CRUSH_W + PB_SV * tau[:, None] + np.array([0, 0, -0.5 * G_F * 0.35]) * (tau * tau)[:, None]
    P = np.where(sp > 0, Ps * (1 - w) + P * w, P)
    return P, alive


def update_powderB(f):
    if not (F_SH <= f < F_BC):
        set_cloud(CLOUD_B, [], [], [], [])
        return
    P, al = powderB_pos(float(f))
    P0, _ = powderB_pos(f - 0.5)
    # only grains that can be seen: inside the open wedge, or in the gap slits behind the section planes
    th = np.degrees(np.arctan2(P[:, 1], P[:, 0]))
    vis = al & (th > CUT0_B - 25) & (th < CUT1_B + 25)
    # thin out the grains lying on the open burr face; keep them dense in the slits at the two
    # section planes (where the teeth meet the ring) and in the exit curtain below the gap
    edge = np.minimum(np.abs(th - CUT0_B), np.abs(th - CUT1_B))
    in_gap = P[:, 2] > 0.03
    vis &= (~in_gap) | (edge < 4.5) | (PB_KEEP < 0.06)
    P, V = P[vis], (P - P0)[vis]
    rot, scl = streak_rot_scale(V, PB_SIZE[vis], PB_SPIN[vis], 5.0)
    set_cloud(CLOUD_B, P, rot, scl, PB_VAR[vis])


CLOUD_B = make_cloud('PowderB')
PB_KEEP = np.random.default_rng(77).uniform(0, 1, N_PB)

# ---- C: chute flow -> free-fall stream -> mound in the basket ----
F_FLOW0 = F_SH + 16          # first grounds reach the chute lip region
V_C = 0.55                   # slide speed on the chute (cm / frame)
G_CF = G_C / C.FPS ** 2
PF_FLOOR = A.BASKET_FLOOR_Z
R_WALL = 2.83
H_END = 2.0
ALPHA = math.radians(36.0)


def w2l(x, y):
    return (y - PF_C.y), -(x - PF_C.x)


def l2w(xl, yl):
    return PF_C.x - yl, PF_C.y + xl


# landing point of the stream centre (ballistic from the lip) -> heap centre
_v0 = np.array(CH_DIR) * V_C
_tl = (-_v0[2] + math.sqrt(_v0[2] ** 2 + 2 * G_CF * (CH_LIP.z - (PF_C.z + PF_FLOOR + 0.9)))) / G_CF
LAND_X = CH_LIP.x + _v0[0] * _tl
HEAP_C = np.array(w2l(min(LAND_X, PF_C.x + 1.0), 0.0))
print(f'[s03] stream lands at x={LAND_X:.2f} (basket centre {PF_C.x:.2f}), heap centre local {HEAP_C}')
F_HEAP0 = F_BC - 8


def heap_H(f):
    u = np.clip((np.asarray(f, float) - F_HEAP0) / (FRAMES - F_HEAP0), 0.0, 1.2)
    return H_END * u ** (1.0 / 1.6)


def heap_R(H):
    return np.maximum(H, 1e-4) / math.tan(ALPHA) * 1.25


def heap_prof(x):
    x = np.clip(x, 0.0, 1.0)
    return (1.0 - x) ** 1.35 * (1.0 + 0.35 * x)


_nrng = np.random.default_rng(21)
_NK = _nrng.normal(0, 1, (7, 2)) * np.array([[5.0, 5.0]])
_NP = _nrng.uniform(0, 2 * math.pi, 7)
_NA = 1.0 / (1 + np.arange(7)) ** 0.7


def heap_noise(xl, yl):
    n = np.zeros_like(xl)
    for k in range(7):
        n += _NA[k] * np.sin(_NK[k, 0] * xl + _NK[k, 1] * yl + _NP[k])
    return n / _NA.sum()


def heap_z_local(xl, yl, f):
    H = heap_H(f)
    R = heap_R(H)
    rho = np.hypot(xl - HEAP_C[0], yl - HEAP_C[1])
    x = rho / R
    h = H * heap_prof(x)
    h = h + 0.07 * np.minimum(1.0, H / 0.6) * heap_noise(xl, yl) * np_ss(0.0, 0.25, h)
    return PF_FLOOR + np.maximum(h, 0.0)


def heap_z_world(xw, yw, f):
    xl, yl = w2l(xw, yw)
    return PF_C.z + heap_z_local(xl, yl, f)


# mound surface mesh (fixed topology polar grid around the heap centre)
NRM, NAM = 64, 256


def mound_verts(f):
    H = float(heap_H(f))
    R = float(heap_R(H))
    ang = np.linspace(0, 2 * math.pi, NAM, endpoint=False)
    u = np.stack([np.cos(ang), np.sin(ang)], -1)
    cu = u @ HEAP_C
    dwall = -cu + np.sqrt(cu ** 2 - HEAP_C @ HEAP_C + R_WALL ** 2)
    rmax = np.minimum(R, dwall)
    t = (np.arange(NRM + 1) / NRM)[:, None]
    rho = (t ** 0.9) * rmax[None, :]
    xl = HEAP_C[0] + rho * u[None, :, 0]
    yl = HEAP_C[1] + rho * u[None, :, 1]
    zl = heap_z_local(xl, yl, f) + 0.006
    return np.stack([xl, yl, zl], -1).reshape(-1, 3)


def build_mound():
    V = mound_verts(FRAMES)
    quads = grid_quads(NRM + 1, NAM, wrap_c=True)
    ob = mesh_np('Mound', V, quads, mats=[M_GROUNDS], smooth_angle=80)
    ob.parent = pf['root']
    return ob


MOUND = build_mound()
_gr = np.random.default_rng(31)
NMV = (NRM + 1) * NAM
MG_JIT = _gr.normal(0, 0.018, (NMV, 2))
MG_SIZE = np.clip(_gr.lognormal(math.log(0.026), 0.35, NMV), 0.012, 0.06)
MG_ROT = _gr.uniform(0, 2 * math.pi, (NMV, 3))
MG_VAR = _gr.integers(0, 5, NMV)


def update_mound(f):
    H = float(heap_H(f))
    if f < F_BC - 1 or H < 0.03:
        MOUND.hide_render = True
        set_cloud(CLOUD_M, [], [], [], [])
        return
    MOUND.hide_render = False
    V = mound_verts(f)
    MOUND.data.vertices.foreach_set('co', V.astype(np.float32).ravel())
    MOUND.data.update()
    # granules sit on the vertices (stable indices -> no flicker); world coords for the cloud
    xl = V[:, 0] + MG_JIT[:, 0]
    yl = V[:, 1] + MG_JIT[:, 1]
    zl = heap_z_local(xl, yl, f) + MG_SIZE * 0.35
    keep = np.hypot(xl, yl) < R_WALL - 0.03
    xw, yw = l2w(xl, yl)
    P = np.stack([xw, yw, PF_C.z + zl], -1)[keep]
    set_cloud(CLOUD_M, P, MG_ROT[keep], np.repeat(MG_SIZE[keep, None], 3, 1), MG_VAR[keep])


CLOUD_M = make_cloud('MoundGrains')

# stream particles
_sr = np.random.default_rng(44)
RATE = 1100.0                 # grains / frame at full flow


def flow_rate(f):
    ramp = np.clip((f - F_FLOW0) / 14.0, 0, 1)
    puls = 1.0 + 0.30 * np.sin(f * 0.83 + 0.5) * np.sin(f * 0.31) + 0.15 * np.sin(f * 2.1)
    return RATE * ramp * ramp * (3 - 2 * ramp) * puls


_fg = np.arange(F_FLOW0, FRAMES + 2, 0.25)
_cdf = np.concatenate([[0], np.cumsum(flow_rate(_fg[:-1]) * 0.25)])
N_ST = int(_cdf[-1])
ST_TS = np.interp(np.sort(_sr.uniform(0, _cdf[-1], N_ST)), _cdf, _fg) - 12.0   # spawn on the chute
ST_V = V_C * _sr.uniform(0.82, 1.18, N_ST)
ST_Y = np.clip(_sr.normal(0, 0.17, N_ST), -0.55, 0.55)
ST_SIZE = np.clip(_sr.lognormal(math.log(0.022), 0.38, N_ST), 0.01, 0.07)
ST_H = np.abs(_sr.normal(0, 0.05, N_ST)) + ST_SIZE * 0.5
ST_VJ = _sr.normal(0, 1, (N_ST, 3)) * np.array([0.03, 0.035, 0.03])
ST_SPIN = _sr.uniform(0, 2 * math.pi, N_ST)
ST_VAR = _sr.integers(0, 5, N_ST)
ST_SETTLE = _sr.uniform(1.0, 9.0, N_ST)
ST_ROLL = _sr.uniform(0.0, 0.35, N_ST)
EY = np.array([0, 1.0, 0])
_CS, _CD, _CU = np.array(CH_START), np.array(CH_DIR), np.array(CH_UP)
ST_TLIP = CH_LEN / ST_V
ST_LIP = _CS + _CD * CH_LEN + EY * ST_Y[:, None] + _CU * ST_H[:, None]
ST_V0 = _CD * ST_V[:, None] + ST_VJ


def _fall(t2):
    return ST_LIP + ST_V0 * t2[:, None] + 0.5 * np.array([0, 0, -G_CF]) * (t2 * t2)[:, None]


def stream_tau_hit():
    """Time after leaving the lip when each grain meets the (growing) mound surface (fixed point)."""
    t = np.full(N_ST, 4.0)
    for _ in range(6):
        P = _fall(t)
        zt = heap_z_world(P[:, 0], P[:, 1], ST_TS + ST_TLIP + t) + ST_SIZE * 0.4
        dz = ST_LIP[:, 2] - zt
        vz = -ST_V0[:, 2]
        t = (-vz + np.sqrt(vz * vz + 2 * G_CF * np.maximum(dz, 0))) / G_CF
    return t


ST_THIT = stream_tau_hit()
ST_HIT = _fall(ST_THIT)


def stream_pos(f):
    tau = f - ST_TS
    alive = (tau >= 0) & (tau < ST_TLIP + ST_THIT + ST_SETTLE)
    on_chute = tau < ST_TLIP
    t2 = tau - ST_TLIP
    flying = (~on_chute) & (t2 < ST_THIT)
    P = np.empty((N_ST, 3))
    sl = np.maximum(tau, 0) * ST_V
    P[:] = _CS + _CD * sl[:, None] + EY * ST_Y[:, None] + _CU * ST_H[:, None]
    Pf = _fall(np.clip(t2, 0, None))
    P[flying] = Pf[flying]
    settled = (~on_chute) & (~flying)
    if settled.any():
        t3 = np.clip(t2 - ST_THIT, 0, None)
        hx, hy = ST_HIT[:, 0], ST_HIT[:, 1]
        cx, cy = l2w(HEAP_C[0], HEAP_C[1])
        dx, dy = hx - cx, hy - cy
        dl = np.maximum(np.hypot(dx, dy), 1e-3)
        roll = ST_ROLL * np.minimum(t3, 4.0) / 4.0
        x = hx + dx / dl * roll
        y = hy + dy / dl * roll
        z = heap_z_world(x, y, f) + ST_SIZE * 0.4
        P[settled] = np.stack([x, y, z], -1)[settled]
    return P, alive


def update_stream(f):
    if f < F_BC - 1:
        set_cloud(CLOUD_S, [], [], [], [])
        return
    P, al = stream_pos(float(f))
    P0, _ = stream_pos(f - 0.5)
    V = P - P0
    P, V = P[al], V[al]
    rot, scl = streak_rot_scale(V, ST_SIZE[al], ST_SPIN[al], 3.5)
    set_cloud(CLOUD_S, P, rot, scl, ST_VAR[al])


CLOUD_S = make_cloud('Stream')


@bpy.app.handlers.persistent
def _s03_frame_handler(sc, depsgraph=None):
    f = sc.frame_current
    update_powderB(f)
    update_stream(f)
    update_mound(f)


for h in list(bpy.app.handlers.frame_change_pre):
    if getattr(h, '__name__', '') == '_s03_frame_handler':
        bpy.app.handlers.frame_change_pre.remove(h)
bpy.app.handlers.frame_change_pre.append(_s03_frame_handler)
print(f'[s03] stream grains {N_ST}, powder grains {N_PB}')

# =============================================================================
# COLLAR CLICKS (servo-turned, ball detent: 2 notches of 9 deg toward finer)
# =============================================================================


def collar_deg(f):
    a = 0.0
    for fc in F_CLICK:
        u = C.remap(f, fc - 4, fc)
        a -= 9.0 * C.ease_in_cubic(u) if f <= fc else 9.0
        if f > fc:
            tau = (f - fc) / C.FPS
            a += 0.9 * math.exp(-22.0 * tau) * math.sin(2 * math.pi * 9.0 * tau)
    return a


C.bake(COLLAR, 'rotation_euler', lambda f: Euler((0, 0, math.radians(collar_deg(f)))))

# =============================================================================
# CAMERAS
# =============================================================================


def look(cam_loc, tgt):
    return cam_loc, tgt


camA, tgtA, focA = C.camera_rig(loc=(0, -40, 30), target=(0, 0, 10), lens=85, fstop=16)
camA.name = 'CamA_Hopper'


IMP_PT = Vector(HOP[F_IMP][0])


def camA_pose(f):
    """Crane: tight on the falling bean and its impact, then pull back and tilt down to the
    throat + collar while the bean spirals in."""
    u = C.ease_in_out_sine(C.remap(f, 7, 21))
    u2 = C.remap(f, 21, F_AB + 6)
    # tilt down with the falling bean (smoothed), then onto the throat + collar
    zb = HOP[max(1, min(f, F_IMP))][0][2]
    t0 = IMP_PT + Vector((0.0, -0.6, 0.0))
    t0.z = C.lerp(IMP_PT.z, zb, 0.75) - 0.6
    t1 = Vector((0.0, 0.3, 4.75))
    tgt = t0.lerp(t1, u) + Vector((0, 0, -0.4 * u2))
    # follow the spiral a little (smoothed bean position)
    bs = sum((Vector(HOP[min(max(ff, 1), F_THROAT)][0]) for ff in range(f - 3, f + 4)), Vector()) / 7.0
    tgt = tgt.lerp(bs, 0.35 * C.smoothstep(C.remap(f, 12, 22)) * (1 - C.smoothstep(C.remap(f, 52, 60))))
    az = math.radians(C.lerp(-104.0, -97.0, u))
    el = math.radians(C.lerp(27.0, 41.0, u))
    dist = C.lerp(28.0, 38.0, u) * (1.0 - 0.06 * u2)
    cam = tgt + Vector((math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el))) * dist
    return cam, tgt


def bean_center(f):
    return Vector(bean_pose(min(f, F_SH))[0])


C.bake_loc(camA, lambda f: camA_pose(f)[0], 1, F_AB)
C.bake_loc(tgtA, lambda f: camA_pose(f)[1], 1, F_AB)
C.bake_loc(focA, lambda f: bean_center(f) if f <= F_THROAT else bean_center(F_THROAT), 1, F_AB)

camB, tgtB, focB = C.camera_rig(loc=(0, -40, 5), target=(0, 0, 0), lens=50, fstop=11)
camB.name = 'CamB_Burrs'
CRUSH = Vector((2.35 * math.cos(math.radians(CUT1)), 2.35 * math.sin(math.radians(CUT1)), Z_WEDGE))


def camB_pose(f):
    u = C.ease_in_out_sine(C.remap(f, F_AB, F_SH + 2))
    u2 = C.remap(f, F_SH + 2, F_BC)
    tgt0 = Vector((0.4, -0.3, 0.9))
    tgt1 = Vector((0.35, -0.25, 1.0))
    tgt = tgt0.lerp(tgt1, u) + Vector((0, 0, -0.35 * C.ease_in_out_sine(u2)))
    az = math.radians(C.lerp(-98.0, -104.0, u) + 7.0 * C.ease_in_out_sine(u2))
    el = math.radians(C.lerp(15.0, 17.0, u))
    dist = math.exp(C.lerp(math.log(21.0), math.log(17.5), u)) * (1.0 + 0.04 * u2)
    cam = tgt + Vector((math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el))) * dist
    return cam, tgt


C.bake_loc(camB, lambda f: camB_pose(f)[0], F_AB, F_BC)
C.bake_loc(tgtB, lambda f: camB_pose(f)[1], F_AB, F_BC)
FRONT_B = Vector((2.1 * math.cos(math.radians(-80)), 2.1 * math.sin(math.radians(-80)), 0.8))
C.bake_loc(focB, lambda f: camB_pose(f)[1].lerp(CRUSH, C.smoothstep(C.remap(f, F_AB + 8, F_SH))).lerp(
    (CRUSH + FRONT_B) / 2, C.smoothstep(C.remap(f, F_SH + 6, F_SH + 24))), F_AB, F_BC)
C.bake(camB.data, 'lens', lambda f: C.lerp(62.0, 80.0, C.ease_in_out_sine(C.remap(f, F_AB, F_SH + 2))), F_AB, F_BC)
C.bake(camB.data.dof, 'aperture_fstop', lambda f: C.lerp(16.0, 45.0, C.ease_in_out_sine(C.remap(f, F_AB, F_SH))) / 100.0,
       F_AB, F_BC)

camC, tgtC, focC = C.camera_rig(loc=(0, -40, 0), target=(0, 0, 0), lens=72, fstop=14)
camC.name = 'CamC_Stream'
STREAM_MID = Vector((CH_LIP.x + 1.2, 0.0, CH_LIP.z - 2.6))


def camC_pose(f):
    u = C.ease_in_out_sine(C.remap(f, F_BC, FRAMES + 10))
    tgt = STREAM_MID + Vector((0.5, 0.0, C.lerp(0.75, 0.35, u)))
    az, el = math.radians(C.lerp(-74.0, -80.0, u)), math.radians(C.lerp(21.0, 25.0, u))
    dist = C.lerp(39.0, 30.0, u)
    cam = tgt + Vector((math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el))) * dist
    return cam, tgt


C.bake_loc(camC, lambda f: camC_pose(f)[0], F_BC, FRAMES)
C.bake_loc(tgtC, lambda f: camC_pose(f)[1], F_BC, FRAMES)
C.bake_loc(focC, lambda f: STREAM_MID + Vector((0.4, 0, -0.8)), F_BC, FRAMES)

for nm, fr_, cam in (('A_hopper', 1, camA), ('B_burrs', F_AB, camB), ('C_stream', F_BC, camC)):
    m = scene.timeline_markers.new(nm, frame=fr_)
    m.camera = cam
scene.camera = camA

# =============================================================================
# LIGHTS (per setup; energies keyed on/off at the cuts)
# =============================================================================


def on_A(f):
    return 1.0 if f < F_AB else 0.0


def on_B(f):
    return 1.0 if F_AB <= f < F_BC else 0.0


def on_C(f):
    return 1.0 if f >= F_BC else 0.0


def bake_energy(obj, fn):
    base = obj.data.energy
    C.bake(obj.data, 'energy', lambda f: base * fn(f))
    C.bake(obj, 'hide_render', lambda f: fn(f) <= 0.0)


HOP_C = Vector((0, 0, 7.5))
# funnel: soft source front-left high -> bright far wall fading to a dark near wall
keyA = C.area_light('KeyA', HOP_C + C.orbit((0, 0, 0), 40, -150, 48), HOP_C, (30, 20), 0.9, 5600)
rimAL = C.area_light('RimAL', HOP_C + C.orbit((0, 0, 0), 35, 145, 18), HOP_C, (1.0, 30), 2.2, 7000, spread_deg=35)
rimAR = C.area_light('RimAR', HOP_C + C.orbit((0, 0, 0), 35, 25, 20), HOP_C, (1.0, 30), 2.2, 7000, spread_deg=35)
colA = C.area_light('CollarA', Vector((0, 0, 4.3)) + C.orbit((0, 0, 0), 30, -60, 8), Vector((0, 0, 4.3)), (6, 3),
                    0.7, 6000)
for L_ in (keyA, rimAL, rimAR, colA):
    bake_energy(L_, on_A)
# hero bean: its own small key + back rim (light-linked to the bean only)
BEAN_ONLY = bpy.data.collections.new('S03BeanOnly')
BEAN_ONLY.objects.link(bean)
beanKeyA = C.area_light('BeanKeyA', HOP_C + C.orbit((0, 0, 0), 30, -120, 55), HOP_C, (4, 4), 1.0, 5600)
beanRimA = C.area_light('BeanRimA', HOP_C + C.orbit((0, 0, 0), 30, 80, 35), HOP_C, (3, 6), 3.0, 7000)
for L_ in (beanKeyA, beanRimA):
    L_.light_linking.receiver_collection = BEAN_ONLY
    bake_energy(L_, on_A)
# the strips only draw edges (rim chamfer, collar, bean), not the big blasted bowl
NOT_BOWL = bpy.data.collections.new('S03NotBowl')
NOT_BOWL.objects.link(hopper)
NOT_BOWL.collection_objects[0].light_linking.link_state = 'EXCLUDE'
for L_ in (rimAL, rimAR, colA):
    L_.light_linking.receiver_collection = NOT_BOWL
NOT_BASE = bpy.data.collections.new('S03NotBase')
NOT_BASE.objects.link(column)
NOT_BASE.collection_objects[0].light_linking.link_state = 'EXCLUDE'
keyA.light_linking.receiver_collection = NOT_BASE

BUR_C = Vector((0, 0, 0.8))
# key from front-left high (lights the right-hand section + burr flutes), a softer front-right
# source for the left-hand section, a low front light into the gear chamber, edge strips behind
keyB = C.area_light('KeyB', BUR_C + C.orbit((0, 0, 0), 28, -150, 38), BUR_C, (6, 6), 1.1, 5600)
secB = C.area_light('SecB', BUR_C + C.orbit((0, 0, 0), 28, -30, 22), BUR_C, (6, 6), 0.55, 5600)
gearB = C.area_light('GearB', Vector((0, 0, -4.3)) + C.orbit((0, 0, 0), 22, -95, 10), Vector((0, 0, -4.3)), (5, 2),
                     0.9, 6000)
rimBL = C.area_light('RimBL', BUR_C + C.orbit((0, 0, 0), 30, 150, 12), BUR_C, (0.8, 24), 2.5, 7000, spread_deg=40)
rimBR = C.area_light('RimBR', BUR_C + C.orbit((0, 0, 0), 30, 20, 14), BUR_C, (0.8, 24), 2.2, 7000, spread_deg=40)
topB = C.area_light('TopB', BUR_C + Vector((0, -6, 34)), BUR_C, (10, 10), 0.25, 6000)
for L_ in (keyB, secB, gearB, rimBL, rimBR, topB):
    bake_energy(L_, on_B)
# edge strips only on the rotating steel (burr flutes, gear) -- the graphite housing stays dark
EDGE_B = bpy.data.collections.new('S03EdgeB')
for o in [inner_burr, crown, nut, carrier, gear, hub, shaft, pinion, ring_burr]:
    EDGE_B.objects.link(o)
rimBL.light_linking.receiver_collection = EDGE_B
rimBR.light_linking.receiver_collection = EDGE_B
# the big key stays off the stationary housing (its orange section faces were the brightest thing in
# frame); secB / topB still fill them
NOT_HOUSING = bpy.data.collections.new('S03NotHousing')
for o in (housing, lid, floor, bottom):
    NOT_HOUSING.objects.link(o)
for co in NOT_HOUSING.collection_objects:
    co.light_linking.link_state = 'EXCLUDE'
keyB.light_linking.receiver_collection = NOT_HOUSING
# the bean and its fragments: small dedicated key + rim (light-linked)
BEAN_B = bpy.data.collections.new('S03BeanFrags')
BEAN_B.objects.link(bean)
for fr in FRAGS:
    BEAN_B.objects.link(fr['obj'])
beanKeyB = C.area_light('BeanKeyB', CRUSH + C.orbit((0, 0, 0), 14, -95, 32), CRUSH, (3.0, 3.0), 4.5, 5600)
beanRimB = C.area_light('BeanRimB', CRUSH + C.orbit((0, 0, 0), 14, -60, 65), CRUSH, (2, 5), 3.5, 7000)
for L_ in (beanKeyB, beanRimB):
    L_.light_linking.receiver_collection = BEAN_B
    bake_energy(L_, on_B)


def bean_light_target(f):
    """Follow the bean from its landing spot to the crush point."""
    return Vector(P_land).lerp(CRUSH, C.smoothstep(C.remap(f, F_LAND + 4, F_SH)))


for L_, az_, el_ in ((beanKeyB, -95, 32), (beanRimB, -60, 65)):
    C.bake_loc(L_, lambda f, az_=az_, el_=el_: bean_light_target(f) + C.orbit((0, 0, 0), 14, az_, el_), F_AB, F_BC)
    C.bake(L_, 'rotation_euler', lambda f, az_=az_, el_=el_: (-C.orbit((0, 0, 0), 14, az_, el_)).to_track_quat(
        '-Z', 'Y').to_euler(), F_AB, F_BC)

ST_C = Vector((PF_C.x, 0, PF_C.z + 1.0))
keyC = C.area_light('KeyC', ST_C + C.orbit((0, 0, 0), 30, -140, 45), ST_C, (14, 10), 1.2, 5600)
backC = C.area_light('BackC', ST_C + C.orbit((0, 0, 0), 30, 70, 20), ST_C + Vector((-1, 0, 2)), (8, 12), 3.0, 6500)
rimCR = C.area_light('RimCR', ST_C + C.orbit((0, 0, 0), 30, 15, 12), ST_C, (0.8, 24), 2.5, 7000, spread_deg=40)
topC = C.area_light('TopC', ST_C + Vector((0, -4, 32)), ST_C, (14, 14), 0.35, 6000)
for L_ in (keyC, backC, rimCR, topC):
    bake_energy(L_, on_C)
# the graphite column / fork block stay dark: key + top only touch the portafilter, chute, grounds
NOT_COL = bpy.data.collections.new('S03NotColumn')
for o in (column, fork_block, housing, flange):
    NOT_COL.objects.link(o)
for o in NOT_COL.collection_objects:
    o.light_linking.link_state = 'EXCLUDE'
for o in [ob for ob in bpy.data.objects if ob.name.startswith('ForkProng') or ob.name.startswith('ForkTip')]:
    NOT_COL.objects.link(o)
for co in NOT_COL.collection_objects:
    co.light_linking.link_state = 'EXCLUDE'
for L_ in (keyC, topC, rimCR, backC):
    L_.light_linking.receiver_collection = NOT_COL
# thin strip above-behind the chute: a crisp line of light along the polished lip and walls
lipC = C.area_light('LipC', CH_LIP + Vector((-1.0, 9.0, 7.0)), CH_LIP, (0.6, 10), 3.0, 7000)
lipC.rotation_euler = (Vector(CH_LIP) - lipC.location).to_track_quat('-Z', 'X').to_euler()
LIP_ONLY = bpy.data.collections.new('S03ChuteOnly')
LIP_ONLY.objects.link(chute)
lipC.light_linking.receiver_collection = LIP_ONLY
bake_energy(lipC, on_C)

# Motion blur is OFF: the burr turns only 4 deg / frame (no strobing) and the per-frame handlers
# ignore subframes, so enabling blur would smear the grain clouds wrongly.  Flags kept for reference.
scene.render.use_motion_blur = False
scene.render.motion_blur_shutter = 0.5
_blur = set([SPIN, PINION, bean] + [fr['obj'] for fr in FRAGS])
_blur |= set(o for o in bpy.data.objects if o.parent in (SPIN, PINION))
for o in bpy.data.objects:
    if o.type in ('MESH', 'CURVE', 'FONT', 'EMPTY'):
        o.cycles.use_motion_blur = o in _blur
        o.cycles.use_deform_motion = False
for cam in (camA, camB, camC):
    cam.cycles.use_motion_blur = False


# =============================================================================
# SETUP B ONLY: crisper burr, darker machined section faces, wider wedge (B-only copies;
# A and C keep the originals so their frames are unchanged)
# =============================================================================


def in_B(f):
    return F_AB <= f < F_BC


def mat_section_b(name='S03SectionB'):
    """Burnt-orange section paint (~2 stops below C.mat_section) with fine lathe-facing marks
    (concentric rings about the part axis) and a thin clearcoat that catches grazing light."""
    m, new = C._new_material(name)
    if not new:
        return m
    nb = C.NB(m.node_tree)
    tc = nb.n('ShaderNodeTexCoord')
    w1 = nb.n('ShaderNodeTexWave', wave_type='RINGS', rings_direction='SPHERICAL', wave_profile='SIN',
              Scale=16.0, Distortion=0.15, Detail=1.0)
    nb.link(tc, 'Object', w1, 'Vector')
    w2 = nb.n('ShaderNodeTexNoise', Scale=60.0, Detail=2.0)
    nb.link(tc, 'Object', w2, 'Vector')
    h = nb.math('ADD', nb.math('MULTIPLY', nb.out(w1, 'Factor'), 0.8), nb.math('MULTIPLY', nb.out(w2, 'Factor'), 0.2))
    col = nb.mix_rgb(nb.out(w1, 'Factor'), (0.15, 0.048, 0.009), (0.24, 0.082, 0.017))
    bsdf = nb.n('ShaderNodeBsdfPrincipled', Roughness=0.42)
    nb.t.links.new(col, C.sock(bsdf, 'Base Color'))
    C.sock(bsdf, 'Coat Weight').default_value = 0.35
    C.sock(bsdf, 'Coat Roughness').default_value = 0.12
    nb.t.links.new(C._bump(nb, h, 0.45, 0.004), C.sock(bsdf, 'Normal'))
    C._finish(nb, bsdf)
    return m


def mat_burr_ground(name='S03BurrGroundB'):
    """Hardened, finely ground tool steel: low roughness, anisotropic along the flute helix
    (per-vertex tangent attribute 'helix_t'), faint grinding lines."""
    m, new = C._new_material(name)
    if not new:
        return m
    nb = C.NB(m.node_tree)
    at = nb.n('ShaderNodeAttribute', attribute_type='GEOMETRY', attribute_name='helix_t')
    vt = nb.n('ShaderNodeVectorTransform', vector_type='VECTOR', convert_from='OBJECT', convert_to='WORLD')
    nb.link(at, 'Vector', vt, 'Vector')
    tc = nb.n('ShaderNodeTexCoord')
    mp = nb.n('ShaderNodeMapping', Scale=(900.0, 900.0, 40.0))
    nb.link(tc, 'Object', mp, 'Vector')
    nz = nb.n('ShaderNodeTexNoise', Scale=1.0, Detail=1.0)
    nb.link(mp, 'Vector', nz, 'Vector')
    bsdf = nb.n('ShaderNodeBsdfPrincipled', Metallic=1.0)
    C.sock(bsdf, 'Base Color').default_value = (0.66, 0.665, 0.68, 1.0)
    C.sock(bsdf, 'Roughness').default_value = 0.2
    C.sock(bsdf, 'Anisotropic').default_value = 0.35
    nb.link(vt, 'Vector', bsdf, 'Tangent')
    nb.t.links.new(C._bump(nb, nb.out(nz, 'Factor'), 0.005, 0.002), C.sock(bsdf, 'Normal'))
    C._finish(nb, bsdf)
    return m


M_SEC_B = mat_section_b()
M_BURR_B = mat_burr_ground()


def build_inner_burr_b():
    nth, nz = 2160, 520
    th_ = np.linspace(0, 2 * math.pi, nth, endpoint=False)
    zz_ = np.linspace(ZB0, ZB1, nz)
    TH_, ZZ_ = np.meshgrid(th_, zz_)
    R_ = r_core(ZZ_) + h_inner(TH_, ZZ_)
    V_ = np.stack([R_ * np.cos(TH_), R_ * np.sin(TH_), ZZ_], -1).reshape(-1, 3)
    ob = mesh_np('InnerBurrB', V_, grid_quads(nz, nth, wrap_c=True), mats=[M_BURR_B], smooth_angle=30)
    # helix tangent (flute direction) per vertex, object space
    dth = 2 * math.pi * K_FL / N_FL
    dr = -0.41
    T = np.stack([dr * np.cos(TH_) - R_ * np.sin(TH_) * dth, dr * np.sin(TH_) + R_ * np.cos(TH_) * dth,
                  np.ones_like(TH_)], -1).reshape(-1, 3)
    T /= np.linalg.norm(T, axis=1)[:, None]
    a = ob.data.attributes.new('helix_t', 'FLOAT_VECTOR', 'POINT')
    a.data.foreach_set('vector', T.astype(np.float32).ravel())
    ob.parent = SPIN
    return ob


inner_burr_b = build_inner_burr_b()
ring_burr_b = build_ring_burr(CUT0_B, CUT1_B, 'RingBurrB', [M_BURR_B, M_SEC_B])
_rbt = np.zeros((len(ring_burr_b.data.vertices), 3), np.float32)
_rbt[:, 2] = 1.0
ring_burr_b.data.attributes.new('helix_t', 'FLOAT_VECTOR', 'POINT').data.foreach_set('vector', _rbt.ravel())
M_SEC_B2 = mat_section_b('S03SectionBDark')
_ramp = [n for n in M_SEC_B2.node_tree.nodes if n.type == 'MIX']
for n in _ramp:
    C.sock(n, 'A').default_value = (0.075, 0.024, 0.005, 1.0)
    C.sock(n, 'B').default_value = (0.12, 0.041, 0.009, 1.0)
housing_b = cut_lathe('HousingB', PROF_HOUSING, M_HOUSING, c0=CUT0_B, c1=CUT1_B, cap=M_SEC_B2)
_bo = housing_b.modifiers.new('Outlet', 'BOOLEAN')
_bo.operation = 'DIFFERENCE'
_bo.object = out_cut
_bo.solver = 'EXACT'
lid_b = cut_lathe('LidB', PROF_LID, M_HOUSING, c0=CUT0_B, c1=CUT1_B, cap=M_SEC_B2)
floor_b = cut_lathe('FloorPlateB', PROF_FLOOR, M_PLATE, c0=CUT0_B, c1=CUT1_B, cap=M_SEC_B2)
bottom_b = cut_lathe('BottomPlateB', PROF_BOTTOM, M_HOUSING, c0=CUT0_B, c1=CUT1_B, cap=M_SEC_B2)
B_COPIES = [inner_burr_b, ring_burr_b, housing_b, lid_b, floor_b, bottom_b]
B_ORIGINALS = [inner_burr, ring_burr, housing, lid, floor, bottom, idx]
# fasteners that would float inside the wider B wedge
for o in bpy.data.objects:
    if o.name.startswith(('LidScrew', 'FloorScrew')):
        a_ = math.degrees(math.atan2(o.location.y, o.location.x))
        if CUT0_B - 3 < a_ < CUT1_B + 3:
            B_ORIGINALS.append(o)
for o in B_COPIES:
    C.hide_between(o, in_B)
for o in B_ORIGINALS:
    C.hide_between(o, lambda f: not in_B(f))
for o in B_COPIES:
    o.cycles.use_motion_blur = False
for coll, objs in ((EDGE_B, [inner_burr_b, ring_burr_b]), (NOT_HOUSING, [housing_b, lid_b, floor_b, bottom_b])):
    for o in objs:
        coll.objects.link(o)
for co in NOT_HOUSING.collection_objects:
    co.light_linking.link_state = 'EXCLUDE'
# long thin strips: a bright specular line runs along every flute crest as the burr turns
CREST_ONLY = bpy.data.collections.new('S03CrestB')
CREST_ONLY.objects.link(inner_burr_b)
CREST_ONLY.objects.link(ring_burr_b)
crestL = C.area_light('CrestBL', BUR_C + C.orbit((0, 0, 0), 24, -145, 22), BUR_C, (0.35, 22), 2.0, 6500)
crestR = C.area_light('CrestBR', BUR_C + C.orbit((0, 0, 0), 24, -55, 26), BUR_C, (0.35, 22), 1.4, 6500)
# grains: grazing light across the open wedge so they separate from the steel
GRAIN_B = bpy.data.collections.new('S03GrainB')
GRAIN_B.objects.link(CLOUD_B)
grainL = C.area_light('GrainRimBL', Vector((0, 0, 0.2)) + C.orbit((0, 0, 0), 16, -150, -4), Vector((0, 0, 0.2)),
                      (1.0, 6), 2.5, 6500)
grainR = C.area_light('GrainRimBR', Vector((0, 0, 0.2)) + C.orbit((0, 0, 0), 16, -48, 6), Vector((0, 0, 0.2)),
                      (1.0, 6), 2.5, 6500)
for L_, rc_ in ((crestL, CREST_ONLY), (crestR, CREST_ONLY), (grainL, GRAIN_B), (grainR, GRAIN_B)):
    L_.light_linking.receiver_collection = rc_
    bake_energy(L_, on_B)

WORLD_STR = {'A': 0.38, 'B': 0.10, 'C': 0.25}
C.bake(_env.inputs['Strength'], 'default_value',
       lambda f: WORLD_STR['A'] if f < F_AB else WORLD_STR['B'] if f < F_BC else WORLD_STR['C'])
for fc in C.fcurves_of(WORLD):
    for kp in fc.keyframe_points:
        kp.interpolation = 'CONSTANT'

# =============================================================================
# EVENTS
# =============================================================================
EVENTS = [{"t": F_IMP, "kind": "tick", "desc": "hero bean hits the funnel wall", "intensity": 0.7}]
for (fe, vn) in HOP_EVENTS[1:3]:
    EVENTS.append({"t": int(fe), "kind": "tick", "desc": "bean bounces on the funnel wall",
                   "intensity": round(min(0.5, vn / 60.0), 2)})
EVENTS += [
    {"t": F_CLICK[0], "kind": "click", "desc": "grind collar detent, notch 1", "intensity": 0.6},
    {"t": F_CLICK[1], "kind": "click", "desc": "grind collar detent, notch 2", "intensity": 0.6},
    {"t": F_THROAT, "kind": "whoosh", "end": F_LAND, "desc": "bean drops through the throat", "intensity": 0.25},
    {"t": F_LAND, "kind": "tick", "desc": "bean lands on the burr crown", "intensity": 0.4},
    {"t": F_MOT0, "kind": "motor", "end": FRAMES, "desc": "motor spin-up (ramp to full speed at f%d) and run" % F_MOT1,
     "intensity": 0.7},
    {"t": F_SH, "kind": "impact", "desc": "bean crushed between the burrs", "intensity": 0.9},
    {"t": F_SH, "kind": "grind", "end": FRAMES, "desc": "burrs grinding", "intensity": 0.8},
    {"t": F_FLOW0, "kind": "pour_dry", "end": FRAMES, "desc": "grounds stream from the chute into the basket",
     "intensity": 0.6},
]
EVENTS.sort(key=lambda e: e['t'])

if os.environ.get("S03_DBG"):
    exec(open(os.environ["S03_DBG"]).read())
C.finalize(SHOT, args, events=EVENTS)
