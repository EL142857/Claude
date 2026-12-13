"""Prop test for lib/assets.py (portafilter, tamper, double-wall glass + espresso). Not part of the film.

blender -b --factory-startup --python shots/_assets_test.py -- --stills 1,2,3,4,5,6
  frame 1: UNDER  - low macro under the bottomless basket (perforated floor, lugs, body ring)
  frame 2: HERO   - 3/4 hero of portafilter on a stand, tamper and glass (fill 0.7)
  frame 3: CUP    - double-wall glass with espresso at fill 0.7 (crema 0.4)
  frame 4: TAMPER - low macro of the calibrated tamper (turned face edge, brass collar, knurl)
  frame 5: PF     - 3/4 high close-up of the portafilter (basket lip, lugs, handle)
  frame 6: CUP    - same as 3 but fill 0.25 via A.animate_cup_fill (checks the frame handler)
Each frame has its own camera (timeline markers); stations far apart so their lights don't mix.
"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib'))
import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402

import common as C  # noqa: E402
import assets as A  # noqa: E402

SHOT, FRAMES = '_assets_test', 6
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
ped_p = C.round_corners([(0, 0), (4.0, 0), (4.0, 5.0), (3.02, 5.0), (3.02, 4.45), (0, 4.45)],
                        [0, 0.05, 0.12, 0.04, 0.03, 0], 4)
PFP = Vector((-5, 4, 0))
C.lathe('Stand', ped_p, 128, C.mat_anodized(), loc=tuple(PFP))
pf = A.make_portafilter('PF', loc=tuple(PFP + Vector((0, 0, 5.0 - A.PF_BODY_BOTTOM))), rot=(0, 0, -35))
tmp = A.make_tamper('Tamper', loc=(6.5, 9, 0), rot=(0, 0, 20))
cup = A.make_glass_cup('Cup', loc=(15.5, -1.5, 0), rot=(0, 0, 0), mark_angle=-80)
liq = A.make_cup_liquid(cup, 0.7, crema=0.4)
A.animate_cup_fill(liq, lambda f: 0.25 if f == 6 else 0.7)      # frame 6 checks the per-frame refill
for i, (x, y, rz) in enumerate([(11.2, -5.0, 30), (12.4, -6.2, 115), (19.6, -4.4, 70)]):
    C.make_bean(f'Bean{i}', seed=11 + i, detail='high', roast=0.8, loc=(x, y, 0.27), rot=(0, 0, rz))
T0 = Vector((5, 2, 4))
C.area_light('Key', tuple(T0 + Vector((-38, -42, 40))), tuple(T0), (30, 22), 0.9, 5600)
C.area_light('RimL', tuple(T0 + Vector((-40, 40, 18))), tuple(T0), (2.5, 40), 2.6, 7000, spread_deg=25)
C.area_light('RimR', tuple(T0 + Vector((42, 36, 16))), tuple(T0), (2.5, 40), 2.6, 7000, spread_deg=25)
C.area_light('Top', tuple(T0 + Vector((0, 6, 55))), tuple(T0), (40, 30), 0.25, 6000)
C.area_light('Fill', tuple(T0 + Vector((45, -40, 8))), tuple(T0), (25, 25), 0.06, 5000)
cams['H'] = C.camera_rig(loc=(-1, -50, 21), target=(3.5, 3, 3.8), lens=50, fstop=11)[0]
bc = PFP + Vector((0, 0, 5.0 - A.PF_BODY_BOTTOM))
cams['P'] = C.camera_rig(loc=tuple(bc + Vector((13, -17, 13))), target=tuple(bc + Vector((-1.6, -1.2, -1.2))), lens=70,
                         fstop=16, focus=tuple(bc + Vector((1.5, -2.0, -0.5))))[0]
cams['C'] = C.camera_rig(loc=(15.5 - 9.5, -1.5 - 25, 3.4 + 7.5), target=(15.5, -1.5, 3.3), lens=90, fstop=8)[0]
tc = Vector((7.5, 6, 0))
cams['T'] = C.camera_rig(loc=tuple(tc + Vector((-11, -27, 6.5))), target=tuple(tc + Vector((0, 0, 3.9))),
                         lens=62, fstop=16, focus=tuple(tc + Vector((-0.8, -1.8, 3.0))))[0]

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
for f, k in ((1, 'U'), (2, 'H'), (3, 'C'), (4, 'T'), (5, 'P'), (6, 'C')):
    m = s.timeline_markers.new(k, frame=f)
    m.camera = cams[k]
s.camera = cams['U']

C.finalize(SHOT, args)
