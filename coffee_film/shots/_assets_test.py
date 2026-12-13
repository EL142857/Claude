"""Prop test for lib/assets.py (portafilter, tamper, double-wall glass + espresso). Not part of the film.

blender -b --factory-startup --python shots/_assets_test.py -- --stills 1,2,3,4,5,6,7
  frame 1: UNDER  - low macro under the bottomless basket (perforated floor, lugs, body ring)
  frame 2: HERO   - 3/4 hero: portafilter resting on the counter, tamper, glass (fill 0.7)
  frame 3: CUP    - double-wall glass with espresso at fill 0.7 (crema 0.4)
  frame 4: TAMPER - low macro of the calibrated tamper (turned face edge, brass collar, knurl)
  frame 5: PF     - 3/4 high close-up of the portafilter (basket lip, lugs, handle)
  frame 6: CUP    - same as 3 but fill 0.25 via A.animate_cup_fill (checks the frame handler)
  frame 7: CAP    - macro of the tamper's laser-etched top cap
Each frame has its own camera (timeline markers); stations far apart so their lights don't mix.
"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib'))
import bpy  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402

import common as C  # noqa: E402
import assets as A  # noqa: E402

SHOT, FRAMES = '_assets_test', 7
args = C.parse_args()
C.reset_scene()
s = C.setup_scene(FRAMES, args.quality, args.samples, args.res)
C.setup_world()
cams = {}

# ---------------------------------------------------------------- HERO station (origin)
floor_m = bpy.data.materials.new('TestFloor')
nb = C.NB(floor_m.node_tree)
bs = nb.n('ShaderNodeBsdfPrincipled', Roughness=0.85)
C.sock(bs, 'Base Color').default_value = (0.006, 0.006, 0.0065, 1)
C.sock(bs, 'Specular IOR Level').default_value = 0.0
C._finish(nb, bs)
C.backdrop(width=400, depth=200, height=150, curve_r=60, loc=(0, 60, 0), mat=floor_m)


def lowest_z(objs, m_root):
    """World min z of the given root children for a root matrix m_root (mesh vertices)."""
    z = 1e9
    for o in objs:
        m = m_root @ o.matrix_basis
        for v in o.data.vertices:
            z = min(z, (m @ v.co).z)
    return z


# portafilter lying on the counter: it rests on the basket floor edge and the handle end cap
PFP, YAW = Vector((-2.0, -0.5, 0)), -118.0
pf = A.make_portafilter('PF')
front, back = [pf['endcap'], pf['handle']], [pf['basket'], pf['body']]
lo, hi = -20.0, 0.0
for _ in range(30):
    a = (lo + hi) / 2
    m = Matrix.Rotation(math.radians(YAW), 4, 'Z') @ Matrix.Rotation(math.radians(a), 4, 'X')
    if lowest_z(front, m) < lowest_z(back, m):
        hi = a
    else:
        lo = a
m = Matrix.Rotation(math.radians(YAW), 4, 'Z') @ Matrix.Rotation(math.radians(a), 4, 'X')
pf['root'].location = PFP + Vector((0, 0, -min(lowest_z(front, m), lowest_z(back, m))))
pf['root'].rotation_euler = m.to_euler('XYZ')
print(f'[assets_test] portafilter tilt {a:.2f} deg, root z {pf["root"].location.z:.3f}')
tmp = A.make_tamper('Tamper', loc=(6.0, 8.0, 0), rot=(0, 0, 20))
CUP0 = Vector((12.8, -1.5, 0))
cup = A.make_glass_cup('Cup', loc=tuple(CUP0), mark_angle=-80)
liq = A.make_cup_liquid(cup, 0.7, crema=0.4)
A.animate_cup_fill(liq, lambda f: 0.25 if f == 6 else 0.7)      # frame 6 checks the per-frame refill
for i, (x, y, rz) in enumerate([(8.6, -4.6, 30), (9.9, -5.7, 115), (17.4, -3.8, 70)]):
    C.make_bean(f'Bean{i}', seed=11 + i, detail='high', roast=0.8, loc=(x, y, 0.27), rot=(0, 0, rz))
T0 = Vector((4, 2, 4))
C.area_light('Key', tuple(T0 + Vector((-38, -42, 40))), tuple(T0), (30, 22), 0.9, 5600)
C.area_light('RimL', tuple(T0 + Vector((-40, 40, 18))), tuple(T0), (2.5, 40), 2.6, 7000, spread_deg=25)
C.area_light('RimR', tuple(T0 + Vector((42, 36, 16))), tuple(T0), (2.5, 40), 2.6, 7000, spread_deg=25)
C.area_light('Top', tuple(T0 + Vector((0, 6, 55))), tuple(T0), (40, 30), 0.25, 6000)
C.area_light('Fill', tuple(T0 + Vector((45, -40, 8))), tuple(T0), (25, 25), 0.06, 5000)
# glass strips: tall narrow soft boxes behind the cup -> crisp vertical edge lines in the glass
CC = CUP0 + Vector((0, 0, 3.3))
C.area_light('CupStripL', tuple(CC + Vector((-13, 13, 3))), tuple(CC), (1.6, 16), 2.2, 7000, spread_deg=40)
C.area_light('CupStripR', tuple(CC + Vector((14, 11, 2))), tuple(CC), (1.6, 16), 2.2, 7000, spread_deg=40)
C.area_light('CupTop', tuple(CC + Vector((-3, 6, 24))), tuple(CC), (10, 10), 0.7, 6000, spread_deg=60)

cams['H'] = C.camera_rig(loc=(3.0, -39, 13.0), target=(4.8, 1.5, 2.9), lens=44, fstop=11)[0]
mw = Matrix.Translation(pf['root'].location) @ m          # portafilter root -> world


def pfw(x, y, z):
    return tuple(mw @ Vector((x, y, z)))


cams['P'] = C.camera_rig(loc=pfw(13, -15, 11), target=pfw(-0.5, -4.0, -1.2), lens=60, fstop=16,
                         focus=pfw(1.8, -3.0, -0.5))[0]
cams['C'] = C.camera_rig(loc=tuple(CC + Vector((-9.5, -25, 7.6))), target=tuple(CC), lens=90, fstop=11)[0]
tc = Vector((6.0, 8.0, 0))
cams['T'] = C.camera_rig(loc=tuple(tc + Vector((-11, -27, 6.5))), target=tuple(tc + Vector((0, 0, 3.9))),
                         lens=62, fstop=16, focus=tuple(tc + Vector((-0.8, -1.8, 3.0))))[0]
ctop = tc + Vector((0, 0, tmp['height']))
cams['K'] = C.camera_rig(loc=tuple(ctop + Vector((-2.5, -7.5, 9.0))), target=tuple(ctop + Vector((0, 0.1, 0))), lens=90,
                         fstop=22)[0]

# ---------------------------------------------------------------- UNDER station (far away)
P = Vector((-400, 0, 40))
pfu = A.make_portafilter('PFU', loc=tuple(P), rot=(0, 0, 125))
floor_c = P + Vector((0, 0, A.BASKET_FLOOR_BOTTOM_Z))
cam_loc = floor_c + Vector((3.0, -15.0, -17.0))
cams['U'] = C.camera_rig(loc=tuple(cam_loc), target=tuple(floor_c + Vector((0.6, 0.4, 0.9))), lens=55, fstop=16,
                         focus=tuple(floor_c))[0]
# soft box that the downward-facing floor mirrors (placed on the reflected view ray)
v = floor_c - cam_loc
refl = Vector((v.x, v.y, -v.z)).normalized()
C.area_light('U_Mirrorbox', tuple(floor_c + refl * 28 + Vector((-6, 0, 0))), tuple(floor_c), (16, 26), 0.9, 6500)
C.area_light('U_RimL', tuple(P + Vector((-16, 10, 3))), tuple(P + Vector((0, 0, -1))), (1.2, 18), 4.0, 7000,
             spread_deg=50)
C.area_light('U_RimR', tuple(P + Vector((15, 12, 1))), tuple(P + Vector((0, 0, -1))), (1.2, 18), 3.0, 7000,
             spread_deg=50)
C.area_light('U_Key', tuple(P + Vector((-14, -16, -14))), tuple(floor_c), (14, 14), 0.5, 5600)

# ---------------------------------------------------------------- cameras per frame
for f, k in ((1, 'U'), (2, 'H'), (3, 'C'), (4, 'T'), (5, 'P'), (6, 'C'), (7, 'K')):
    m = s.timeline_markers.new(k, frame=f)
    m.camera = cams[k]
s.camera = cams['U']

C.finalize(SHOT, args)
