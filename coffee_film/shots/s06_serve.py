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
    mp = nb.n('ShaderNodeMapping', Scale=(0.18, 1.0, 1.0))
    nb.link(tc, 'Object', mp, 'Vector')
    streak = nb.n('ShaderNodeTexNoise', Scale=1.6, Detail=8.0, Roughness=0.62, Distortion=0.25)
    nb.link(mp, 'Vector', streak, 'Vector')
    grain = nb.n('ShaderNodeTexNoise', Scale=95.0, Detail=3.0, Roughness=0.5)
    nb.link(tc, 'Object', grain, 'Vector')
    mott = nb.n('ShaderNodeTexNoise', Scale=0.25, Detail=4.0, Roughness=0.5)
    nb.link(tc, 'Object', mott, 'Vector')
    base = (0.013, 0.014, 0.016)
    col = nb.mix_rgb(nb.out(streak, 'Factor'), tuple(c * 0.75 for c in base), tuple(c * 1.35 for c in base))
    col = nb.mix_rgb(nb.maprange(nb.out(mott, 'Factor'), 0.35, 0.65, 0.0, 0.35), col, (0.030, 0.031, 0.033))
    bsdf = nb.n('ShaderNodeBsdfPrincipled')
    nb.t.links.new(col, C.sock(bsdf, 'Base Color'))
    r = nb.maprange(nb.out(streak, 'Factor'), 0.35, 0.65, 0.42, 0.58, interp='LINEAR')
    nb.t.links.new(r, C.sock(bsdf, 'Roughness'))
    C.sock(bsdf, 'Specular IOR Level').default_value = 0.45
    h = nb.math('ADD', nb.math('MULTIPLY', nb.out(grain, 'Factor'), 0.6), nb.math('MULTIPLY', nb.out(streak, 'Factor'), 0.4))
    nb.t.links.new(C._bump(nb, h, 0.06, 0.01), C.sock(bsdf, 'Normal'))
    C._finish(nb, bsdf)
    return m


def mat_crema_s06(name='S06Crema'):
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
    # tiger mottling: polar coords, mildly stretched along the tangent
    sw_sep = nb.n('ShaderNodeSeparateXYZ')
    nb.t.links.new(sw, sw_sep.inputs[0])
    ang = nb.math('ARCTAN2', nb.out(sw_sep, 'Y'), nb.out(sw_sep, 'X'))
    pol = nb.n('ShaderNodeCombineXYZ')
    nb.t.links.new(nb.math('MULTIPLY', r, 7.0), pol.inputs[0])
    nb.t.links.new(nb.math('MULTIPLY', nb.math('MULTIPLY', ang, r), 2.8), pol.inputs[1])
    nb.t.links.new(nb.math('MULTIPLY', nb.out(n1, 'Factor'), 2.0), pol.inputs[2])
    n2 = nb.n('ShaderNodeTexNoise', Scale=1.0, Detail=7.0, Roughness=0.7, Distortion=0.6)
    nb.t.links.new(pol.outputs[0], n2.inputs['Vector'])
    fleck = nb.maprange(nb.out(n2, 'Factor'), 0.57, 0.68, 0.0, 1.0)
    col = nb.ramp(nb.out(n1, 'Factor'), [(0.30, (0.34, 0.165, 0.060)), (0.52, (0.50, 0.285, 0.115)),
                                        (0.72, (0.62, 0.39, 0.175))])
    col = nb.mix_rgb(nb.maprange(nb.out(n3, 'Factor'), 0.3, 0.7, 0.0, 0.35), col, (0.70, 0.48, 0.25))
    # lighter golden heart, slightly off-centre
    hx = nb.math('SUBTRACT', x, 0.30)
    hy = nb.math('SUBTRACT', y, -0.20)
    hr = nb.math('SQRT', nb.math('ADD', nb.math('MULTIPLY', hx, hx), nb.math('MULTIPLY', hy, hy)))
    heart = nb.maprange(hr, 1.7, 0.1, 0.0, 0.40)
    col = nb.mix_rgb(heart, col, (0.72, 0.50, 0.27))
    # red-brown ring where the crema thins at the glass
    rim = nb.maprange(r, 1.85, 2.56, 0.0, 0.85)
    col = nb.mix_rgb(rim, col, (0.20, 0.080, 0.025))
    col = nb.mix_rgb(nb.math('MULTIPLY', fleck, 0.70), col, (0.17, 0.070, 0.022))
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
    nb.t.links.new(C._bump(nb, hgt, 0.25, 0.006), C.sock(bsdf, 'Normal'))
    C._finish(nb, bsdf)
    return m


M_SLATE = mat_slate()
M_COUNTER = C.mat_powdercoat('S06Counter', color=(0.010, 0.010, 0.011), rough=0.55)
M_CHROME = C.mat_metal('S06Chrome', (0.90, 0.90, 0.91), 0.06, 'plain')
M_GH_TURN = C.mat_metal('S06GroupTurned', (0.82, 0.82, 0.83), 0.16, 'turned', scale=1.0)
M_PANEL = C.mat_metal('S06Panel', (0.62, 0.62, 0.63), 0.28, 'brushed', aniso=0.6)
M_BLACK = C.mat_powdercoat('S06MachineBlack', color=(0.008, 0.008, 0.009), rough=0.45)
M_KNOB = C.mat_paint('S06Bakelite', color=(0.012, 0.011, 0.011), rough=0.22, coat=0.6)
M_SCREW = C.mat_metal('S06Screw', (0.06, 0.062, 0.066), 0.28, 'turned', scale=4.0)

# =============================================================================
# SET: slate slab on a dark counter
# =============================================================================
SLAB_T = 3.0
counter = C.box('SlateCounter', (300.0, 260.0, SLAB_T), M_SLATE, bevel=0.2, segments=3,
                loc=(0.0, 70.0, -SLAB_T / 2))

# =============================================================================
# CUP + ESPRESSO (shared props)
# =============================================================================
CUP_MARK_ANGLE = -62.0
cup = A.make_glass_cup('GlassCup', loc=(0, 0, 0), rot=(0, 0, 0), scale_marks=True, mark_angle=CUP_MARK_ANGLE)
LEVEL, CREMA = 0.80, 0.55
liq = A.make_cup_liquid(cup, LEVEL, crema=CREMA, bulk_opaque=False)
liq['crema'].data.materials.clear()
liq['crema'].data.materials.append(mat_crema_s06())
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


HERO_AZ = -58.0
hero = C.make_bean('HeroBean', seed=7, detail='hero', roast=ROAST)
C.set_roast(hero, ROAST)
hero_pts = lean_on_cup(hero, HERO_AZ, pitch=24.0, roll=-80.0, yaw_off=12.0)
HERO_C = Vector(hero_pts.mean(0))
print(f'[s06] hero bean at {tuple(round(c, 3) for c in hero.location)}  centre {HERO_C}')

# a few roasted beans scattered on the slab (front right + one behind for depth)
BEAN_SPOTS = [  # (x, y, yaw, roll, seed)
    (5.6, -3.9, 38.0, 180.0, 21),
    (7.2, -1.6, 112.0, 0.0, 22),
    (4.3, -6.3, -20.0, 0.0, 23),
    (8.9, -5.0, 70.0, 180.0, 24),
    (-4.6, 4.6, 140.0, 180.0, 25),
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
T_HERO = Vector((0.6, 0.0, 5.6))            # aim point of the hero composition (above the rim: title space)


def cam_pose(f):
    u = C.ease_in_out_sine(C.remap(f, 1, F_CRANE1))
    k = C.smootherstep(C.remap(f, 1, F_CRANE1))
    az = C.lerp(-150.0, -106.0, u)
    el = C.lerp(82.0, 8.0, C.smoothstep(C.remap(f, 1, F_CRANE1)))
    dist = math.exp(C.lerp(math.log(19.0), math.log(42.0), k))
    tgt = Vector(C.lerp(CREMA_C, T_HERO, C.smoothstep(C.remap(f, 10, F_CRANE1))))
    # f110-192: very slow push-in, still easing
    p = C.ease_in_out_sine(C.remap(f, F_CRANE1 - 20, FRAMES + 30))
    dist *= 1.0 - 0.09 * p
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
C.bake(cam.data.dof, 'aperture_fstop', lambda f: C.lerp(8.0, 13.0, C.smoothstep(C.remap(f, 40, 110))) / 100.0)
mk = scene.timeline_markers.new('A_serve', frame=1)
mk.camera = cam
scene.camera = cam

# =============================================================================
# BACKGROUND: simplified chrome group head on the machine, far behind (defocused)
# Placed by projection so that in the hero frame it sits in the upper-left corner,
# outside the centred end-title block.
# =============================================================================
GH_Z = 11.0                            # bottom of the bayonet ring above the counter
_c, _d = view_ray(FRAMES, 0.14, 0.10)
_t = (GH_Z + 6.0 - _c.z) / _d.z
GH = _c + _d * _t - Vector((0, 0, 6.0))      # group head axis point (bottom of the bayonet ring)
print(f'[s06] group head at {tuple(round(v, 1) for v in GH)}  ({_t:.0f} cm from the camera)')
TRAY_TOP = 3.0                         # drip tray grate top (machine feet + tray)
machine = C.box('MachineBody', (80.0, 40.0, 70.0), M_BLACK, bevel=0.8,
                loc=(GH.x + 8.0, GH.y + 30.0, 35.0))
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
stripL = C.area_light('StripL', CC + C.orbit((0, 0, 0), 19, BEHIND + 50, 8), CC, (1.6, 18), 2.0, 7000, spread_deg=40)
stripR = C.area_light('StripR', CC + C.orbit((0, 0, 0), 19, BEHIND - 48, 6), CC, (1.6, 18), 2.0, 7000, spread_deg=40)
stripL.light_linking.receiver_collection = NO_SLATE
stripR.light_linking.receiver_collection = NO_SLATE
# the slate: a big soft source far behind and low -> one soft sheen band on the honed
# surface right behind the cup (the glass and beans read against it); nothing else lit
glow = C.area_light('SlateGlow', CC + C.orbit((0, 0, 0), 90, BEHIND + 4, 9), CC + Vector((0, 8, -3.3)), (70, 14),
                    0.5, 6000)
glow.light_linking.receiver_collection = SLATE_ONLY
pool = C.area_light('SlatePool', CC + Vector((-6, -4, 60)), CC + Vector((0, 0, -3.3)), (24, 24), 0.10, 5600)
pool.light_linking.receiver_collection = SLATE_ONLY
# low cool kicker from behind-right: rims the beans only
kick = C.area_light('Kicker', Vector((24, 18, 2.5)), Vector((5, -3, 0.4)), (1.2, 14), 1.6, 7000, spread_deg=35)
kick.light_linking.receiver_collection = BEANS_ONLY
# crema glint: a small soft box near the mirror direction of the opening top-down view;
# linked to the crema only, it puts a soft wet window highlight on the foam
glint = C.area_light('CremaGlint', CREMA_C + C.orbit((0, 0, 0), 30, 30, 74), CREMA_C, (3.0, 2.0), 0.35, 6000)
glint.light_linking.receiver_collection = CREMA_ONLY
# weak front fill
fill = C.area_light('Fill', CC + C.orbit((0, 0, 0), 50, -70, 18), CC, (20, 20), 0.05, 5000)
fill.light_linking.receiver_collection = NO_SLATE
# background group head: its own soft lights (linked) -> a few chrome highlights in the bokeh
ghk = C.area_light('GH_Key', GH + Vector((-30, -25, 30)), GH + Vector((0, 0, 6)), (20, 14), 0.8, 6000)
ghr = C.area_light('GH_Rim', GH + Vector((22, -10, 12)), GH + Vector((0, 0, 6)), (2, 24), 2.5, 7000, spread_deg=40)
ghk.light_linking.receiver_collection = BG_ONLY
ghr.light_linking.receiver_collection = BG_ONLY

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
