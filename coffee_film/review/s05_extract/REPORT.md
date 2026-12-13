# S05 · EXTRACT · 萃取: report

`shots/s05_extract.py`, 264 frames (11.0 s). No helper modules. Shared files were not edited.

## Summary

### Set
- **Group head:** a saturated commercial group head made of turned stainless.
  - Massive body with turned V-grooves and a domed cap.
  - Bayonet collar with two internal ears. Each ear has a helical lead-in ramp and an end-stop block.
  - Six socket-head cap screws on the collar face.
  - Black gasket.
  - Perforated shower screen (shader lattice) with a centre screw.
  - Horizontal neck with a bolted 4-screw flange into a black powder-coated front panel.
- **Gauge:** a 63 mm manometer on the panel, upper left.
  - Black dial, white 0–16 bar ticks (minor 0.5, major 1, numerals every 2), amber 8–10 arc, "bar / PUMP / CL 1.0 0-16" legends.
  - Slim orange needle with a dark counterweight tail, chrome hub, zero stop pin, chrome bezel, glass.
- **Drip tray:** slotted stainless grate made of real bars and frame, over an open dark tray.
- **Shared props:** the bottomless portafilter with a tamped puck (lathe matched to `basket_inner_radius_at`) and the double-wall glass cup (`assets.py`).

### Mechanisms
- **Bayonet lock:**
  - f1–30: the portafilter rises at yaw −35° (lugs pass between the ears) and decelerates like a servo.
  - f37–55: it turns +35°. The lugs climb the ramps, which add 1.2 mm of lift into the gasket.
  - f55: the lugs land on the stop blocks (clack), with a damped micro-rebound of 0.4 mm and 1.8°.
- **Gauge needle:**
  - Before f73 it rests on the stop pin.
  - It then rises to 9 bar with `C.damped_spring` (overshoot to about 10.4 bar around f87).
  - After that, a pump tremble: 6 Hz plus a 12 Hz partial, about 0.7° amplitude.
- **Extraction:** metaballs driven by a pure `frame_change_pre` handler; elements are preallocated, and the state is a pure function of the frame.
  - 34 droplets bead on real hole centres (`A.basket_hole_centers()`) at the basket underside from f124 and grow from zero.
  - From f148 they slide to the centre and pool into a small hanging cone.
  - The cone sheds 3 single drops (f163/169/174), falling under deliberate ~0.45× slow-motion gravity and stretched along their velocity.
  - From f178 a continuous stream runs. Its radius follows mass conservation, r ∝ √(v0/v(z)), with a travelling wobble, and it ends inside the crema.
  - The cup fills via `A.animate_cup_fill` with the volume that has arrived (to about 52 ml), and the crema thickens.
  - The stream material is glossy transmissive with Beer–Lambert absorption plus faint downward-scrolling "tiger" banding (keyed node value).

### Cameras (timeline markers)
- **A, f1–66:** low 3/4 front-right looking up into the collar; slow arc and rise. The handle sweeps across frame-left during the lock.
- **B, f67–120:** 100 mm macro on the gauge, oblique, slow push. The 8–10 arc and the 9-bar needle sit in the upper half.
- **C, f121–264:** slow push-in plus crane-up. It starts low under the basket (droplets) and ends above the cup rim (stream into the crema). Focus racks from the basket to the cup.

### Lighting
- **Per setup:** each light's energy and `hide_render` are keyed on and off at the cuts.
- **Light linking:**
  - The black panel (and the dial) are excluded from the keys and rims.
  - The A key skips the mirror-turned group body (it showed as a clipped stripe).
  - The gauge glass is excluded from the box lights (it showed as a clipped glare blob).
  - The droplet glint light only reaches the metaballs.
  - A crema light only reaches the crema.
- **Stream backlight:** an emissive card, invisible to the camera, sits opposite the camera on the stream axis, so the stream glows amber. The cup glass, liquid, basket and panel are excluded from it, so it gives no hard refracted blocks.
- **World:** the procedural studio world is baked to an equirect image, as in s01. It is rotated 55° (keyed, constant interpolation) for setup C.

## Render cost
Measured at `--quality final` (1920×1080), 3 consecutive frames per setup, one process, build time subtracted. 4 cores, nothing else running.

| Setup | spp (OIDN), keyed, constant interpolation | s/frame |
|---|---|---|
| A | 12 | ≈ 24.7 |
| B | 12 | ≈ 23.7 |
| C | 13 | ≈ 22–23 (re-measured after the director pass: f148–150 ≈ 21.7, f228–230 ≈ 22.7) |

At 32 spp the cost was about 33 / 57 / 40 s; the 12–13 spp crops are clean. `transmission_bounces` is 6 and `max_bounces` is 8; this made no visible difference and saved almost nothing.

## Events
`renders/s05_extract/events.json` (copy in this folder):

| Frame | Kind | Description |
|---|---|---|
| 1–30 | servo | portafilter rises |
| 30 | click | lift stops |
| 37–55 | servo | bayonet turn |
| **55** | **clack** | locked |
| 69 | click | solenoid |
| 70–264 | pump | |
| 77–264 | hiss | soft, 0.2 |
| 169, 175, 180 | drip | |
| 183–264 | pour_liquid | |

## Independent review and fixes
A fresh reviewer subagent rendered its own motion sheet, stills and crops and read the script. Its findings and what I did:

### Blockers
- **Setup B cropped the 9-bar point and amber arc (and put ticks in the title-safe zone).** Fixed: re-aimed the target to gauge-local y 0.75→1.15 and pulled the camera back. The 8/9/10 and the arc now sit in the upper half; the lower-left zone has only defocused dial.
- **Setup A's lock was illegible: side-on, empty lower frame, grey card reflection, cropped chrome.** Fixed:
  - New front-right low camera (az −60→−46, el −14→−9, dist 30→26).
  - Handle sweeps visibly; the ears, screws and shower screen read at f1.
  - Added a grazing strip on the lug/ear band and moved the rims behind.
  - The A key is excluded from the group body.

### Majors
- **The basket underside read as a white plate.** Fixed: the basket is excluded from the backlight card, and the droplet glint is linked to the droplets only. It is now dark steel.
- **Droplets looked like grounds.** Fixed: 34 droplets instead of 48, radius 0.035–0.07, lower absorption density, and dedicated glints.
- **Crema never read.** Fixed:
  - Added a crema-only rake light.
  - Thicker crema (up to 0.48), `ML_END` 52 ml.
  - The final camera is higher (cz 11.6), so the crema disc reads at the end.
- **The stream was dark red and the pendant cone oversized.** Fixed:
  - Absorption colour is now (0.85, 0.45, 0.10) at density 4.5.
  - The cone is about 5 mm.
  - The backlight card is taller and lower.
- **The push-in was too small.** Fixed: `dist_h` 27→20, lens 58, with crane-up.

### Minors
- **Lug pocket had no end stop.** Fixed: added stop blocks at the end of each lug pocket.
- **The rim-seat event was false.** Reworded.
- **The lock bounce was invisible.** Enlarged.
- **The needle tail drew the eye.** Now dark and narrower.
- **The tremble aliased.** Changed to 6 Hz (4 frames per cycle).
- **Glass edge lines are dull.** Not done: the rim strips are kept glossy only, but no extra cup strip was added.
- **The handler is lost with `--save-blend`.** Not fixed; see the known issues below.

## Director pass (setup C only, frames 121–264)
Frames 1–120 are unchanged:
- f90 renders bit-identical to the approved version.
- f58 differs only at sampling-noise level (mean 0.05/255). Hidden setup-C lights change the light tree, so a few noise samples move.

### 1. Beading beat (f121–178)
- **Basket underside:**
  - Added `UnderMirrorC`, a cool 7200 K soft source placed on the underside's mirror direction (from the f150 camera).
  - It is linked to the basket only, so the perforated steel and hex hole field read dark but legible.
- **Beads:**
  - Larger: `rmax` is now 0.06–0.11, and they swell from zero.
  - `BeadBackC` is a warm backlight linked to the metaballs only. The beads glow amber and are the brightest thing in frame, and each keeps a crisp specular dot from `DropSpecC`.
  - `BeadBackC` fades out as the stream forms (f172–190), so the stream stays amber.
- **Pendant cone:** before each of the three first drops, the cone tip now visibly swells over 0.45 s and sags, then lets go.

### 2. Cup visibility
- **Edge strips:**
  - Added tall glass-only edge strips `CupStripL`/`CupStripR` (reflection only, not visible in transmission), so the double-wall silhouette reads.
  - The rear-right strip sits close (7 cm) because the machine panel blocks anything further behind.
- **Liquid:** added `LiquidSideC`, linked to the espresso body and crema, so the rising fill and crema read through the glass.

### 3. Ripple
- A second frame-pure handler runs after `A.animate_cup_fill` has rebuilt the crema.
- It adds a small dimple under the stream and travelling ripple rings on the crema top surface.
- It is a pure function of the frame, because the fill handler resets every vertex first.

## Known issues left
- **Handler and `.blend` files:** the metaball extraction and `A.animate_cup_fill` use frame-pure `frame_change_pre` handlers. Frames must be built and rendered in the same process, as the pipeline does. A saved `.blend` rendered elsewhere would freeze the droplets, stream and fill.
- **Pendant cone:** the cone under the basket stays a small, dark bulb. There is no visible film flowing across the underside between holes; the droplets slide in instead.
- **Liquid realism:** the ripple at the stream entry is subtle, and there is no crown or splash. One small clipped glint sits on the rolled rim at the left edge strip.
- **Bayonet visibility:** the lugs and ears are physically consistent (lug at insertion −54..−16°, ears −14..40°, stop at 19.5–25.5°, neck clears the ears by ≥4°). However, the camera never clearly shows a lug sliding over its ear; the lock mostly reads through the handle sweep.

## Monkeypatches of shared helpers
None. Shot-local helpers in the shot file:
- `world_to_image`: copied from s01, with a keyed azimuth offset.
- `mat_turned_fine`: copied from s01.
- Materials: `mat_screen`, `mat_stream`, `mat_dial`, `mat_thin_glass`, `mat_puck`, `mat_grate`.
- Geometry: `prism`, `sector_mesh`, `emissive_card`.
