# Cloud shot brief: build one shot of the coffee film on a cloud machine

You are building ONE shot of a ~57 s industrial / mechanical-aesthetic product film,
"FROM BEAN TO CUP / 从一粒豆，到一杯咖啡". A coffee bean travels through precision machines and ends
as an espresso. Every shot must look like a premium machine-tool / Swiss-watch commercial: dark low-key
studio, crisp rim light along chamfered steel, precise mechanisms, macro detail, smooth motion-control camera.
Other shots are being built in parallel on other machines from the same spec, so follow the spec closely.

## 0. Setup (do this first)
- Repository root = your working directory; the film lives in `coffee_film/` (below: ROOT).
- Install the toolchain: `bash coffee_film/post/install_blender.sh` (Blender 5.3.1 -> `blender` on PATH,
  numpy/scipy/pillow). If ffmpeg is missing: `apt-get install -y ffmpeg`.
- CPU-only Cycles, 4 cores, all yours. ALWAYS run Blender as
  `blender -b --factory-startup --python <script> -- [args]` from inside ROOT.
- Never run one foreground command longer than ~9 min (use run_in_background for long renders).
- Scratch: /tmp/<shot>/ for throwaway renders.

## 1. Read first
- ROOT/STORYBOARD.md sections 1 and 2 (mandatory look + technical rules) and your shot's spec in section 3.
- ROOT/lib/common.py: the shared API (render setup + CLI, studio world, industrial materials,
  lathe/tube/box/round_corners/socket_screw/polar_array/text, make_bean/mat_bean, lights, camera_rig,
  easing, bake helpers, finalize). Example usage: ROOT/shots/_libtest.py.
- ROOT/lib/assets.py: shared hero props (portafilter, tamper, glass cup + liquid) — API summary below.
- For continuity of style, look at an existing finished shot: ROOT/shots/s01_origin.py (excellent reference
  for camera markers, light linking, per-setup lights, keyframed samples, baked world).
- Blender 5.x API notes: texture/attribute nodes output 'Factor' (not 'Fac'); Action fcurves live in layered
  channelbags (use C.fcurves_of); Principled sockets are 'Base Color','Metallic','Roughness','Coat Weight',
  'Transmission Weight','Emission Color','Emission Strength','Anisotropic','Tangent'...; use C.sock(node, name)
  for Mix/MapRange nodes with duplicate socket names. Geometry Nodes groups need interface sockets:
  ng.interface.new_socket(name='Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry').
- Scale: 1 BU = 1 cm. A bean is ~1.1 x 0.8 x 0.55 BU. camera_rig(fstop=) takes a REAL f-number.
- View renders with the Read tool on the PNG path. Contact sheets:
  `python3 ROOT/post/contact_sheet.py OUT.png img1.png img2.png ...` (or `--dir DIR --every N`).
- Quality presets: preview 960x540 16spp (default), draft 1280x720, final 1920x1080 32spp.
  Measure final cost with `-- --stills N --quality final` (target <= 25 s/frame, hard cap 40 s on 4 cores).

## 2. Hard rules
- Write ONLY: ROOT/shots/<shot>.py, optional helper modules ROOT/lib/<shot>_*.py, and ROOT/review/<shot>/.
- Do NOT edit lib/common.py, lib/assets.py, STORYBOARD.md, other shots, or post/ — other machines depend on
  them. If a shared helper is wrong or missing, override/monkeypatch it inside your own shot file and note it
  in your report.
- Exactly the frame count in the spec; SHOT id = file stem; every frame must render correctly in isolation
  (deterministic; any sim baked inside the script; frame_change_pre handlers must be pure functions of the frame).
- Keep the lower-left title-safe zone (x < 32 %, y > 80 % of frame) free of critical detail.
- Emit the spec's events through C.finalize(SHOT, args, events) exactly like s01_origin.py.

## 3. Quality bar (check every iteration, be your own harsh critic)
1. Reads instantly: one clear subject, clear story beat, strong silhouette and rim light.
2. Industrial precision: chamfers catching light, correct machining finishes, fasteners, engraved scales,
   split lines, believable mechanism logic (parts connect, pivots exist, things are supported).
3. Exposure: deep blacks but subject readable; no large clipped areas; no muddy flat grey.
4. Physical plausibility: real-world scale, no interpenetration, nothing floating, contacts touch.
5. Camera: deliberate composition, focus on the right thing, smooth eased moves.
6. Technical: no fireflies/blotches, no z-fighting, no missing materials (pink), no black frames.

## 4. Process
1. Read the docs/API. Plan set, mechanism logic, camera setups (markers), lighting, event list.
2. Build incrementally. Render preview stills at the key beats and LOOK at them. Iterate many times
   (expect 8-15 render/inspect cycles): composition, exposure, materials, detail, scale, intersections.
3. Motion check: a cheap strided sequence (e.g. `--stills 1,7,13,... --res 40 --samples 6 --out /tmp/<shot>/motion`)
   as a contact sheet; verify the action reads, timing matches the beats, nothing pops or intersects,
   camera moves are smooth.
4. Measure one representative frame at `--quality final`; optimise if > 25 s (see s01_origin.py tricks:
   baked world equirect, keyframed per-setup samples 10-16 spp with OIDN, light linking, fewer glass bounces).
5. INDEPENDENT REVIEW: spawn a fresh subagent (Agent tool) as an art director + technical QA that did not build
   the shot. Give it this brief's sections 1-3, the spec, the script path and your stills; ask it to render its
   own strided motion contact sheet + 2-3 stills of frames it chooses, read the script (timing, events,
   determinism) and return a prioritised issue list (blocker/major/minor) with concrete Blender-level fixes.
   It must not edit files.
6. Fix every blocker and major issue (minor ones where they help); verify each fix visually.
7. Finish with fresh preview stills at the key beats in ROOT/renders/<shot>/preview/ and a contact sheet,
   plus a strided motion contact sheet of the final version.

## 5. Deliverables + git (your branch was given to you; never push anywhere else, no pull request)
- Commit and push work in progress at least every ~45 minutes (script only), so it is never lost.
- At the end, put into ROOT/review/<shot>/ (convert PNG to JPEG q88 with PIL to keep it small):
  key-beat stills (stills_fNNNN.jpg), contact.jpg, motion.jpg, and REPORT.md containing: summary (set,
  mechanisms, cameras, lighting, techniques), measured final s/frame, the events list, the reviewer's issues
  and what you fixed, known issues left, and any monkeypatches of shared helpers.
- `git add coffee_film/shots/<shot>.py coffee_film/lib/<shot>_*.py coffee_film/review/<shot>` (use -f if
  ignored), commit, push to your branch (retry up to 4 times with backoff on network errors).
- Your final message: the branch, the commit hash, measured s/frame, and the known issues.

## 6. Shot-specific guidance
### S03 grind (s03_grind, 216 frames, key beats 1,30,60,90,120,160,210)
- Conical burr teeth must be REAL geometry (e.g. lathe a cone then displace vertices with a helical sawtooth
  f(angle - k*z), or polar-array twisted blade ridges). Outer ring burr with inward teeth. Spur gear with real
  involute-ish teeth (polygon). Cut-away section faces in C.mat_section() orange.
- Grounds stream: thousands of tiny granules. Deterministic options: (a) Geometry Nodes points whose positions are
  a pure function of the frame (Scene Time) + per-point random, instanced with a small irregular granule mesh;
  (b) a frame_change_pre handler that rebuilds a vertex-only mesh from a pure function of the frame, with an
  instanced child granule (instance_type='VERTS'). Use motion blur only if affordable; streak-stretching the
  granules along velocity is a cheaper alternative.
- The basket below the chute is the shared portafilter from lib/assets.py (import assets as A). Roasted beans:
  C.make_bean(..., roast ~0.85) + C.set_roast; the hero is seed=7.
### S04 tamp (s04_tamp, 192 frames, key beats 1,50,95,112,124,150,190)
- Use the shared portafilter + tamper from lib/assets.py (import assets as A).
- Grounds mound: a dense radial grid mesh inside the basket with shape keys Mound -> Tamped. Put granules on the
  mesh VERTICES (stable indices, seeded jitter) via Geometry Nodes Instance on Points, NOT Distribute Points on
  Faces (that re-randomises as the mesh deforms and flickers). Granules should sink/flatten as it tamps
  (e.g. scale instances by the shape-key value or hide them after the tamp, crossfading to a compressed-puck
  material with a faint concentric imprint).
- Tamper must never intersect the basket wall; its base diameter is just under the basket inner diameter.
  The tamper face must stay at or above z = -1.45 in portafilter coordinates (puck top around -0.7).
### S05 extract (s05_extract, 264 frames, key beats 1,40,58,90,118,150,200,260)
- Use the shared portafilter (bottomless) + glass cup from lib/assets.py (import assets as A).
- Gauge needle: 0 -> 9 bar with C.damped_spring overshoot then a small high-frequency tremble (sin at ~6-8 Hz,
  amplitude 0.5-1 deg).
- Extraction: droplets = small spheres/blobs growing at the basket underside (placed on A.basket_hole_centers()
  at z = basket_floor_bottom_z), sliding to the centre and merging into a thin tapered stream (lathe or curve with
  slight noise wobble) whose length grows downward to the cup. Use C.mat_espresso (absorption makes thin parts
  amber) and a back/rim light behind the stream so it glows. Cup fill: espresso body rising + crema layer
  (A.make_cup_liquid / A.animate_cup_fill); never intersect the inner glass wall. Glass is expensive: keep the cup
  modest in frame or use bulk_opaque=True when it does not show.
### S06 serve (s06_serve, 192 frames, key beats 1,40,80,110,150,192)
- Use the shared glass cup (+ liquid helpers) from lib/assets.py (import assets as A); a few roasted beans
  (make_bean roast ~0.8, the hero is seed=7). Background: a simplified chrome group head far behind, out of focus.
- Steam is optional and must be cheap (no volumes): e.g. a few thin curved ribbons with a transparent/emissive
  gradient material and animated noise, very subtle. Skip it if it looks fake.
- End composition must leave clean negative space for the end title (upper third or right third); the end
  title appears from frame 112. State in REPORT.md where the free space is (e.g. "upper third, centred").
- Mind the double-wall glass optics note in the assets API below (mirrored crema seen from above the rim).

## 7. Shared props API (lib/assets.py, written by its author)
import common as C; import assets as A. Each make_* builds its parts under one root Empty in real cm, Z up, and returns a dict. Children are parented with an identity inverse, so animate only d['root'] (or d['handle'] for the tamper spring).

make_portafilter(name='Portafilter', bottomless=True, loc=(0,0,0), rot=(0,0,0)) -> dict
  Local frame: origin on the brew axis. z=0 is the TOP of the basket rim (gasket sealing plane). The handle points along local -Y and drops 12 deg. Lugs are centred at 0 and 180 deg (+X/-X). Locking is a +Z (CCW from above) rotation; the lug tops ramp 1 mm lower toward +angle.
  Objects: root, body, basket, lugs[2], neck, ferrule, handle (walnut), endcap, screw, spouts ([] when bottomless).
  Dims:
    basket_inner_radius 2.92 (walls are straight from z=0 down to basket_straight_z -1.45, then narrow to 2.86 with a 0.22 fillet into the floor); basket_inner_radius_at(z) callable
    basket_rim_z 0.0, basket_floor_z -2.20 (inner floor), basket_floor_bottom_z -2.28 (underside)
    basket_flange_radius 3.45, basket_thickness 0.08
    body_top_z -0.085, body_bottom_z -1.92 (the basket sticks out 0.36 below the body ring), body_radius 3.74
    lug_angles (0,180), lug_radius 4.40, lug_width_deg 38
    handle_origin (0,-3.16,-0.98), handle_dir (unit Vector), handle_end (end-cap face, about (0,-17.7,-4.07))
    hole_centers (889 (x,y) pairs), hole_radius 0.024, hole_pitch 0.15
  A.basket_hole_centers() returns exactly the hex lattice used in the shader, so droplets in S05 can sit on the holes. Holes are see-through (Transparent BSDF) on both floor faces, inside a 2.35 radius.
  Materials: A_PFSteel (turned), A_BasketSteel (holes), A_Walnut (custom straight grain), A_Brass, A_CapSteel.

make_tamper(name='Tamper', loc, rot, text='58.35') -> dict
  Local frame: root origin = centre of the flat base's BOTTOM face (z=0 is the tamping face).
  Objects: root, base (fixed: stainless disc with turned grooves, hub and shaft), and handle (an Empty at z=0 that carries the spring-loaded collar (brass), grip (dark anodized with a knurled band z 3.26-7.15) and cap (turned steel with an etched '58.35', 'CALIBRATED 15 KG' and a 72-tick ring)), plus etch[3].
  Dims: base_radius 2.9175, base_height 1.10, spring_travel 0.25 (calibrated stop: handle.location.z = -0.25 closes the gap between collar and base), height 8.26, collar_bottom_z 1.35.

make_glass_cup(name='GlassCup', loc, rot, scale_marks=True, mark_angle=-58) -> dict
  Local frame: origin = centre of the foot, z=0 on the table.
  Geometry: one closed double-wall borosilicate solid (IOR 1.47). Rim top 6.5, outer radius 3.17, rolled rim 0.6 thick. The inner bowl floats with an air gap around and under it; the base is 0.42 thick.
  Optional etched ml scale: ticks every 10 ml, numbers 20/40/60 and an 'ml' label, centred at mark_angle (0 = +X, -90 faces a camera on -Y).
  Dims: height 6.5, outer_radius, inner_radius_top 2.56, inner_floor_z 1.55, fill_top_z 6.2, inner_profile [(r,z)...] bottom to top, inner_radius_at(z) callable, volume_ml(level) (86 ml at level 1, 57.6 ml at 0.7), level_for_ml(ml).

make_cup_liquid(cup, level, crema=0.4, name=None, bulk_opaque=False) -> dict(body, crema, cup, level, crema_thickness, surface_z)
  level 0..1 maps linearly from inner_floor_z (1.55) to fill_top_z (6.2).
  crema is the layer THICKNESS in cm, clamped to 60% of the liquid height.
  The body is inset 0.006 and the crema 0.003 from the inner wall; the crema overlaps 0.02 into the body so no faces coincide. The crema has a meniscus and a slight dome.
  Body uses C.mat_espresso, or A.mat_espresso_bulk() (opaque) when bulk_opaque=True. Crema uses C.mat_crema.
  Liquid objects are parented to the cup root.

set_cup_liquid(liq, level, crema=None) reshapes the liquid in place with the same topology, and hides it when level <= 0.002.

animate_cup_fill(liq, level_fn, crema_fn=None) registers a frame_change_pre handler that depends only on the frame number. Checked: frames 3 and 6 rendered at different levels in one session with persistent data.

Also public: basket_inner_profile(); materials mat_pf_steel, mat_basket, mat_walnut, mat_brass, mat_tamper_steel, mat_knurl_dark, mat_anod_dark, mat_glass, mat_glass_etch, mat_engrave_light, mat_espresso_bulk; constants such as PF_BODY_BOTTOM, BASKET_FLOOR_BOTTOM_Z, TAMPER_R, CUP_FILL_TOP.

Test command: blender -b --factory-startup --python shots/_assets_test.py -- --stills 1,2,3,4,5,6,7
  The test also shows how to rest the portafilter on a counter: it solves the tilt (about -8.0 deg) so the end cap and the basket floor both touch.

Known issues reported by the assets author:
- Render cost of the glass. A frame-filling cup close-up at final quality (1920x1080, 32 spp) took 97 s wall clock while another agent was rendering (load average about 4-5). At half resolution it uses about 55 s of CPU, so a frame on a free machine is probably around 45-55 s, above the 40 s cap. The cost is spread across the double-wall glass (4 surfaces), the absorbing espresso, the crema subsurface scattering in C.mat_crema and the world shader. Ways for S05/S06 to cut it: keep the cup smaller in frame; make_cup_liquid(..., bulk_opaque=True) saves about 7% (19% if crema subsurface scattering is also off) and only loses a faint amber band under the crema; lower the bounce counts (gave no real saving in my test).
- Double-wall optics. Seen from slightly above the rim, the far inner wall above the liquid (and the thick near rim) shows a bright mirrored copy of the crema. This is physically plausible (total internal reflection across the air gap) but can read as a second crema layer, most strongly at low fill (frame 6). S06 may want camera elevations that avoid it, or a thinner layer of liquid above the cup line.
- The basket holes are shader-only (Transparent BSDF), not geometry. They look right from any angle, but droplets in S05 must be real objects placed with A.basket_hole_centers() at z = basket_floor_bottom_z (-2.28). With a puck in the basket the holes show the puck's underside; with no puck they show whatever is behind (black against the studio world).
- Liquid fill animation uses a frame_change_pre handler (a pure function of the frame number). It is lost if a shot saves a .blend and renders it in a different process; shots must build and render in the same run, as the pipeline already does.
- Tamper vs basket fit: the tamper face radius is 2.9175 and the basket inner radius is 2.92 only in the straight zone (z >= -1.45 in portafilter coordinates). Below that the wall narrows to 2.86, so in S04 the tamper face must stay at or above z = -1.45 (the puck top should be around -0.7).
- The test scene uses its own non-specular near-black floor and dedicated glass strip lights (the default glossy backdrop at grazing angles reflected the world panels as large grey areas). These lighting choices are not in assets.py; each shot must light the props itself. The test scene also puts two portafilters in two separate stations far apart.
- The mat_glass_etch scale marks are thin one-sided ribbons and text meshes 0.003 cm off the outer wall. Up close at a grazing angle they can look slightly raised. Pass scale_marks=False if a shot does not want them.
- No common.py changes were made. Materials are new names prefixed A_ (A_Walnut is a custom straight-grain walnut, because C.mat_wood's growth rings sit on the same axis as a turned handle and come out nearly uniform).

