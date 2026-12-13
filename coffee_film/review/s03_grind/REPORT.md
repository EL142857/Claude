# S03 · GRIND · 研磨: build report

Script: `shots/s03_grind.py` (216 frames, 3 camera setups via timeline markers). No helper modules.
No changes to `lib/common.py`, `lib/assets.py` or any other shared file, and no monkeypatches.

## Summary
**Set.** A single-dose conical-burr grinder, built at real scale (1 BU = 1 cm), axis Z.
- **Hopper.** A bead-blasted aluminium funnel (throat r 1.25, rim r 6.45) with a polished chamfered rim ring.
- **Collar.** A dark anodized grind-adjust collar with a knurled grip band and a filled-engraved 0–40 scale: 40 ticks of 9°, with numbers every 5. A fixed orange index sits on the lid.
- **Burr chamber.** Shown as an engineering cut-away: a 90° wedge (az −130…−40) is removed from the housing, lid, ring burr, floor plate and bottom plate. The cut faces use `C.mat_section()` in orange.
- **Inner burr.** A real-geometry conical burr (r 2.55→1.16, 1440×110 grid). It has 6 helical feeder flutes, deep at the top, and 36 helical sawtooth cutting teeth in the bottom 1.6 cm.
- **Ring burr.** A static ring burr with inward teeth on the opposite helix (44 fine + 14 breaker teeth). The radial gap closes from 0.55 to 0.035 cm and is checked numerically (min clearance 0.035, asserted).
- **Below the burrs.** The burr carrier has sweeper fins. Then come the discharge ring, the floor plate with its bearing boss, the shaft, and a 40T involute spur gear (m 0.12, with lightening holes and a hub with screws). The gear is driven by a 12T brass pinion; the two are phase-matched so the teeth mesh.
- **Chute and portafilter.** A polished U-chute (32°) on a screwed flange sits over the outlet Boolean. It feeds the shared bottomless portafilter (`A.make_portafilter`), which rests on its lugs in a fork on the dark base column.

**Animation.** Everything is deterministic: baked keyframes, plus `frame_change_pre` handlers that are pure functions of the frame.
- **A f1–60.** The hero bean (seed 7, roast 0.85) moves by a physical simulation of a point on the cone.
  - The bean falls and hits the far wall at f7, with impulsive Coulomb friction at impact.
  - It then rolls and spirals in for 2.3 turns, in slow motion (g×0.36²). The bean rolls like a barrel; its contact offset is the actual mesh support distance, so it never sinks into the wall.
  - It enters the throat at f57.
  - Camera: a crane and tilt-down from the falling bean to the throat and collar, following the spiral. The collar clicks 2 notches (ease-in, then a damped detent overshoot) at f22 and f32.
- **B f61–140.** The camera pushes in on the cut-away; the motor ramps up f64–92 to 4°/frame.
  - The speed is a deliberate high-speed-camera look; the 10° tooth pitch never strobes.
  - The bean drops out of the throat and lands in a feeder pocket at f63. It rides the helical pocket down and jams against the ring burr at the right section plane at f86. The motor speed dips at the jam.
  - The bean breaks into 16 Voronoi fragments (bmesh bisect, with fracture faces in a darker interior material).
  - 4 chips pop out ballistically, and a dust puff follows. The other pieces are dragged into the gap and shrink as they are ground.
  - 120k powder grains flow helically down between the actual tooth surface and the ring tips. They exit the gap bottom into the discharge ring, where the fins sweep them toward the outlet.
  - Only grains near the open wedge are instanced.
- **C f141–216.** The camera makes a slow push.
  - About 76k grains slide down the chute, leave the polished lip ballistically (g×0.5²), and are streak-stretched along their velocity (0.5-frame shutter, ≤3.5×).
  - They land on a growing heap: an analytic cone at a 36° repose angle, with noise, clipped to the basket wall. The heap is drawn as a fixed-topology polar mesh with about 16k grains on its vertices (stable indices, so they don't flicker).
  - The landing time of each grain is solved against the growing mound, after which it settles and rolls briefly.

**Lighting.** Each setup has its own lights. Their energy and `hide_render` are keyed at the cuts, and the world strength is keyed per setup (0.38, 0.35, 0.25).
- **Light linking:**
  - Rim strips stay off the bead-blasted bowl.
  - The A key stays off the base column.
  - The B edge strips touch only the rotating steel.
  - The B key stays off the housing, so the orange section is not the brightest thing in frame.
  - The bean and fragments have their own key and rim in B; these lights follow the bean from the pocket to the crush point.
  - The C lights stay off the column, fork and housing.
  - A dedicated lip strip lights the chute.

**Render budget.**
- The studio world is baked to an equirect image (same method as S01).
- Samples are keyed per setup at final quality: A 9, B 8 and C 11 spp, with OIDN and an adaptive threshold of 0.06.
- Bounces: max 6, diffuse 1, glossy 3, transmission 2, transparent 8.
- Motion blur is off. The burr is slow enough not to strobe, and the handlers ignore subframes.

## Measured final cost (1920×1080, 4 cores, steady state, persistent data)
| setup | frame | s/frame |
|---|---|---|
| A | 40, 50 | ≈ 22.5 |
| B | 86, 100, 120 | ≈ 23–24 (after the director's B pass) |
| C | 190 | ≈ 19 |

The first frame of a process also pays about 8 s of scene build (about 29 s total).

## Events (`renders/s03_grind/events.json`)
- tick f7: the bean hits the funnel wall
- click f22 and click f32: collar detents
- whoosh f57–63: the bean drops through the throat
- tick f63: the bean lands on the burr crown
- motor f64–216: spin-up (full speed at f92), then run
- impact f86: the bean is crushed
- grind f86–216
- pour_dry f102–216: the grounds stream

## Independent review (fresh subagent) and fixes
The reviewer rendered its own strided motion check and stills, and confirmed determinism: f141 and f100 produce identical cloud, mound and stream hashes whether rendered fresh or after jumping frames.

**Blocker**
1. Chips jumped up to z≈6 at f93 and flew out through the ring burr, because the landing point had no gravity term. **Fixed:**
   - Added gravity to the landing point.
   - Slowed the chips to 7–11 cm/s.
   - Made their direction mostly tangential and upward.
   - Reduced their number to 4.

**Major**
2. The bean could not be seen at the start of B. **Fixed:**
   - Tighter start (dist 25, lens 62), with the target raised to the burr top.
   - The motor ramp moved so the bean lands at az −64, inside the wedge.
   - The bean lights now follow the bean.
3. The orange sections dominated, and the end of B was static. **Fixed:**
   - The key is linked to exclude the housing.
   - A tighter end framing (dist 16).
   - A +10° orbit after the crush.
4. The ring-burr teeth looked like crumpled foil. **Fixed:** the sharp-edge angle is now 10°.
5. Powder and fragments sat inside the teeth. **Fixed:** their radius is now placed between the local tooth surface (`h_inner` at the burr-relative angle) and the ring tip.
6. The hopper read as black plastic. **Fixed:** a bigger, stronger key (30×20, 0.9); world 0.38 in A; and a lighter, rougher material (0.66 colour, 0.5 roughness).
7. Camera A pulled back too far, so the bean was tiny and the clicks were missed. **Fixed:** the crane now ends by f21 at dist 38, and the camera follows the bean's spiral by 35%.
8. The chute was cropped in C. **Fixed:** lens 72, the target raised, and an elevation of 21–25°, so the lip and the grounds sliding down the chute read.

**Minor**
9. Mound growth was hidden. **Fixed:** the heap starts at f133 with a 1/1.6 growth curve, and the higher camera now shows the mound.
10. Distractions in the title-safe zone. **Fixed:** the fork prongs are excluded from the C lights and the column from the A key. Some dark machine silhouette still sits lower-left, but no critical detail.
11. The stream looked like rice. **Fixed:** the stretch cap is now 3.5 and the flow rate 1100 grains/frame.
12. The fragment interior was too pale. **Fixed:** it is darker.
13. Bright edge objects. **Partly fixed:** the brass ferrule of the portafilter handle still enters the right edge in C, which is plausible and dark.
14. A stale motion-blur comment. **Fixed:** the comment now explains why blur is off.
15. The sweeper fin looked like a flat card. **Fixed:** it is now a thicker steel fin with a bevel.

## Known issues left
- **Collar.** The collar scale and click are legible in A only at the bottom of frame; the 9° notch rotation is subtle.
- **Powder in B.** It still partly reads as grains on the burr surface, a limit of the cut-away convention, since the open wedge has no ring to contain them.
- **Fragments.** They shrink to zero as they are ground, which is visible if watched closely.
- **Hopper surface.** The inner hopper surface shows only a broad gradient; there are no visible machining marks.
- **Cut-away timing.** The cut-away is visible at the bottom of A from about f20, as a foreshadow.
- **Discharge chamber.** In B, the floor of the discharge chamber is dark, so the swept grounds there read weakly.
- **Basket floor.** The mound starts just above the basket floor (+0.006). No z-fighting was seen, but the basket's shader holes under the mound edge are not covered.

## Director pass on setup B (f61–140 only)
Setups A and C were approved at commit `2fe9252`. After this pass I re-rendered f40 and f190 at final quality: both match the approved renders exactly (maximum pixel difference 0).

Every B change is confined to B in one of three ways:
- **B-only duplicate objects.** They render only in f61–140, and the originals are hidden for those frames.
- **B-only lights.** Their energy and `hide_render` are keyed at the f61 and f141 cuts.
- **Keyed render settings.** World strength drops to 0.10 in B. Glossy bounces drop to 2 and samples to 7 in B.

The random number streams for A and C are untouched.

**1. Section faces**
- B uses its own cut-away copies of the housing, lid, plates and ring burr with a wider wedge (−160…−40°). The right section plane, and with it the crush point, is unchanged.
- The cut faces are now thin bands at the frame edges.
- Two new materials replace the flat orange:
  - The ring burr's sections use a burnt orange about 2 stops darker, with fine lathe-facing rings (bump) and a thin clearcoat.
  - The housing sections are one stop darker again, so the toothed ring-burr profile is the band that reads.
- The camera reframes so the burr pair fills the frame. It pushes in from dist 21 to 17.5 and orbits +7° after the crush.

**2. Burr steel**
- B uses its own inner burr mesh: 2160×520 grid, sharp edges above 30°.
- Material: finely ground steel, roughness 0.2, anisotropy 0.35 along the flute helix (a per-vertex `helix_t` tangent), and only a faint bump.
- World reflections are cut (world 0.10 in B).
- Two long, thin light-linked strips put a specular line on each crest, so the highlights travel as the burr turns.

**3. Powder**
- On the open burr face only about 6% of the grains are kept.
- The grains are dense in the slits at both section planes (within 4.5° of each plane) and in the exit curtain.
- The exit curtain now falls as a narrow band just outside the gap bottom, with little sideways drift and a short life.
- Two grazing rim lights, linked to the grains only, separate them from the steel.

**4. Crush**
- The timing is unchanged: the crush is at f86 and all events are identical.
- The bean's key light now comes from the front and is stronger (4.5); its rim light comes from above. Both lights follow the bean, so it stays lit until it breaks, and the fragments read at f88–92.

**Review.** A fresh reviewer checked B only. I fixed its majors:
- Too much powder on the burr face.
- The burr mesh was too coarse and its bump too strong.
- The bean light was too weak and came from behind the section plane.
- The section texture could not be seen.
- The start of B was framed too wide.

I did not follow its suggestion to narrow the wedge. A narrower wedge would make the section faces larger in frame, not smaller.

**Files:** `final_f0086.jpg`, `final_f0100.jpg`, `final_f0120.jpg` (final quality), `motion_B.jpg` (f61–136, every 5 frames), and updated `stills_f0090.jpg` and `stills_f0120.jpg`.

**Known issues left in B:**
- The collar's tick band still shows as a dark strip along the top edge of the close-up.
- The flute flanks are true helicoids, so their reflections still bend.
- The fine-tooth band reads as busy texture rather than individual teeth.
