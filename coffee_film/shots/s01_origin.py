"""S01 · ORIGIN · 生豆  (144 frames, 6.0 s)

A single green coffee bean rests on a closed mechanical iris diaphragm like a precision
specimen.  Extreme macro slide along the bean (setup A), crane-up reveal of the iris with
an engraved scale in the foreground and a rack focus (setup B), then a pneumatic actuator
swings the brass lever, the seven blued-steel blades rotate open and the bean drops
through the aperture into darkness.

    blender -b --factory-startup --python shots/s01_origin.py -- --stills 1,40,85,112,124,140

Mechanism logic
---------------
* Fixed housing (turned stainless, bolted to a dark anodised plate with 8 socket-head
  screws) carries 7 pivot pins at R=2.2.  Each blade rotates about its own pin.
* The engraved scale ring is the actuator ring: it rotates with the brass lever (which
  passes through a 40 deg slot in the housing wall) and drives the blades (theta = k*psi).
  The scale slides past a fixed orange index mark while the iris opens.
* A small pneumatic cylinder, pivoting on a clevis bracket, pulls the lever pin; the lever
  hits the end of its slot at full open (click, tiny rebound).
* Blades are stacked on a helicoid: blade i's height at polar angle a is
  z0 + H * frac((a - phi_i - delta) / 2pi), so two blades over the same point are always
  >= H/N apart (never z-fight / intersect) and overlap like real shingled iris leaves.
"""
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib'))
import common as C  # noqa: E402

SHOT, FRAMES = 's01_origin', 144
args = C.parse_args()
C.reset_scene()
scene = C.setup_scene(FRAMES, args.quality, args.samples, args.res)
SPP_FINAL_A, SPP_FINAL_B = 10, 12
if args.quality == 'final' and args.samples is None:
    # render budget (~4 s per sample per 1080p frame here): every pixel of the macro hits the
    # bean (SSS + bump + coat) or the DOF-blurred blades, so adaptive sampling never stops early.
    # OIDN at 1080p is clean at 10 spp on the macro and 12 on the reveal (checked against 16 / 32).
    # Keyed per setup (constant interpolation) so any frame rendered alone gets its own count.
    for f, n in ((1, SPP_FINAL_A), (70, SPP_FINAL_B)):   # 70 = F_CUT
        scene.cycles.samples = n
        scene.keyframe_insert('cycles.samples', frame=f)
    for fc in C.fcurves_of(scene):
        if fc.data_path == 'cycles.samples':
            for kp in fc.keyframe_points:
                kp.interpolation = 'CONSTANT'
WORLD_STRENGTH = 0.45
C.setup_world(strength=WORLD_STRENGTH)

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
    img = bpy.data.images.new('S01StudioEnv', w, h, alpha=True, float_buffer=True)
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

# =============================================================================
# TIMING
# =============================================================================
F_CUT = 70                 # setup A (macro) -> setup B (reveal)
F_OPEN0, F_OPEN1 = 108, 127  # servo move: lever + blades (lever hits stop at F_OPEN1)
PSI_CLOSED, PSI_SWING = -25.0, 30.0   # lever angle about iris axis (deg)
THETA_OPEN = 36.0          # blade rotation about own pivot at full open (deg) -> aperture R ~1.30
G_EFF = 981.0 * 0.33 ** 2  # deliberate slow-motion fall (~1/3 speed, ~107 cm/s^2)


def lever_u(f):
    """Servo travel 0..1: smooth start, still moving when it hits the slot end at
    F_OPEN1, then a few decaying micro-rebounds off the stop."""
    t = (f - F_OPEN0) / float(F_OPEN1 - F_OPEN0)
    if t <= 0:
        return 0.0
    if t < 1:
        k = 1.18
        return C.smootherstep(t / k) / C.smootherstep(1 / k)
    tau = (f - F_OPEN1) / C.FPS
    return 1.0 - 0.018 * math.exp(-14.0 * tau) * abs(math.sin(2 * math.pi * 7.0 * tau))


def theta_deg(f):
    return THETA_OPEN * lever_u(f)


def psi_deg(f):
    return PSI_CLOSED + PSI_SWING * lever_u(f)


# =============================================================================
# IRIS GEOMETRY (pure python / numpy)
# =============================================================================
N_BL = 7
RP, RC, W0, W1, EXT = 2.2, 1.48, 1.27, 0.85, 60.0   # pivot radius, edge radius, widths
BL_T = 0.035               # blade thickness
BL_Z0, BL_H = 0.45, 0.35   # helicoid base / pitch (layer gap = H/N = 0.05)
BL_DELTA = math.radians(70.0)  # helicoid seam (inside every blade's angular gap)
BORE = 1.70                # visible bore of the scale ring


def blade_rows():
    """Blade 0 (pivot at (RP,0), closed) as rows (beta, m, hw) around edge-circle centre C0.
    Inner (aperture) edge = circle radius RC about C0, outer edge RC + w(t)."""
    rm0 = RC + W0 / 2
    x = (RP * RP - rm0 * rm0 + RC * RC) / (2 * RP)
    y = math.sqrt(RC * RC - x * x)
    c0 = (x, y)
    b_p = math.atan2(-y, RP - x)
    b_o = math.atan2(-y, -x)
    d = (b_o - b_p + math.pi) % (2 * math.pi) - math.pi
    sg = 1.0 if d > 0 else -1.0
    b_end = b_o + sg * math.radians(EXT)
    span = b_end - b_p
    rows = []
    nc, nm = 9, 110
    r0, m0 = W0 / 2, RC + W0 / 2
    for k in range(nc, 0, -1):
        dd = 0.965 * r0 * math.sin(0.5 * math.pi * k / nc)
        rows.append((b_p - sg * dd / m0, m0, math.sqrt(r0 * r0 - dd * dd)))
    for k in range(nm + 1):
        t = k / nm
        w = W0 + (W1 - W0) * t ** 0.8
        rows.append((b_p + span * t, RC + w / 2, w / 2))
    r1, m1 = W1 / 2, RC + W1 / 2
    for k in range(1, nc + 1):
        dd = 0.965 * r1 * math.sin(0.5 * math.pi * k / nc)
        rows.append((b_end + sg * dd / m1, m1, math.sqrt(r1 * r1 - dd * dd)))
    return c0, rows


C0, ROWS = blade_rows()
NV = 6  # segments across the blade


def blade_local_grid():
    """2D points (rows x (NV+1)) of blade 0 at theta=0, phi=0."""
    pts = []
    for (b, m, hw) in ROWS:
        cb, sb = math.cos(b), math.sin(b)
        for j in range(NV + 1):
            v = -1.0 + 2.0 * j / NV
            rr = m + v * hw
            pts.append((C0[0] + rr * cb, C0[1] + rr * sb))
    return np.array(pts)


GRID2D = blade_local_grid()
NR = len(ROWS)


def blade_outline_idx():
    """Indices into GRID2D forming the blade outline loop."""
    idx = [r * (NV + 1) + 0 for r in range(NR)]                 # inner edge
    idx += [(NR - 1) * (NV + 1) + j for j in range(1, NV + 1)]  # tip end
    idx += [r * (NV + 1) + NV for r in range(NR - 2, -1, -1)]   # outer edge back
    idx += [j for j in range(NV - 1, 0, -1)]                     # pivot end
    return idx


OUTLINE = blade_outline_idx()


def blade_xy(pts, i, theta):
    """Transform blade-0 local points to blade i at rotation theta (rad)."""
    ct, st = math.cos(theta), math.sin(theta)
    x0, y0 = pts[:, 0] - RP, pts[:, 1]
    x1, y1 = RP + ct * x0 - st * y0, st * x0 + ct * y0
    phi = 2 * math.pi * i / N_BL
    cp, sp = math.cos(phi), math.sin(phi)
    return np.stack([cp * x1 - sp * y1, sp * x1 + cp * y1], axis=1)


def blade_u(xy, i):
    phi = 2 * math.pi * i / N_BL
    a = np.arctan2(xy[:, 1], xy[:, 0])
    return np.mod(a - phi - BL_DELTA, 2 * math.pi) / (2 * math.pi)


def aperture_radius(theta):
    """Inscribed radius of the aperture (distance from centre to blade 0 outline)."""
    p = blade_xy(GRID2D[OUTLINE], 0, theta)
    q = np.roll(p, -1, axis=0)
    d = q - p
    L = np.maximum((d ** 2).sum(1), 1e-12)
    t = np.clip(-(p * d).sum(1) / L, 0, 1)
    cl = p + d * t[:, None]
    return float(np.sqrt((cl ** 2).sum(1)).min())


def pip(px, py, poly):
    x, y = poly[:, 0], poly[:, 1]
    x2, y2 = np.roll(x, -1), np.roll(y, -1)
    inside = np.zeros(px.shape, bool)
    for k in range(len(x)):
        yk, y2k = y[k], y2[k]
        cond = ((yk > py) != (y2k > py))
        if not cond.any():
            continue
        xc = (x2[k] - x[k]) * (py - yk) / (y2k - yk + 1e-12) + x[k]
        inside ^= cond & (px < xc)
    return inside


# =============================================================================
# MATERIALS (shot-local variants)
# =============================================================================
def mat_blued(name='BluedSteel'):
    """Heat-blued spring steel leaf: thin-film oxide (~54 nm) over steel, satin face with
    faint rolling lines along object X, and polished (low-roughness) edge chamfers so the
    blade edges glint."""
    m, new = C._new_material(name)
    if not new:
        return m
    nb = C.NB(m.node_tree)
    tc = nb.n('ShaderNodeTexCoord')
    geo = nb.n('ShaderNodeNewGeometry')
    sep = nb.n('ShaderNodeSeparateXYZ')
    nb.link(geo, 'Normal', sep, 'Vector')
    edge = nb.maprange(nb.math('ABSOLUTE', nb.out(sep, 'Z')), 0.97, 0.85, 0.0, 1.0)   # 1 on chamfers / sides
    mp = nb.n('ShaderNodeMapping', Scale=(1.0, 1.0, 1.0))
    nb.link(tc, 'Object', mp, 'Vector')
    fine = nb.n('ShaderNodeTexNoise', Scale=1400.0, Detail=1.0, Roughness=0.5)
    nb.link(tc, 'Object', fine, 'Vector')
    bsdf = nb.n('ShaderNodeBsdfPrincipled', Metallic=1.0)
    C.sock(bsdf, 'Base Color').default_value = (0.20, 0.205, 0.22, 1.0)
    nb.t.links.new(nb.maprange(edge, 0.0, 1.0, 0.36, 0.10, interp='LINEAR'), C.sock(bsdf, 'Roughness'))
    C.sock(bsdf, 'Thin Film Thickness').default_value = 54.0
    C.sock(bsdf, 'Thin Film IOR').default_value = 2.3
    nb.t.links.new(C._bump(nb, nb.out(fine, 'Factor'), 0.03, 0.004), C.sock(bsdf, 'Normal'))
    C._finish(nb, bsdf)
    return m


def mat_turned_fine(name, color=(0.80, 0.80, 0.81), rough=0.15, scale=1.0, aniso=0.75):
    """Clean lathe finish: fine regular concentric grooves (spherical rings about the object
    origin = circles on faces), radial-tangent anisotropy -> bow-tie highlights."""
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


M_PLATE = C.mat_anodized('PlateAnod', color=(0.032, 0.034, 0.038), rough=0.36)
M_TURN = mat_turned_fine('S01Turned', rough=0.13)
M_TURN_HOUSING = mat_turned_fine('S01TurnedHousing', color=(0.74, 0.745, 0.75), rough=0.2, scale=0.8)
M_POLISH = C.mat_metal('S01Polished', (0.86, 0.86, 0.87), 0.07, 'turned', scale=3.0)
M_ENGRAVE = C.mat_paint('S01Engrave', color=(0.008, 0.008, 0.009), rough=0.78, coat=0.0)
M_INDEX = C.mat_section('S01IndexOrange')
M_SCREW = C.mat_metal('S01ScrewBlack', (0.06, 0.062, 0.066), 0.28, 'turned', scale=4.0)
M_BRASS = C.mat_brass('S01BrassBrushed', rough=0.2, finish='brushed')
M_BRASS_T = C.mat_brass('S01BrassTurned', rough=0.18, finish='turned')
M_STEEL = C.mat_turned_steel('S01PinSteel', scale=5.0, rough=0.14)
M_CHROME = C.mat_chrome('S01Chrome')
M_CYL = C.mat_metal('S01CylBody', (0.80, 0.81, 0.82), 0.3, 'blasted', scale=0.7)
M_BLADE = mat_blued()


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


def stadium(x0, x1, half_w, n=16):
    """Lever outline along +X: square root end at x0, round end centred at x1."""
    pts = [(x0, -half_w)]
    for k in range(n + 1):
        a = -math.pi / 2 + math.pi * k / n
        pts.append((x1 + half_w * math.cos(a), half_w * math.sin(a)))
    pts.append((x0, half_w))
    return pts


def ring_poly(r, n=40, cx=0.0, cy=0.0):
    return [(cx + r * math.cos(2 * math.pi * k / n), cy + r * math.sin(2 * math.pi * k / n)) for k in range(n)]


# =============================================================================
# BASE PLATE
# =============================================================================
PLATE_X = (-6.6, 7.2)
PLATE_Y = (-5.8, 9.0)
PLATE_T = 1.2
px0, px1 = PLATE_X
py0, py1 = PLATE_Y
plate = C.box('BasePlate', (px1 - px0, py1 - py0, PLATE_T), M_PLATE, bevel=0.09, segments=3,
              loc=((px0 + px1) / 2, (py0 + py1) / 2, -PLATE_T / 2))
cut = C.cylinder('PlateHoleCutter', 1.75, PLATE_T + 1.0, None, segments=96, chamfer=0.0, loc=(0, 0, -PLATE_T - 0.5))
cut.hide_render = True
cut.display_type = 'WIRE'
bo = plate.modifiers.new('Hole', 'BOOLEAN')
bo.operation = 'DIFFERENCE'
bo.object = cut
plate.modifiers.move(len(plate.modifiers) - 1, 0)   # cut first, then bevel (+harden normals): flat shading

# =============================================================================
# HOUSING (fixed)
# =============================================================================
SLOT_A0 = PSI_CLOSED - 5.6          # slot spans the lever travel (+ lever half-width);
SLOT_A1 = PSI_CLOSED + PSI_SWING + 4.85  # the lever's flank lands on this end face at full open
low_prof = C.round_corners([(1.75, 0.0), (3.95, 0.0), (3.95, 0.22), (3.60, 0.22), (3.60, 0.47), (1.75, 0.47)],
                           [0, 0.0, 0.03, 0.02, 0.012, 0.0], 2, closed=True)
C.lathe('HousingLower', low_prof, 192, M_TURN_HOUSING, closed=True)
mid_prof = C.round_corners([(2.97, 0.475), (3.60, 0.475), (3.60, 0.695), (2.97, 0.695)], 0.012, 2, closed=True)
C.lathe('HousingMid', mid_prof, 192, M_TURN_HOUSING, M_TURN_HOUSING, closed=True,
        angle=360.0 - (SLOT_A1 - SLOT_A0), start_angle=SLOT_A1)
up_prof = C.round_corners([(2.97, 0.70), (3.60, 0.70), (3.60, 1.05), (2.97, 1.05)], [0.012, 0.012, 0.05, 0.02],
                          2, closed=True)
C.lathe('HousingTop', up_prof, 192, M_TURN_HOUSING, closed=True)
# bolt circle (8 socket-head cap screws on the housing top face)
scr = C.socket_screw('HousingScrew', d=0.36, mat=M_SCREW, loc=(3.3, 0, 1.05))
C.polar_array(scr, 8, radius=3.3, start_deg=22.5)
# counterbore shadow rings under screws (thin dark washers seen as split lines)
# fixed orange index mark on the housing top face, pointing at the scale (front, -Y)
IDX_ANG = -90.0
tri = [(3.01, 0.0), (3.29, -0.1), (3.29, 0.1)]
prism('IndexMark', tri, 1.05 - 0.004, 1.05 + 0.0015, M_INDEX, bevel=0.0, rot=(0, 0, IDX_ANG))
# small engraved housing legend
LEG_A = -140.0
C.text('LegendA', 'IRIS  7 · 34', size=0.13, mat=M_ENGRAVE, font=C.FONT_SANS, extrude=0.0008,
       loc=(3.3 * math.cos(math.radians(LEG_A)), 3.3 * math.sin(math.radians(LEG_A)), 1.0515),
       rot=(0, 0, LEG_A + 90))

# =============================================================================
# ROTATING SCALE / ACTUATOR RING (+ brass lever)
# =============================================================================
rot_ring = C.empty('RotRing', (0, 0, 0))
ring_prof = C.round_corners([(1.70, 0.81), (1.70, 0.86), (1.95, 1.10), (2.91, 1.10), (2.95, 1.06),
                             (2.95, 0.50), (2.88, 0.50), (2.88, 0.81)],
                            [0.0, 0.015, 0.02, 0.0, 0.0, 0.008, 0.0, 0.0], 2, closed=True)
sr = C.lathe('ScaleRing', ring_prof, 256, M_TURN, closed=True)
sr.parent = rot_ring
# engraved ticks every 5 deg + ring line, numbers every 30 deg (labels increase clockwise so
# the fixed index reads the opening angle as the ring turns counter-clockwise)
bm = bmesh.new()
ZT = 1.10


def add_box(bm, cx, cy, ang, length, width, z0, z1):
    ca, sa = math.cos(ang), math.sin(ang)
    hl, hw = length / 2, width / 2
    corners = [(-hl, -hw), (hl, -hw), (hl, hw), (-hl, hw)]
    vb = [bm.verts.new((cx + ca * x - sa * y, cy + sa * x + ca * y, z0)) for x, y in corners]
    vt = [bm.verts.new((cx + ca * x - sa * y, cy + sa * x + ca * y, z1)) for x, y in corners]
    bm.faces.new(vt)
    bm.faces.new(vb[::-1])
    for k in range(4):
        bm.faces.new((vb[k], vb[(k + 1) % 4], vt[(k + 1) % 4], vt[k]))


R_LINE = 2.43
for k in range(72):
    a = math.radians(IDX_ANG + 5.0 * k)
    major, medium = k % 6 == 0, k % 3 == 0
    r0 = 2.13 if major else (2.22 if medium else 2.28)
    L = R_LINE - r0
    rc = (r0 + R_LINE) / 2
    add_box(bm, rc * math.cos(a), rc * math.sin(a), a, L, 0.022 if major else 0.016, ZT - 0.003, ZT + 0.0012)
# continuous ring line
nseg = 288
for k in range(nseg):
    a0 = 2 * math.pi * k / nseg
    a1 = 2 * math.pi * (k + 1) / nseg
    ri, ro = R_LINE - 0.008, R_LINE + 0.008
    v = [bm.verts.new((ri * math.cos(a0), ri * math.sin(a0), ZT + 0.0012)),
         bm.verts.new((ro * math.cos(a0), ro * math.sin(a0), ZT + 0.0012)),
         bm.verts.new((ro * math.cos(a1), ro * math.sin(a1), ZT + 0.0012)),
         bm.verts.new((ri * math.cos(a1), ri * math.sin(a1), ZT + 0.0012))]
    bm.faces.new(v)
bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
me = bpy.data.meshes.new('ScaleTicks')
bm.to_mesh(me)
bm.free()
ticks = C.link(bpy.data.objects.new('ScaleTicks', me))
C.assign(ticks, M_ENGRAVE)
ticks.parent = rot_ring
for k in range(12):
    a = IDX_ANG + 30.0 * k
    lab = (-30 * k) % 360
    rr = 2.69
    t = C.text(f'Num{k}', str(lab), size=0.21, mat=M_ENGRAVE, font=C.FONT_SANS, extrude=0.0006,
               loc=(rr * math.cos(math.radians(a)), rr * math.sin(math.radians(a)), ZT + 0.0008),
               rot=(0, 0, a + 90.0), parent=rot_ring)
# brass lever through the housing slot (built along +X, rotated to PSI_CLOSED)
LEV_R_PIN = 4.40
lever = prism('Lever', stadium(2.89, LEV_R_PIN, 0.25), 0.50, 0.65, M_BRASS, bevel=0.018, segs=3,
              rot=(0, 0, PSI_CLOSED), parent=rot_ring)
# two small screws fixing the lever to the ring skirt (on lever top)
for rr in (3.22, 3.46):
    s = C.socket_screw(f'LeverScrew{rr}', d=0.2, mat=M_SCREW,
                       loc=(rr * math.cos(math.radians(PSI_CLOSED)), rr * math.sin(math.radians(PSI_CLOSED)), 0.65))
    s.parent = rot_ring
# pivot pin at lever end (rod-end eye sits on top of it)
pin_x, pin_y = LEV_R_PIN * math.cos(math.radians(PSI_CLOSED)), LEV_R_PIN * math.sin(math.radians(PSI_CLOSED))
pin = C.lathe('LeverPin', C.round_corners([(0, 0.44), (0.09, 0.44), (0.09, 0.82), (0.13, 0.82), (0.13, 0.86),
                                          (0.10, 0.89), (0, 0.89)], 0.012, 2), 48, M_STEEL, loc=(pin_x, pin_y, 0))
pin.parent = rot_ring
C.bake_rot(rot_ring, lambda f: (0, 0, psi_deg(f) - PSI_CLOSED))

# =============================================================================
# PNEUMATIC ACTUATOR (pivoting cylinder pulling the lever pin)
# =============================================================================
Q = Vector((4.95, 7.4, 0.0))       # rear clevis pivot on the plate
AX_Z = 0.73                         # cylinder axis height


def pin_world(f):
    a = math.radians(psi_deg(f))
    return Vector((LEV_R_PIN * math.cos(a), LEV_R_PIN * math.sin(a), AX_Z))


cyl = C.empty('CylinderPivot', (Q.x, Q.y, AX_Z))
# body along local -Y?  Build along +X (from rear eye toward rod end), then aim X at pin.
BODY0, BODY1 = 0.55, 4.0
body_prof = C.round_corners([(0, BODY0), (0.47, BODY0), (0.47, BODY0 + 0.42), (0.41, BODY0 + 0.42),
                             (0.41, BODY1 - 0.42), (0.47, BODY1 - 0.42), (0.47, BODY1), (0.16, BODY1),
                             (0.16, BODY1 + 0.08), (0, BODY1 + 0.08)], 0.02, 2)
body = C.lathe('CylBody', body_prof, 96, M_CYL, rot=(0, 90, 0))
body.parent = cyl
for zz0, zz1, nm in ((BODY0, BODY0 + 0.42, 'CapR'), (BODY1 - 0.42, BODY1, 'CapF')):
    capp = C.round_corners([(0, zz0), (0.475, zz0), (0.475, zz1), (0, zz1)], 0.03, 2)
    cobj = C.lathe(nm, capp, 96, M_TURN_HOUSING, rot=(0, 90, 0))
    cobj.parent = cyl
eye_r = C.tube('RearEye', 0.27, 0.09, 0.14, M_STEEL, segments=48, chamfer=0.02, loc=(0, 0, -0.07))
eye_r.parent = cyl
web = C.box('RearWeb', (0.6, 0.3, 0.14), M_STEEL, bevel=0.02, loc=(0.33, 0, 0))
web.parent = cyl
brk = C.box('ClevisBracket', (1.05, 0.95, AX_Z - 0.1), M_TURN_HOUSING, bevel=0.04,
            loc=(Q.x, Q.y, (AX_Z - 0.1) / 2))
pin2 = C.lathe('RearPin', C.round_corners([(0, AX_Z - 0.1), (0.09, AX_Z - 0.1), (0.09, AX_Z + 0.1), (0.13, AX_Z + 0.1),
                                          (0.13, AX_Z + 0.14), (0.10, AX_Z + 0.17), (0, AX_Z + 0.17)], 0.012, 2),
               48, M_STEEL, loc=(Q.x, Q.y, 0))
for sx in (-0.33, 0.33):
    C.socket_screw(f'BrkScrew{sx}', d=0.22, mat=M_SCREW, loc=(Q.x + sx, Q.y + 0.33, AX_Z - 0.1))
rod = C.lathe('Rod', [(0, 0.0), (0.13, 0.0), (0.13, 1.0), (0, 1.0)], 48, M_CHROME, rot=(0, 90, 0))
rod_eye = C.tube('RodEye', 0.27, 0.09, 0.14, M_STEEL, segments=48, chamfer=0.02)
rod_web = C.box('RodWeb', (0.5, 0.3, 0.14), M_STEEL, bevel=0.02)


def cyl_frame(f):
    p = pin_world(f)
    d = p - Vector((Q.x, Q.y, AX_Z))
    ang = math.atan2(d.y, d.x)
    return d.length, ang


def cyl_mat(f):
    L, ang = cyl_frame(f)
    return Matrix.Translation((Q.x, Q.y, AX_Z)) @ Matrix.Rotation(ang, 4, 'Z')


C.bake_matrix(cyl, cyl_mat)


def rod_mat(f):
    L, ang = cyl_frame(f)
    x0 = BODY1 - 0.3
    x1 = L - 0.40
    return (Matrix.Translation((Q.x, Q.y, AX_Z)) @ Matrix.Rotation(ang, 4, 'Z') @ Matrix.Translation((x0, 0, 0))
            @ Matrix.Diagonal((x1 - x0, 1, 1, 1)) @ Matrix.Rotation(math.radians(90), 4, 'Y'))


C.bake_matrix(rod, rod_mat)
C.bake_matrix(rod_eye, lambda f: Matrix.Translation(pin_world(f) + Vector((0, 0, -0.07 + 0.0))))
C.bake_matrix(rod_web, lambda f: (Matrix.Translation((Q.x, Q.y, AX_Z)) @ Matrix.Rotation(cyl_frame(f)[1], 4, 'Z')
                                  @ Matrix.Translation((cyl_frame(f)[0] - 0.33, 0, 0))))

# =============================================================================
# BLADES (per-frame helicoid deformation; pure function of frame)
# =============================================================================


def build_blade_mesh(name):
    nv1 = NV + 1
    nvert = NR * nv1
    faces = []
    for r in range(NR - 1):
        for j in range(NV):
            a, b = r * nv1 + j, r * nv1 + j + 1
            c, d = (r + 1) * nv1 + j + 1, (r + 1) * nv1 + j
            faces.append((a, b, c, d))                                 # top
            faces.append((d + nvert, c + nvert, b + nvert, a + nvert))  # bottom
    for r in range(NR - 1):
        for j in (0, NV):
            a, b = r * nv1 + j, (r + 1) * nv1 + j
            faces.append((a, b, b + nvert, a + nvert) if j == 0 else (b, a, a + nvert, b + nvert))
    for r in (0, NR - 1):
        for j in range(NV):
            a, b = r * nv1 + j, r * nv1 + j + 1
            faces.append((b, a, a + nvert, b + nvert) if r == 0 else (a, b, b + nvert, a + nvert))
    verts = [(0, 0, 0)] * (2 * nvert)
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.validate()
    for p in me.polygons:
        p.use_smooth = True
    return me


blades = []
for i in range(N_BL):
    me = build_blade_mesh(f'Blade{i}')
    ob = C.link(bpy.data.objects.new(f'Blade{i}', me))
    C.assign(ob, M_BLADE)
    bv = ob.modifiers.new('Bevel', 'BEVEL')
    bv.width = 0.009
    bv.segments = 2
    bv.limit_method = 'ANGLE'
    bv.angle_limit = math.radians(40)
    bv.harden_normals = True
    blades.append(ob)


def blade_coords(i, theta):
    xy = blade_xy(GRID2D, i, theta)
    zb = BL_Z0 + BL_H * blade_u(xy, i)
    top = np.column_stack([xy, zb + BL_T])
    bot = np.column_stack([xy, zb])
    return np.vstack([top, bot])


def update_blades(f):
    th = math.radians(theta_deg(f))
    for i, ob in enumerate(blades):
        co = blade_coords(i, th)
        ob.data.vertices.foreach_set('co', co.astype(np.float32).ravel())
        ob.data.update()


@bpy.app.handlers.persistent
def _s01_frame_handler(sc, depsgraph=None):
    update_blades(sc.frame_current)


for h in list(bpy.app.handlers.frame_change_pre):
    if getattr(h, '__name__', '') == '_s01_frame_handler':
        bpy.app.handlers.frame_change_pre.remove(h)
bpy.app.handlers.frame_change_pre.append(_s01_frame_handler)
update_blades(1)

# pivot pins visible as tiny rivet heads under the lip? (hidden: inside housing)

# =============================================================================
# HERO BEAN + release dynamics
# =============================================================================
BEAN_YAW = 18.0
bean = C.make_bean('HeroBean', seed=7, detail='hero', roast=0.0)
bean.rotation_euler = (math.radians(180), 0, 0)      # crease up
bpy.context.view_layer.update()
co = np.array([v.co[:] for v in bean.data.vertices])
# local coords after crease-up flip (rotation about X by 180: y->-y, z->-z)
co_flip = co * np.array([1.0, -1.0, -1.0])
ctr = (co_flip.max(0) + co_flip.min(0)) / 2
co_flip -= np.array([ctr[0], ctr[1], 0.0])
BEAN_ZMIN, BEAN_ZMAX = float(co_flip[:, 2].min()), float(co_flip[:, 2].max())
BEAN_ZC = 0.5 * (BEAN_ZMIN + BEAN_ZMAX)            # bean centre relative to its origin
bottom_sel = co_flip[:, 2] < co_flip[:, 2].min() + 0.32
samp = co_flip[bottom_sel][::3]


def bean_rot_matrix(yaw_deg, pitch_deg=0.0, roll_deg=0.0):
    return (Matrix.Rotation(math.radians(yaw_deg), 4, 'Z') @ Matrix.Rotation(math.radians(pitch_deg), 4, 'Y')
            @ Matrix.Rotation(math.radians(roll_deg), 4, 'X'))


def support_offset(f, yaw):
    """Lowest bean-origin z such that no sampled bean point penetrates a blade top."""
    th = math.radians(theta_deg(f))
    R = np.array(bean_rot_matrix(yaw).to_3x3())
    pts = samp @ R.T
    best = -1e9
    for i in range(N_BL):
        poly = blade_xy(GRID2D[OUTLINE], i, th)
        inside = pip(pts[:, 0], pts[:, 1], poly)
        if not inside.any():
            continue
        q = pts[inside]
        topz = BL_Z0 + BL_H * blade_u(q[:, :2], i) + BL_T
        best = max(best, float((topz - q[:, 2]).max()))
    return best


def yaw_at(f):
    # blade friction twists the bean a little while it sinks
    return BEAN_YAW + 7.0 * C.smoothstep(C.remap(f, F_OPEN0 + 1, F_OPEN0 + 9))


REST_Z = support_offset(1, BEAN_YAW) + 0.002
# simulate: quasi-static on the support, ballistic once the support drops away
g = G_EFF / (C.FPS ** 2)  # BU / frame^2
sub = 8
z, v = REST_Z, 0.0
released = None
bean_z = {}
sup_cache = {}


def sup(fi):
    if fi not in sup_cache:
        sup_cache[fi] = support_offset(fi, yaw_at(fi)) + 0.002 if fi >= F_OPEN0 else REST_Z
    return sup_cache[fi]


for f in range(1, FRAMES + 1):
    if f <= F_OPEN0:
        bean_z[f] = REST_Z
        continue
    for k in range(1, sub + 1):
        ff = f - 1 + k / sub
        s0, s1 = sup(f - 1), sup(f)
        s = s0 + (s1 - s0) * (k / sub)
        dt = 1.0 / sub
        zn = z + v * dt - 0.5 * g * dt * dt
        vn = v - g * dt
        if zn < s:
            vn = (s - z) / dt
            zn = s
        elif released is None and s < zn - 1e-4 and f > F_OPEN0 + 2 and s < REST_Z - 0.05:
            released = ff
        z, v = zn, vn
    bean_z[f] = z
F_RELEASE = released or (F_OPEN0 + 8)
print(f'[s01] bean rest z={REST_Z:.3f}  release at frame {F_RELEASE:.2f}')


def bean_matrix(f):
    yaw = yaw_at(f)
    pitch = roll = 0.0
    if f > F_RELEASE:
        tt = f - F_RELEASE
        pitch = -0.55 * tt * tt * 0.9 - 3.0 * tt   # one end dips first, gentle tumble
        roll = 1.8 * tt
    zc = bean_z[f]
    # rotate about the bean's centre (approx 0.2 above its lowest point)
    piv = Vector((0, 0, BEAN_ZC))
    Mrot = bean_rot_matrix(yaw, pitch, roll)
    M = Matrix.Translation((0, 0, zc)) @ Matrix.Translation(piv) @ Mrot @ Matrix.Translation(-piv)
    flip = Matrix.Rotation(math.radians(180), 4, 'X')
    return M @ Matrix.Translation((-ctr[0], -ctr[1], 0)) @ flip


C.bake_matrix(bean, bean_matrix)

# =============================================================================
# CAMERAS
# =============================================================================
BEAN_C = Vector((0, 0, REST_Z + BEAN_ZC))
print(f'[s01] bean centre {BEAN_C}, height {BEAN_ZMAX - BEAN_ZMIN:.3f}')
yaw_r = math.radians(BEAN_YAW)
AXIS = Vector((math.cos(yaw_r), math.sin(yaw_r), 0))       # bean long axis
bpy.context.view_layer.update()


def surface_focus(cam_loc, tgt):
    """Point where the view ray hits the bean (static before F_OPEN0) -> crisp macro focus."""
    dg = bpy.context.evaluated_depsgraph_get()
    d = (Vector(tgt) - Vector(cam_loc)).normalized()
    hit, loc, *_ = scene.ray_cast(dg, Vector(cam_loc), d)
    return loc if hit else Vector(tgt)


# ---- setup A: extreme macro slide along the bean (tip -> crease) ----
camA, tgtA, focA = C.camera_rig(loc=(0, -5, 2), target=BEAN_C, lens=100, fstop=32)
camA.name = 'CamA_Macro'


def camA_pose(f):
    """Motion-control slider: starts tight on the +X tip, glides along the bean to the
    crease centre while easing back a little, so the whole crease resolves by the cut."""
    u = C.ease_in_out_sine(C.remap(f, 1, F_CUT - 1))
    s_ax = C.lerp(0.40, -0.03, u)                  # along the bean axis: tip -> crease centre
    tgt = BEAN_C + AXIS * s_ax + Vector((0, 0, C.lerp(0.08, 0.06, u)))
    az = math.radians(C.lerp(-104.0, -97.0, u))
    el = math.radians(C.lerp(30.0, 27.0, u))
    dist = C.lerp(3.1, 3.75, u)
    cam = tgt + Vector((math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el))) * dist
    return cam, tgt


scene.frame_set(1)
C.bake_loc(camA, lambda f: camA_pose(f)[0], 1, F_CUT)
C.bake_loc(tgtA, lambda f: camA_pose(f)[1], 1, F_CUT)
C.bake_loc(focA, lambda f: surface_focus(camA_pose(f)[0], camA_pose(f)[1] - Vector((0, 0, 0.10))), 1, F_CUT)

# ---- setup B: low over the engraved scale -> crane up to the whole iris ----
camB, tgtB, focB = C.camera_rig(loc=(0, -30, 20), target=(0, 0, 0.8), lens=100, fstop=8)
camB.name = 'CamB_Reveal'
SCALE_PT = Vector((2.69 * math.cos(math.radians(-120)), 2.69 * math.sin(math.radians(-120)), ZT))
T_START = Vector((-0.9, -1.5, 1.05))
T_END = Vector((-0.9, 0.25, 0.5))


def camB_u(f):
    x = C.remap(f, F_CUT, 108)
    return 0.93 * C.ease_in_out_sine(x) + 0.07 * C.remap(f, F_CUT, FRAMES)


def camB_pose(f):
    u = camB_u(f)
    k = C.smoothstep(C.remap(u, 0.0, 0.85))
    tgt = Vector(C.lerp(T_START, T_END, k))
    az = math.radians(C.lerp(-122.0, -106.0, C.smoothstep(u)))
    el = math.radians(C.lerp(22.0, 44.0, C.smoothstep(u)))
    dist = math.exp(C.lerp(math.log(7.0), math.log(40.0), C.ease_in_out_sine(min(1.0, u / 0.93))))
    dist *= 1.0 - 0.07 * C.smoothstep(C.remap(f, 96, FRAMES + 40))
    cam = tgt + Vector((math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el))) * dist
    return cam, tgt


def focB_loc(f):
    r = C.smootherstep(C.remap(f, 75, 93))
    p = Vector(C.lerp(SCALE_PT, BEAN_C, r))
    # settle the focus slightly below the bean, on the blade plane, for the release
    return p + Vector((0, 0, -0.25 * C.smoothstep(C.remap(f, 100, 112))))


C.bake_loc(camB, lambda f: camB_pose(f)[0], F_CUT, FRAMES)
C.bake_loc(tgtB, lambda f: camB_pose(f)[1], F_CUT, FRAMES)
C.bake_loc(focB, focB_loc, F_CUT, FRAMES)
C.bake(camB.data.dof, 'aperture_fstop', lambda f: C.lerp(16.0, 9.0, C.smoothstep(C.remap(f, 84, 106))) / 100.0,
       F_CUT, FRAMES)

mA = scene.timeline_markers.new('A_macro', frame=1)
mA.camera = camA
mB = scene.timeline_markers.new('B_reveal', frame=F_CUT)
mB.camera = camB
scene.camera = camA

# =============================================================================
# LIGHTS  (two setups; each light's energy is keyed on / off at the cut)
# =============================================================================


def on_A(f):
    return 1.0 if f < F_CUT else 0.0


def on_B(f):
    return 0.0 if f < F_CUT else 1.0


def bake_energy(obj, fn):
    base = obj.data.energy
    C.bake(obj.data, 'energy', lambda f: base * fn(f))
    # lights of the other setup are removed from the render, not just dimmed to zero
    C.bake(obj, 'hide_render', lambda f: fn(f) <= 0.0)


def aim_e(src, dst):
    return (Vector(dst) - Vector(src)).to_track_quat('-Z', 'Y').to_euler()


# --- setup A: macro.  Soft top-front key, narrow strip sweeping over the skin, cool rim ---
keyA = C.area_light('KeyA', BEAN_C + C.orbit((0, 0, 0), 9, -175, 38), BEAN_C, (4.0, 4.0), 0.26, 5600)
bake_energy(keyA, on_A)
stripA = C.area_light('StripA', BEAN_C + Vector((0, 0, 6)), BEAN_C, (0.32, 7.0), 2.0, 6500)
FAR = Vector((math.cos(math.radians(72)), math.sin(math.radians(72)), 0))


def stripA_loc(f):
    """Strip 6 cm above, travelling along the bean axis so its highlight glides tip -> crease."""
    u = C.ease_in_out_sine(C.remap(f, 1, F_CUT - 1))
    return BEAN_C + AXIS * C.lerp(1.9, -1.6, u) + FAR * 2.2 + Vector((0, 0, 5.6))


def stripA_rot(f):
    p = stripA_loc(f)
    z = (p - BEAN_C).normalized()
    x = (AXIS - z * AXIS.dot(z)).normalized()
    y = z.cross(x)
    return Matrix((x, y, z)).transposed().to_euler()


C.bake_loc(stripA, stripA_loc, 1, F_CUT)
C.bake(stripA, 'rotation_euler', stripA_rot, 1, F_CUT)
bake_energy(stripA, on_A)
rimA = C.area_light('RimA', BEAN_C + C.orbit((0, 0, 0), 7, 85, 10), BEAN_C, (7.0, 0.2), 3.0, 7000)
bake_energy(rimA, on_A)
# the macro strip and rim only touch the bean: the blued blades behind stay dark
bean_only = bpy.data.collections.new('BeanOnly')
bean_only.objects.link(bean)
stripA.light_linking.receiver_collection = bean_only
rimA.light_linking.receiver_collection = bean_only
# a dim soft sheen on the blades behind the bean, so it visibly rests on the iris leaves
bladeA = C.area_light('BladeSheenA', BEAN_C + C.orbit((0, 0, 0), 9, 66, 27), BEAN_C + Vector((0, 0, -0.3)), (7, 2.2),
                      0.09, 6500)
bake_energy(bladeA, on_A)
blade_coll = bpy.data.collections.new('BladesOnly')
for ob in blades:
    blade_coll.objects.link(ob)
bladeA.light_linking.receiver_collection = blade_coll

# --- setup B: reveal / release ---
IR = Vector((0.0, 0.0, 0.8))
# soft gradient source opposite the camera, just below the mirror direction of the flat faces:
# the far half of the turned faces / blades catches it, the near half falls off to graphite
keyB = C.area_light('KeyB', IR + C.orbit((0, 0, 0), 42, 72, 33), IR, (34, 7), 0.75, 6000)
bake_energy(keyB, lambda f: on_B(f) * (0.25 + 0.75 * C.smoothstep(C.remap(f, 80, 100))))
topB = C.area_light('TopB', IR + Vector((-4, -6, 40)), IR, (16, 16), 0.16, 5600)
bake_energy(topB, on_B)
beanB = C.area_light('BeanKeyB', IR + C.orbit((0, 0, 0), 14, -175, 42), IR + Vector((0, 0, 0.2)), (3, 3), 0.9, 5600)
bake_energy(beanB, on_B)
rimBL = C.area_light('RimBL', IR + C.orbit((0, 0, 0), 30, 150, 9), IR, (0.8, 24), 3.5, 7000, spread_deg=40)
bake_energy(rimBL, on_B)
rimBR = C.area_light('RimBR', IR + C.orbit((0, 0, 0), 30, 12, 11), IR, (0.8, 24), 3.0, 7000, spread_deg=40)
bake_energy(rimBR, on_B)


def rimBR_loc(f):
    # slow azimuth drift during the open hold: glints run along the blade edges
    az = 12.0 + 26.0 * C.smoothstep(C.remap(f, 112, FRAMES))
    return IR + C.orbit((0, 0, 0), 30, az, 11)


C.bake_loc(rimBR, rimBR_loc, F_CUT, FRAMES)
C.bake(rimBR, 'rotation_euler', lambda f: aim_e(rimBR_loc(f), IR), F_CUT, FRAMES)
# low horizon behind the iris, linked to the scale ring only: while the camera is low the
# engraved face reads as bright steel with dark ticks; fades out as the camera cranes up
horB = C.area_light('HorizonB', IR + C.orbit((0, 0, 0), 30, 60, 19), IR, (12, 5), 0.1, 6000)
bake_energy(horB, lambda f: on_B(f) * (1.0 - C.smoothstep(C.remap(f, 82, 100))))
ll = bpy.data.collections.new('HorizonReceivers')
ll.objects.link(sr)
horB.light_linking.receiver_collection = ll
# the big gradient source is for the metal only: excluding the bean keeps its jade colour
# (otherwise its waxy coat mirrors the softbox and it reads pale mint from above)
no_bean = bpy.data.collections.new('AllButBean')
no_bean.objects.link(bean)
no_bean.collection_objects[0].light_linking.link_state = 'EXCLUDE'
keyB.light_linking.receiver_collection = no_bean
topB.light_linking.receiver_collection = no_bean
rimBL.light_linking.receiver_collection = no_bean   # grazing strips would turn the waxy bean white
rimBR.light_linking.receiver_collection = no_bean
# the bean gets its own gentle back rim instead: a thin edge line separating it from the blades
rimBean = C.area_light('RimBeanB', IR + C.orbit((0, 0, 0), 12, 62, 24), IR + Vector((0, 0, 0.2)), (0.6, 5), 1.2, 7000)
bake_energy(rimBean, on_B)
rimBean.light_linking.receiver_collection = bean_only

# =============================================================================
# EVENTS
# =============================================================================
EVENTS = [
    {"t": F_OPEN0 - 2, "kind": "click", "desc": "pneumatic valve opens", "intensity": 0.25},
    {"t": F_OPEN0, "kind": "servo", "end": F_OPEN1, "desc": "brass lever swings, iris blades rotate open",
     "intensity": 0.6},
    {"t": F_OPEN1, "kind": "click", "desc": "iris fully open: lever hits end stop", "intensity": 0.8},
    {"t": int(round(F_RELEASE)), "kind": "whoosh", "end": int(round(F_RELEASE)) + 10,
     "desc": "bean drops through the aperture into darkness", "intensity": 0.5},
]

C.finalize(SHOT, args, events=EVENTS)
