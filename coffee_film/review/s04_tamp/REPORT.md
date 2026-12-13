# S04 · TAMP · 压粉 — build report

Script: `coffee_film/shots/s04_tamp.py` (192 frames, 24 fps). There are no helper modules. Everything renders in one Blender run and is deterministic: every animated value is a baked keyframe, and there are no frame handlers.

## Summary

### Set
- **Portafilter:** the shared bottomless portafilter (`A.make_portafilter`). It sits level, with its body ring resting on a matte nitrile C-shaped pad. The pad is open at the front where the handle neck passes, and the walnut handle's end cap rests on the counter. The script solves the counter height from the end-cap vertices.
- **Tamping stand:** a machined dark-anodized block, made of a full base block plus a keyhole-shaped top plate. The top plate has a basket pocket and a slot for the handle neck. The stand has chamfered bevels, four socket-head screws and an engraved "58".
- **Counter:** a near-black, almost non-specular slate.

### Mechanism
The tamper is never floating. The shared calibrated tamper (`A.make_tamper`) is held by a motion-control press:
- A ground-steel round column stands on a bolted base plate behind the stand.
- A dark-anodized carriage on the column carries an arm, which ends in a split clamp ring (with pinch screws) on the tamper grip.
- The carriage lowers the tamper. The face touches the mound at f100 and reaches puck level (z = −0.70 in portafilter coordinates) at f116. The tamper is coaxial with the basket, so its face never comes near the −1.45 limit.
- The sprung handle (collar, grip and cap) keeps travelling until the collar reaches its calibrated stop at f122. It settles with a tiny elastic overshoot (`C.damped_spring`, about 0.15 mm). A 2–3 frame glint lights only the brass collar at the click.
- The handle travel is 0.22 cm instead of the asset's 0.25. This avoids a 0.1–0.3 mm overlap between the collar and base that is built into the asset geometry.
- From f128 the spring releases and the press lifts the tamper to 7.5 cm. Between f144 and f172 the carriage rotates 105° around the column, carrying the tamper out of the top-down view.

### Grounds
- One dense radial-grid mesh: about 63k vertices at 0.021 cm spacing, with seeded jitter and a noise-lumped, off-centre mound whose peak is at +0.9. Vertex indices are stable.
- A Geometry Nodes modifier does three things:
  - It clamps the mesh to a puck level, read from an Empty that is keyed per frame. The level is the lowest face height reached so far, clamped to be no lower than the puck level.
  - Just below the face, the grounds first rise into a soft shoulder (0.07 cm), so they visibly yield before they flatten.
  - It stores a `press` attribute.
- One granule instance sits on every vertex (5 meshes: 3 grains and 2 rounded clumps; seeded id, rotation, size and lift per vertex). Instance on Points works on the mesh vertices, not Distribute Points on Faces, so the granules do not flicker. They shrink into the surface as they are pressed.
- The surface material crossfades with `press` from loose grounds to a compressed-puck finish: satin, compacted-grain bump, speckled colour ramp, a faint patchy concentric imprint of the turned tamper face, and a darker chamfer lip at the wall.
- During the macro, nine larger loose grains settle down the near slope along steepest-descent paths.

### Cameras (timeline markers)
- **A, f1–57:** 100 mm macro, low across the basket rim. It slides 40° around the mound while pushing in from 21 to 15.5 cm, with a rack focus from the near lip to the crest (f4–30).
- **B, f58–130:** 75 mm. It opens wide on the press holding the tamper, which establishes the mechanism. It then pushes in to a low profile (about 3–4.5° elevation) at rim height, so the touch, the yielding shoulder and the flattening read in silhouette between the face and the rim (f96–108). A slow push continues through the click.
- **C, f131–192:** 65 mm. It cuts on the lift, mid-motion. It then cranes up from 34° to 78° elevation while orbiting 110°, to a near top-down view of the puck: a perfect circle, with the handle exiting to the right.

### Lighting
- A shared rig: a soft key, two cool rim strips, and a faint top light.
- Per-setup lights, with energy and `hide_render` keyed at the cuts: A_Back, A_Graze (sweeps), A_Soft, B_Soft, B_Mound, B_StandEdge, B_Glint, C_Rake, C_Sheen and C_Stand.
- Light linking:
  - The rims skip the counter, the grounds and the stand's flat top. They bleached the grounds and painted glossy pools.
  - The key and top skip the grounds, which turned milky.
  - B_Mound, C_Sheen, C_Stand and B_Glint each light only their own target.
- The studio world is baked to a 2K equirect image (the technique from s01). Its strength is 0.35.

### Render budget
- Final samples are keyed per setup with constant interpolation: A 11, B 10, C 10, with OIDN.
- Transmission bounces are 2 and glossy bounces 3.

## Measured final cost

1920×1080, `--quality final`, on 4 cores. The figures are wall-clock time minus the 3 s build:

| Frame | Setup | Time |
|---|---|---|
| f30 | A | 24.0 s |
| f104 | B | 18.8 s |
| f175 | C | 24.1 s |

Average is about **22.5 s/frame**, under the 25 s target. After the director pass, the slowest frame is f175 at 25.2 s. The reviewer measured 22.5 s on f100.

## Events (`renders/s04_tamp/events.json`)

| t | end | kind | description |
|---|---|---|---|
| 60 | 100 | servo | press Z-axis lowers the tamper (0.25) |
| 100 | | thud | face touches the mound, soft crunch (0.55) |
| 100 | 116 | pour_dry | grounds crunch and settle into a puck (0.2) |
| 122 | | click | calibrated spring collar reaches its stop (0.85) |
| 128 | | tick | spring collar releases (0.3) |
| 128 | 152 | whoosh | tamper lifts away (0.45) |
| 144 | 172 | servo | press arm swings the tamper aside (0.3) |

## Independent review: issues and fixes

### BLOCKER: the compression was never seen
Camera B was at 9–13° elevation and the face hid the mound. **Fixed:**
- Camera B now drops to a low profile at rim height for f96–108.
- A GN yield shoulder makes the grounds bulge before they flatten.
- B_Mound lights the grounds under the face.

Verified in `final_f0104.jpg` and `stills_f0104.jpg`.

### MAJOR
1. **The tamper looked unsupported in B.** **Fixed:** B opens wide on the press, with the column, arm and clamp. The azimuth is mirrored so the arm reads clearly.
2. **The click had no accent.** **Fixed:** a damped-spring settle on the handle and arm, plus a collar-only glint light keyed at f122.
3. **The B→C cut landed on a static hold and was close to a jump cut.** **Fixed:** the cut is now at f131, mid-lift. C opens at a different scale and elevation (36 cm, 34°) and orbits 110°.
4. **The puck read as plastic or a vinyl record.** **Fixed:**
   - Ring amplitude cut from 0.45 to 0.13 and shown only in patches.
   - Voronoi compacted-grain bump and a speckled, wider colour ramp.
   - Roughness raised to 0.58.
   - C_Rake lowered to 14° elevation.
5. **Setup A was nearly static.** **Fixed:** a larger slide and push, and settling grains 2–3× larger, timed f18–56.
6. **The press base poked in at the left edge in C.** **Fixed** by the new C azimuth. The column is now readable background at the start of C and leaves the frame as the camera cranes up.

### MINOR
- **Busy title-safe zone.** **Fixed:** with B mirrored, the handle exits lower-right. B_StandEdge was cut from 0.35 to 0.15.
- **Illegible "TAMP STATION" engraving.** **Removed.**
- **Collar overlap.** **Fixed** with the 0.03 travel margin.
- **Event kinds.** **Fixed:** the descent is now a servo; added a spring-release tick and the arm-swing servo; the compression is now thud + pour_dry.
- **`level()` clamped** to be no lower than PUCK_Z.
- **Pale grey rubber pad.** **Fixed** with a new matte pad material.
- **Stand screw blowing out in f150.** Not changed. It is no longer prominent at the new C framing.

## Director pass: the payoff puck and the B wide

**Puck (setup C, f131–192).** It now reads as a compacted coffee puck rather than a flat brown disc. Checked in draft crops at f160 and f192, and at final quality in `final_f0175.jpg`.
- **Grain and relief.** Each Voronoi cell (about 0.25 mm, 3–4 px at 1080p) has its own tone, from dark specks to a few lighter fines. A two-scale cell-distance bump gives the pressed grains micro relief that catches light.
- **Imprint.** The tamper imprint (period 0.065 cm, broken into patches by noise) now shows mainly as a change in roughness, i.e. satin bands in the highlight, plus a very small bump. It stays subtle.
- **Moving highlight.** C_Rake is now keyed per frame and swings 85° around the puck at 16–24° elevation during the crane. Its glancing highlight travels across the face.
- **Edge.** A rounded shoulder from the tamper chamfer, then a crisp, near-black, matte gap line where the puck meets the wall. Above it, the polished inner lip of the basket reads as a bright machined ring.

**B wide.** The opening distance of camera B is now 47 cm instead of 62, so the tamper reads larger at f58–64. Trade-off: the clamp and arm are partly cropped at the top edge in those frames; the column stays visible.

**Render cost.** f175 at final quality now takes 25.2 s, up from 24.1 s, because of the extra Voronoi lookups. That is at the 25 s target and well under the 40 s cap. The other setups are unchanged at 18.8–24.0 s.

## Known issues left
- **Faint imprint.** The concentric imprint is deliberately faint. At 1080p it reads as a soft satin texture with occasional ring patches, not crisp grooves.
- **Compression is a vertical clamp.** The grounds are clamped vertically with a small shoulder; there is no volumetric flow. Once the face is below the rim, the rest of the compression is hidden by the rim and the face. Physically that is correct.
- **Grains at macro distance.** In A, a few single grains still show low-poly facets up close.
- **Press column in B.** In B the column is a vertical chrome element at the left, partly out of focus. It is intentional, because it is the press, but it is a strong vertical.
- **f58–64.** The tamper reads small in the wide establishing frames of B.

## Monkeypatches of shared helpers
None. `lib/common.py` and `lib/assets.py` are untouched. Two shot-local workarounds replace parts of the shared helpers' behaviour:
- **Handle travel.** It is driven with `A.TAMPER_TRAVEL − 0.03` to avoid the asset's built-in collar/base overlap.
- **Pad material.** It uses `S04_PadRubber` instead of `C.mat_rubber`.
- **Studio world.** It is converted to an equirect image inside the shot (the same technique as s01).

`C.finalize` writes `renders/s04_tamp/events.json` on every run, as for every shot.
