# 光锥 LIGHTCONE — 相对论射击场

A first-person firing range where the speed of light is 20 m/s. Everything is simulated in the
yard's rest frame; each frame the renderer reconstructs what the player would actually *see*
from light-travel delay, aberration, Doppler shift and the searchlight effect.

```
npm install
npm run build        # -> dist/index.html and dist/lab.html (single self-contained files)
npm test             # physics + world unit tests
```

Open `dist/index.html` in a desktop browser with WebGL2 (Chrome / Edge / Firefox). Append
`#q-low`, `#q-medium`, `#q-high` (default) or `#q-ultra` to pick a quality preset.

## What is simulated

| Effect | Where |
| --- | --- |
| Aberration of light | per vertex, `relApparent` in `src/render/chunks.glsl.js` (the world mesh is tessellated to ≤ 0.6 m so straight edges can bend) |
| Doppler shift | per pixel in the grade pass, through a 5-band spectral LUT (`src/render/spectrum.js`) |
| Searchlight effect | same pass; shown compressed by default, `N` switches to the physical brightness |
| Light-travel delay | targets, sentries, clocks, flashes, bullet scars and tracer trails are all drawn at the emission time whose light is arriving now |
| Length contraction + retarded positions of moving bodies | prop vertex shader (`src/render/worldMaterial.js`), used by the rocket sled |
| Time dilation | player proper time vs yard time; the gun cycles on the shooter's clock; the sled carries its own clock |
| Velocity addition | muzzle velocity is given in the shooter's frame and composed relativistically |
| Causality | hits are scored only when their light reaches you; sentries aim at the image of you that has reached *them* |

The spacetime diagram (bottom right) plots x against ct and can be switched between the yard
frame and the player's instantaneous rest frame (`M`).

## No image assets

All 15 surface materials (asphalt, concrete, brick, corrugated steel, rust, wood, glass…) are
synthesised on the GPU at start-up from tileable integer-hash noise (`src/render/materials.glsl.js`),
including height (for parallax occlusion mapping), normals, roughness and cavity AO. The sky is a
single-scattering atmosphere with procedural clouds; global illumination is ray traced on the CPU
into vertex colours at load time (`src/world/bake.js`). Sound is synthesised with WebAudio.

## Layout

- `src/physics/relativity.js` — boosts, velocity addition, aberration, Doppler, retarded time
- `src/render/` — engine, material synthesis, surface shader, sky, shadows, post chain
- `src/world/` — level construction (`map.js`), mesh builder, GI bake
- `src/game/` — player dynamics, bullets and trails, sentries, sled, clocks, HUD, audio
- `src/lab/` — the Lightcone Lab puzzle demo (below)

---

# 光锥实验室 LIGHTCONE LAB — 速度即钥匙

A second game on the same renderer: a clean test-facility puzzle demo in which the only key is
*how fast you run*. Design document: [`docs/DESIGN.md`](docs/DESIGN.md). Build output:
`dist/lab.html` (single self-contained file, about 5.4 MB with the level embedded).

| Hall | Rule being used | What the player does |
|---|---|---|
| 01 色锁 (4 gates) | Doppler shift, λ' = λ₀ / [γ(1 + β·n̂)] | run toward / away from a signal lamp until it arrives in the colour band the gate accepts |
| 02 保鲜样本 (3 stations) | proper time, dτ = dt / γ | carry a sample that only lives a few seconds of *its own* time over a distance light itself needs longer to cover; the last one is a there-and-back "twin" trip |
| 03 标尺过棚 (2 gauges) | length contraction and relativity of simultaneity | tow a 10 m rod through a 6 m shed whose shutters drop together, then through a 5 ± 0.25 m caliper |

Controls: `WASD` run at the cruise speed, `Q`/`E` or wheel ±0.01c (`Shift` ±0.05c), `1`–`9`/`0`
presets, `R` restart the stage, `V` lab-frame view, `Z` slow motion, `H` menu (stage select and
quality). Touch: left half = stick, right half = look, speed buttons bottom right.

## Level pipeline (Blender)

```
python -m venv /opt/bpyenv && /opt/bpyenv/bin/pip install bpy     # Blender as a Python module
/opt/bpyenv/bin/python blender/build_lab.py                       # -> blender/lab.blend, assets/lab.bin, assets/lab.json
npm run build
```

- `blender/build_lab.py` models the whole facility with bmesh (halls, ribs, skylights, panel
  cladding with chamfered joints, gates, lamp housings, scan arches, pedestals, the rod carriage,
  service runs, stencilled numerals) and bevels the fittings. `blender/lab.blend` is the saved scene.
- The export is geometry only: positions, normals, a paint colour and a material *name* per
  face, plus collision boxes, luminaires and gameplay markers. No UVs and no images — the
  loader (`src/lab/level.js`) box-projects world-space UVs and tessellates crack-free to
  ≤ 0.9 m edges so that per-vertex aberration bends long walls smoothly.
- Surfaces use nine additional procedural materials (`panel`, `darkpanel`, `labfloor`, `track`,
  `glass`, `light`, `enamel`, `steel`, `labconc`) synthesised on the GPU at load like the rest.
- Lighting is baked at load: ceiling luminaires are sampled explicitly, sun and sky come
  through the skylights by ray tracing, bounces come from a small irradiance volume that also
  lights the moving props; each section has its own reflection probe.

## Lab files

- `src/lab/main.js` — boot, level descriptor for the engine
- `src/lab/level.js` — binary loader, UV projection, tessellation
- `src/lab/game.js` — stages, gates, samples, rod, checkpoints, input
- `src/lab/lamp.js`, `src/lab/hud.js` — signal lamps; spectrometer, sample and length read-outs
- `test/lab.test.mjs` — loader and bake checks (watertight seams, luminaire lighting, no ray leaks)
