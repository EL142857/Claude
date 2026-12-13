# S06 · SERVE · 成杯 — build report (`shots/s06_serve.py`, 192 frames)

## Summary
- **Set:** the shared double-wall glass (`A.make_glass_cup`, etched ml scale turned toward the hero camera) holding about 67 ml (level 0.80, crema 0.80 cm), on a honed blue-black slate counter. Six roasted beans (roast about 0.8). The hero bean (`seed=7`, `detail='hero'`) leans against the rounded heel of the cup foot with its crease toward the lens. The lean is solved by bisection against the cup's outer profile: the tip rests on the slate, the body rests on the heel, and nothing intersects. The other beans rest on their flat or round side with their lowest vertex on z = 0. Far behind (about 1.75 m from the camera) stands a simplified E61-style chrome group head: bell body, neck, cap, lever with a bakelite knob, a bolt circle, and a drip tray with a slotted grate. The machine stands on a lower back bar behind the slate's back edge, so the tray is not buried. It is placed by back-projecting a frame point, so in the hero frame it sits soft in the upper-left corner, outside the title block.
- **Camera:** one motion-control setup on a 50 mm lens.
  - f1–110: descending crane plus a 44° orbit. It starts near top-down over the crema (elevation 82°, 19 cm), with the descent already under way at f1. It lands on a low three-quarter hero angle (elevation 10°, 38 cm) at f110. Focus racks from the crema to the front wall of the cup and the hero bean. The aperture goes from f/7 to f/9.
  - f110–192: a slow eased push of 13 % that continues to the last frame.
- **Lighting:** low-key, with most lights linked to specific objects:
  - High back-left soft key and a top fill, both excluding the slate.
  - Two tall glass strips behind the cup that draw the edge lines.
  - One full-height front-left strip that reflects in the glass only.
  - A slate-only soft glow far behind for the sheen band the cup reads against, plus a slate-only overhead pool so the beans are grounded in the top-down view.
  - A bean-only kicker and a bean key.
  - A crema-only glint: a soft wet highlight on the foam.
  - Two group-head-only lights that give the background chrome a few soft highlights.
- **Materials (shot-local):**
  - `S06Slate`: honed slate with mineral grain and faint streaks.
  - `S06Crema`: hazelnut micro-foam with isotropic warped "tiger" mottling, a lighter heart and a red-brown ring at the glass. It has micro and large bubble bump and a coat, but no SSS. It rotates 7° over the shot so the surface is not frozen.
  - `S06EspressoLiquid` (pass 2): a real liquid. The surface is clear and glossy (IOR 1.34) with Beer-Lambert absorption tuned to a deep ruby brown (colour 0.60/0.16/0.035, density 1.8 per cm). The bulk is near black, and the thin paths at the edges and bottom of the bowl show the warm slate behind as a reddish-brown glow. The opaque stand-in `S06EspressoBody` is still in the file behind the `ESPRESSO_VOLUME` switch.
  - Machine chrome and powdercoat.
- **Techniques:**
  - The studio world is baked to an equirect, as in S01, and world light sampling is off (`sampling_method='NONE'`, about 10 % faster with no visible change).
  - Bounces: max 12, glossy 3, transmission 12, transparent 4.
  - **Ghost-crema fix:** `liq['crema'].visible_glossy = False`. The mirrored crema band that total internal reflection across the double wall produces (assets known issue) is a reflection. The true view of the crema through the glass is transmission, so it is kept.
  - Everything is baked keyframes. There is no frame handler (`A.animate_cup_fill` is not used, the level is static), so every frame renders correctly on its own.

## End-title space
**Upper third, centred.** The box about x 30–70 %, y 8–28 % is clean near-black from f97 on, which suits post's default `draw_end_title` position (W/2, 200 px). The group head bokeh sits in the upper-left corner (x of about 15–22 %), outside the title block. Checked with the real overlay: `title_check_f0192.jpg`. The lower-left label zone (x < 32 %, y > 80 %) holds only slate.

## Render cost (final 1920×1080, 10 spp + OIDN, 4 cores, build of about 8 s excluded; pass 2 with the volume espresso)
| frame | s/frame |
|---|---|
| f1 (top-down crema) | 24.8 |
| f80 (mid crane) | 22.5 |
| f192 (hero) | 21.4 |

The average is about **23 s/frame**, with bounces at max 12 and transmission 12, so the back light reaches through both glass walls and the liquid. At 10 spp the result is visually identical to 14 and 32 spp at 100 % crops. 32 spp with the transmissive espresso cost 47–59 s.

## Events
| t | kind | desc |
|---|---|---|
| 1 | impact (0.35) | low resonant impact under the opening top-down view of the crema |
| 110 | chime (0.5) | soft chime: the camera settles on the hero composition |

## Independent review (art director + QA subagent) and fixes
- **BLOCKER: doubled crema band and white "drip" streaks on the glass.**
  - Streaks: the front glass strip was rebuilt as a full-height, weaker strip further round (1.2 × 40, 0.35 at azimuth -172). Its reflection now runs the whole wall as a clean edge line.
  - Ghost band: the crema is now hidden from glossy rays (see above).
- **MAJOR: crema read as hairline scratches or a vortex, with a pale washed disc.** The flecks were rebuilt as isotropic warped noise blotches with no polar coordinates. The low stop is darker and redder, the heart is halved, the glint is halved, and the bump distance is doubled. Verified at f1 and f40.
- **MAJOR: the group head read as clipped blobs and was physically wrong (tray buried in the slate).** Group-head lights were cut to 0.3 / 0.7, the lights were linked to the chrome only, and the machine was moved to a lower back bar behind the slate's chamfered back edge. It now reads as a soft chrome bell with highlights.
- **MAJOR: the slate read as muddy water-ripple sheen in mid-crane and as a black void in the top-down view.** Glow down to 0.17, streak scale ×3.3, streak bump 0.05, and a 70 cm overhead pool at 0.85, so the beans and cup are grounded in the top-down view.
- **MAJOR: the hero composition was weak (small cup, illegible hero bean).** End distance 42 → 38 and a 13 % push (cup about 30 % wider). Elevation 8 → 10°. The hero bean was moved toward the camera (azimuth -70) with its crease toward the lens.
- **Minor:** pacing (the descent now starts at f1), the group head touching the frame edge (re-projected lower), and the machine overhang (solved by the two-level bar) were all fixed. Steam is skipped, see below.

## Pass 2 (director notes) and what changed
1. **The espresso read as flat black plastic.** It is now a real transmissive and absorbing liquid (see Materials). It cost about 3 s/frame, well inside the 35 s the director allowed.
2. **The crema through the side wall was a thin uniform stripe.** The crema is now 0.8 cm. Its side grades from pale hazelnut at the top, through mid-brown, to a dark red-brown that melts into the body with no hard line. A tone variation and very fine micro-bubbles (Voronoi, scale 220) add texture against the glass.
3. **The final hold was too dark and cool.**
   - Added a warm 3200 K rim from behind-right, linked to the glass and liquid.
   - The glass edge strips went from 2.0 to 2.6.
   - The slate sheen band is warmer (4300 K, 0.20).
   - Added a 3000 K `WarmPool` on the slate just behind the cup. Rays through the liquid exit the back of the cup heading down onto that spot, so the espresso glows against it.
   - The pool's energy is keyed to fade in over f45–92, so the top-down opening keeps its blue-black slate.
   - The cup is the richest element in the hero frame.
4. **The top-down crema looked like cork or sponge.** The mottling is finer (fleck noise scale 4.2 → 7.5, softer mix), the heart is lighter, and the dark ring at the glass and the micro-bubble bump are kept.

Timing, events, title space and determinism are unchanged; the only new animated channel is a baked key.

## Known issues left
- Looking down through the thick rolled rim, the crema is still visible once more as a lighter band refracted through the rim glass. This is real transmission, not the TIR ghost. It reads as the crema top seen through the rim, and I left it as is.
- The liquid is deliberately near-black in bulk; the ruby glow shows mainly at the thin edges and the bottom of the bowl.
- Steam is intentionally **skipped**. Cheap ribbon steam looked fake against the black background, and the brief allows leaving it out.
- The background machine stands on a lower back bar so that the group head can appear in a low hero frame at all. At elevation 10° anything at real group-head height behind the cup falls above the frame. It is soft and blurred, so the step is not visible.

## Monkeypatches of shared helpers
None. `lib/common.py` and `lib/assets.py` are untouched. The shot only replaces the materials on its own copies of the cup liquid (body and crema) and sets `visible_glossy` on the crema object.
