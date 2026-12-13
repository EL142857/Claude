"""S06 · SERVE · 成杯  (192 frames, 8.0 s)

The result.  Calm.  The finished double espresso stands in the shared double-wall glass on a
honed slate slab; a few roasted beans lie around it and the hero bean (seed 7) leans against
the cup's foot.  Far behind, the machine's chrome group head is a soft out-of-focus shape.

    blender -b --factory-startup --python shots/s06_serve.py -- --stills 1,40,80,110,150,192

Camera (one motion-control setup)
---------------------------------
* f1-110: descending crane + orbit.  Starts almost top-down over the crema (the tiger-striped
  surface fills the frame), cranes down and swings ~40 deg around the cup while pulling back to
  a low three-quarter hero angle.  Rack focus crema -> front of the cup / hero bean.
* f110-192: settles into the hero composition with a very slow push-in.  The upper third
  (centred) stays clean black negative space for the end title (post: centre x, y = 200 px).

Lighting
--------
Low-key product rig.  A large soft top/back key gives the crema its sheen and a gradient on
the slate, two tall narrow strips behind the cup draw the vertical edge lines of the glass,
a low cool kicker rims the beans, and the background group head has its own linked lights so
it reads as a few soft chrome highlights.  Studio world baked to an equirect (cheap lookups).
"""
import math
import os
import random
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib'))
import common as C  # noqa: E402
import assets as A  # noqa: E402

SHOT, FRAMES = 's06_serve', 192
args = C.parse_args()
C.reset_scene()
scene = C.setup_scene(FRAMES, args.quality, args.samples, args.res)
SPP_FINAL = 10
if args.quality == 'final' and args.samples is None:
    # render budget: the frame is dominated by the double-wall glass + crema; OIDN at 1080p is
    # clean at 10 spp here (checked against 32 and 14)
    scene.cycles.samples = SPP_FINAL
scene.cycles.max_bounces = 12
scene.cycles.glossy_bounces = 3
scene.cycles.transmission_bounces = 12   # back light through 2 glass walls x 2 sides + the liquid
scene.cycles.transparent_max_bounces = 4
WORLD_STRENGTH = 0.35
C.setup_world(strength=WORLD_STRENGTH, rotation_deg=0.0)

# same studio panels as C.setup_world()'s default (az0, half-width, el_min, el_max, strength)
_STUDIO_PANELS = [(0, 180, 72, 90, 0.55), (-130, 22, 8, 42, 1.1), (-50, 14, 5, 30, 0.35),
                  (35, 3.0, -5, 55, 3.0), (145, 3.0, -5, 55, 3.0), (90, 30, -8, 4, 0.12)]


def world_to_image(world, res=(2048, 1024)):
    """Render budget (same trick as S01): evaluate the procedural studio panels once in numpy
    into an equirect image and look that up instead of ~80 math nodes per world sample."""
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
    img = bpy.data.images.new('S06StudioEnv', w, h, alpha=True, float_buffer=True)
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
# the dim studio world only matters in reflections (BSDF-sampled); no light sampling (~10% faster)
scene.world.cycles.sampling_method = 'NONE'

# =============================================================================
# TIMING
# =============================================================================
F_CRANE1 = 110      # crane / orbit lands on the hero angle (chime)
F_TITLE = 112       # end title starts (post)

# =============================================================================
# MATERIALS (shot-local)
# =============================================================================


def mat_slate(name='S06Slate'):
    """Honed dark slate: blue-black, fine mineral grain, faint cleavage streaks along X,
    satin sheen (roughness ~0.4) so the cup and beans leave soft reflections."""
    m, new = C._new_material(name)
    if not new:
        return m
    nb = C.NB(m.node_tree)
    tc = nb.n('ShaderNodeTexCoord')
    mp = nb.n('ShaderNodeMapping', Scale=(0.35, 1.0, 1.0))
    nb.link(tc, 'Object', mp, 'Vector')
    streak = nb.n('ShaderNodeTexNoise', Scale=3.0, Detail=5.0, Roughness=0.55, Distortion=0.6)
    nb.link(mp, 'Vector', streak, 'Vector')
    grain = nb.n('ShaderNodeTexNoise', Scale=95.0, Detail=3.0, Roughness=0.5)
    nb.link(tc, 'Object', grain, 'Vector')
    mott = nb.n('ShaderNodeTexNoise', Scale=0.25, Detail=4.0, Roughness=0.5)
    nb.link(tc, 'Object', mott, 'Vector')
    base = (0.016, 0.017, 0.019)
    col = nb.mix_rgb(nb.out(streak, 'Factor'), tuple(c * 0.85 for c in base), tuple(c * 1.2 for c in base))
    col = nb.mix_rgb(nb.maprange(nb.out(mott, 'Factor'), 0.35, 0.65, 0.0, 0.35), col, (0.030, 0.031, 0.033))
    bsdf = nb.n('ShaderNodeBsdfPrincipled')
    nb.t.links.new(col, C.sock(bsdf, 'Base Color'))
    r = nb.maprange(nb.out(streak, 'Factor'), 0.35, 0.65, 0.44, 0.54, interp='LINEAR')
    nb.t.links.new(r, C.sock(bsdf, 'Roughness'))
    C.sock(bsdf, 'Specular IOR Level').default_value = 0.45
    h = nb.math('ADD', nb.math('MULTIPLY', nb.out(grain, 'Factor'), 0.8), nb.math('MULTIPLY', nb.out(streak, 'Factor'), 0.05))
    nb.t.links.new(C._bump(nb, h, 0.05, 0.01), C.sock(bsdf, 'Normal'))
    C._finish(nb, bsdf)
    return m


def mat_crema_s06(z_top, thick, name='S06Crema'):
    """Hero crema seen from above: fine hazelnut micro-foam with a lighter golden heart,
    darker 'tiger' mottling (irregular specks drawn out slightly along the slow circular
    flow), a red-brown ring where the crema thins against the glass, micro-bubble bump and a
    few larger bubbles that collect near the wall.  No SSS (render budget).
    Works in the crema object's own coordinates (= cup-local, axis at the origin)."""
    m, new = C._new_material(name)
    if not new:
        return m
    nb = C.NB(m.node_tree)
    tc = nb.n('ShaderNodeTexCoord')
    obj = nb.out(tc, 'Object')
    sep = nb.n('ShaderNodeSeparateXYZ')
    nb.t.links.new(obj, sep.inputs[0])
    x, y = nb.out(sep, 'X'), nb.out(sep, 'Y')
    r = nb.math('SQRT', nb.math('ADD', nb.math('MULTIPLY', x, x), nb.math('MULTIPLY', y, y)))
    # gentle swirl: rotate xy by an angle that grows with r
    rot = nb.n('ShaderNodeVectorRotate', rotation_type='Z_AXIS')
    nb.t.links.new(obj, rot.inputs['Vector'])
    nb.t.links.new(nb.math('MULTIPLY', r, 0.30), C.sock(rot, 'Angle'))
    sw = rot.outputs[0]
    # colour field (low frequency) + fine foam variation
    n1 = nb.n('ShaderNodeTexNoise', Scale=0.75, Detail=6.0, Roughness=0.55, Distortion=0.35)
    nb.t.links.new(sw, n1.inputs['Vector'])
    n3 = nb.n('ShaderNodeTexNoise', Scale=5.5, Detail=8.0, Roughness=0.7, Distortion=0.2)
    nb.t.links.new(sw, n3.inputs['Vector'])
    # tiger mottling: isotropic dark blotches (cartesian, so no vortex at the centre), the
    # coordinates warped by the colour field so the specks cluster and drift like real crema
    warp = nb.n('ShaderNodeVectorMath', operation='ADD')
    nb.t.links.new(sw, warp.inputs[0])
    wv = nb.n('ShaderNodeCombineXYZ')
    nb.t.links.new(nb.math('MULTIPLY', nb.out(n1, 'Factor'), 0.6), wv.inputs[0])
    nb.t.links.new(nb.math('MULTIPLY', nb.out(n3, 'Factor'), 0.25), wv.inputs[1])
    nb.t.links.new(wv.outputs[0], warp.inputs[1])
    n2 = nb.n('ShaderNodeTexNoise', Scale=7.5, Detail=2.5, Roughness=0.55, Distortion=0.3)
    nb.t.links.new(warp.outputs[0], n2.inputs['Vector'])
    clus = nb.n('ShaderNodeTexNoise', Scale=1.1, Detail=2.0, Roughness=0.5)
    nb.t.links.new(sw, clus.inputs['Vector'])
    fleck = nb.math('MULTIPLY', nb.maprange(nb.out(n2, 'Factor'), 0.53, 0.70, 0.0, 1.0),
                    nb.maprange(nb.out(clus, 'Factor'), 0.40, 0.62, 0.15, 1.0))
    col = nb.ramp(nb.out(n1, 'Factor'), [(0.25, (0.24, 0.09, 0.025)), (0.52, (0.50, 0.26, 0.090)),
                                        (0.72, (0.62, 0.37, 0.150))])
    col = nb.mix_rgb(nb.maprange(nb.out(n3, 'Factor'), 0.3, 0.7, 0.0, 0.30), col, (0.68, 0.44, 0.20))
    # lighter golden heart, slightly off-centre
    hx = nb.math('SUBTRACT', x, 0.30)
    hy = nb.math('SUBTRACT', y, -0.20)
    hr = nb.math('SQRT', nb.math('ADD', nb.math('MULTIPLY', hx, hx), nb.math('MULTIPLY', hy, hy)))
    heart = nb.maprange(hr, 1.8, 0.1, 0.0, 0.30)
    col = nb.mix_rgb(heart, col, (0.70, 0.46, 0.21))
    # red-brown ring where the crema thins at the glass
    rim = nb.maprange(r, 1.85, 2.56, 0.0, 0.85)
    col = nb.mix_rgb(rim, col, (0.20, 0.080, 0.025))
    col = nb.mix_rgb(nb.math('MULTIPLY', fleck, 0.75), col, (0.20, 0.078, 0.020))
    # side wall seen through the glass: fresh crema grades from pale hazelnut at the top to a
    # dark red-brown that melts into the body (no hard line at the bottom)
    depth = nb.math('SUBTRACT', z_top, nb.out(sep, 'Z'))
    dz = nb.maprange(depth, 0.0, thick, 0.0, 1.0, interp='LINEAR')
    side = nb.maprange(depth, 0.005, 0.03, 0.0, 1.0)            # 0 on the top surface
    grad = nb.ramp(dz, [(0.0, (0.70, 0.47, 0.23)), (0.40, (0.54, 0.30, 0.115)), (0.75, (0.22, 0.085, 0.025)),
                        (1.0, (0.035, 0.012, 0.004))])
    grad = nb.mix_rgb(nb.maprange(nb.out(n3, 'Factor'), 0.3, 0.7, 0.0, 0.25), grad, (0.17, 0.065, 0.02))
    col = nb.mix_rgb(side, col, grad)
    bsdf = nb.n('ShaderNodeBsdfPrincipled', Roughness=0.42)
    nb.t.links.new(col, C.sock(bsdf, 'Base Color'))
    C.sock(bsdf, 'Coat Weight').default_value = 0.35
    C.sock(bsdf, 'Coat Roughness').default_value = 0.10
    # micro foam + larger bubbles that collect near the wall
    vb = nb.n('ShaderNodeTexVoronoi', Scale=85.0)
    nb.t.links.new(obj, vb.inputs['Vector'])
    vb2 = nb.n('ShaderNodeTexVoronoi', Scale=16.0, Randomness=1.0)
    nb.t.links.new(obj, vb2.inputs['Vector'])
    near_wall = nb.maprange(r, 1.6, 2.4, 0.0, 1.0)
    big = nb.math('MULTIPLY', nb.maprange(nb.out(vb2, 'Distance'), 0.0, 0.10, -1.0, 0.0), near_wall)
    hgt = nb.math('ADD', nb.math('MULTIPLY', nb.out(vb, 'Distance'), 0.5), nb.math('MULTIPLY', big, 0.6))
    hgt = nb.math('ADD', hgt, nb.math('MULTIPLY', nb.out(n3, 'Factor'), 0.3))
    # very fine micro-bubbles on the top and against the glass
    vb3 = nb.n('ShaderNodeTexVoronoi', Scale=220.0)
    nb.t.links.new(obj, vb3.inputs['Vector'])
    hgt = nb.math('ADD', hgt, nb.math('MULTIPLY', nb.out(vb3, 'Distance'), 0.35))
    nb.t.links.new(C._bump(nb, hgt, 0.25, 0.012), C.sock(bsdf, 'Normal'))
    C._finish(nb, bsdf)
    return m


def mat_espresso_body(z_top, name='S06EspressoBody'):
    """Opaque stand-in for the absorbing espresso (render budget) that keeps the one thing the
    real shader shows through the glass: a thin amber-brown glow just under the crema that
    fades to near-black within a few mm.  Glossy, no transmission."""
    m, new = C._new_material(name)
    if not new:
        return m
    nb = C.NB(m.node_tree)
    tc = nb.n('ShaderNodeTexCoord')
    sep = nb.n('ShaderNodeSeparateXYZ')
    nb.link(tc, 'Object', sep, 'Vector')
    depth = nb.math('SUBTRACT', z_top, nb.out(sep, 'Z'))
    t = nb.maprange(depth, 0.0, 0.55, 0.0, 1.0)
    col = nb.mix_rgb(t, (0.085, 0.034, 0.010), (0.009, 0.004, 0.0018))
    bsdf = nb.n('ShaderNodeBsdfPrincipled', Roughness=0.04)
    nb.t.links.new(col, C.sock(bsdf, 'Base Color'))
    C._finish(nb, bsdf)
    return m


def mat_espresso_liquid(z_top, name='S06EspressoLiquid'):
    """Real liquid: clear glossy surface + Beer-Lambert absorption tuned deep ruby-brown.
    Bulk (5 cm) is near-black; thin paths at the edges of the bowl and just under the crema
    let the back light through as a warm ruby / amber glow.  Absorption per cm (R, G, B) =
    DENS * (1 - colour): ~1.3 / 2.8 / 3.2 -> 1 cm transmits 27 % red, 6 % green."""
    m, new = C._new_material(name)
    if not new:
        return m
    nb = C.NB(m.node_tree)
    bsdf = nb.n('ShaderNodeBsdfPrincipled', Roughness=0.02, IOR=1.34)
    C.sock(bsdf, 'Base Color').default_value = (1.0, 0.92, 0.85, 1.0)
    C.sock(bsdf, 'Transmission Weight').default_value = 1.0
    vol = nb.n('ShaderNodeVolumeAbsorption', Density=1.8)
    C.sock(vol, 'Color').default_value = (0.60, 0.16, 0.035, 1.0)
    out = nb.n('ShaderNodeOutputMaterial', target='ALL')
    nb.link(bsdf, 0, out, 'Surface')
    nb.link(vol, 0, out, 'Volume')
    return m


M_SLATE = mat_slate()
M_COUNTER = C.mat_powdercoat('S06Counter', color=(0.010, 0.010, 0.011), rough=0.55)
M_CHROME = C.mat_metal('S06Chrome', (0.90, 0.90, 0.91), 0.06, 'plain')
M_GH_TURN = C.mat_metal('S06GroupTurned', (0.82, 0.82, 0.83), 0.16, 'turned', scale=1.0)
M_PANEL = C.mat_metal('S06Panel', (0.30, 0.30, 0.31), 0.32, 'brushed', aniso=0.6)
M_BLACK = C.mat_powdercoat('S06MachineBlack', color=(0.008, 0.008, 0.009), rough=0.45)
M_KNOB = C.mat_paint('S06Bakelite', color=(0.012, 0.011, 0.011), rough=0.22, coat=0.6)
M_SCREW = C.mat_metal('S06Screw', (0.06, 0.062, 0.066), 0.28, 'turned', scale=4.0)

# =============================================================================
# SET: slate slab on a dark counter
# =============================================================================
SLAB_T = 3.0     # slate counter top at z = 0 (built after the background is placed, see below)

# =============================================================================
# CUP + ESPRESSO (shared props)
# =============================================================================
CUP_MARK_ANGLE = -62.0
cup = A.make_glass_cup('GlassCup', loc=(0, 0, 0), rot=(0, 0, 0), scale_marks=True, mark_angle=CUP_MARK_ANGLE)
LEVEL, CREMA = 0.80, 0.80
ESPRESSO_VOLUME = True     # transmissive + absorbing body (False: opaque stand-in, cheaper)
liq = A.make_cup_liquid(cup, LEVEL, crema=CREMA, bulk_opaque=True)
liq['body'].data.materials.clear()
SURF_Z_BODY = A.CUP_INNER_FLOOR + LEVEL * (A.CUP_FILL_TOP - A.CUP_INNER_FLOOR) - CREMA
liq['body'].data.materials.append(mat_espresso_liquid(SURF_Z_BODY) if ESPRESSO_VOLUME else mat_espresso_body(SURF_Z_BODY))
liq['crema'].data.materials.clear()
liq['crema'].data.materials.append(mat_crema_s06(liq['surface_z'], CREMA))
# Double-wall optics (assets note): seen from above the rim, total internal reflection across the
# air gap shows a mirrored second crema band on the far wall / thick rim.  That copy is a
# reflection; the real crema seen through the glass is transmission.  Hiding the crema from
# glossy rays removes the ghost band and keeps the true view.
liq['crema'].visible_glossy = False
SURF_Z = liq['surface_z']
print(f'[s06] liquid surface z={SURF_Z:.3f}  volume {cup["volume_ml"](LEVEL):.1f} ml')
# the crema drifts very slowly (a few degrees over the shot): the surface is alive, not frozen
C.bake_rot(liq['crema'], lambda f: (0, 0, -7.0 * (f - 1) / (FRAMES - 1)))

# outer profile of the cup (for bean contact): same construction as assets._cup_section()
_r_rim_o = A._cup_outer_r(A.CUP_FILL_TOP)
_OUTER = C.round_corners([(0, 0.05), (2.1, 0.0), (2.96, 0.0), (3.12, 1.0), (_r_rim_o, A.CUP_FILL_TOP)],
                         [0, 0.0, 0.55, 0.8, 0], segments=12)
_OUT_RZ = sorted([(r, z) for r, z in _OUTER if r >= 2.1], key=lambda p: p[1])


def cup_outer_r(z):
    if z <= _OUT_RZ[0][1]:
        return _OUT_RZ[0][0]
    for (r0, z0), (r1, z1) in zip(_OUT_RZ, _OUT_RZ[1:]):
        if z0 <= z <= z1:
            return r0 + (r1 - r0) * (z - z0) / max(1e-9, z1 - z0)
    return _OUT_RZ[-1][0]


# =============================================================================
# BEANS
# =============================================================================
ROAST = 0.8


def bean_points(obj):
    """Local vertex coords of the bean in its roasted (swollen) shape."""
    kb = obj.data.shape_keys.key_blocks['Roasted']
    co = np.empty(len(kb.data) * 3, dtype=np.float64)
    kb.data.foreach_get('co', co)
    return co.reshape(-1, 3)


def rot_matrix(yaw, pitch=0.0, roll=0.0):
    return (Matrix.Rotation(math.radians(yaw), 3, 'Z') @ Matrix.Rotation(math.radians(pitch), 3, 'Y')
            @ Matrix.Rotation(math.radians(roll), 3, 'X'))


def rest_on_table(obj, xy, yaw, roll):
    """Bean lying on the slab (z=0): roll 0 = crease down (rests on its flat face),
    180 = crease up.  Origin placed so the lowest vertex just touches z = 0."""
    R = rot_matrix(yaw, 0.0, roll)
    P = bean_points(obj) @ np.array(R).T
    obj.rotation_euler = R.to_euler('XYZ')
    obj.location = (xy[0], xy[1], -float(P[:, 2].min()) + 0.002)
    return P + np.array(obj.location)


def lean_on_cup(obj, az_deg, pitch, roll, yaw_off=0.0):
    """Hero bean leaning against the cup's foot: the long axis points (roughly) at the cup axis
    and is tilted up by `pitch`; the outer tip rests on the slab and the inner end on the
    rounded heel of the glass.  Solved by bisection on the radial distance."""
    yaw = az_deg + 180.0 + yaw_off
    R = rot_matrix(yaw, -pitch, roll)
    P0 = bean_points(obj) @ np.array(R).T
    dz = -float(P0[:, 2].min()) + 0.002
    d = np.array([math.cos(math.radians(az_deg)), math.sin(math.radians(az_deg)), 0.0])

    def gap(dist):
        P = P0 + d * dist + np.array([0, 0, dz])
        rr = np.sqrt(P[:, 0] ** 2 + P[:, 1] ** 2)
        need = np.array([cup_outer_r(z) for z in P[:, 2]])
        return float((rr - need).min())
    lo, hi = 2.0, 8.0
    for _ in range(40):
        mid = (lo + hi) / 2
        if gap(mid) < 0.003:
            lo = mid
        else:
            hi = mid
    obj.rotation_euler = R.to_euler('XYZ')
    obj.location = tuple(d * hi + np.array([0, 0, dz]))
    return P0 + d * hi + np.array([0, 0, dz])


HERO_AZ = -70.0
hero = C.make_bean('HeroBean', seed=7, detail='hero', roast=ROAST)
C.set_roast(hero, ROAST)
hero_pts = lean_on_cup(hero, HERO_AZ, pitch=30.0, roll=80.0, yaw_off=25.0)
HERO_C = Vector(hero_pts.mean(0))
print(f'[s06] hero bean at {tuple(round(c, 3) for c in hero.location)}  centre {HERO_C}')

# a few roasted beans scattered on the slab (front right + one behind for depth)
BEAN_SPOTS = [  # (x, y, yaw, roll, seed)
    (5.6, -3.9, 38.0, 180.0, 21),
    (7.2, -1.6, 112.0, 0.0, 22),
    (4.3, -6.3, -20.0, 0.0, 23),
    (8.9, -5.0, 70.0, 180.0, 24),
    (-3.4, 6.8, 140.0, 180.0, 25),
]
beans = [hero]
for i, (x, y, yaw, roll, seed) in enumerate(BEAN_SPOTS):
    b = C.make_bean(f'Bean{i}', seed=seed, detail='high', roast=ROAST + 0.03 * ((seed % 3) - 1))
    C.set_roast(b, b['roast'])
    rest_on_table(b, (x, y), yaw, roll)
    beans.append(b)

# =============================================================================
# CAMERA: descending crane + orbit (f1-110), then a slow push (f110-192)
# =============================================================================
LENS = 50.0
CREMA_C = Vector((0.0, 0.0, SURF_Z))
T_HERO = Vector((0.5, 0.0, 5.3))            # aim point of the hero composition (above the rim: title space)


def cam_pose(f):
    u = C.ease_in_out_sine(C.remap(f, 1, F_CRANE1))
    k = C.smootherstep(C.remap(f, 1, F_CRANE1))
    az = C.lerp(-150.0, -106.0, u)
    # the descent is already under way at f1 (eased from a virtual start at f-14)
    e0 = C.ease_in_out_sine(C.remap(1, -14, F_CRANE1))
    g = (C.ease_in_out_sine(C.remap(f, -14, F_CRANE1)) - e0) / (1.0 - e0)
    el = C.lerp(82.0, 10.0, g)
    dist = math.exp(C.lerp(math.log(19.0), math.log(38.0), k))
    tgt = Vector(C.lerp(CREMA_C, T_HERO, C.smoothstep(C.remap(f, 10, F_CRANE1))))
    # f110-192: very slow push-in, still easing
    p = C.ease_in_out_sine(C.remap(f, F_CRANE1 - 20, FRAMES + 30))
    dist *= 1.0 - 0.13 * p
    el -= 0.6 * p
    cam = tgt + Vector((math.cos(math.radians(az)) * math.cos(math.radians(el)),
                        math.sin(math.radians(az)) * math.cos(math.radians(el)), math.sin(math.radians(el)))) * dist
    return cam, tgt


def view_ray(f, fx, fy):
    """World ray through the frame point (fx, fy) = fractions from the top-left corner."""
    c, t = cam_pose(f)
    fw = (t - c).normalized()
    rt = fw.cross(Vector((0, 0, 1))).normalized()
    up = rt.cross(fw)
    sw = 36.0
    sh = sw * scene.render.resolution_y / scene.render.resolution_x
    return c, (fw + rt * ((fx - 0.5) * sw / LENS) + up * ((0.5 - fy) * sh / LENS)).normalized()


FOCUS_END = Vector((0.6, -2.6, 3.2))     # front surface of the cup, next to the hero bean


def focus_loc(f):
    r = C.smootherstep(C.remap(f, 30, 105))
    return Vector(C.lerp(CREMA_C + Vector((0, 0, 0.05)), FOCUS_END, r))


cam, tgt, foc = C.camera_rig(loc=cam_pose(1)[0], target=cam_pose(1)[1], lens=LENS, fstop=8)
cam.name = 'CamServe'
C.bake_loc(cam, lambda f: cam_pose(f)[0])
C.bake_loc(tgt, lambda f: cam_pose(f)[1])
C.bake_loc(foc, focus_loc)
C.bake(cam.data.dof, 'aperture_fstop', lambda f: C.lerp(7.0, 9.0, C.smoothstep(C.remap(f, 40, 110))) / 100.0)
mk = scene.timeline_markers.new('A_serve', frame=1)
mk.camera = cam
scene.camera = cam

# =============================================================================
# BACKGROUND: simplified chrome group head on the machine, far behind (defocused)
# Placed by projection so that in the hero frame it sits in the upper-left corner,
# outside the centred end-title block.
# =============================================================================
_c, _d = view_ray(FRAMES, 0.19, 0.24)
_t = 175.0
GH = _c + _d * _t - Vector((0, 0, 6.0))      # group head axis point (bottom of the bayonet ring)
print(f'[s06] group head at {tuple(round(v, 1) for v in GH)}  ({_t:.0f} cm from the camera)')
TRAY_TOP = GH.z - 10.0                 # drip tray grate top (cup clearance under the group head)
# Two-level bar: the slate serving counter (top z = 0) ends in a chamfered edge in front of the
# machine, which stands on a lower back bar (blurred, so only the silhouette reads).
BAR_Z = min(0.0, TRAY_TOP - 2.2)
SLAB_BACK = GH.y - 16.0 if BAR_Z < -0.5 else GH.y + 60.0
counter = C.box('SlateCounter', (300.0, SLAB_BACK + 60.0, SLAB_T), M_SLATE, bevel=0.2, segments=3,
                loc=(0.0, (SLAB_BACK - 60.0) / 2, -SLAB_T / 2))
backbar = C.box('BackBar', (300.0, 120.0, 4.0), M_BLACK, bevel=0.3, loc=(0.0, SLAB_BACK + 60.5, BAR_Z - 2.0))
print(f'[s06] tray top {TRAY_TOP:.1f}, back bar z {BAR_Z:.1f}, slate ends at y={SLAB_BACK:.1f}')
machine = C.box('MachineBody', (80.0, 40.0, 70.0), M_BLACK, bevel=0.8,
                loc=(GH.x + 8.0, GH.y + 30.0, BAR_Z + 35.0))
front_y = GH.y + 10.0
panel = C.box('MachinePanel', (60.0, 0.6, 30.0), M_PANEL, bevel=0.2,
              loc=(GH.x + 6.0, front_y - 0.3, GH.z + 18.0))
# group head body (E61-like bell), chrome
gh_prof = C.round_corners([(0.0, 0.0), (3.0, 0.0), (3.3, 0.25), (3.3, 1.2), (4.3, 1.3), (4.4, 2.1), (3.6, 2.3),
                           (3.8, 4.2), (5.0, 6.2), (5.1, 8.2), (4.2, 9.6), (2.6, 10.2), (2.6, 13.0), (0.0, 13.0)],
                          [0, 0.1, 0.08, 0.08, 0.1, 0.1, 0.2, 0.5, 0.6, 0.5, 0.3, 0.2, 0.1, 0], 4)
gh = C.lathe('GroupHead', gh_prof, 96, M_CHROME, loc=tuple(GH))
neck = C.cylinder('GroupNeck', 2.2, front_y - (GH.y + 2.0), M_CHROME, segments=64, chamfer=0.15,
                  loc=(GH.x, GH.y + 2.0, GH.z + 6.6), rot=(-90, 0, 0))
cap = C.cylinder('GroupCap', 2.0, 2.2, M_GH_TURN, segments=64, chamfer=0.2, loc=(GH.x, GH.y, GH.z + 13.0))
lever_piv = C.cylinder('LeverPivot', 0.6, 3.0, M_CHROME, segments=32, chamfer=0.1,
                       loc=(GH.x - 1.5, GH.y, GH.z + 15.6), rot=(0, 90, 0))
lever = C.cylinder('LeverArm', 0.35, 9.0, M_CHROME, segments=24, chamfer=0.05,
                   loc=(GH.x, GH.y, GH.z + 15.6), rot=(-90 + 25, 0, 0))
knob = C.lathe('LeverKnob', [(0, -1.3), (0.9, -1.1), (1.25, 0.0), (0.9, 1.1), (0, 1.3)], 32, M_KNOB)
arm_dir = (Matrix.Rotation(math.radians(-90 + 25), 3, 'X') @ Vector((0, 0, 1)))
knob.location = Vector((GH.x, GH.y, GH.z + 15.6)) + arm_dir * 9.4
knob.rotation_euler = arm_dir.to_track_quat('Z', 'Y').to_euler()
scr = C.socket_screw('GHScrew', d=0.7, mat=M_SCREW, loc=(GH.x, GH.y, GH.z + 0.0), rot=(180, 0, 0))
C.polar_array(scr, 6, radius=2.2, axis_center=(GH.x, GH.y, GH.z))
# drip tray + slotted grate under the group head
tray = C.box('DripTray', (26.0, 18.0, 2.2), M_PANEL, bevel=0.3, loc=(GH.x, GH.y - 2.0, TRAY_TOP - 1.1))
for k in range(9):
    C.box(f'TraySlot{k}', (22.0, 0.55, 0.3), M_BLACK, bevel=0.05,
          loc=(GH.x, GH.y - 2.0 - 7.2 + 1.8 * k, TRAY_TOP + 0.02))
bg_objs = [machine, panel, gh, neck, cap, lever_piv, lever, knob, tray] + \
    [o for o in bpy.data.objects if o.name.startswith('GHScrew') or o.name.startswith('TraySlot')]

# =============================================================================
# LIGHTS
# =============================================================================
CC = Vector((0.0, 0.0, 3.3))     # cup centre
BEHIND = 74.0                    # azimuth straight behind the cup as seen from the hero camera


def coll(name, objs, exclude=False):
    c = bpy.data.collections.new(name)
    for o in objs:
        c.objects.link(o)
    if exclude:
        for co in c.collection_objects:
            co.light_linking.link_state = 'EXCLUDE'
    return c


NO_SLATE = coll('S06AllButSlate', [counter], exclude=True)
SLATE_ONLY = coll('S06SlateOnly', [counter])
BEANS_ONLY = coll('S06BeansOnly', beans)
CREMA_ONLY = coll('S06CremaOnly', [liq['crema']])
BG_ONLY = coll('S06Background', bg_objs)

# big soft key: high, behind-left -> crema sheen, top of the glass, bean highlights
key = C.area_light('Key', CC + C.orbit((0, 0, 0), 55, 125, 58), CC, (30, 20), 0.6, 5600)
key.light_linking.receiver_collection = NO_SLATE
# soft top fill for the crema colour in the top-down opening
top = C.area_light('Top', CC + C.orbit((0, 0, 0), 50, -130, 70), CC, (26, 26), 0.22, 5600)
top.light_linking.receiver_collection = NO_SLATE
# glass strips: tall narrow soft boxes behind the cup -> vertical edge lines on the glass
stripL = C.area_light('StripL', CC + C.orbit((0, 0, 0), 19, BEHIND + 50, 8), CC, (1.6, 18), 2.6, 7000, spread_deg=40)
stripR = C.area_light('StripR', CC + C.orbit((0, 0, 0), 19, BEHIND - 48, 6), CC, (1.6, 18), 2.6, 7000, spread_deg=40)
stripL.light_linking.receiver_collection = NO_SLATE
stripR.light_linking.receiver_collection = NO_SLATE
# one vertical soft strip front-left: its reflection runs down the near glass wall
GLASS_ONLY = coll('S06GlassOnly', [cup['glass']])
gspec = C.area_light('GlassSpec', CC + C.orbit((0, 0, 0), 26, -172, 8), CC, (1.2, 40), 0.35, 6500, spread_deg=50)
gspec.light_linking.receiver_collection = GLASS_ONLY
# warmth for the payoff: a warm (3200 K) rim/kicker from behind-right on the glass and the
# liquid, and a small warm panel low behind the cup that the camera sees THROUGH the
# espresso (transmission) -> the thin edges of the body glow ruby / amber against it
CUP_COLL = coll('S06CupAndLiquid', [cup['glass'], liq['body']])
wrim = C.area_light('WarmRim', CC + C.orbit((0, 0, 0), 22, BEHIND - 38, 10), CC, (2.5, 14), 2.2, 3200,
                    spread_deg=45)
wrim.light_linking.receiver_collection = CUP_COLL
# rays through the liquid leave the back of the cup heading DOWN onto the slate a few cm
# behind it, so the warm source the espresso glows against is a pool on the slate there
wpool = C.area_light('WarmPool', CC + Vector((-3, 14, 22)), Vector((0.5, 9.0, 0.0)), (7, 7), 1.3, 3000)
wpool.light_linking.receiver_collection = SLATE_ONLY
# the warm pool belongs to the ending: it fades in during the descent (keyed per frame), so the
# top-down opening keeps its blue-black slate
_wp_e = wpool.data.energy
C.bake(wpool.data, 'energy', lambda f: _wp_e * C.smoothstep(C.remap(f, 45, 92)))
# the slate: a big soft source far behind and low -> one soft sheen band on the honed
# surface right behind the cup (the glass and beans read against it); nothing else lit
glow = C.area_light('SlateGlow', CC + C.orbit((0, 0, 0), 90, BEHIND + 2, 9), CC + Vector((0, 8, -3.3)), (40, 12),
                    0.20, 4300)
glow.light_linking.receiver_collection = SLATE_ONLY
pool = C.area_light('SlatePool', CC + Vector((-6, -4, 60)), CC + Vector((0, 0, -3.3)), (70, 70), 0.85, 5600)
pool.light_linking.receiver_collection = SLATE_ONLY
# low cool kicker from behind-right: rims the beans only
kick = C.area_light('Kicker', Vector((24, 18, 2.5)), Vector((5, -3, 0.4)), (1.2, 14), 1.6, 7000, spread_deg=35)
kick.light_linking.receiver_collection = BEANS_ONLY
# soft warm-neutral key on the beans from camera-left (their glossy roast oil shows)
bkey = C.area_light('BeanKey', HERO_C + C.orbit((0, 0, 0), 30, -150, 35), HERO_C, (10, 10), 0.9, 5200)
bkey.light_linking.receiver_collection = BEANS_ONLY
# crema glint: a small soft box near the mirror direction of the opening top-down view;
# linked to the crema only, it puts a soft wet window highlight on the foam
glint = C.area_light('CremaGlint', CREMA_C + C.orbit((0, 0, 0), 30, 30, 74), CREMA_C, (5.0, 3.0), 0.08, 6000)
glint.light_linking.receiver_collection = CREMA_ONLY
# weak front fill
fill = C.area_light('Fill', CC + C.orbit((0, 0, 0), 50, -70, 18), CC, (20, 20), 0.05, 5000)
fill.light_linking.receiver_collection = NO_SLATE
# background group head: its own soft lights (linked) -> a few chrome highlights in the bokeh
ghk = C.area_light('GH_Key', GH + Vector((-30, -25, 30)), GH + Vector((0, 0, 6)), (20, 14), 0.3, 6000)
ghr = C.area_light('GH_Rim', GH + Vector((22, -10, 12)), GH + Vector((0, 0, 6)), (2, 24), 0.7, 7000, spread_deg=40)
GH_CHROME = coll('S06GroupChrome', [gh, neck, cap, lever_piv, lever, knob])
ghk.light_linking.receiver_collection = GH_CHROME
ghr.light_linking.receiver_collection = GH_CHROME

# =============================================================================
# EVENTS
# =============================================================================
EVENTS = [
    {"t": 1, "kind": "impact", "desc": "low resonant impact under the opening top-down view of the crema",
     "intensity": 0.35},
    {"t": F_CRANE1, "kind": "chime", "desc": "soft chime: camera settles on the hero composition",
     "intensity": 0.5},
]

C.finalize(SHOT, args, events=EVENTS)
