"""S04 · TAMP · 压粉  (192 frames, 8.0 s)

Precision compression.  The shared bottomless portafilter (lib/assets.py) sits in a machined
dark-anodized tamping stand (rubber ring pad, handle slot, handle end cap resting on the counter).
A fluffy mound of fresh grounds fills the basket; the shared calibrated tamper descends on a
motion-control path, touches the mound at f100, compresses it into a flat puck, its spring collar
reaches the calibrated stop with a click at f122, then lifts away and the camera cranes up to a
near top-down view of the polished puck: a perfect circle.

Setups (timeline markers):
  A  f1-57    macro, low across the basket rim: granular mound, slow lateral slide
  B  f58-124  three-quarter low: tamper descends, touches (f100), compresses, click (f122)
  C  f125-192 tamper lifts away; camera rises and orbits to a near top-down view of the puck

Grounds: one dense radial-grid mesh inside the basket (stable vertex indices).  A Geometry Nodes
modifier clamps it to the keyed puck level (= lowest tamper-face height reached so far, a pure
function of the frame) and puts one granule instance on every vertex (stable, seeded jitter /
rotation / size per vertex: no re-randomising while it deforms).  Granules shrink into the surface as
they are compressed; the surface material crossfades from loose grounds to a compressed-puck finish
with a faint concentric imprint of the tamper's turned face.
"""
import math
import os
import random
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector, noise

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib'))
import common as C  # noqa: E402
import assets as A  # noqa: E402

SHOT, FRAMES = 's04_tamp', 192
args = C.parse_args()
C.reset_scene()
scene = C.setup_scene(FRAMES, args.quality, args.samples, args.res)

# =============================================================================
# TIMING
# =============================================================================
F_B = 58                    # cut A -> B
F_C = 131                   # cut B -> C (mid-lift, on motion)
F_DESC0 = 60                # tamper starts descending
F_TOUCH = 100               # face touches the mound peak
F_PRESS1 = 116              # face reaches puck level (base stops)
F_SPRING0 = 103             # spring starts to load
F_CLICK = 122               # collar reaches the calibrated stop
F_LIFT0 = 128               # lift starts
F_LIFT1 = 152               # straight lift done (face ~ 7 cm above the rim)
F_AWAY1 = 172               # press arm has swung the tamper out of the top-down view
PUCK_Z = -0.70              # puck top (portafilter-local)

SPP_FINAL = {1: 11, F_B: 10, F_C: 10}
if args.quality == 'final' and args.samples is None:
    for f, n in SPP_FINAL.items():
        scene.cycles.samples = n
        scene.keyframe_insert('cycles.samples', frame=f)
    for fc in C.fcurves_of(scene):
        if fc.data_path == 'cycles.samples':
            for kp in fc.keyframe_points:
                kp.interpolation = 'CONSTANT'
scene.cycles.transmission_bounces = 2
scene.cycles.transparent_max_bounces = 6
scene.cycles.glossy_bounces = 3

# =============================================================================
# WORLD  (studio panels baked to an equirect image, as in s01_origin.py)
# =============================================================================
WORLD_STRENGTH = 0.35
C.setup_world(strength=WORLD_STRENGTH)
_STUDIO_PANELS = [(0, 180, 72, 90, 0.55), (-130, 22, 8, 42, 1.1), (-50, 14, 5, 30, 0.35),
                  (35, 3.0, -5, 55, 3.0), (145, 3.0, -5, 55, 3.0), (90, 30, -8, 4, 0.12)]


def world_to_image(world, res=(2048, 1024)):
    """Evaluate C.setup_world()'s panel formula once in numpy (render budget: the procedural
    world is ~80 math nodes evaluated on every world hit / light sample)."""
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
    img = bpy.data.images.new('S04StudioEnv', w, h, alpha=True, float_buffer=True)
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
    u = nb.math('ADD', nb.math('MULTIPLY', nb.math('ARCTAN2', nb.out(sep, 'Y'), nb.out(sep, 'X')), 0.5 / math.pi), 0.5)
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


world_to_image(scene.world)

# =============================================================================
# PORTAFILTER  (level, handle end cap resting on the counter, body on the stand's pad)
# =============================================================================
PF_YAW = -40.0              # handle (local -Y) points toward the front-left of the set
pf = A.make_portafilter('PF')
YAW_M = Matrix.Rotation(math.radians(PF_YAW), 4, 'Z')


def lowest_local_z(objs):
    z = 1e9
    for o in objs:
        m = o.matrix_basis
        for v in o.data.vertices:
            z = min(z, (m @ v.co).z)
    return z


Z_COUNTER_LOCAL = lowest_local_z([pf['endcap']])          # end-cap rim, ~ -5.15
RZ = -Z_COUNTER_LOCAL + 0.001                              # root height above the counter (z = 0)
pf['root'].location = (0.0, 0.0, RZ)
pf['root'].rotation_euler = (0.0, 0.0, math.radians(PF_YAW))
PFM = Matrix.Translation((0, 0, RZ)) @ YAW_M               # portafilter local -> world
RIM = Vector((0.0, 0.0, RZ))                               # basket rim centre (world)


def pfw(x, y, z):
    return PFM @ Vector((x, y, z))


# =============================================================================
# MATERIALS (shot-local)
# =============================================================================
def mat_counter():
    m, new = C._new_material('S04_Counter')
    if not new:
        return m
    nb = C.NB(m.node_tree)
    tc = nb.n('ShaderNodeTexCoord')
    nz = nb.n('ShaderNodeTexNoise', Scale=0.35, Detail=6.0, Roughness=0.6)
    nb.link(tc, 'Object', nz, 'Vector')
    col = nb.ramp(nb.out(nz, 'Factor'), [(0.3, (0.004, 0.004, 0.0045)), (0.7, (0.008, 0.008, 0.0085))])
    bs = nb.n('ShaderNodeBsdfPrincipled', Roughness=0.9)
    nb.t.links.new(col, C.sock(bs, 'Base Color'))
    C.sock(bs, 'Specular IOR Level').default_value = 0.05
    fine = nb.n('ShaderNodeTexNoise', Scale=60.0, Detail=2.0)
    nb.link(tc, 'Object', fine, 'Vector')
    nb.t.links.new(C._bump(nb, nb.out(fine, 'Factor'), 0.15, 0.01), C.sock(bs, 'Normal'))
    C._finish(nb, bs)
    return m


def mat_mound():
    """Loose grounds (press = 0) -> compressed puck (press = 1, faint concentric imprint)."""
    m, new = C._new_material('S04_Mound')
    if not new:
        return m
    nb = C.NB(m.node_tree)
    tc = nb.n('ShaderNodeTexCoord')
    at = nb.n('ShaderNodeAttribute', attribute_type='GEOMETRY', attribute_name='press')
    press = nb.out(at, 'Factor')
    # loose: mottled ground coffee with powdery micro relief
    nz = nb.n('ShaderNodeTexNoise', Scale=26.0, Detail=5.0, Roughness=0.65)
    nb.link(tc, 'Object', nz, 'Vector')
    col_l = nb.ramp(nb.out(nz, 'Factor'), [(0.25, (0.012, 0.0065, 0.0035)), (0.55, (0.026, 0.014, 0.0075)),
                                            (0.85, (0.048, 0.027, 0.014))])
    vo = nb.n('ShaderNodeTexVoronoi', Scale=95.0, Randomness=1.0)
    nb.link(tc, 'Object', vo, 'Vector')
    h_loose = nb.math('ADD', nb.out(vo, 'Distance'), nb.math('MULTIPLY', nb.out(nz, 'Factor'), 0.6))
    # puck: compressed, darker, satin; concentric turned-ring imprint + fine grain
    sep = nb.n('ShaderNodeSeparateXYZ')
    nb.link(tc, 'Object', sep, 'Vector')
    rr = nb.math('SQRT', nb.math('ADD', nb.math('MULTIPLY', nb.out(sep, 'X'), nb.out(sep, 'X')),
                                 nb.math('MULTIPLY', nb.out(sep, 'Y'), nb.out(sep, 'Y'))))
    fine = nb.n('ShaderNodeTexNoise', Scale=260.0, Detail=2.0)
    nb.link(tc, 'Object', fine, 'Vector')
    wob = nb.n('ShaderNodeTexNoise', Scale=2.2, Detail=2.0)
    nb.link(tc, 'Object', wob, 'Vector')
    rr_w = nb.math('ADD', rr, nb.math('MULTIPLY', nb.out(wob, 'Factor'), 0.05))
    rings = nb.math('SINE', nb.math('MULTIPLY', rr_w, 2 * math.pi / 0.065))
    # the faint imprint fades in and out across the face (uneven contact), never a perfect record groove
    vis = nb.maprange(nb.out(wob, 'Factor'), 0.38, 0.62, 0.25, 1.0)
    rings = nb.math('MULTIPLY', rings, vis)
    # compacted grains: Voronoi cells ~0.2-0.3 mm (3-4 px at 1080p top-down), each its own tone
    grain = nb.n('ShaderNodeTexVoronoi', Scale=42.0, Randomness=1.0)
    nb.link(tc, 'Object', grain, 'Vector')
    gsep = nb.n('ShaderNodeSeparateColor')
    nb.link(grain, 'Color', gsep, 'Color')
    gcell = nb.out(gsep, 'Red')                               # 0..1 random per grain
    grain2 = nb.n('ShaderNodeTexVoronoi', Scale=95.0, Randomness=1.0)
    nb.link(tc, 'Object', grain2, 'Vector')
    # micro relief: each grain a slightly domed, pressed-flat cell (F1 distance), crevices between
    relief = nb.math('ADD', nb.math('MULTIPLY', nb.out(grain, 'Distance'), 0.55),
                     nb.math('MULTIPLY', nb.out(grain2, 'Distance'), 0.25))
    # machined edge: the tamper chamfer leaves a rounded shoulder (bright) then a crisp gap line at the wall
    shoulder = nb.maprange(rr, 2.82, 2.88, 0.0, 1.0)
    gap = nb.maprange(rr, 2.884, 2.898, 0.0, 1.0, interp='LINEAR')
    h_puck = nb.math('ADD', nb.math('MULTIPLY', rings, 0.10), relief)
    h_puck = nb.math('SUBTRACT', h_puck, nb.math('MULTIPLY', shoulder, 0.9))
    spk = nb.n('ShaderNodeTexNoise', Scale=140.0, Detail=1.0)
    nb.link(tc, 'Object', spk, 'Vector')
    pf_ = nb.math('ADD', nb.math('MULTIPLY', gcell, 0.7), nb.math('MULTIPLY', nb.out(nz, 'Factor'), 0.3))
    col_p = nb.ramp(pf_, [(0.08, (0.005, 0.0021, 0.0008)), (0.45, (0.022, 0.0088, 0.0032)),
                          (0.85, (0.042, 0.018, 0.0068)), (0.96, (0.11, 0.058, 0.025))])
    col_p = nb.mix_rgb(gap, col_p, (0.0012, 0.0008, 0.0006))
    col = nb.mix_rgb(press, col_l, col_p)
    # the imprint shows as a SPECULAR modulation (satin bands) rather than relief
    rough_p = nb.math('ADD', 0.50, nb.math('MULTIPLY', rings, 0.09))
    rough_p = nb.math('ADD', rough_p, nb.math('MULTIPLY', nb.out(grain2, 'Distance'), 0.12))
    rough_p = nb.math('ADD', rough_p, nb.math('MULTIPLY', gap, 0.4))
    rough = nb.math('ADD', nb.math('MULTIPLY', 0.85, nb.math('SUBTRACT', 1.0, press)),
                    nb.math('MULTIPLY', rough_p, press))
    h = nb.math('ADD', nb.math('MULTIPLY', h_loose, nb.math('SUBTRACT', 1.0, press)),
                nb.math('MULTIPLY', h_puck, press))
    strength = nb.math('ADD', 0.55, nb.math('MULTIPLY', press, 0.15))
    bs = nb.n('ShaderNodeBsdfPrincipled')
    nb.t.links.new(col, C.sock(bs, 'Base Color'))
    nb.t.links.new(rough, C.sock(bs, 'Roughness'))
    nb.t.links.new(nb.math('ADD', 0.10, nb.math('MULTIPLY', press, 0.10)), C.sock(bs, 'Specular IOR Level'))
    bump = nb.n('ShaderNodeBump', Distance=0.01)
    nb.t.links.new(h, bump.inputs['Height'])
    nb.t.links.new(strength, bump.inputs['Strength'])
    nb.t.links.new(bump.outputs['Normal'], C.sock(bs, 'Normal'))
    C._finish(nb, bs)
    return m


def mat_granule():
    m, new = C._new_material('S04_Granule')
    if not new:
        return m
    nb = C.NB(m.node_tree)
    oi = nb.n('ShaderNodeObjectInfo')
    tc = nb.n('ShaderNodeTexCoord')
    nz = nb.n('ShaderNodeTexNoise', Scale=3.0, Detail=2.0)
    nb.link(tc, 'Object', nz, 'Vector')
    f = nb.math('ADD', nb.math('MULTIPLY', nb.out(oi, 'Random'), 0.75), nb.math('MULTIPLY', nb.out(nz, 'Factor'), 0.25))
    col = nb.ramp(f, [(0.05, (0.008, 0.0042, 0.0022)), (0.5, (0.024, 0.0125, 0.0062)), (0.97, (0.058, 0.031, 0.015))])
    bs = nb.n('ShaderNodeBsdfPrincipled', Roughness=0.78)
    nb.t.links.new(col, C.sock(bs, 'Base Color'))
    C.sock(bs, 'Specular IOR Level').default_value = 0.22
    C._finish(nb, bs)
    return m


# =============================================================================
# COUNTER + TAMPING STAND  (stand built in portafilter-local coordinates)
# =============================================================================
ctr = C.mesh_object('Counter', [(-120, -90, 0), (120, -90, 0), (120, 90, 0), (-120, 90, 0)], [(0, 1, 2, 3)],
                    mat_counter(), smooth=False)

stand_root = C.empty('StandRoot', size=3.0)
stand_root.matrix_world = PFM
PAD_TOP = A.PF_BODY_BOTTOM                 # -1.92: body bottom face rests on the rubber pad
PAD_H = 0.30
BLOCK_TOP = PAD_TOP - PAD_H                # -2.22
ZC = Z_COUNTER_LOCAL - 0.001               # counter in PF-local z
POCKET_R = 3.08
SLOT_W = 1.20                              # half width of the handle slot
SLOT_FLOOR = -3.30
BX0, BX1, BY0, BY1 = -6.2, 6.2, -6.6, 6.0  # block footprint (local); the slot opens toward -Y
anod = C.mat_anodized('S04_StandAnod', color=(0.030, 0.031, 0.035), rough=0.55)


def rrect(x0, y0, x1, y1, r, n=6):
    pts = []
    for (cx, cy, a0) in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        for k in range(n + 1):
            a = math.radians(a0 + 90 * k / n)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def prism_mesh(name, outline, z0, z1, mat, bevel=0.06):
    """Extrude a simple (possibly concave) polygon outline from z0 to z1 (bmesh, n-gon caps)."""
    import bmesh
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bot = [bm.verts.new((x, y, z0)) for x, y in outline]
    top = [bm.verts.new((x, y, z1)) for x, y in outline]
    n = len(outline)
    bm.faces.new(list(reversed(bot)))
    bm.faces.new(top)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((bot[i], bot[j], top[j], top[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    ob = C.link(bpy.data.objects.new(name, me))
    C.assign(ob, mat)
    if bevel:
        bv = ob.modifiers.new('Bevel', 'BEVEL')
        bv.width = bevel
        bv.segments = 3
        bv.limit_method = 'ANGLE'
        bv.angle_limit = math.radians(30)
        bv.harden_normals = True
        tr = ob.modifiers.new('Tri', 'TRIANGULATE')
        tr.min_vertices = 5
    for p in me.polygons:
        p.use_smooth = True
    return ob


def keyhole_outline(r_out_rect, r_pocket, slot_w, n_arc=96):
    """Outer rounded rectangle with a pocket + slot cut opening at the front (-Y) edge,
    as ONE simple polygon (CCW)."""
    x0, y0, x1, y1, rr = r_out_rect
    outer = rrect(x0, y0, x1, y1, rr)
    # rotate outer so it starts at the front edge, right of the slot
    a_s = math.asin(slot_w / r_pocket)
    # pocket arc from the slot's left side, around the back, to the slot's right side (clockwise)
    arc = []
    a_start = -math.pi / 2 - a_s          # left slot wall meets the circle
    a_end = -math.pi / 2 + a_s - 2 * math.pi
    for k in range(n_arc + 1):
        a = a_start + (a_end - a_start) * k / n_arc
        arc.append((r_pocket * math.cos(a), r_pocket * math.sin(a)))
    # outer contour: from (slot_w, y0) CCW around to (-slot_w, y0)
    pts = [(slot_w, y0)]
    # outer rect points (excluding the front edge between corners), CCW starting bottom-right corner
    pts += [p for p in outer if not (abs(p[1] - y0) < 1e-6 and abs(p[0]) < x1 - rr - 1e-6)]
    pts += [(-slot_w, y0)]
    pts += arc
    return pts


def mat_pad():
    """Matte black nitrile pad (C.mat_rubber's sheen read as a pale grey ring under the key)."""
    m, new = C._new_material('S04_PadRubber')
    if not new:
        return m
    nb = C.NB(m.node_tree)
    bs = nb.n('ShaderNodeBsdfPrincipled', Roughness=0.92)
    C.sock(bs, 'Base Color').default_value = (0.004, 0.004, 0.0042, 1.0)
    C.sock(bs, 'Specular IOR Level').default_value = 0.15
    C._finish(nb, bs)
    return m


# block: two prisms (lower full block up to the slot floor, upper keyhole part)
blk_lo = prism_mesh('StandBase', rrect(BX0, BY0, BX1, BY1, 1.2), ZC, SLOT_FLOOR, anod, 0.0)
blk_hi = prism_mesh('StandTop', keyhole_outline((BX0, BY0, BX1, BY1, 1.2), POCKET_R, SLOT_W), SLOT_FLOOR - 0.01,
                    BLOCK_TOP, anod, 0.07)
# a single continuous body: bevel only the outer top edges; the base keeps a chamfered bottom
bv = blk_lo.modifiers.new('Bevel', 'BEVEL')
bv.width = 0.12
bv.segments = 3
bv.limit_method = 'ANGLE'
bv.harden_normals = True
for o in (blk_lo, blk_hi):
    o.parent = stand_root
# rubber pad: a C-shaped ring (open where the handle neck leaves)
gap = math.degrees(math.asin((SLOT_W + 0.05) / 3.95)) + 2.0
pad = C.lathe('StandPad', C.round_corners([(POCKET_R, BLOCK_TOP), (3.95, BLOCK_TOP), (3.95, PAD_TOP),
                                            (POCKET_R, PAD_TOP)], [0.0, 0.06, 0.06, 0.04], 3, closed=True),
              192, mat_pad(), mat_pad(), closed=True,
              angle=360 - 2 * gap, start_angle=-90 + gap)
pad.parent = stand_root
# fasteners: four socket-head screws on the top face
for i, (sx, sy) in enumerate(((BX1 - 1.0, BY1 - 1.0), (BX0 + 1.0, BY1 - 1.0), (BX1 - 1.0, BY0 + 1.0),
                              (BX0 + 1.0, BY0 + 1.0))):
    sc = C.socket_screw(f'StandScrew{i}', d=0.55, mat=C.mat_gunmetal('S04_ScrewSteel'), loc=(sx, sy, BLOCK_TOP - 0.02))
    sc.parent = stand_root
# engraved size on the top face (right of the pocket)
eng = C.text('StandEngrave', '58', 0.55, C.mat_engrave('S04_EngraveDark', (0.008, 0.008, 0.009)),
             C.FONT_MONO_BOLD, 0.0, 'CENTER', loc=(4.6, -3.6, BLOCK_TOP + 0.002), rot=(0, 0, -90))
eng.parent = stand_root
eng2 = C.text('StandEngrave2', 'TAMP STATION  ·  58 MM', 0.2, C.mat_engrave('S04_EngraveDark'),
              C.FONT_MONO, 0.0, 'CENTER', loc=(0.0, BY1 - 0.55, BLOCK_TOP + 0.002), rot=(0, 0, 0))
eng2.parent = stand_root
bpy.data.objects.remove(eng2)

# =============================================================================
# GROUNDS MOUND  (radial grid; granules on vertices)
# =============================================================================
R_WALL = A.BASKET_R_IN
R_MESH = 2.935              # the surface edge tucks 0.015 into the basket wall (no visible gap)
SPACING = 0.021
rng = random.Random(404)
MOUND_C = Vector((0.35, 0.22))          # peak slightly off-centre (grinder chute)


def mound_z(x, y):
    d = math.hypot(x - MOUND_C.x, y - MOUND_C.y)
    r = math.hypot(x, y)
    # dome that meets the wall at ~ -0.15 (below the rolled lip)
    t = max(0.0, 1.0 - d / 3.25)
    dome = 0.96 * (t ** 1.25)
    edge = -0.16 + 0.08 * C.smoothstep(C.clamp01((R_WALL - r) / 0.6))
    z = edge + dome * C.smoothstep(C.clamp01((R_WALL - r) / 0.55))
    p = Vector((x, y, 0.0))
    z += 0.085 * noise.noise(p * 0.9 + Vector((3.1, 7.7, 1.3)))
    z += 0.045 * noise.noise(p * 2.6 + Vector((-5.0, 2.0, 9.0)))
    z += 0.020 * noise.noise(p * 7.0 + Vector((11.0, -4.0, 2.0)))
    z += 0.008 * noise.noise(p * 19.0 + Vector((1.0, 4.0, -2.0)))
    return min(z, -0.04 + 3.0 * max(0.0, R_WALL - 0.05 - r)) if r > R_WALL - 0.4 else z


verts, rings = [], []
n_rings = int(R_MESH / SPACING)
for i in range(n_rings + 1):
    r = R_MESH * i / n_rings
    n = 1 if i == 0 else max(6, int(round(2 * math.pi * r / SPACING)))
    ph = rng.random() * 2 * math.pi
    ring = []
    for k in range(n):
        if i == 0:
            x, y = 0.0, 0.0
        else:
            jr = 0.0 if i == n_rings else (rng.random() - 0.5) * 0.45 * SPACING
            ja = (rng.random() - 0.5) * 0.45 * SPACING / r if i < n_rings else 0.0
            a = ph + 2 * math.pi * k / n + ja
            x, y = (r + jr) * math.cos(a), (r + jr) * math.sin(a)
        ring.append(len(verts))
        verts.append((x, y, mound_z(x, y)))
    rings.append(ring)
faces = []
for i in range(n_rings):
    A_, B_ = rings[i], rings[i + 1]
    if len(A_) == 1:
        for k in range(len(B_)):
            faces.append((A_[0], B_[k], B_[(k + 1) % len(B_)]))
        continue
    # zipper by angle

    def ang(idx):
        x, y, _ = verts[idx]
        return math.atan2(y, x) % (2 * math.pi)
    a_s = sorted(range(len(A_)), key=lambda k: ang(A_[k]))
    b_s = sorted(range(len(B_)), key=lambda k: ang(B_[k]))
    AA = [A_[k] for k in a_s]
    BB = [B_[k] for k in b_s]
    na, nb_ = len(AA), len(BB)
    ia = ib = 0
    while ia < na or ib < nb_:
        a0, a1 = AA[ia % na], AA[(ia + 1) % na]
        b0, b1 = BB[ib % nb_], BB[(ib + 1) % nb_]
        ta = ang(a1) + (2 * math.pi if ia + 1 >= na else 0.0)
        tb = ang(b1) + (2 * math.pi if ib + 1 >= nb_ else 0.0)
        if ib >= nb_ or (ia < na and ta < tb):
            faces.append((a0, b0, a1))
            ia += 1
        else:
            faces.append((a0, b0, b1))
            ib += 1
mound = C.mesh_object('Mound', verts, faces, mat_mound(), smooth=True, sharp_angle=89.0)
me = mound.data
NV = len(me.vertices)
# per-vertex granule attributes (seeded, stable indices)
g_on = me.attributes.new('g_on', 'FLOAT', 'POINT')
g_id = me.attributes.new('g_id', 'INT', 'POINT')
g_rot = me.attributes.new('g_rot', 'FLOAT_VECTOR', 'POINT')
g_sc = me.attributes.new('g_sc', 'FLOAT', 'POINT')
g_lift = me.attributes.new('g_lift', 'FLOAT', 'POINT')
rg = random.Random(4041)
for v in me.vertices:
    r = math.hypot(v.co.x, v.co.y)
    i = v.index
    clump = rg.random() < 0.07
    g_on.data[i].value = 1.0 if r < R_WALL - 0.07 else 0.0
    g_id.data[i].value = (3 + rg.randrange(2)) if clump else rg.randrange(3)
    g_rot.data[i].vector = (rg.random() * 6.283, rg.random() * 6.283, rg.random() * 6.283)
    s = 0.013 + 0.016 * rg.random() ** 1.5
    g_sc.data[i].value = s * (2.0 + 0.9 * rg.random() if clump else 1.0)
    g_lift.data[i].value = rg.uniform(-0.25, 0.15)
mound.parent = pf['root']
mound.matrix_parent_inverse = Matrix.Identity(4)

# granule instance meshes (normalised radius ~1): 3 single grains + 2 small clumps
gcoll = bpy.data.collections.new('S04_Granules')


def grain_mesh(name, seed, clump=False):
    import bmesh
    gr = random.Random(seed)
    bm = bmesh.new()
    parts = 1 if not clump else 5
    for p in range(parts):
        mat = Matrix.Identity(4)
        res = bmesh.ops.create_icosphere(bm, subdivisions=1 if not clump else 2, radius=1.0 if not clump else 0.55)
        off = Vector((0, 0, 0)) if p == 0 else Vector((gr.uniform(-0.6, 0.6), gr.uniform(-0.6, 0.6),
                                                       gr.uniform(-0.2, 0.3)))
        ax = Vector((gr.uniform(0.7, 1.25), gr.uniform(0.7, 1.2), gr.uniform(0.55, 0.9)))
        for v in res['verts']:
            d = 1.0 + 0.28 * (gr.random() - 0.5)
            v.co = Vector((v.co.x * ax.x * d, v.co.y * ax.y * d, v.co.z * ax.z * d)) + off
    m = bpy.data.meshes.new(name)
    bm.to_mesh(m)
    bm.free()
    for poly in m.polygons:
        poly.use_smooth = clump
    ob = bpy.data.objects.new(name, m)
    gcoll.objects.link(ob)
    C.assign(ob, mat_granule())
    return ob


for k in range(3):
    grain_mesh(f'Grain{k}', 70 + k)
for k in range(2):
    grain_mesh(f'Clump{k}', 90 + k, clump=True)


def build_tamp_gn():
    ng = bpy.data.node_groups.new('S04_Tamp', 'GeometryNodeTree')
    ng.interface.new_socket(name='Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
    ng.interface.new_socket(name='Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    N = ng.nodes
    L = ng.links
    gi = N.new('NodeGroupInput')
    go = N.new('NodeGroupOutput')
    # puck level = local z of an Empty (child of the portafilter root), keyed per frame
    oinf = N.new('GeometryNodeObjectInfo')
    oinf.transform_space = 'RELATIVE'
    oinf.inputs['Object'].default_value = LEVEL_EMPTY
    lsep = N.new('ShaderNodeSeparateXYZ')
    L.new(oinf.outputs['Location'], lsep.inputs[0])
    LVL = lsep.outputs['Z']
    pos = N.new('GeometryNodeInputPosition')
    sep = N.new('ShaderNodeSeparateXYZ')
    L.new(pos.outputs[0], sep.inputs[0])
    # grounds just below the face yield upward into a soft shoulder before they flatten:
    # z = min(z0 + 0.07 * clamp(1 - (level - z0) / 0.3), level)
    dl = N.new('ShaderNodeMath')
    dl.operation = 'SUBTRACT'
    L.new(LVL, dl.inputs[0])
    L.new(sep.outputs['Z'], dl.inputs[1])
    sh = N.new('ShaderNodeMath')
    sh.operation = 'MULTIPLY_ADD'
    sh.use_clamp = True
    L.new(dl.outputs[0], sh.inputs[0])
    sh.inputs[1].default_value = -1.0 / 0.3
    sh.inputs[2].default_value = 1.0
    shz = N.new('ShaderNodeMath')
    shz.operation = 'MULTIPLY_ADD'
    L.new(sh.outputs[0], shz.inputs[0])
    shz.inputs[1].default_value = 0.07
    L.new(sep.outputs['Z'], shz.inputs[2])
    zmin = N.new('ShaderNodeMath')
    zmin.operation = 'MINIMUM'
    L.new(shz.outputs[0], zmin.inputs[0])
    L.new(LVL, zmin.inputs[1])
    comb = N.new('ShaderNodeCombineXYZ')
    L.new(sep.outputs['X'], comb.inputs['X'])
    L.new(sep.outputs['Y'], comb.inputs['Y'])
    L.new(zmin.outputs[0], comb.inputs['Z'])
    # press = clamp((z0 - level) / 0.22)
    dz = N.new('ShaderNodeMath')
    dz.operation = 'SUBTRACT'
    L.new(sep.outputs['Z'], dz.inputs[0])
    L.new(LVL, dz.inputs[1])
    pr = N.new('ShaderNodeMath')
    pr.operation = 'DIVIDE'
    pr.use_clamp = True
    L.new(dz.outputs[0], pr.inputs[0])
    pr.inputs[1].default_value = 0.22
    store = N.new('GeometryNodeStoreNamedAttribute')
    store.data_type = 'FLOAT'
    store.domain = 'POINT'
    store.inputs['Name'].default_value = 'press'
    L.new(gi.outputs['Geometry'], store.inputs['Geometry'])
    L.new(pr.outputs[0], store.inputs['Value'])
    setp = N.new('GeometryNodeSetPosition')
    L.new(store.outputs['Geometry'], setp.inputs['Geometry'])
    L.new(comb.outputs[0], setp.inputs['Position'])
    # granules
    def named(name, dtype):
        n = N.new('GeometryNodeInputNamedAttribute')
        n.data_type = dtype
        n.inputs['Name'].default_value = name
        return n
    a_on = named('g_on', 'FLOAT')
    a_id = named('g_id', 'INT')
    a_rot = named('g_rot', 'FLOAT_VECTOR')
    a_sc = named('g_sc', 'FLOAT')
    a_lift = named('g_lift', 'FLOAT')
    a_pr = named('press', 'FLOAT')
    keep = N.new('ShaderNodeMath')            # on * (press < 0.98)
    keep.operation = 'LESS_THAN'
    L.new(a_pr.outputs['Attribute'], keep.inputs[0])
    keep.inputs[1].default_value = 0.98
    sel = N.new('ShaderNodeMath')
    sel.operation = 'MULTIPLY'
    L.new(keep.outputs[0], sel.inputs[0])
    L.new(a_on.outputs['Attribute'], sel.inputs[1])
    selb = N.new('ShaderNodeMath')
    selb.operation = 'GREATER_THAN'
    L.new(sel.outputs[0], selb.inputs[0])
    selb.inputs[1].default_value = 0.5
    # scale = g_sc * (1 - press)
    inv = N.new('ShaderNodeMath')
    inv.operation = 'SUBTRACT'
    inv.inputs[0].default_value = 1.0
    L.new(a_pr.outputs['Attribute'], inv.inputs[1])
    scl = N.new('ShaderNodeMath')
    scl.operation = 'MULTIPLY'
    L.new(a_sc.outputs['Attribute'], scl.inputs[0])
    L.new(inv.outputs[0], scl.inputs[1])
    # lift the grain centre so it sits ON the surface (g_lift in grain radii)
    lift = N.new('ShaderNodeMath')
    lift.operation = 'MULTIPLY'
    L.new(scl.outputs[0], lift.inputs[0])
    L.new(a_lift.outputs['Attribute'], lift.inputs[1])
    offv = N.new('ShaderNodeCombineXYZ')
    L.new(lift.outputs[0], offv.inputs['Z'])
    pts_pos = N.new('GeometryNodeSetPosition')
    L.new(setp.outputs['Geometry'], pts_pos.inputs['Geometry'])
    L.new(offv.outputs[0], pts_pos.inputs['Offset'])
    m2p = N.new('GeometryNodeMeshToPoints')
    L.new(pts_pos.outputs['Geometry'], m2p.inputs['Mesh'])
    L.new(selb.outputs[0], m2p.inputs['Selection'])
    coll = N.new('GeometryNodeCollectionInfo')
    coll.transform_space = 'ORIGINAL'
    coll.inputs['Collection'].default_value = gcoll
    coll.inputs['Separate Children'].default_value = True
    coll.inputs['Reset Children'].default_value = True
    e2r = N.new('FunctionNodeEulerToRotation')
    L.new(a_rot.outputs['Attribute'], e2r.inputs[0])
    iop = N.new('GeometryNodeInstanceOnPoints')
    L.new(m2p.outputs['Points'], iop.inputs['Points'])
    L.new(coll.outputs[0], iop.inputs['Instance'])
    iop.inputs['Pick Instance'].default_value = True
    L.new(a_id.outputs['Attribute'], iop.inputs['Instance Index'])
    L.new(e2r.outputs[0], iop.inputs['Rotation'])
    L.new(scl.outputs[0], iop.inputs['Scale'])
    join = N.new('GeometryNodeJoinGeometry')
    L.new(setp.outputs['Geometry'], join.inputs[0])
    L.new(iop.outputs['Instances'], join.inputs[0])
    L.new(join.outputs[0], go.inputs[0])
    return ng


LEVEL_EMPTY = C.empty('PuckLevel', size=0.5)
LEVEL_EMPTY.parent = pf['root']
tamp_ng = build_tamp_gn()
gn = mound.modifiers.new('Tamp', 'NODES')
gn.node_group = tamp_ng

# =============================================================================
# TAMPER MOTION  (portafilter-local face height; the axis is the brew axis)
# =============================================================================
PEAK_Z = max(v.co.z for v in me.vertices)
Z_TOUCH = PEAK_Z + 0.03                  # face meets the top grains
Z_HI = 5.5


def hermite(p0, v0, p1, v1, f0, f1, f):
    T = f1 - f0
    t = (f - f0) / T
    h00, h10 = 2 * t ** 3 - 3 * t ** 2 + 1, t ** 3 - 2 * t ** 2 + t
    h01, h11 = -2 * t ** 3 + 3 * t ** 2, t ** 3 - t ** 2
    return h00 * p0 + h10 * T * v0 + h01 * p1 + h11 * T * v1


def face_z(f):
    """Tamper face height (PF-local z) on the brew axis."""
    if f <= F_DESC0:
        return Z_HI
    if f <= F_TOUCH:
        return hermite(Z_HI, 0.0, Z_TOUCH, -0.05, F_DESC0, F_TOUCH, f)
    if f <= F_PRESS1:
        return hermite(Z_TOUCH, -0.05, PUCK_Z, 0.0, F_TOUCH, F_PRESS1, f)
    if f <= F_LIFT0:
        return PUCK_Z
    return C.lerp(PUCK_Z, Z_UP, C.ease_in_out_sine(C.remap(f, F_LIFT0, F_LIFT1)))


def swing(f):
    """Arm rotation about the press column (deg): carries the raised tamper out of the view."""
    return SWING_DEG * C.ease_in_out_sine(C.remap(f, F_SW0, F_AWAY1))


def spring(f):
    """0 -> 1: the collar gap closes; hits the stop at F_CLICK, releases as the lift starts."""
    if f <= F_SPRING0:
        return 0.0
    if f <= F_CLICK:
        u = C.remap(f, F_SPRING0, F_CLICK)
        return u ** 1.6
    if f <= F_LIFT0 - 1:
        # hard stop: a tiny elastic settle after the click (C.damped_spring, ~0.15 mm)
        return 1.0 + 0.06 * (1.0 - C.damped_spring((f - F_CLICK) / 24.0, freq=7.0, damping=9.0))
    return 1.0 - C.smoothstep(C.remap(f, F_LIFT0 - 1, F_LIFT0 + 5))


TRAVEL = A.TAMPER_TRAVEL - 0.03     # collar stops 0.3 mm short of the base face (asset collar overlaps otherwise)


def level(f):
    """Puck level for the GN clamp: lowest face height reached so far (pure function of f)."""
    if f < F_TOUCH - 2:
        return 10.0
    if f <= F_PRESS1:
        return max(PUCK_Z, min(10.0, face_z(f)))
    return PUCK_Z


# ---- motion-control press: round column behind the stand, rotating carriage + arm, split clamp on the grip
COL_Y = 14.5                    # column axis (PF-local, behind the basket)
COL_R = 0.95
Z_UP = 7.5                      # face height after the lift
SWING_DEG = 105.0
F_SW0 = F_LIFT1 - 8
CLAMP_Z0, CLAMP_Z1 = 7.28, 7.76  # on the grip (handle-local z), above the knurled band
ARM_Z = (CLAMP_Z0 + CLAMP_Z1) / 2
COL_TOP = Z_UP + ARM_Z + 3.4
press_mat = C.mat_anodized('S04_PressAnod', color=(0.032, 0.033, 0.037), rough=0.32)
col_steel = C.mat_metal('S04_GroundSteel', (0.62, 0.62, 0.63), 0.2, 'turned', scale=0.5, axis='Z', aniso=0.5)
press_root = C.empty('PressRoot', size=2.0)
press_root.parent = stand_root
press_root.location = (0.0, COL_Y, 0.0)
# base plate on the counter, column, top cap
bp = C.lathe('PressBase', C.round_corners([(0, ZC), (3.3, ZC), (3.3, ZC + 1.1), (2.9, ZC + 1.35), (0, ZC + 1.35)],
                                          [0, 0.04, 0.08, 0.06, 0], 4), 128, press_mat)
col = C.lathe('PressColumn', C.round_corners([(0, ZC + 1.3), (COL_R, ZC + 1.3), (COL_R, COL_TOP), (0, COL_TOP)],
                                             [0, 0, 0.08, 0], 4), 96, col_steel)
cap = C.lathe('PressColCap', C.round_corners([(0, COL_TOP - 0.01), (1.25, COL_TOP - 0.01), (1.25, COL_TOP + 0.5),
                                              (0, COL_TOP + 0.5)], [0, 0.03, 0.08, 0], 4), 96, press_mat)
for o in (bp, col, cap):
    o.parent = press_root
for k in range(6):
    a = 2 * math.pi * (k + 0.5) / 6
    sc = C.socket_screw(f'PressBaseScrew{k}', d=0.42, mat=C.mat_gunmetal('S04_ScrewSteel'),
                        loc=(2.45 * math.cos(a), 2.45 * math.sin(a), ZC + 1.33))
    sc.parent = press_root
# moving carriage (rotates about and slides along the column) carrying the arm + clamp
arm_root = C.empty('PressArm', size=2.0)
arm_root.parent = press_root
car = C.tube('PressCarriage', 1.95, COL_R + 0.012, 3.2, press_mat, segments=96, chamfer=0.08, z0=ARM_Z - 1.6)
L_ARM0, L_ARM1 = -1.75, -COL_Y + 2.25        # arm along -Y (pivot-local) toward the brew axis
arm = C.box('PressArmBar', (1.15, L_ARM0 - L_ARM1, 1.5), press_mat, bevel=0.08,
            loc=(0.0, (L_ARM0 + L_ARM1) / 2, ARM_Z))
clamp = C.tube('PressClamp', 2.38, 1.895, CLAMP_Z1 - CLAMP_Z0, col_steel, segments=128, chamfer=0.04,
               z0=CLAMP_Z0, loc=(0.0, -COL_Y, 0.0))
# clamp split + pinch screws on the side facing away from the arm
for k, zz in enumerate((CLAMP_Z0 + 0.12, CLAMP_Z1 - 0.12)):
    sc = C.socket_screw(f'PressClampScrew{k}', d=0.26, mat=C.mat_gunmetal('S04_ScrewSteel'),
                        loc=(2.38, -COL_Y, zz), rot=(0, 90, 0))
    sc.parent = arm_root
lock = C.socket_screw('PressCarriageLock', d=0.5, mat=C.mat_gunmetal('S04_ScrewSteel'),
                      loc=(1.95, 0.0, ARM_Z + 0.9), rot=(0, 90, 0))
for o in (car, arm, clamp, lock):
    o.parent = arm_root
eng3 = C.text('PressEngrave', 'Z-AXIS  ·  MC-58', 0.17, C.mat_engrave('S04_EngraveLight', (0.30, 0.30, 0.31)),
              C.FONT_MONO, 0.0, 'CENTER', loc=(0.581, (L_ARM0 + L_ARM1) / 2, ARM_Z), rot=(90, 0, 90))
eng3.parent = arm_root


def arm_local(f):
    """press_root-local matrix of the moving arm (rotation about the column, height = grip height)."""
    zz = face_z(f) - TRAVEL * min(1.0, spring(f)) + 0.012 * (min(1.0, spring(f)) - spring(f)) / 0.06
    return Matrix.Translation((0, 0, zz)) @ Matrix.Rotation(math.radians(swing(f)), 4, 'Z')


C.bake_matrix(arm_root, arm_local)

tmp = A.make_tamper('Tamper')
COLW = PFM @ Matrix.Translation((0, COL_Y, 0))


def tamper_world(f):
    return (COLW @ Matrix.Rotation(math.radians(swing(f)), 4, 'Z') @ Matrix.Translation((0, -COL_Y, face_z(f)))
            @ Matrix.Rotation(math.radians(15.0), 4, 'Z'))


C.bake_matrix(tmp['root'], tamper_world)
C.bake_loc(tmp['handle'], lambda f: (0.0, 0.0, -TRAVEL * min(1.0, spring(f)) + 0.012 * (min(1.0, spring(f)) - spring(f)) / 0.06))

C.bake_loc(LEVEL_EMPTY, lambda f: (0.0, 0.0, level(f)))

# =============================================================================
# CAMERAS
# =============================================================================
CAMS = {}


def make_cam(key, lens, fstop):
    cam, tgt, foc = C.camera_rig(lens=lens, fstop=fstop)
    cam.name = f'Cam{key}'
    tgt.name = f'CamTarget{key}'
    foc.name = f'CamFocus{key}'
    CAMS[key] = (cam, tgt, foc)
    return cam, tgt, foc


def pfo(az, el, dist, center):
    """Orbit point around a world centre; az measured relative to the portafilter frame."""
    return C.orbit(center, dist, az + PF_YAW, el)


# --- A: macro low across the rim, lateral slide ---
camA, tgtA, focA = make_cam('A', 100, 22)
CA = pfw(0.2, 0.1, 0.35)


def camA_loc(f):
    u = C.ease_in_out_sine(C.remap(f, 1, F_B + 4))
    return pfo(C.lerp(-22.0, 18.0, u), C.lerp(5.0, 8.0, u), C.lerp(21.0, 15.5, u), CA)


C.bake_loc(camA, camA_loc, 1, F_B - 1)
C.bake_loc(tgtA, lambda f: CA + Vector((0, 0, 0.05)), 1, F_B - 1)


def focA_loc(f):
    """Rack focus: from the near basket lip to the mound's crest (f4 -> f30)."""
    u = C.smootherstep(C.remap(f, 4, 30))
    az = math.radians(C.lerp(-22.0, 18.0, C.ease_in_out_sine(C.remap(f, 1, F_B + 4))))
    lip = Vector((2.98 * math.cos(az), 2.98 * math.sin(az), 0.0))
    crest = Vector((0.6, 0.3, 0.55))
    return pfw(*C.lerp(tuple(lip), tuple(crest), u))


C.bake_loc(focA, focA_loc, 1, F_B - 1)

# a few loose grains settle down the near slope during the macro (deterministic paths)
settle_rng = random.Random(4077)
grain_srcs = [o for o in gcoll.objects if o.name.startswith('Grain')]


def grad_mound(x, y, h=0.01):
    return Vector(((mound_z(x + h, y) - mound_z(x - h, y)) / (2 * h), (mound_z(x, y + h) - mound_z(x, y - h)) / (2 * h)))


ROLLERS = []
for k in range(9):
    src = grain_srcs[k % len(grain_srcs)]
    ob = C.link(bpy.data.objects.new(f'SettleGrain{k}', src.data))
    ob.parent = pf['root']
    rad = settle_rng.uniform(0.055, 0.08)
    ob.scale = (rad, rad, rad)
    a0 = math.radians(settle_rng.uniform(-50, 55))
    r0 = settle_rng.uniform(0.25, 0.85)
    p0 = Vector((MOUND_C.x + r0 * math.cos(a0), MOUND_C.y + r0 * math.sin(a0)))
    fs = settle_rng.uniform(18, 38)
    dur = settle_rng.uniform(10, 18)
    dist = settle_rng.uniform(0.45, 1.1)
    # trace the downhill path once (steepest descent), then move along it with an ease-out roll
    path, q = [p0.copy()], p0.copy()
    for _ in range(60):
        g = grad_mound(q.x, q.y)
        if g.length < 1e-6:
            break
        q = q - g.normalized() * (dist / 60)
        path.append(q.copy())
    ROLLERS.append((ob, path, fs, dur, rad, settle_rng.uniform(0, 6.28)))


def roller_state(spec, f):
    ob, path, fs, dur, rad, ph = spec
    u = C.clamp01((f - fs) / dur)
    u = 1 - (1 - u) ** 2.2                       # starts rolling, slows as it settles
    i = u * (len(path) - 1)
    i0 = min(int(i), len(path) - 2)
    t = i - i0
    p = path[i0].lerp(path[i0 + 1], t)
    z = mound_z(p.x, p.y) + rad * 0.55
    roll = (u * (len(path) - 1)) * (dist_len(path) / max(1, len(path) - 1)) / rad
    return Vector((p.x, p.y, z)), roll + ph


def dist_len(path):
    return sum((path[i + 1] - path[i]).length for i in range(len(path) - 1))


for spec in ROLLERS:
    ob = spec[0]
    C.bake_loc(ob, lambda f, sp=spec: roller_state(sp, f)[0], 1, F_B)
    C.bake(ob, 'rotation_euler', lambda f, sp=spec: (roller_state(sp, f)[1], 0.4 * roller_state(sp, f)[1], 0.0), 1, F_B)
    C.hide_between(ob, lambda f: f < F_B, 1, F_B + 1)

# --- B: three-quarter low; tamper descends, touches, compresses, click ---
camB, tgtB, focB = make_cam('B', 75, 16)


def camB_u(f):
    return C.ease_in_out_sine(C.remap(f, F_B, 98)), C.ease_in_out_sine(C.remap(f, 98, F_C))


def camB_loc(f):
    u, v = camB_u(f)
    az = C.lerp(C.lerp(-110.0, -122.0, u), -126.0, v)
    el = C.lerp(C.lerp(9.0, 3.2, u), 4.5, v)
    d = C.lerp(C.lerp(47.0, 27.0, u), 23.0, v)
    return pfo(az, el, d, RIM + Vector((0, 0, C.lerp(6.5, 0.5, u))))


def tgtB_loc(f):
    u, v = camB_u(f)
    return RIM + Vector((0, 0, C.lerp(C.lerp(7.0, 0.9, u), 1.3, v)))


C.bake_loc(camB, camB_loc, F_B, F_C)
C.bake_loc(tgtB, tgtB_loc, F_B, F_C)
C.bake_loc(focB, lambda f: pfw(0, -1.2, C.lerp(4.0, 0.4, camB_u(f)[0])), F_B, F_C)

# --- C: tamper lifts away, camera cranes up to a near top-down view ---
camC, tgtC, focC = make_cam('C', 65, 11)


def camC_loc(f):
    u = C.ease_in_out_sine(C.remap(f, F_C, FRAMES - 6))
    return pfo(C.lerp(-62.0, -172.0, u), C.lerp(34.0, 78.0, u), C.lerp(36.0, 30.0, u), RIM)


C.bake_loc(camC, camC_loc, F_C, FRAMES)
C.bake_loc(tgtC, lambda f: RIM + Vector((0, 0, C.lerp(1.6, -0.6, C.ease_in_out_sine(C.remap(f, F_C, FRAMES - 6))))),
           F_C, FRAMES)
C.bake_loc(focC, lambda f: pfw(0, 0, PUCK_Z), F_C, FRAMES)

for key, f0 in (('A', 1), ('B', F_B), ('C', F_C)):
    mk = scene.timeline_markers.new(key, frame=f0)
    mk.camera = CAMS[key][0]
scene.camera = camA

# =============================================================================
# LIGHTS
# =============================================================================


def setup_of(f):
    return 'A' if f < F_B else ('B' if f < F_C else 'C')


def keyed(obj, key):
    base = obj.data.energy
    C.bake(obj.data, 'energy', lambda f: base if setup_of(f) in key else 0.0)
    C.bake(obj, 'hide_render', lambda f: setup_of(f) not in key)
    return obj


def L(name, az, el, dist, center, size, irr, k=6000, spread=180.0, keys='ABC'):
    o = C.area_light(name, tuple(pfo(az, el, dist, center)), tuple(center), size, irr, k, spread_deg=spread)
    return keyed(o, keys)


# shared rig (all setups): soft key front-left high, two cool rim strips behind, faint top
L('Key', -135, 42, 45, RIM, (26, 18), 0.9, 5600)
L('RimL', 140, 14, 40, RIM + Vector((0, 0, 2)), (1.6, 30), 3.2, 7000, 45)
L('RimR', 35, 16, 40, RIM + Vector((0, 0, 2)), (1.6, 30), 2.6, 7000, 45)
L('Top', 180, 82, 45, RIM, (30, 30), 0.18, 6000)
# A: low back strip that rims the mound's silhouette, and a grazing side light for granules
L('A_Back', 95, 13, 22, CA, (10, 1.2), 6.0, 6500, 60, 'A')
ag = L('A_Graze', -20, 9, 20, CA, (5, 3), 0.8, 5200, 90, 'A')


def agraze_loc(f):
    return pfo(C.lerp(-38.0, -5.0, C.ease_in_out_sine(C.remap(f, 1, F_B))), 9, 20, CA)


C.bake_loc(ag, agraze_loc, 1, F_B)
C.bake(ag, 'rotation_euler', lambda f: (CA - agraze_loc(f)).to_track_quat('-Z', 'Y').to_euler(), 1, F_B)
L('A_Soft', -100, 40, 25, CA, (12, 8), 0.3, 5600, 180, 'A')
L('B_Soft', -130, 45, 30, RIM, (12, 8), 0.5, 5600, 180, 'B')
glint = C.area_light('B_Glint', tuple(pfo(-160, 20, 14, RIM + Vector((0, 0, 1.7)))), tuple(RIM + Vector((0, 0, 1.7))),
                     (0.6, 3.0), 6.0, 7000, spread_deg=40)
_gE = glint.data.energy
C.bake(glint.data, 'energy', lambda f: _gE * math.exp(-max(0.0, f - F_CLICK) / 2.5) if F_CLICK <= f < F_C else 0.0)
C.bake(glint, 'hide_render', lambda f: not (F_CLICK <= f < F_C))
gcol = bpy.data.collections.new('S04_OnlyCollar')
gcol.objects.link(tmp['collar'])
glint.light_linking.receiver_collection = gcol
L('B_Mound', -150, 16, 24, RIM + Vector((0, 0, 0.3)), (8, 4), 1.4, 5600, 90, 'B')
# C: raking light across the puck surface (reveals the imprint), mirror box for the rim flange
cr = L('C_Rake', 160, 14, 28, RIM, (14, 3), 1.3, 6000, 60, 'C')
PUCKC = RIM + Vector((0, 0, PUCK_Z))


def crake_loc(f):
    # sweeps round the puck while the camera cranes: the glancing highlight travels across the satin face
    u = C.ease_in_out_sine(C.remap(f, F_C, FRAMES))
    return pfo(C.lerp(95.0, 10.0, u), C.lerp(16.0, 24.0, u), 28, PUCKC)


C.bake_loc(cr, crake_loc, F_C, FRAMES)
C.bake(cr, 'rotation_euler', lambda f: (PUCKC - crake_loc(f)).to_track_quat('-Z', 'Y').to_euler(), F_C, FRAMES)
# soft box on the mirror direction of the final top-down view: a satin sheen gradient across the puck
L('C_Sheen', 8, 62, 30, RIM + Vector((0, 0, PUCK_Z)), (9, 14), 2.2, 6000, 180, 'C')
# the stand only: a soft gradient on the slab top in C, a thin chamfer line in B
L('C_Stand', 20, 58, 40, RIM + Vector((0, 0, BLOCK_TOP)), (22, 30), 0.8, 6000, 180, 'C')
L('B_StandEdge', 120, 12, 40, RIM + Vector((0, 0, BLOCK_TOP)), (40, 1.5), 0.15, 7000, 60, 'B')

# the counter only takes the soft key / top: grazing rims would paint glossy pools on it
no_counter = bpy.data.collections.new('S04_NoCounter')
no_counter.objects.link(ctr)
no_counter.collection_objects[0].light_linking.link_state = 'EXCLUDE'
for ln in ('A_Back', 'A_Graze', 'C_Rake'):
    bpy.data.objects[ln].light_linking.receiver_collection = no_counter
# the cool rim strips are for the steel: on the grounds they bleach the brown to tan
no_cm = bpy.data.collections.new('S04_NoCounterNoMound')
no_cm.objects.link(ctr)
no_cm.objects.link(mound)
for ob in (blk_lo, blk_hi):        # its flat top mirrors the grazing strips as a white sheet
    no_cm.objects.link(ob)
for co in no_cm.collection_objects:
    co.light_linking.link_state = 'EXCLUDE'
for ln in ('RimL', 'RimR'):
    bpy.data.objects[ln].light_linking.receiver_collection = no_cm
# the big overhead soft box would mirror flat on the satin puck (milky): keep it for the metal
no_mound = bpy.data.collections.new('S04_NoMound')
no_mound.objects.link(mound)
no_mound.collection_objects[0].light_linking.link_state = 'EXCLUDE'
bpy.data.objects['Top'].light_linking.receiver_collection = no_mound
no_mound_stand = bpy.data.collections.new('S04_NoMoundStand')
for ob in (mound, blk_lo, blk_hi):
    no_mound_stand.objects.link(ob)
for co in no_mound_stand.collection_objects:
    co.light_linking.link_state = 'EXCLUDE'
bpy.data.objects['Key'].light_linking.receiver_collection = no_mound_stand
only_mound = bpy.data.collections.new('S04_OnlyMound')
only_mound.objects.link(mound)
bpy.data.objects['C_Sheen'].light_linking.receiver_collection = only_mound
bpy.data.objects['B_Mound'].light_linking.receiver_collection = only_mound
only_stand = bpy.data.collections.new('S04_OnlyStand')
for ob in (blk_lo, blk_hi):
    only_stand.objects.link(ob)
for ln in ('C_Stand', 'B_StandEdge'):
    bpy.data.objects[ln].light_linking.receiver_collection = only_stand

# =============================================================================
# EVENTS
# =============================================================================
EVENTS = [
    {"t": F_DESC0, "kind": "servo", "end": F_TOUCH, "desc": "press Z-axis lowers the tamper (slow motion-control move)",
     "intensity": 0.25},
    {"t": F_TOUCH, "kind": "thud", "desc": "tamper face touches the mound: soft crunch of grounds",
     "intensity": 0.55},
    {"t": F_TOUCH, "kind": "pour_dry", "end": F_PRESS1, "desc": "compression: grounds crunch and settle into a puck",
     "intensity": 0.2},
    {"t": F_CLICK, "kind": "click", "desc": "calibrated spring collar reaches its stop", "intensity": 0.85},
    {"t": F_LIFT0, "kind": "tick", "desc": "spring collar releases as the load comes off", "intensity": 0.3},
    {"t": F_LIFT0, "kind": "whoosh", "end": F_LIFT1, "desc": "tamper lifts away", "intensity": 0.45},
    {"t": F_SW0, "kind": "servo", "end": F_AWAY1, "desc": "press arm swings the tamper aside", "intensity": 0.3},
]

C.finalize(SHOT, args, events=EVENTS)
