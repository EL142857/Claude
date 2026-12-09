# 光锥 LIGHTCONE — 相对论射击场

A first-person firing range where the speed of light is 20 m/s. Everything is simulated in the
yard's rest frame; each frame the renderer reconstructs what the player would actually *see*
from light-travel delay, aberration, Doppler shift and the searchlight effect.

```
npm install
npm run build        # -> dist/index.html (single self-contained file)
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
