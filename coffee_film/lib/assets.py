"""
Shared hero props for "FROM BEAN TO CUP" (shots S03-S06): portafilter + precision basket,
calibrated tamper, double-wall espresso glass and its liquid.  Same objects in every shot.

Usage (inside a shot script, after the usual common.py setup):

    import common as C
    import assets as A

    pf  = A.make_portafilter('PF')               # dict: pf['root'], pf['basket'], pf['basket_floor_z'], ...
    pf['root'].location = (0, 0, 12)             # move / rotate / animate the ROOT only
    tmp = A.make_tamper('Tamper', loc=(10, 0, 0))
    tmp['handle'].location.z = -tmp['spring_travel']      # calibrated stop reached (spring compressed)
    cup = A.make_glass_cup('Cup', loc=(20, 0, 0))
    liq = A.make_cup_liquid(cup, level=0.7, crema=0.4)    # liq['body'], liq['crema']
    A.animate_cup_fill(liq, lambda f: 0.7 * C.smoothstep(C.remap(f, 140, 250)))  # S05: fill over time

Every make_* builds its parts under ONE root Empty (returned as d['root']) in real centimetres
(1 BU = 1 cm), Z up.  Children are built in root-local coordinates, so animate only the root.

LOCAL COORDINATES
-----------------
Portafilter  origin = on the brew axis, z = 0 at the TOP of the basket rim (the gasket sealing plane).
             Basket cavity is below: inner floor at d['basket_floor_z'] (-2.20), underside at
             d['basket_floor_bottom_z'] (-2.28).  Handle points along local -Y and slopes down 12 deg.
             Bayonet lugs centred at local angles d['lug_angles'] = (0, 180) deg (= +X / -X).
             Lock rotation is +Z (counter-clockwise seen from above): lug tops ramp down toward +angle.
Tamper       origin = centre of the flat base's BOTTOM face (z = 0 is the tamping face).  The sprung
             upper assembly (collar + grip + cap) is parented to d['handle'] (an Empty at z=0); move
             d['handle'].location.z from 0 down to -d['spring_travel'] to close the calibration gap.
GlassCup     origin = centre of the foot, z = 0 on the table.  Rim top at z = d['height'] (6.5).
             Liquid-facing inner wall: d['inner_radius_at'](z) for z in [d['inner_floor_z'], d['fill_top_z']].

Hole pattern of the basket floor: a hex lattice (pitch 0.15 BU, hole radius 0.024 BU, field radius 2.35)
done in the shader (true see-through holes via Transparent BSDF).  A.basket_hole_centers() returns
the exact same centres (root-local XY) so S05 can bead droplets precisely on the holes.
"""
import math

import bmesh
import bpy
from mathutils import Matrix, Vector

import common as C

# =============================================================================
# DIMENSIONS (cm)
# =============================================================================
# ---- basket (58 mm precision basket, ~18-20 g) ------------------------------
BASKET_T = 0.08                 # sheet thickness
BASKET_R_IN = 2.92              # inner radius at the top (straight tamping zone down to z=-1.45)
BASKET_R_IN_LOW = 2.86          # inner radius where the wall meets the floor fillet
BASKET_FLANGE_R = 3.45          # rim flange outer radius
BASKET_FLOOR_Z = -2.20          # inner floor (top surface)
BASKET_FLOOR_BOTTOM_Z = BASKET_FLOOR_Z - BASKET_T
BASKET_STRAIGHT_Z = -1.45       # wall is perfectly cylindrical from the lip down to here
HOLE_PITCH = 0.15
HOLE_R = 0.024
HOLE_FIELD_R = 2.35

# ---- portafilter body --------------------------------------------------------
PF_BODY_TOP = -0.085            # body top face (basket flange rests here, 0.05 mm split line)
PF_BODY_R_IN = 3.10
PF_BODY_R_OUT = 3.74
PF_BODY_BOTTOM = -1.92
PF_LUG_ANGLES = (0.0, 180.0)
PF_LUG_WIDTH = 38.0             # degrees of arc per lug
PF_LUG_R = 4.40                 # lug tip radius
PF_HANDLE_DROP = 12.0           # degrees below horizontal
PF_HANDLE_ORIGIN = (0.0, -3.16, -0.98)

# ---- tamper -----------------------------------------------------------------
TAMPER_R = 2.9175               # 58.35 mm (basket 58.40 mm)
TAMPER_BASE_H = 1.10
TAMPER_TRAVEL = 0.25            # calibration gap (spring travel)

# ---- glass -------------------------------------------------------------------
CUP_H = 6.5
CUP_FILL_TOP = 6.2              # level 1.0 = liquid at the start of the rim roll
CUP_INNER_FLOOR = 1.55          # lowest point of the liquid cavity
CUP_T_OUT = 0.13
CUP_T_IN = 0.11


# =============================================================================
# small geometry helpers
# =============================================================================
def _arc(cx, cz, r, a0, a1, n):
    """Points on a circle arc in the (r, z) plane, angles in degrees, inclusive."""
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cz + r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def _catmull(points, n_per=8):
    """Catmull-Rom spline through 2D points (open), returns dense polyline incl. endpoints."""
    P = [Vector(p) for p in points]
    P = [P[0] * 2 - P[1]] + P + [P[-1] * 2 - P[-2]]
    out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for k in range(n_per):
            t = k / n_per
            t2, t3 = t * t, t * t * t
            v = 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3)
            out.append((v.x, v.y))
    out.append(tuple(P[-2]))
    return out


def _resample(path, step):
    """Resample a 2D polyline at ~uniform arc-length spacing (keeps both ends)."""
    pts = [Vector(p) for p in path]
    seg = [(pts[i + 1] - pts[i]).length for i in range(len(pts) - 1)]
    total = sum(seg)
    n = max(2, int(math.ceil(total / step)))
    out, i, acc = [], 0, 0.0
    for k in range(n + 1):
        s = total * k / n
        while i < len(seg) - 1 and acc + seg[i] < s:
            acc += seg[i]
            i += 1
        t = 0.0 if seg[i] == 0 else (s - acc) / seg[i]
        v = pts[i].lerp(pts[i + 1], min(1.0, max(0.0, t)))
        out.append((v.x, v.y))
    return out


def _offset(path, d):
    """Offset a 2D polyline by d along its left normal (-tz, tr) (vertex-averaged normals)."""
    pts = [Vector(p) for p in path]
    out = []
    for i, p in enumerate(pts):
        a = pts[max(0, i - 1)]
        b = pts[min(len(pts) - 1, i + 1)]
        t = (b - a).normalized()
        nrm = Vector((-t.y, t.x))
        out.append(tuple(p + nrm * d))
    return out


def _interp_r(path_rz, z):
    """Radius of a z-monotonic (r, z) polyline at height z (clamped)."""
    if z <= path_rz[0][1]:
        return path_rz[0][0]
    for (r0, z0), (r1, z1) in zip(path_rz, path_rz[1:]):
        if z0 <= z <= z1:
            return r0 if z1 == z0 else r0 + (r1 - r0) * (z - z0) / (z1 - z0)
    return path_rz[-1][0]


def _adopt(root, objs):
    for o in objs:
        o.parent = root
        o.matrix_parent_inverse = Matrix.Identity(4)


def _place_root(root, loc, rot):
    root.location = loc
    root.rotation_euler = [math.radians(a) for a in rot]


def _bevel(obj, width=0.03, segments=2, angle=30.0):
    bv = obj.modifiers.new('Bevel', 'BEVEL')
    bv.width = width
    bv.segments = segments
    bv.limit_method = 'ANGLE'
    bv.angle_limit = math.radians(angle)
    bv.harden_normals = True
    return bv


def _flat_mesh(name, polys, mat, z=0.0):
    """One mesh object made of flat polygons [(x,y), ...] at height z (decals / engravings)."""
    verts, faces = [], []
    for poly in polys:
        i0 = len(verts)
        verts += [(x, y, z) for (x, y) in poly]
        faces.append(list(range(i0, i0 + len(poly))))
    return C.mesh_object(name, verts, faces, mat, smooth=False)


def _text_mesh(name, body, size, font=C.FONT_MONO_BOLD):
    """Text -> flat mesh in its local XY plane (centred)."""
    t = C.text(name + '_tmp', body, size, None, font, 0.0, 'CENTER')
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(t.evaluated_get(dg))
    bpy.data.objects.remove(t)
    me.name = name
    return me


def _wrap_on_cylinder(me, radius_fn, z_center, angle_deg, lift=0.003):
    """Bend a flat (x, y) text mesh onto a vertical surface of revolution: x -> arc length
    around Z (centred at angle_deg, reading left-to-right seen from outside), y -> z."""
    a0 = math.radians(angle_deg)
    for v in me.vertices:
        x, y = v.co.x, v.co.y
        z = z_center + y
        r = radius_fn(z) + lift
        a = a0 + x / r
        v.co = (r * math.cos(a), r * math.sin(a), z)
    me.update()
    return me


# =============================================================================
# MATERIALS (cached by name, all prefixed A_)
# =============================================================================
def mat_pf_steel():
    """Polished-turned stainless (portafilter body, lugs, neck)."""
    return C.mat_metal('A_PFSteel', (0.80, 0.80, 0.81), 0.13, 'turned', scale=0.45, aniso=0.6)


def mat_basket():
    """Satin stainless basket with a hex lattice of see-through holes on the flat floor
    (both floor faces).  Holes are Transparent so the puck / light shows through them."""
    m, new = C._new_material('A_BasketSteel')
    if not new:
        return m
    nb = C.NB(m.node_tree)
    M = nb.math
    s3 = math.sqrt(3.0)
    tc = nb.n('ShaderNodeTexCoord')
    sep = nb.n('ShaderNodeSeparateXYZ')
    nb.link(tc, 'Object', sep, 'Vector')
    X, Y, Z = nb.out(sep, 'X'), nb.out(sep, 'Y'), nb.out(sep, 'Z')
    px, py = M('DIVIDE', X, HOLE_PITCH), M('DIVIDE', Y, HOLE_PITCH)
    # lattice A: (i, j*sqrt3);  lattice B: (i+0.5, (j+0.5)*sqrt3)  (pitch units)
    ax = M('SUBTRACT', px, M('FLOOR', M('ADD', px, 0.5)))
    ay = M('SUBTRACT', py, M('MULTIPLY', M('FLOOR', M('ADD', M('DIVIDE', py, s3), 0.5)), s3))
    bx = M('SUBTRACT', M('SUBTRACT', px, 0.5), M('FLOOR', px))
    by = M('SUBTRACT', M('SUBTRACT', py, s3 / 2), M('MULTIPLY', M('FLOOR', M('DIVIDE', py, s3)), s3))
    da = M('ADD', M('MULTIPLY', ax, ax), M('MULTIPLY', ay, ay))
    db = M('ADD', M('MULTIPLY', bx, bx), M('MULTIPLY', by, by))
    use_a = M('LESS_THAN', da, db)
    dx = M('ADD', bx, M('MULTIPLY', use_a, M('SUBTRACT', ax, bx)))
    dy = M('ADD', by, M('MULTIPLY', use_a, M('SUBTRACT', ay, by)))
    dist = M('MULTIPLY', M('SQRT', M('MINIMUM', da, db)), HOLE_PITCH)
    cx, cy = M('SUBTRACT', px, dx), M('SUBTRACT', py, dy)
    cr = M('MULTIPLY', M('SQRT', M('ADD', M('MULTIPLY', cx, cx), M('MULTIPLY', cy, cy))), HOLE_PITCH)
    in_field = M('LESS_THAN', cr, HOLE_FIELD_R)
    on_floor = M('LESS_THAN', Z, BASKET_FLOOR_Z + 0.03)
    mask = M('MULTIPLY', in_field, on_floor)
    hole = M('MULTIPLY', nb.maprange(dist, HOLE_R * 0.8, HOLE_R * 1.1, 1.0, 0.0), mask)
    # tiny countersink around every hole + fine turned rings
    cs = nb.maprange(dist, HOLE_R, HOLE_R * 1.9, 0.0, 1.0)
    cs = M('SUBTRACT', 1.0, M('MULTIPLY', M('SUBTRACT', 1.0, cs), mask))
    wv = nb.n('ShaderNodeTexWave', wave_type='RINGS', rings_direction='SPHERICAL', wave_profile='SIN',
              Scale=160.0, Distortion=0.4, Detail=1.0)
    nb.link(tc, 'Object', wv, 'Vector')
    height = M('ADD', M('MULTIPLY', cs, 1.0), M('MULTIPLY', nb.out(wv, 'Factor'), 0.015))
    bsdf = nb.n('ShaderNodeBsdfPrincipled', Metallic=1.0, Roughness=0.2)
    C.sock(bsdf, 'Base Color').default_value = (0.80, 0.80, 0.81, 1.0)
    C.sock(bsdf, 'Anisotropic').default_value = 0.45
    tg = nb.n('ShaderNodeTangent', direction_type='RADIAL', axis='Z')
    nb.link(tg, 'Tangent', bsdf, 'Tangent')
    nb.t.links.new(C._bump(nb, height, 0.5, 0.004), C.sock(bsdf, 'Normal'))
    tr = nb.n('ShaderNodeBsdfTransparent')
    mix = nb.n('ShaderNodeMixShader')
    nb.t.links.new(hole, mix.inputs[0])
    nb.link(bsdf, 0, mix, 1)
    nb.link(tr, 0, mix, 2)
    out = nb.n('ShaderNodeOutputMaterial', target='ALL')
    nb.link(mix, 0, out, 'Surface')
    return m


def mat_walnut():
    """Oiled walnut, straight grain running along object Z.  Unlike C.mat_wood the growth-ring
    centre is offset far from the handle axis, so the turned surface cuts the rings into long
    stripes (as a real handle turned from a plank does)."""
    m, new = C._new_material('A_Walnut')
    if not new:
        return m
    nb = C.NB(m.node_tree)
    tc = nb.n('ShaderNodeTexCoord')
    mp = nb.n('ShaderNodeMapping', Location=(5.5, 2.0, 0.0), Scale=(1.0, 1.0, 0.11))
    nb.link(tc, 'Object', mp, 'Vector')
    wv = nb.n('ShaderNodeTexWave', wave_type='RINGS', rings_direction='Z', wave_profile='SAW',
              Scale=1.45, Distortion=2.2, Detail=3.0)
    C.sock(wv, 'Detail Scale').default_value = 1.4
    nb.link(mp, 'Vector', wv, 'Vector')
    fine = nb.n('ShaderNodeTexNoise', Scale=9.0, Detail=4.0, Roughness=0.6)
    nb.link(mp, 'Vector', fine, 'Vector')
    g = nb.math('ADD', nb.math('MULTIPLY', nb.out(wv, 'Factor'), 0.8), nb.math('MULTIPLY', nb.out(fine, 'Factor'), 0.2))
    col = nb.ramp(g, [(0.0, (0.016, 0.008, 0.0045)), (0.35, (0.045, 0.022, 0.011)), (0.7, (0.085, 0.043, 0.021)),
                      (1.0, (0.030, 0.015, 0.008))])
    bsdf = nb.n('ShaderNodeBsdfPrincipled')
    nb.t.links.new(col, C.sock(bsdf, 'Base Color'))
    nb.t.links.new(nb.maprange(g, 0.0, 1.0, 0.42, 0.32, interp='LINEAR'), C.sock(bsdf, 'Roughness'))
    C.sock(bsdf, 'Coat Weight').default_value = 0.18
    C.sock(bsdf, 'Coat Roughness').default_value = 0.2
    nb.t.links.new(C._bump(nb, g, 0.08, 0.01), C.sock(bsdf, 'Normal'))
    C._finish(nb, bsdf)
    return m


def mat_brass():
    return C.mat_brass('A_Brass', rough=0.2, finish='turned')


def mat_cap_steel():
    return C.mat_metal('A_CapSteel', (0.78, 0.78, 0.79), 0.22, 'turned', scale=0.6)


def mat_tamper_steel():
    """Tamper base: mirror-ish turned stainless (rings readable in macro)."""
    return C.mat_metal('A_TamperSteel', (0.82, 0.82, 0.83), 0.15, 'turned', scale=0.3, aniso=0.65)


def mat_knurl_dark():
    return C.mat_knurled('A_KnurlDark', color=(0.055, 0.056, 0.06), rough=0.36, around=112, pitch=2.5,
                         strength=0.5)


def mat_anod_dark():
    return C.mat_anodized('A_AnodDark', color=(0.035, 0.036, 0.04), rough=0.3)


def mat_engrave_light():
    """Laser-etched marking on stainless: pale, matte."""
    return C.mat_paint('A_EtchLight', (0.33, 0.33, 0.34), rough=0.6, coat=0.0)


def mat_glass():
    return C.mat_glass('A_Borosilicate', tint=(1.0, 1.0, 1.0), rough=0.0, ior=1.47)


def mat_glass_etch():
    """Sand-blasted / acid-etched scale on the glass: frosted, slightly translucent white."""
    m, new = C._new_material('A_GlassEtch')
    if not new:
        return m
    nb = C.NB(m.node_tree)
    bsdf = nb.n('ShaderNodeBsdfPrincipled', Roughness=0.55)
    C.sock(bsdf, 'Base Color').default_value = (0.75, 0.75, 0.76, 1.0)
    C.sock(bsdf, 'Transmission Weight').default_value = 0.35
    C.sock(bsdf, 'Alpha').default_value = 0.85
    C._finish(nb, bsdf)
    return m


# =============================================================================
# 1. PORTAFILTER + PRECISION BASKET
# =============================================================================
def basket_inner_profile():
    """Liquid/coffee-facing inner surface of the basket as (r, z), bottom (axis) -> top (lip),
    root-local coordinates.  Monotonic in z."""
    pts = [(0.0, BASKET_FLOOR_Z), (BASKET_R_IN_LOW - 0.02, BASKET_FLOOR_Z), (BASKET_R_IN_LOW, -1.95),
           (BASKET_R_IN, BASKET_STRAIGHT_Z), (BASKET_R_IN, 0.0), (BASKET_FLANGE_R, 0.0)]
    pr = C.round_corners(pts, [0, 0.22, 0, 0, 0.12, 0], segments=8)
    # keep only the z-monotonic part (axis -> lip top) for radius queries
    out = []
    for r, z in pr:
        if out and z < out[-1][1] - 1e-9:
            continue
        out.append((r, z))
        if z >= -1e-6:
            break
    return out


_BASKET_INNER = None


def basket_inner_radius_at(z):
    """Inner radius of the basket at root-local height z (0 = rim top, floor at -2.20)."""
    global _BASKET_INNER
    if _BASKET_INNER is None:
        _BASKET_INNER = basket_inner_profile()
    return _interp_r(_BASKET_INNER, z)


def basket_hole_centers(field_r=HOLE_FIELD_R):
    """Exact (x, y) centres of the floor holes (root-local, same lattice as mat_basket()).
    Holes go through the floor from z = basket_floor_z to basket_floor_bottom_z."""
    s3 = math.sqrt(3.0)
    n = int(field_r / HOLE_PITCH) + 2
    out = []
    for i in range(-n, n + 1):
        for j in range(-n, n + 1):
            for ox, oy in ((0.0, 0.0), (0.5, s3 / 2)):
                x = (i + ox) * HOLE_PITCH
                y = (j * s3 + oy) * HOLE_PITCH
                if math.hypot(x, y) < field_r:
                    out.append((x, y))
    return out


def _basket_section():
    t = BASKET_T
    pts = [
        (BASKET_FLANGE_R, 0.0),                         # flange top, outer
        (BASKET_R_IN, 0.0),                             # rolled lip (inner bend)
        (BASKET_R_IN, BASKET_STRAIGHT_Z),
        (BASKET_R_IN_LOW, -1.95),
        (BASKET_R_IN_LOW - 0.02, BASKET_FLOOR_Z),       # floor fillet (inner)
        (0.0, BASKET_FLOOR_Z),
        (0.0, BASKET_FLOOR_Z - t),
        (BASKET_R_IN_LOW - 0.02 + t, BASKET_FLOOR_Z - t),  # floor fillet (outer)
        (BASKET_R_IN_LOW + t, -1.95),
        (BASKET_R_IN + t, BASKET_STRAIGHT_Z),
        (BASKET_R_IN + t, -t),                          # outer bend under the flange
        (BASKET_FLANGE_R, -t),
    ]
    radii = [0.04, 0.12, 0, 0, 0.22, 0, 0, 0.22 + t, 0, 0, 0.12 - t, 0.04]
    return C.round_corners(pts, radii, segments=8, closed=True)


def _pf_body_section(bottomless=True):
    ri, ro, top, bot = PF_BODY_R_IN, PF_BODY_R_OUT, PF_BODY_TOP, PF_BODY_BOTTOM
    if bottomless:
        pts = [(ri, top), (ro, top),
               (ro, -0.30), (ro - 0.03, -0.325), (ro, -0.35),       # turned V-groove on the lug band
               (ro, -0.62), (3.58, -0.78),                          # 45 deg chamfer step
               (3.34, -1.78), (3.30, bot), (ri + 0.02, bot), (ri, bot + 0.02)]
        radii = [0.02, 0.05, 0, 0, 0, 0.03, 0.05, 0.10, 0.05, 0.02, 0]
    else:
        pts = [(ri, top), (ro, top), (ro, -0.30), (ro - 0.03, -0.325), (ro, -0.35), (ro, -0.62), (3.58, -0.78),
               (3.40, -1.9), (2.9, -2.75), (0.62, -2.85), (0.62, -2.47), (2.75, -2.40), (ri, -2.0)]
        radii = [0.02, 0.05, 0, 0, 0, 0.03, 0.05, 0.5, 0.25, 0.05, 0.05, 0.3, 0.1]
    return C.round_corners(pts, radii, segments=6, closed=True)


def _pf_lug(name, center_deg, mat):
    w = PF_LUG_WIDTH
    prof = C.round_corners([(3.62, -0.70), (PF_LUG_R - 0.20, -0.70), (PF_LUG_R, -0.46), (PF_LUG_R, -0.12),
                            (3.62, -0.12)], [0.0, 0.05, 0.05, 0.05, 0.0], segments=3, closed=True)
    lug = C.lathe(name, prof, 720, mat, mat, closed=True, angle=w, start_angle=center_deg - w / 2)
    # helical ramp on the top face: leading (CCW, +angle) end sits lower
    a0 = math.radians(center_deg - w / 2)
    for v in lug.data.vertices:
        if v.co.z > -0.30:
            a = (math.atan2(v.co.y, v.co.x) - a0) % (2 * math.pi)
            t = min(1.0, max(0.0, a / math.radians(w)))
            v.co.z -= 0.10 * t
    lug.data.update()
    _bevel(lug, 0.07, 4, 40.0)
    return lug


def make_portafilter(name='Portafilter', bottomless=True, loc=(0, 0, 0), rot=(0, 0, 0)):
    """Commercial 58 mm portafilter (bottomless by default) with a precision basket.

    Returns dict with objects: root, body, basket, lugs[2], neck, ferrule, handle (walnut),
    endcap, screw, spouts (only if bottomless=False), and dims (root-local, cm):
      basket_inner_radius (2.92), basket_inner_radius_at(z) (callable), basket_rim_z (0.0),
      basket_floor_z (-2.20, inner floor), basket_floor_bottom_z (-2.28, underside),
      basket_flange_radius, body_top_z, body_bottom_z, body_radius, lug_angles (deg), lug_radius,
      lug_width_deg, handle_origin, handle_dir (unit Vector), handle_end (Vector, end-cap face centre),
      hole_centers (list of (x, y)), hole_radius, hole_pitch.
    """
    root = C.empty(name, size=4.0)
    steel = mat_pf_steel()
    objs = []

    basket = C.lathe(f'{name}_Basket', _basket_section(), 256, mat_basket(), closed=True, sharp_angle=50)
    body = C.lathe(f'{name}_Body', _pf_body_section(bottomless), 256, steel, closed=True, sharp_angle=50)
    lugs = [_pf_lug(f'{name}_Lug{k}', a, steel) for k, a in enumerate(PF_LUG_ANGLES)]
    objs += [basket, body] + lugs

    # ---- handle: all parts are lathes along a local axis s (object +Z) ------------------
    drop = PF_HANDLE_DROP
    hrot = (90.0 + drop, 0.0, 0.0)          # object +Z -> (0, -cos(drop), -sin(drop))
    h0 = Vector(PF_HANDLE_ORIGIN)
    hdir = Vector((0.0, -math.cos(math.radians(drop)), -math.sin(math.radians(drop))))
    neck_p = C.round_corners([(0, 0.0), (0.84, 0.0), (0.84, 0.75), (0.70, 2.55), (0.665, 2.62), (0.70, 2.69),
                              (0.68, 3.40), (0.60, 3.48), (0, 3.48)],
                             [0, 0, 0.6, 0.0, 0, 0, 0.04, 0.03, 0], segments=6)
    neck = C.lathe(f'{name}_Neck', neck_p, 96, steel, loc=h0, rot=hrot)
    fer_p = C.round_corners([(0, 3.49), (0.80, 3.49), (0.80, 3.62), (0.84, 3.66), (0.84, 4.20), (0.80, 4.25),
                             (0, 4.25)], [0, 0, 0.02, 0.02, 0.02, 0.02, 0], segments=3)
    ferrule = C.lathe(f'{name}_Ferrule', fer_p, 96, mat_brass(), loc=h0, rot=hrot)
    wood_ctrl = [(0.79, 4.27), (0.82, 4.8), (0.93, 6.2), (1.08, 8.2), (1.20, 10.4), (1.23, 12.0), (1.17, 13.5),
                 (1.09, 14.28)]
    wood_p = [(0, 4.26)] + _catmull(wood_ctrl, 8) + [(0, 14.29)]
    wood_p = C.round_corners(wood_p, [0, 0.04] + [0] * (len(wood_p) - 4) + [0.04, 0], segments=3)
    handle = C.lathe(f'{name}_Handle', wood_p, 96, mat_walnut(), loc=h0, rot=hrot)
    cap_p = C.round_corners([(0, 14.30), (1.07, 14.30), (1.10, 14.36), (1.10, 14.72), (0.98, 14.86), (0, 14.86)],
                            [0, 0.01, 0.02, 0.06, 0.03, 0], segments=4)
    endcap = C.lathe(f'{name}_EndCap', cap_p, 96, mat_cap_steel(), loc=h0, rot=hrot)
    screw = C.socket_screw(f'{name}_CapScrew', d=0.46, mat=C.mat_gunmetal('A_ScrewBlack'))
    screw.location = h0 + hdir * (14.86 + 0.008 - 0.46 * 0.62)
    screw.rotation_euler = [math.radians(a) for a in hrot]
    objs += [neck, ferrule, handle, endcap, screw]

    spouts = []
    if not bottomless:
        sp = C.lathe(f'{name}_SpoutBody', C.round_corners(
            [(0, -3.6), (0.5, -3.6), (0.62, -3.4), (0.62, -2.8), (0, -2.8)], [0, 0.05, 0.1, 0, 0], 4), 64, steel)
        spouts.append(sp)
        for k, sx in enumerate((-1, 1)):
            s = C.tube(f'{name}_Spout{k}', 0.2, 0.12, 0.9, steel, segments=32, chamfer=0.02,
                       loc=(sx * 0.35, 0, -3.35), rot=(0, sx * 160, 0))
            spouts.append(s)
        objs += spouts

    _adopt(root, objs)
    _place_root(root, loc, rot)
    d = dict(root=root, body=body, basket=basket, lugs=lugs, neck=neck, ferrule=ferrule, handle=handle,
             endcap=endcap, screw=screw, spouts=spouts,
             basket_inner_radius=BASKET_R_IN, basket_inner_radius_at=basket_inner_radius_at,
             basket_rim_z=0.0, basket_floor_z=BASKET_FLOOR_Z, basket_floor_bottom_z=BASKET_FLOOR_BOTTOM_Z,
             basket_straight_z=BASKET_STRAIGHT_Z, basket_flange_radius=BASKET_FLANGE_R,
             basket_thickness=BASKET_T, body_top_z=PF_BODY_TOP, body_bottom_z=PF_BODY_BOTTOM,
             body_radius=PF_BODY_R_OUT, lug_angles=PF_LUG_ANGLES, lug_radius=PF_LUG_R,
             lug_width_deg=PF_LUG_WIDTH, handle_origin=h0.copy(), handle_dir=hdir,
             handle_end=h0 + hdir * 14.86, hole_centers=basket_hole_centers(), hole_radius=HOLE_R,
             hole_pitch=HOLE_PITCH)
    return d


# =============================================================================
# 2. CALIBRATED TAMPER
# =============================================================================
def make_tamper(name='Tamper', loc=(0, 0, 0), rot=(0, 0, 0), text='58.35'):
    """Calibrated spring tamper.  Root origin = centre of the base's bottom (tamping) face.

    Parts: base (turned stainless disc + hub + shaft, fixed), and the sprung assembly under
    d['handle'] (Empty): collar (brass), grip (dark anodized, knurled band), cap (stainless,
    laser-etched size + tick ring).  Dims: base_radius (2.9175), base_height (1.10),
    spring_travel (0.25), height (8.26).
    """
    root = C.empty(name, size=3.0)
    R, H = TAMPER_R, TAMPER_BASE_H
    base_p = C.round_corners([
        (0, 0.0), (R - 0.025, 0.0), (R, 0.025),
        (R, 0.30), (R - 0.025, 0.32), (R, 0.34),                 # fine turned grooves on the side
        (R, 0.40), (R - 0.025, 0.42), (R, 0.44),
        (R, H - 0.10), (R - 0.12, H), (1.32, H), (1.22, H + 0.06), (1.20, H + 0.45), (1.14, H + 0.50),
        (0.50, H + 0.50), (0.50, H + 1.10), (0, H + 1.10)],
        [0, 0, 0, 0, 0, 0, 0, 0, 0, 0.03, 0.03, 0.06, 0.03, 0.03, 0.02, 0.02, 0, 0], segments=4)
    base = C.lathe(f'{name}_Base', base_p, 192, mat_tamper_steel(), sharp_angle=50)

    handle = C.empty(f'{name}_Handle', size=2.0)
    cz0 = H + TAMPER_TRAVEL                                   # collar bottom (gap above the base top face)
    col_p = C.round_corners([(1.26, cz0), (1.80, cz0), (1.80, cz0 + 0.88), (1.26, cz0 + 0.88)],
                            [0.03, 0.06, 0.06, 0.03], segments=3, closed=True)
    collar = C.lathe(f'{name}_Collar', col_p, 160, mat_brass(), closed=True)
    # small turned index groove on the collar
    gz0 = cz0 + 0.89                                          # grip starts after a split line
    zt = 8.20                                                 # grip top face
    kb0, kb1 = gz0 + 1.02, 7.15                               # knurled band (z range)
    grip_p = C.round_corners([
        (0, gz0), (1.30, gz0), (1.34, gz0 + 0.04), (1.34, gz0 + 0.55), (1.64, gz0 + 0.86),
        (1.64, kb0 - 0.08), (1.60, kb0 - 0.04), (1.64, kb0),                         # groove: band start
        (1.86, kb1), (1.82, kb1 + 0.04), (1.86, kb1 + 0.08),                         # groove: band end
        (1.88, 7.80), (1.80, zt), (1.37, zt), (1.37, zt - 0.10), (0, zt - 0.10)],
        [0, 0.02, 0.03, 0.12, 0.10, 0, 0, 0, 0, 0, 0, 0.22, 0.07, 0.015, 0.01, 0], segments=6)
    grip = C.lathe(f'{name}_Grip', grip_p, 192, mat_anod_dark(), sharp_angle=50)
    C.assign(grip, mat_anod_dark(), mat_knurl_dark())
    for p in grip.data.polygons:
        c = p.center
        if kb0 + 0.005 <= c.z <= kb1 - 0.005 and math.hypot(c.x, c.y) > 1.6:
            p.material_index = 1
    cap_top = zt + 0.06
    cap_p = C.round_corners([(0, zt - 0.10), (1.335, zt - 0.10), (1.335, cap_top - 0.03), (1.305, cap_top),
                             (0, cap_top)], [0, 0, 0.02, 0.01, 0], segments=3)
    cap = C.lathe(f'{name}_Cap', cap_p, 160, mat_cap_steel())
    # laser etching on the cap: size + tick ring
    etch = mat_engrave_light()
    zt_e = cap_top + 0.0015
    tme = _text_mesh(f'{name}_Etch', text, 0.42)
    for v in tme.vertices:
        v.co = (v.co.x, v.co.y + 0.12, zt_e)
    t1 = bpy.data.objects.new(f'{name}_EtchSize', tme)
    C.link(t1)
    C.assign(t1, etch)
    tme2 = _text_mesh(f'{name}_Etch2', 'CALIBRATED  15 KG', 0.105, C.FONT_MONO)
    for v in tme2.vertices:
        v.co = (v.co.x, v.co.y - 0.30, zt_e)
    t2 = bpy.data.objects.new(f'{name}_EtchSub', tme2)
    C.link(t2)
    C.assign(t2, etch)
    ticks = []
    for k in range(72):
        a = 2 * math.pi * k / 72
        ln = 0.14 if k % 6 == 0 else 0.07
        w = 0.008
        r0, r1 = 1.16 - ln, 1.16
        ca, sa = math.cos(a), math.sin(a)
        tx, ty = -sa * w, ca * w
        ticks.append([(r0 * ca - tx, r0 * sa - ty), (r1 * ca - tx, r1 * sa - ty),
                      (r1 * ca + tx, r1 * sa + ty), (r0 * ca + tx, r0 * sa + ty)])
    tk = _flat_mesh(f'{name}_EtchTicks', ticks, etch, zt_e)
    sprung = [collar, grip, cap, t1, t2, tk]
    _adopt(handle, sprung)
    _adopt(root, [base, handle])
    _place_root(root, loc, rot)
    return dict(root=root, base=base, handle=handle, collar=collar, grip=grip, cap=cap,
                etch=[t1, t2, tk], base_radius=R, base_height=H, spring_travel=TAMPER_TRAVEL,
                height=cap_top, collar_bottom_z=cz0)


# =============================================================================
# 3. DOUBLE-WALL GLASS + LIQUID
# =============================================================================
def _cup_outer_r(z):
    """Outer surface radius on the straight part (z >= 1.0)."""
    return 3.12 + 0.05 * (z - 1.0) / (CUP_FILL_TOP - 1.0)


def _cup_inner_path():
    """Liquid-facing inner surface, (r, z) from the axis (bottom) up to z = CUP_FILL_TOP."""
    a, zc, n = 2.50, 3.0, 2.6
    b = zc - CUP_INNER_FLOOR
    pts = []
    for i in range(41):
        ph = (math.pi / 2) * i / 40
        r = a * math.sin(ph) ** (2 / n)
        z = zc - b * math.cos(ph) ** (2 / n)
        pts.append((r, z))
    pts += [(2.50 + 0.06 * k / 8, zc + (CUP_FILL_TOP - zc) * k / 8) for k in range(1, 9)]
    return _resample(pts, 0.04)


def _cup_section():
    inner = _cup_inner_path()                                        # axis -> (2.56, 6.2)
    r_rim_o, r_rim_i = _cup_outer_r(CUP_FILL_TOP), inner[-1][0]
    rim_c, rim_r = (r_rim_o + r_rim_i) / 2, (r_rim_o - r_rim_i) / 2
    # outer surface: slightly concave foot, soft heel, straight gently flaring wall
    outer = C.round_corners([(0, 0.05), (2.1, 0.0), (2.96, 0.0), (3.12, 1.0), (r_rim_o, CUP_FILL_TOP)],
                            [0, 0.0, 0.55, 0.8, 0], segments=12)
    rim = _arc(rim_c, CUP_FILL_TOP, rim_r, 0, 180, 24)[1:-1]
    # gap side of the inner wall (offset away from the liquid)
    gap_in = _offset(inner, -CUP_T_IN)
    gz = 5.88
    gap_in = [p for p in gap_in if p[1] <= gz]
    r_gi = _interp_r(_offset(inner, -CUP_T_IN), gz)
    r_go = _cup_outer_r(gz) - CUP_T_OUT
    gap_in.append((r_gi, gz))
    ac, ar = (r_gi + r_go) / 2, (r_go - r_gi) / 2
    arch = _arc(ac, gz, ar, 180, 0, 16)[1:-1]
    gap_out = C.round_corners([(r_go, gz), (_cup_outer_r(1.0) - CUP_T_OUT, 1.0), (2.80, 0.42), (0, 0.42)],
                              [0, 0.5, 0.22, 0], segments=10)
    loop = outer + rim + inner[::-1] + gap_in + arch + gap_out
    return loop, inner


def make_glass_cup(name='GlassCup', loc=(0, 0, 0), rot=(0, 0, 0), scale_marks=True, mark_angle=-58.0):
    """Double-wall borosilicate espresso glass (~85 ml to the brim), 6.5 cm tall, 6.3 cm wide.
    One closed glass solid: outer wall + base, thick rolled rim, inner bowl (floating, air gap
    all around and below it).  Optional acid-etched ml scale (20/40/60) on the outer wall at
    mark_angle (deg, 0 = +X; -90 faces a camera on -Y).

    Dims: height, outer_radius, inner_radius_top, inner_floor_z, fill_top_z, inner_profile (list of
    (r, z) bottom->top), inner_radius_at(z) (callable), volume_ml(level), level_for_ml(ml).
    """
    root = C.empty(name, size=3.0)
    loop, inner = _cup_section()
    glass = C.lathe(f'{name}_Glass', loop, 192, mat_glass(), closed=True, sharp_angle=60)

    def r_at(z):
        return _interp_r(inner, z)

    def vol_to(z):
        zs = CUP_INNER_FLOOR
        n = 200
        v = 0.0
        for k in range(n):
            za = zs + (z - zs) * (k + 0.5) / n
            v += math.pi * r_at(za) ** 2 * (z - zs) / n
        return v

    def volume_ml(level):
        return vol_to(CUP_INNER_FLOOR + level * (CUP_FILL_TOP - CUP_INNER_FLOOR))

    def level_for_ml(ml):
        lo, hi = 0.0, 1.0
        for _ in range(40):
            mid = (lo + hi) / 2
            if volume_ml(mid) < ml:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2

    objs = [glass]
    marks = []
    if scale_marks:
        etch = mat_glass_etch()
        out_r = lambda z: _cup_outer_r(max(1.0, z))  # noqa: E731
        polys_me = []
        for ml in range(10, 81, 10):
            z = CUP_INNER_FLOOR + level_for_ml(ml) * (CUP_FILL_TOP - CUP_INNER_FLOOR)
            major = ml % 20 == 0
            if z < 2.0:
                continue
            half = 0.30 if major else 0.15
            a0 = math.radians(mark_angle) - half / out_r(z)
            a1 = math.radians(mark_angle) + half / out_r(z)
            polys_me.append((a0, a1, z, 0.014 if major else 0.010))
            if major and ml <= 60:
                tm = _text_mesh(f'{name}_Mark{ml}', str(ml), 0.30, C.FONT_SANS)
                _wrap_on_cylinder(tm, out_r, z, mark_angle + math.degrees(0.62 / out_r(z)), 0.003)
                o = bpy.data.objects.new(f'{name}_Mark{ml}', tm)
                C.link(o)
                C.assign(o, etch)
                marks.append(o)
        # tick ribbons: one mesh
        verts, faces = [], []
        for a0, a1, z, hw in polys_me:
            seg = 10
            base_i = len(verts)
            for k in range(seg + 1):
                a = a0 + (a1 - a0) * k / seg
                for dz in (-hw, hw):
                    rr = out_r(z + dz) + 0.003
                    verts.append((rr * math.cos(a), rr * math.sin(a), z + dz))
            for k in range(seg):
                i = base_i + 2 * k
                faces.append((i, i + 2, i + 3, i + 1))
        tick_obj = C.mesh_object(f'{name}_Ticks', verts, faces, etch, smooth=True)
        ml_obj = bpy.data.objects.new(f'{name}_MlLabel', _wrap_on_cylinder(
            _text_mesh(f'{name}_MlLabel', 'ml', 0.22, C.FONT_SANS), out_r,
            CUP_INNER_FLOOR + level_for_ml(80) * (CUP_FILL_TOP - CUP_INNER_FLOOR),
            mark_angle + math.degrees(0.55 / out_r(5.6)), 0.003))
        C.link(ml_obj)
        C.assign(ml_obj, etch)
        marks += [tick_obj, ml_obj]
        objs += marks

    _adopt(root, objs)
    _place_root(root, loc, rot)
    return dict(root=root, glass=glass, marks=marks, name=name, height=CUP_H, outer_radius=_cup_outer_r(CUP_FILL_TOP),
                inner_radius_top=inner[-1][0], inner_floor_z=CUP_INNER_FLOOR, fill_top_z=CUP_FILL_TOP,
                inner_profile=inner, inner_radius_at=r_at, volume_ml=volume_ml, level_for_ml=level_for_ml)


# ---- liquid -------------------------------------------------------------------
_LIQ_WALL = 28      # profile points along the wall (body)
_CR_SIDE = 6        # crema side points
_CR_TOP = 22        # crema top surface points
_LIQ_SEG = 128
_EPS_BODY = 0.006   # inset from the glass (avoids coincident surfaces)
_EPS_CREMA = 0.003


def _path_s(inner):
    s = [0.0]
    for (r0, z0), (r1, z1) in zip(inner, inner[1:]):
        s.append(s[-1] + math.hypot(r1 - r0, z1 - z0))
    return s


def _path_at(inner, cum, s):
    if s <= 0:
        return Vector(inner[0]), Vector((1.0, 0.0))
    for i in range(len(inner) - 1):
        if cum[i] <= s <= cum[i + 1] or i == len(inner) - 2:
            a, b = Vector(inner[i]), Vector(inner[i + 1])
            t = 0.0 if cum[i + 1] == cum[i] else (s - cum[i]) / (cum[i + 1] - cum[i])
            return a.lerp(b, min(1.0, t)), (b - a).normalized()


def _s_at_z(inner, cum, z):
    for i in range(len(inner) - 1):
        z0, z1 = inner[i][1], inner[i + 1][1]
        if z0 <= z <= z1:
            t = 0.0 if z1 == z0 else (z - z0) / (z1 - z0)
            return cum[i] + (cum[i + 1] - cum[i]) * t
    return cum[-1] if z > inner[-1][1] else 0.0


def _wall_pt(inner, cum, s, eps):
    p, t = _path_at(inner, cum, s)
    nrm = Vector((-t.y, t.x))              # points into the liquid
    q = p + nrm * eps
    return (max(0.0005, q.x), q.y)


def _liquid_profiles(inner, level, crema):
    """Fixed-topology (r, z) profiles: body = [pole] + wall + [pole], crema = [pole] + side + top..[pole]."""
    cum = _path_s(inner)
    level = min(1.0, max(0.0, level))
    zf = CUP_INNER_FLOOR
    z_top = zf + max(0.004, level * (CUP_FILL_TOP - zf))
    h = z_top - zf
    c = min(crema, 0.6 * h) if crema > 0 else 0.0
    z_bt = z_top - c
    ov = min(0.02, 0.3 * c) if c > 0 else 0.0
    # body
    s_bt = _s_at_z(inner, cum, z_bt)
    body = [(0.0, zf + _EPS_BODY)]
    for k in range(1, _LIQ_WALL + 1):
        u = k / _LIQ_WALL
        body.append(_wall_pt(inner, cum, s_bt * u, _EPS_BODY))
    body[-1] = (body[-1][0], z_bt)
    body.append((0.0, z_bt))
    # crema: bottom disc slightly inside the body, side up the wall, meniscus top
    zc0 = z_bt - ov
    men = min(0.06, 0.5 * max(c, 0.01))              # meniscus: crema climbs the glass at the wall
    s0, s1 = _s_at_z(inner, cum, zc0), _s_at_z(inner, cum, z_top + men)
    cr = [(0.0, zc0)]
    for k in range(_CR_SIDE + 1):
        cr.append(_wall_pt(inner, cum, s0 + (s1 - s0) * k / _CR_SIDE, _EPS_CREMA))
    R = cr[-1][0]
    dome = 0.012 * min(1.0, c / 0.2)
    for k in range(1, _CR_TOP + 1):
        u = 1.0 - k / _CR_TOP                         # r/R from the wall inward
        u2 = u ** 0.8
        z = z_top + men * (u2 ** 14) + dome * (1 - u2 * u2)
        cr.append((R * u2 if k < _CR_TOP else 0.0, z))
    return body, cr


def _revolve_fixed(profile, seg=_LIQ_SEG):
    """First & last profile points are poles; returns verts list (same ordering every call)."""
    verts = []
    for i, (r, z) in enumerate(profile):
        if i == 0 or i == len(profile) - 1:
            verts.append((0.0, 0.0, z))
        else:
            for j in range(seg):
                a = 2 * math.pi * j / seg
                verts.append((r * math.cos(a), r * math.sin(a), z))
    return verts


def _revolve_faces(n_prof, seg=_LIQ_SEG):
    faces = []
    rings = n_prof - 2

    def ring(i, j):
        return 1 + (i - 1) * seg + (j % seg)
    bottom, top = 0, 1 + rings * seg
    for j in range(seg):
        faces.append((bottom, ring(1, j + 1), ring(1, j)))
    for i in range(1, rings):
        for j in range(seg):
            faces.append((ring(i, j), ring(i, j + 1), ring(i + 1, j + 1), ring(i + 1, j)))
    for j in range(seg):
        faces.append((ring(rings, j), ring(rings, j + 1), top))
    return faces


def _make_revolve_obj(name, profile, mat):
    me = bpy.data.meshes.new(name)
    me.from_pydata(_revolve_fixed(profile), [], _revolve_faces(len(profile)))
    me.validate()
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    C.finalize_shading(me, True, 50.0)
    obj = C.link(bpy.data.objects.new(name, me))
    C.assign(obj, mat)
    return obj


def mat_espresso_bulk():
    """Opaque stand-in for C.mat_espresso() in bulk (>1 cm deep the real one is black anyway):
    ~7 % cheaper per frame, loses only the faint amber glow just under the crema."""
    return C.mat_paint('A_EspressoBulk', (0.010, 0.0045, 0.002), rough=0.04, coat=0.0)


def make_cup_liquid(cup, level, crema=0.4, name=None, bulk_opaque=False):
    """Espresso body + crema filling the cup's inner wall to `level` (0 = empty, 1 = brim, i.e.
    z = fill_top_z).  crema = crema layer thickness in cm (clamped to 60 % of the liquid height, so
    early in a pour the cup holds mostly foam).  Objects are parented to the cup root.
    Body uses C.mat_espresso() (transmissive + absorption), or mat_espresso_bulk() if bulk_opaque.
    Returns dict(body, crema, cup, level, crema_thickness, surface_z).  Update in place with
    set_cup_liquid(liq, level, crema) or animate with animate_cup_fill()."""
    name = name or f"{cup['name']}_Espresso"
    inner = cup['inner_profile']
    bp, cp = _liquid_profiles(inner, level, crema)
    body = _make_revolve_obj(name, bp, mat_espresso_bulk() if bulk_opaque else C.mat_espresso())
    cr = _make_revolve_obj(name + '_Crema', cp, C.mat_crema())
    _adopt(cup['root'], [body, cr])
    liq = dict(body=body, crema=cr, cup=cup, level=level, crema_thickness=crema)
    liq['surface_z'] = CUP_INNER_FLOOR + level * (CUP_FILL_TOP - CUP_INNER_FLOOR)
    return liq


def set_cup_liquid(liq, level, crema=None):
    """Re-shape the liquid in place (same topology) for a new fill level / crema thickness."""
    crema = liq['crema_thickness'] if crema is None else crema
    bp, cp = _liquid_profiles(liq['cup']['inner_profile'], level, crema)
    for obj, prof in ((liq['body'], bp), (liq['crema'], cp)):
        co = [c for v in _revolve_fixed(prof) for c in v]
        obj.data.vertices.foreach_set('co', co)
        obj.data.update()
    hide = level <= 0.002
    liq['body'].hide_render = liq['crema'].hide_render = hide
    liq['level'], liq['crema_thickness'] = level, crema
    liq['surface_z'] = CUP_INNER_FLOOR + level * (CUP_FILL_TOP - CUP_INNER_FLOOR)


def animate_cup_fill(liq, level_fn, crema_fn=None):
    """Drive the fill per frame with a pure function of the frame number (deterministic):
    registers a frame_change_pre handler that calls set_cup_liquid(liq, level_fn(f), crema_fn(f))."""
    body_name, crema_name = liq['body'].name, liq['crema'].name

    def _handler(scene, *_):
        f = scene.frame_current
        b, c = bpy.data.objects.get(body_name), bpy.data.objects.get(crema_name)
        if b is None or c is None:
            return
        liq['body'], liq['crema'] = b, c
        set_cup_liquid(liq, level_fn(f), crema_fn(f) if crema_fn else None)
    bpy.app.handlers.frame_change_pre.append(_handler)
    _handler(bpy.context.scene)
    return _handler
