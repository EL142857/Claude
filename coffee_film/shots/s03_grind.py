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
C.setup_world(strength=0.5)
scene.cycles.max_bounces = 8
scene.cycles.glossy_bounces = 3
scene.cycles.transmission_bounces = 2
scene.cycles.transparent_max_bounces = 8

# =============================================================================
# TIMING
# =============================================================================
F_AB, F_BC = 61, 141          # camera cuts
F_CLICK = (22, 32)            # collar detent clicks
F_MOT0, F_MOT1 = 63, 104      # motor spin-up (servo ramp)
W_MAX = math.radians(13.0)    # burr rad / frame at full speed (0.87 rev/s, slow-motion look)
GEAR_RATIO = 40.0 / 12.0
G_SLOW = 981.0 * 0.55 ** 2    # slight slow motion in setup A / B (cm/s^2)
CUT0, CUT1 = -130.0, -40.0    # cut-away wedge (deg), centred on the B camera side


def ss(e0, e1, x):
    t = min(1.0, max(0.0, (x - e0) / (e1 - e0)))
    return t * t * (3 - 2 * t)


def np_ss(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def burr_omega(f):
    """rad / frame (servo-like S ramp)."""
    return W_MAX * C.smootherstep(C.remap(f, F_MOT0, F_MOT1))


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
M_HOUSING = C.mat_metal('S03Housing', (0.80, 0.81, 0.82), 0.36, 'blasted', scale=0.9)
M_HOPPER = C.mat_metal('S03Hopper', (0.86, 0.87, 0.88), 0.40, 'blasted', scale=1.2)
M_POLISH = C.mat_metal('S03Polished', (0.90, 0.90, 0.91), 0.06, 'turned', scale=3.0)
M_CHUTE = C.mat_metal('S03Chute', (0.88, 0.88, 0.89), 0.08, 'brushed', aniso=0.5, scale=1.5)
M_ANOD = C.mat_anodized('S03Anod', color=(0.035, 0.037, 0.042), rough=0.32)
M_KNURL = C.mat_knurled('S03Knurl', color=(0.06, 0.062, 0.068), rough=0.3, around=180, pitch=3.0, strength=0.5)
M_ENGRAVE = C.mat_metal('S03EngraveBright', (0.85, 0.86, 0.87), 0.30, 'plain')
M_INDEX = C.mat_section('S03IndexOrange')
M_SCREW = C.mat_metal('S03ScrewBlack', (0.06, 0.062, 0.066), 0.28, 'turned', scale=4.0)
M_SHAFT = C.mat_turned_steel('S03Shaft', scale=4.0, rough=0.12)
M_GEAR = C.mat_metal('S03Gear', (0.74, 0.74, 0.76), 0.2, 'turned', scale=2.0)
M_PINION = C.mat_brass('S03Pinion', rough=0.22)
M_POWDER = C.mat_powdercoat('S03Powder', color=(0.014, 0.014, 0.016), rough=0.5)
M_RUBBER = C.mat_rubber('S03Rubber')
M_GROUNDS = C.mat_grounds('S03Grounds')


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
    col = nb.ramp(nb.out(nz, 'Factor'), [(0.3, (0.16, 0.075, 0.03)), (0.7, (0.30, 0.15, 0.065))])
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


def cut_lathe(name, prof, mat, segments=256, sharp=35.0):
    """Stationary turned part with the cut-away wedge removed (orange section caps)."""
    return C.lathe(name, prof, segments, mat, M_SEC, closed=True, angle=360.0 - (CUT1 - CUT0),
                   start_angle=CUT1, sharp_angle=sharp)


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
    h = np.clip((u - 0.45) / 0.33, 0.0, 1.0)
    h = h * h * (3 - 2 * h)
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
inner_burr = mesh_np('InnerBurr', V, grid_quads(NZ_IN, NTH_IN, wrap_c=True), mats=[M_BURR], smooth_angle=50)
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
    fin = C.box(f'SweeperFin{k}', (0.62, 0.12, 0.9), M_BURR_FACE, bevel=0.02,
                loc=(2.78 * math.cos(a), 2.78 * math.sin(a), -0.78), rot=(0, 0, math.degrees(a)))
    fin.parent = SPIN
shaft = C.lathe('Shaft', C.round_corners([(0.0, -6.15), (0.40, -6.15), (0.40, ZB1 + 0.2), (0.25, ZB1 + 0.62),
                                          (0.0, ZB1 + 0.62)], 0.03, 2), 64, M_SHAFT)
shaft.parent = SPIN

# ---- ring burr (static, cut-away) ----
def build_ring_burr():
    nth, nz = 1040, 96
    a0, a1 = math.radians(CUT1), math.radians(CUT0 + 360.0)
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
    ob_ = mesh_np('RingBurr', V, Q, polys, mats=[M_BURR, M_SEC], poly_mat=pm, smooth_angle=50)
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
housing = cut_lathe('Housing', rc([(4.0, Z_BOT + 0.31), (H_OUT, Z_BOT + 0.31), (H_OUT, ZO1 - 0.01),
                                   (3.36, ZO1 - 0.01), (3.36, ZO0), (3.13, ZO0), (3.13, ZO0 - 0.24),
                                   (3.36, ZO0 - 0.24), (3.36, Z_FLOOR), (4.0, Z_FLOOR)],
                                  [0.0, 0.03, 0.05, 0.01, 0.01, 0.01, 0.01, 0.01, 0.0, 0.0]),
                    M_HOUSING)
# lid with conical feed throat (sits on the ring burr)
Z_LID0, Z_LID1 = ZO1 + 0.01, 3.62
lid = cut_lathe('Lid', rc([(2.95, Z_LID0), (H_OUT, Z_LID0), (H_OUT, Z_LID1), (1.30, Z_LID1), (1.30, 3.55),
                           (2.30, 3.0), (2.95, 2.62)], [0.01, 0.01, 0.05, 0.02, 0.05, 0.08, 0.05]), M_HOUSING)
# discharge floor plate with bearing boss
floor = cut_lathe('FloorPlate', rc([(0.42, Z_FLOOR - 0.40), (4.0, Z_FLOOR - 0.40), (4.0, Z_FLOOR),
                                    (1.25, Z_FLOOR), (1.05, Z_FLOOR + 0.55), (0.42, Z_FLOOR + 0.55)],
                                   [0.0, 0.0, 0.0, 0.05, 0.04, 0.01]), M_HOUSING)
bottom = cut_lathe('BottomPlate', rc([(0.42, Z_BOT), (H_OUT, Z_BOT), (H_OUT, Z_BOT + 0.30), (4.0, Z_BOT + 0.30),
                                      (4.0, Z_BOT + 0.62), (1.1, Z_BOT + 0.62), (0.9, Z_BOT + 1.0),
                                      (0.42, Z_BOT + 1.0)], [0, 0.03, 0.0, 0.0, 0.0, 0.04, 0.03, 0.0]),
                    M_HOUSING)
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
col_body = C.lathe('Collar', rc([(1.50, Z_COL0), (R_COL, Z_COL0), (R_COL, 4.22), (R_COL - 0.07, 4.27),
                                 (R_COL - 0.07, 4.31), (1.50, 4.31)], [0.01, 0.04, 0.02, 0.01, 0.0, 0.0]),
                   256, M_ANOD)
col_body.parent = COLLAR
col_grip = C.lathe('CollarGrip', rc([(1.50, 4.33), (R_COL - 0.07, 4.33), (R_COL + 0.08, 4.40),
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
    add_tick(bm, ang, Z_COL0 + 0.06, Z_COL0 + (0.30 if major else 0.18), 0.035 if major else 0.024, R_COL + 0.004)
me = bpy.data.meshes.new('CollarTicks')
bm.to_mesh(me)
bm.free()
ticks = C.link(bpy.data.objects.new('CollarTicks', me))
C.assign(ticks, M_ENGRAVE)
ticks.parent = COLLAR
for k in range(8):
    ang = -90.0 + 45.0 * k
    a = math.radians(ang)
    t = C.text(f'CollarNum{k}', str(5 * k), size=0.21, mat=M_ENGRAVE, font=C.FONT_SANS, extrude=0.0,
               loc=((R_COL + 0.005) * math.cos(a), (R_COL + 0.005) * math.sin(a), Z_COL0 + 0.43),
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
PF_C = Vector((CH_LIP.x + 1.75, 0.0, CH_LIP.z - 4.2))
pf = A.make_portafilter('PF', bottomless=True, loc=tuple(PF_C), rot=(0, 0, 90))
FORK_Z = PF_C.z - 0.70
for sy in (-1, 1):
    C.lathe(f'ForkProng{sy}', C.round_corners([(0.0, 0.0), (0.26, 0.0), (0.26, 8.4), (0.0, 8.4)], 0.06, 3), 48,
            M_POLISH, loc=(5.0, sy * 4.0, FORK_Z - 0.26), rot=(0, 90, 0))
    C.lathe(f'ForkTip{sy}', [(0.0, 0.0), (0.27, 0.0), (0.27, 0.35), (0.20, 0.45), (0.0, 0.45)], 32, M_RUBBER,
            loc=(13.4, sy * 4.0, FORK_Z - 0.26), rot=(0, 90, 0))
fork_block = C.box('ForkBlock', (1.2, 9.6, 1.4), M_ANOD, bevel=0.08, loc=(5.6, 0, FORK_Z - 0.26))

# ---------------- TEMP TEST ----------------
if os.environ.get('S03_TEST'):
    rig = C.studio_rig(target=(2, 0, -1), dist=60, key=1.5, rim=3.0)
    views = {'1': ((-4, -40, 8), (2, 0, -1.5), 50), '2': ((0, -22, 4), (0, 0, 1.5), 70),
             '3': ((6, -24, 14), (0, 0, 7), 60), '4': ((14, -22, -2), (9, 0, -6), 60)}
    cams = {}
    for k, (l, t, lens) in views.items():
        cam, tg, fc = C.camera_rig(loc=l, target=t, lens=lens, fstop=11)
        cams[int(k)] = cam
    for f, cam in cams.items():
        m = scene.timeline_markers.new(f'T{f}', frame=f)
        m.camera = cam
    C.finalize(SHOT, args, events=[])
