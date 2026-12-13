"""Library test scene: material swatches + beans. Not part of the film.
blender -b --factory-startup --python shots/_libtest.py -- --stills 1 [--quality draft]
          (add  -- ... --view beans  for a macro bean shot)
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib'))
import common as C  # noqa: E402

view = 'swatch'
if '--view' in sys.argv:
    view = sys.argv[sys.argv.index('--view') + 1]
    i = sys.argv.index('--view')
    del sys.argv[i:i + 2]

args = C.parse_args()
C.reset_scene()
C.setup_scene(24, args.quality, args.samples, args.res)
C.setup_world()
C.backdrop(width=600, depth=300, height=250, curve_r=80, loc=(0, 60, 0))

if view == 'swatch':
    # row 1: metals
    C.box('Brushed', (8, 8, 1.2), C.mat_brushed_steel(), bevel=0.15, loc=(-24, 0, 0.6))
    prof = C.round_corners([(0, 0), (3.6, 0), (3.6, 1.5), (3.0, 1.5), (3.0, 3.0), (2.0, 3.6), (0, 3.6)], 0.12, 3)
    C.lathe('Turned', prof, 128, C.mat_turned_steel(), loc=(-13, 0, 0))
    kn = C.cylinder('Knurl', 2.2, 4.0, C.mat_knurled(), chamfer=0.15, loc=(-4, 0, 0))
    C.tube('BrassRing', 3.2, 2.2, 1.6, C.mat_brass(), chamfer=0.12, loc=(5, 0, 0))
    C.tube('CopperTube', 1.0, 0.8, 7, C.mat_copper(), loc=(11, 0, 3.6), rot=(0, 90, 0))
    C.cylinder('Anod', 2.6, 3.0, C.mat_anodized(), chamfer=0.2, loc=(19, 0, 0))
    C.box('Powder', (6, 6, 4), C.mat_powdercoat(), bevel=0.3, loc=(27, 0, 2))
    import bpy
    bpy.ops.mesh.primitive_uv_sphere_add(radius=2.0, location=(34, 0, 2), segments=64, ring_count=32)
    sp = bpy.context.active_object
    sp.data.materials.append(C.mat_chrome())
    for p in sp.data.polygons:
        p.use_smooth = True
    # row 2: cup + coffee + beans
    cup = C.lathe('Cup', C.round_corners([(2.6, 0.0), (3.0, 0.0), (3.4, 6.0), (3.15, 6.0), (2.8, 0.5), (0.0, 0.5)][::-1], 0.08, 2), 128,
                  C.mat_glass(), closed=False, loc=(-10, -14, 0))
    cup2 = C.lathe('CupSolid', [(0.0, 0.0), (3.0, 0.0), (3.4, 6.0), (3.15, 6.0), (2.8, 0.5), (0.0, 0.5)], 128,
                   C.mat_glass(), closed=True, loc=(-10, -14, 0))
    bpy.data.objects.remove(cup)
    C.lathe('Coffee', [(0, 0.55), (2.84, 0.55), (3.1, 4.0), (0, 4.0)], 96, C.mat_espresso(), closed=True,
            loc=(-10, -14, 0))
    C.lathe('Crema', [(0, 4.0), (3.1, 4.0), (3.13, 4.4), (0, 4.45)], 96, C.mat_crema(), closed=True, loc=(-10, -14, 0))
    C.lathe('Saucer', C.round_corners([(0, 0), (5.5, 0), (6.5, 0.6), (6.4, 0.75), (5.2, 0.3), (0, 0.3)], 0.1, 2),
            128, C.mat_ceramic(), closed=True, loc=(2, -14, 0))
    for i, r in enumerate([0.0, 0.3, 0.55, 0.8, 1.0]):
        b = C.make_bean(f'B{i}', seed=i, detail='high', roast=r, loc=(8 + i * 2.0, -14, 0.25),
                        rot=(180 if i % 2 else 0, 0, 30 * i))
    C.studio_rig(target=(4, -5, 2), dist=90)
    C.camera_rig(loc=(4, -78, 30), target=(4, -5, 1.5), lens=40, fstop=8.0)
elif view == 'beans':
    for i, r in enumerate([0.0, 0.85]):
        C.make_bean(f'B{i}', seed=3 + i, detail='hero', roast=r, loc=(-0.75 + 1.5 * i, 0, 0.2),
                    rot=(180 if i else 0, 0, 20 - 40 * i))
    C.make_bean('Bflat', seed=9, detail='hero', roast=0.75, loc=(0.2, 1.2, 0.3), rot=(180, 0, 80))
    C.box('Plate', (30, 30, 1), C.mat_brushed_steel(scale=6), bevel=0.05, loc=(0, 0, -0.5))
    C.studio_rig(target=(0, 0, 0), dist=12)
    C.camera_rig(loc=(1.5, -5.5, 3.2), target=(0, 0.2, 0.2), lens=85, fstop=22)

C.finalize('_libtest_' + view, args)
