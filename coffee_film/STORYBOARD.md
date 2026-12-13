# FROM BEAN TO CUP · 从一粒豆，到一杯咖啡

A ~58 s industrial product film. One coffee bean travels through precision machines,
from a green seed to a finished espresso. Every stage is shot like a high-end
machine-tool or watch commercial: dark studio, crisp rim light on chamfered steel,
slow motion-control camera moves, macro detail, mechanical precision.

Total runtime: opening title 2.5 s (post) + 6 rendered chapters (1224 frames = 51.0 s) + end card 4 s (post).
24 fps. 1920×1080 final. Rendered with Blender 5.3 Cycles (CPU), scripted in Python.

| # | file | chapter | frames | seconds |
|---|------|---------|--------|---------|
| S01 | `shots/s01_origin.py` | ORIGIN · 生豆 | 144 | 6.0 |
| S02 | `shots/s02_roast.py` | ROAST · 烘焙 | 216 | 9.0 |
| S03 | `shots/s03_grind.py` | GRIND · 研磨 | 216 | 9.0 |
| S04 | `shots/s04_tamp.py` | TAMP · 压粉 | 192 | 8.0 |
| S05 | `shots/s05_extract.py` | EXTRACT · 萃取 | 264 | 11.0 |
| S06 | `shots/s06_serve.py` | SERVE · 成杯 | 192 | 8.0 |

Frame counts are fixed: the soundtrack and edit are built against them.

---

## 1. Look and feel (applies to every shot)

**Mood.** Low-key and contrasty. Near-black backgrounds with pools of light. The beauty comes
from highlights running along machined edges, not from flat fill. Think of a Swiss
watch commercial or a CNC machine-tool reel.

**Palette.**
- Graphite / black: powder-coated housings, dark anodized aluminium, the background.
- Neutral steel: brushed, turned (lathe rings), bead-blasted, polished chrome.
- Warm accents, used sparingly: brass and copper fittings, the orange heat glow of the roaster,
  amber espresso, and the hazelnut crema.
- Signature accent: **safety-orange section cuts** (`C.mat_section()`). Every cut-away (roaster,
  grinder, maybe the group head) shows its cut faces in this flat orange, like an engineering
  drawing. It's the film's visual motif, so use it consistently.
- Light colour: cool white key and rims (5600–7000 K). Warmth comes only from coffee and heat.

**Materials** (all from `lib/common.py`). Every metal part should have a finish that fits its
manufacturing process: turned rings on round parts (`mat_turned_steel`, `mat_metal(finish='turned')`),
linear brushing on flat plates, knurling on grips (`mat_knurled`), and bead-blasting on housings.
Give every hard edge a chamfer or fillet (`C.round_corners` in lathe profiles,
`bevel=` on boxes). A machine with sharp CG edges looks fake; chamfers that catch a line of
light look precise.

**Engineering details sell the realism.** Use socket-head cap screws in bolt circles
(`C.socket_screw` + `C.polar_array`), hex nuts, gaskets (`mat_rubber`), engraved scale ticks and
numbers (`C.text` with `C.mat_engrave()`, small `extrude`), sight glasses, split lines between
parts (0.05–0.2 mm gaps), and pivot pins. Keep the detail purposeful: one well-made machine,
not clutter.

**Camera.** A motion-control rig: perfectly smooth, eased moves (`C.ease_in_out_sine`,
`C.smootherstep`), with no shake. Macro and telephoto lenses (60–135 mm) and shallow depth of field.
`camera_rig(fstop=...)` takes a **real** f-number. Each camera setup has one clear move
(slide, push, crane or orbit). A chapter may cut between 2–3 camera setups using timeline
markers (`m = scene.timeline_markers.new('A', frame=1); m.camera = cam`). Keep each setup at
least 2 s long.

**Motion.** Mechanical: things accelerate and decelerate like servos (ease curves), lock
with a tiny overshoot (`C.damped_spring`), and needles tremble. Gravity is 981 cm/s² (falls look
right at 24 fps; slow-motion moments are fine if they're deliberate).

**Composition / title-safe.** Post adds a small chapter label (e.g. `02 — ROAST 烘焙`) in the
**lower-left corner**, roughly the region x < 32 %, y > 80 % of the frame. Keep critical detail out of it.
S06 also needs clean negative space (upper or right third) for the end title.

**Flow / continuity.** The story moves **downward with gravity** through each machine:
the bean drops out of S01, falls into the roaster, falls into the grinder hopper, and grounds fall into
the basket. Espresso falls into the cup. Cuts land on motion.
- Hero bean: `C.make_bean('HeroBean', seed=7, detail='hero')`, green (roast 0) in S01,
  roast ≈ 0.8 from late S02 onward.
- Shared props from `lib/assets.py`: portafilter, basket, tamper and glass cup must be the same
  objects in S03 (basket under the chute, if visible), S04, S05 and S06.

---

## 2. Technical rules for shot scripts

- Script skeleton:
  ```python
  import sys, os
  sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib'))
  import common as C
  # import assets as A          # shared props (S03-S06)
  SHOT, FRAMES = 's02_roast', 216
  args = C.parse_args()
  C.reset_scene()
  C.setup_scene(FRAMES, args.quality, args.samples, args.res)
  C.setup_world()
  ... build, light, animate ...
  C.finalize(SHOT, args, events=EVENTS)
  ```
- Run: `blender -b --factory-startup --python shots/s02_roast.py -- --stills 1,60,120,200`
  (preview quality by default: 960×540, 16 spp). Stills are written to `renders/<shot>/preview/`.
  Look at them with the Read tool. Build contact sheets with
  `python3 post/contact_sheet.py OUT.png img1 img2 ...`.
- Motion check: `-- --anim --res 50 --samples 6 --out /tmp/.../motion` with `--start/--end`
  (or a strided set of `--stills`) renders a cheap low-res sequence. Contact-sheet every Nth frame.
- **Render budget.** Measure one representative frame at final quality:
  `-- --stills N --quality final`. Target **≤ 25 s per frame** on this 4-core machine; hard cap 40 s.
  Lean choices: black world background (camera rays hitting the world are nearly free), no
  volumetrics (fake steam with transparent or emissive geometry if needed), modest glass, and instanced
  (linked) meshes for crowds. Don't raise samples; OIDN denoising is on.
- **Deterministic animation.** Everything must render correctly when an arbitrary frame is rendered
  alone, because the final render may be split across machines. Use baked keyframes (`C.bake*`).
  Procedural per-frame geometry via `bpy.app.handlers.frame_change_pre` is OK if it's a pure
  function of the frame number. Physics sims (rigid body, particles) must be baked within the script
  before rendering, e.g. `bpy.ops.ptcache.bake_all(bake=True)` or convert them to keyframes.
- **Events for sound design.** Pass `events=[...]` to `C.finalize`. Each event is
  `{"t": frame, "kind": KIND, "desc": "...", "end": frame?, "intensity": 0..1}`. Kinds: `click`, `clack`
  (heavy metal lock), `thud`, `tick`, `whoosh`, `servo` (short motor move, use end),
  `motor` (continuous, use end), `rumble` (continuous), `crackle` (continuous, roasting first crack),
  `grind` (continuous), `pour_dry` (grounds falling, continuous), `pour_liquid` (continuous), `drip`,
  `pump` (vibratory pump, continuous), `hiss` (steam), `impact`, `chime`.
  Include every audible mechanical moment, frame-accurate.
- Don't change the look of existing functions in `lib/common.py`. Shot-specific helpers and
  material variants belong in the shot file (or call `C.mat_*` with a new `name=`). Fixing a
  genuine bug in common.py is allowed, but report it. (S01 owns the hero-bean look: it may
  improve `make_bean` / `mat_bean` in place.)
- Keep shot files self-contained, readable and deterministic (seed every `random.Random`).

---

## 3. Shots

### S01 · ORIGIN · 生豆: 144 frames (6.0 s)

*A single green coffee bean, presented like a precision specimen, then released.*

**Set.** The bean rests on a closed **mechanical iris diaphragm**, like a camera aperture
blown up into a machine part. The iris housing is a turned stainless ring (Ø ≈ 6–7 cm) with
fine concentric machining, an engraved scale on its top face (ticks every 5°, small numbers), and
a bolt circle of socket-head screws. It sits in a dark anodized base plate. 6–9 thin, slightly
overlapping blades (dark blued or gunmetal steel, crisp edges) form the closed iris. Each blade
rotates about its own pivot pin on the ring, so the aperture opens as an irregular polygon,
exactly like a lens iris. A small brass actuator lever on the ring's side drives the opening.
Black background, with the plate edge catching a rim light.

**Beats.**
- f1–70: extreme macro slider move along the green bean (≈100 mm, around f/16–f/32 real) from one
  tip toward the crease. A narrow strip light slowly sweeps so a highlight glides over the bean's
  skin and crease.
- f70–105: pull back / crane up to reveal the iris mechanism, with the engraved scale sliding past
  in the foreground and a rack focus.
- f105–135: the brass lever swings and the iris blades rotate open (servo ease, ~0.8 s). The bean
  drops through the opening and falls out of frame **downward** into darkness.
- f135–144: hold on the open iris; dust of light on the blade edges.

**Events.** servo (lever + iris), click (iris fully open), whoosh (bean drop).

### S02 · ROAST · 烘焙: 216 frames (9.0 s)

*Heat, rotation, transformation: green beans become brown.*

**Set.** A drum roaster shown in **cut-away** (section faces orange):
- Horizontal drum (Ø ≈ 22 cm, length ≈ 26 cm) of **perforated stainless sheet**. Holes can be a
  transparency or bump pattern in a shot-local material. Inside it, two or three helical mixing vanes
  (paddles) lift and cascade the beans. The drum rotates at about 0.5 rev/s.
- About 150–250 beans (`detail='low'` variants, linked duplicates) tumbling and cascading off the
  vanes. Realistic tumbling is the key image. Use a baked rigid-body sim (drum and vanes as an
  animated passive collider) or a convincing procedural tumble.
- Below the drum: a burner manifold with a row of glowing elements or flame jets (`mat_heat`,
  animated `heat`) throwing warm orange light up onto the drum. This is the only warm light in the shot.
- Outer housing: heavy black powder-coated steel with bolts, plus a front door with a brass-rimmed
  glass sight window. A large **analog thermometer dial** (black face, white ticks 0–250 °C, slim
  orange needle) shows the needle climbing from ~150 to ~205 °C over the shot.
- All beans roast together: `roast` 0 → ≈0.8 (green → yellow → cinnamon → brown), with the
  `Roasted` shape key swelling. The hero bean is one of them.

**Beats.**
- Setup A, f1–72: macro on the thermometer dial; the needle sweeps up with a mechanical tremble.
  The burner ignites at f≈6 (glow ramps in and bounces warm light onto the dial glass).
- Setup B, f73–216: the cut-away drum, wide, then a slow push-in. Beans cascade off the vanes and
  the colour visibly shifts over the shot. Late in the shot ("first crack") a few beans jump slightly.

**Events.** burner ignite (whoosh/impact) f≈6, rumble (drum) for the whole shot, ticks on the
needle, crackle (first crack) f≈150–216.

### S03 · GRIND · 研磨: 216 frames (9.0 s)

*Precision conical burrs turn a bean into powder.*

**Set.**
- Top: a machined aluminium **hopper funnel** (bead-blasted body, polished chamfered rim).
- Middle: a **grind-adjust collar** with an engraved number ring (e.g. 0–40) and a fixed pointer.
- Burr chamber shown in **cut-away** (orange section faces): a **conical inner burr** with
  helical cutting teeth (real geometry: spiral ridges / teeth on a cone) rotating inside a static
  **outer ring burr** with inward teeth. A steel drive shaft below, and a **spur gear** (real teeth)
  driving it.
- Exit: a short polished chute angled downward. Fine grounds stream out and fall into the shared
  **portafilter basket** below (`assets.py`), where a mound starts to form.

**Beats.**
- Setup A, f1–60: the roasted hero bean (roast 0.8) falls into the hopper from above in slight slow
  motion, hits the funnel wall, rolls and spirals down. The camera tilts down with it.
  The collar clicks two notches at f≈20–35.
- Setup B, f61–140: cut-away close-up of the burrs spinning up (motor ramp). The bean enters the gap
  and shatters into fragments and powder, which are carried down through the teeth.
- Setup C, f141–216: the chute exit. A fine, continuous stream of grounds (thousands of tiny instanced
  granules with motion blur or streaks) pours down into the basket. Slow push.

**Events.** tick (bean hits funnel), click ×2 (collar), motor (spin-up and run), grind (burrs),
pour_dry (grounds stream).

### S04 · TAMP · 压粉: 192 frames (8.0 s)

*Precision compression.*

**Set.** The shared portafilter (`assets.py`: bottomless, stainless body with turned finish, two
bayonet lugs, precision basket, walnut handle with brass ferrule) rests in a machined dark anodized
**tamping stand** with a rubber pad. Shared **calibrated tamper**: flat stainless base with turned
rings, knurled grip, brass collar.

**Beats.**
- f1–60: macro, low angle across the basket rim: a fluffy mound of grounds with visible granules
  (dense instanced granules on a mound surface).
- f60–125: the tamper descends slowly (motion control), touches at f≈100, and compresses the mound
  into a perfectly flat puck (mesh deformation, e.g. shape keys). The tamper's spring collar reaches its
  stop with a precise click at f≈122.
- f125–192: the tamper lifts away to reveal a flat, polished puck with a faint concentric imprint.
  The camera rises and orbits to a near top-down view of the puck in the basket, a perfect circle.

**Events.** thud/crunch on contact f≈100, click (calibrated stop) f≈122, whoosh on lift.

### S05 · EXTRACT · 萃取: 264 frames (11.0 s)

*Nine bars of pressure. Liquid amber.*

**Set.** A commercial espresso **group head**: a massive chrome/stainless body (E61-style with
exposed bolts, or a modern saturated group), a shower screen, and a gasket. A **pressure gauge**
(manometer) with a black face, white ticks 0–16 bar, an amber arc at 8–10 bar, a slim needle and a
glass with a chrome bezel. Below: a slotted stainless **drip tray grate**, with the shared **double-wall
glass cup** standing on it.

**Beats.**
- Setup A, f1–66: low angle. The portafilter (with the tamped puck) rises into the group head and
  rotates ~35° to lock: a heavy, satisfying clack with a micro-bounce.
- Setup B, f67–120: macro on the gauge. The needle rises from 0 to 9 bar with damped overshoot,
  then a fine vibrating tremble (pump).
- Setup C, f121–264: under the bottomless portafilter. Tiny dark droplets bead across the basket's
  perforated underside, merge, and form a single amber "mouse-tail" stream (tiger-striped, glossy,
  thin) falling into the glass cup. The cup fills: a dark body with a rising hazelnut crema layer.
  Slow push-in, with the stream back-lit so it glows amber.

**Events.** clack (lock) f≈55, pump (continuous from ~f70), drip (first drops), pour_liquid
(stream), hiss (soft steam/pressure).

### S06 · SERVE · 成杯: 192 frames (8.0 s)

*The result. Calm.*

**Set.** The finished espresso in the shared double-wall glass cup: dark body, thick hazelnut crema
with tiger striping. It stands on a dark slate/concrete or brushed-steel surface. A few roasted beans
lie nearby, with the hero bean leaning against the cup's foot (a callback to S01). Far behind, the
chrome group head is softly out of focus. Optional: a few thin wisps of steam (cheap fake: thin
transparent/emissive ribbons with noise, no volumetrics).

**Beats.**
- f1–110: a slow descending crane/orbit from a high, near top-down view of the crema surface to a
  three-quarter hero angle.
- f110–192: settle into the hero composition, with a very slow push. Leave the upper third (or the right
  third) clean for the end title.

**Events.** chime (soft, f≈110), a low resonant impact (f≈1, optional).
