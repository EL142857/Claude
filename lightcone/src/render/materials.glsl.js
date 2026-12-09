// Procedural surface definitions. Each material k provides
//   float H(vec2 uv)                              height, 0..1, tileable on the unit square
//   void  S(vec2 uv, float h, out vec3 col, out float rough, out float ao)
// Albedo is linear. "Paint" areas are emitted as exact greys so the world shader can
// re-tint them per object while rust, dirt and exposed substrate keep their own colour.

export const MATERIALS = [
  // name, tile size in metres [u, v], physical height range in metres, metalness
  { name: 'asphalt',   tile: [4, 4],         heightM: 0.012, metal: 0 },
  { name: 'slab',      tile: [3, 3],         heightM: 0.010, metal: 0 },
  { name: 'concwall',  tile: [3, 3],         heightM: 0.012, metal: 0 },
  { name: 'brick',     tile: [2, 2],         heightM: 0.014, metal: 0 },
  { name: 'plaster',   tile: [3, 3],         heightM: 0.016, metal: 0 },
  { name: 'container', tile: [2.224, 2.224], heightM: 0.036, metal: 0 },
  { name: 'wood',      tile: [1.2, 1.2],     heightM: 0.008, metal: 0 },
  { name: 'paintmetal', tile: [2, 2],        heightM: 0.003, metal: 0 },
  { name: 'galv',      tile: [1, 1],         heightM: 0.0015, metal: 1 },
  { name: 'shutter',   tile: [1.2, 1.2],     heightM: 0.018, metal: 0 },
  { name: 'window',    tile: [2.4, 2.4],     heightM: 0.030, metal: 0 },
  { name: 'gravel',    tile: [3, 3],         heightM: 0.030, metal: 0 },
  { name: 'rubber',    tile: [0.5, 0.5],     heightM: 0.001, metal: 0 },
  { name: 'hazard',    tile: [1, 1],         heightM: 0.004, metal: 0 },
  { name: 'rust',      tile: [2, 2],         heightM: 0.006, metal: 0 },
  // clean test-facility surfaces
  { name: 'panel',     tile: [2, 2],         heightM: 0.0012, metal: 0 },
  { name: 'darkpanel', tile: [0.6, 0.6],     heightM: 0.003, metal: 0 },
  { name: 'labfloor',  tile: [4, 4],         heightM: 0.0025, metal: 0 },
  { name: 'track',     tile: [1.5, 1.5],     heightM: 0.003, metal: 0 },
  { name: 'glass',     tile: [2, 2],         heightM: 0.0004, metal: 0 },
  { name: 'light',     tile: [0.6, 0.6],     heightM: 0.001, metal: 0 },
  { name: 'enamel',    tile: [2, 2],         heightM: 0.0015, metal: 0 },
  { name: 'steel',     tile: [1, 1],         heightM: 0.0008, metal: 1 },
  { name: 'labconc',   tile: [2.4, 2.4],     heightM: 0.006, metal: 0 },
];

export const MAT = Object.fromEntries(MATERIALS.map((m, i) => [m.name, i]));

const G = [];

// ------------------------------------------------------------------ 0 asphalt
G[0] = /* glsl */`
float asphaltCrack(vec2 p){
  vec2 q = p + 0.03 * vec2(fbm(p * 6.0, ivec2(6), 3, 31), fbm(p * 6.0 + 3.7, ivec2(6), 3, 32));
  vec3 v = voronoi(q * 5.0, ivec2(5), 33, 1.0);
  float region = smoothstep(0.45, 0.7, fbm01(p * 3.0, ivec2(3), 2, 34));
  float wdt = 0.010 + 0.012 * vnoise(p * 40.0, ivec2(40), 35);
  float c = 1.0 - smoothstep(0.0, wdt, v.x);
  vec3 v2 = voronoi(q * 13.0 + 5.3, ivec2(13), 36, 1.0);
  float c2 = (1.0 - smoothstep(0.0, 0.014, v2.x)) * smoothstep(0.55, 0.75, fbm01(p * 5.0 + 1.3, ivec2(5), 2, 37));
  return max(c * region, c2 * 0.8);
}
float H(vec2 uv){
  float und = fbm(uv * 4.0, ivec2(4), 3, 11);
  vec3 w = voronoi(uv * 200.0, ivec2(200), 21, 0.95);
  float stone = smoothstep(0.02, 0.25, w.x) * (0.5 + 0.5 * w.y);
  vec3 w2 = voronoi(uv * 80.0, ivec2(80), 22, 0.95);
  float big = smoothstep(0.03, 0.22, w2.x) * step(0.7, w2.y);
  float pores = vnoise(uv * 512.0, ivec2(512), 23);
  float h = 0.42 + 0.12 * und + 0.24 * stone + 0.14 * big - 0.08 * pores;
  h = mix(h, 0.0, asphaltCrack(uv));
  return sat(h);
}
void S(vec2 uv, float h, out vec3 col, out float rough, out float ao){
  vec3 w = voronoi(uv * 200.0, ivec2(200), 21, 0.95);
  vec3 w2 = voronoi(uv * 80.0, ivec2(80), 22, 0.95);
  float stone = smoothstep(0.02, 0.25, w.x);
  float big = smoothstep(0.03, 0.22, w2.x) * step(0.7, w2.y);
  vec3 binder = vec3(0.034, 0.034, 0.037);
  vec3 sc = mix(vec3(0.13, 0.125, 0.12), vec3(0.30, 0.285, 0.26), w.y * w.y);
  sc = mix(sc, vec3(0.21, 0.15, 0.10), step(0.86, fract(w.y * 7.31)));
  vec3 sc2 = mix(vec3(0.16, 0.155, 0.15), vec3(0.36, 0.34, 0.31), fract(w2.y * 5.7));
  float wear = fbm01(uv * 3.0, ivec2(3), 4, 41);
  wear = 0.35 + 0.65 * smoothstep(0.25, 0.75, wear);
  col = mix(binder, sc, stone * wear * 0.75);
  col = mix(col, sc2, big * wear * 0.85);
  col *= 0.78 + 0.44 * fbm01(uv * 2.0, ivec2(2), 5, 42);
  // bleached, dusty areas
  float dustM = smoothstep(0.5, 0.8, fbm01(uv * 5.0 + 2.2, ivec2(5), 4, 45));
  col = mix(col, vec3(0.17, 0.155, 0.135), dustM * 0.35);
  float c = asphaltCrack(uv);
  col = mix(col, vec3(0.10, 0.088, 0.07), smoothstep(0.0, 0.5, c) * 0.7);
  col = mix(col, vec3(0.010), smoothstep(0.55, 1.0, c));
  float oil = smoothstep(0.60, 0.72, fbm01(uv * 3.0 + 7.1, ivec2(3), 4, 43)) * smoothstep(0.35, 0.7, vnoise(uv * 2.0, ivec2(2), 44));
  col = mix(col, col * 0.30, oil * 0.85);
  rough = mix(0.93, 0.68, max(stone, big) * wear);
  rough = mix(rough, 0.32, oil * 0.85);
  ao = mix(1.0, 0.45, c) * (0.72 + 0.28 * smoothstep(0.25, 0.6, h));
}`;

// ------------------------------------------------------------------ 1 concrete slabs (ground)
G[1] = /* glsl */`
vec2 slabJoint(vec2 uv){
  vec2 p = uv * 2.0; vec2 f = fract(p); vec2 d2 = min(f, 1.0 - f);
  return vec2(min(d2.x, d2.y) * 0.5, h1(wrapi(ivec2(floor(p)), ivec2(2)), 101));
}
float slabCrack(vec2 uv){
  vec2 q = uv + 0.04 * vec2(fbm(uv * 5.0, ivec2(5), 3, 111), fbm(uv * 5.0 + 1.7, ivec2(5), 3, 112));
  vec3 v = voronoi(q * 3.0, ivec2(3), 113, 1.0);
  return (1.0 - smoothstep(0.0, 0.007, v.x)) * smoothstep(0.52, 0.66, fbm01(uv * 2.0 + 0.4, ivec2(2), 2, 114));
}
float H(vec2 uv){
  vec2 j = slabJoint(uv);
  float wav = fbm(uv * 3.0, ivec2(3), 3, 102);
  float edge = j.x + 0.0012 * gnoise(uv * 70.0, ivec2(70), 103) + 0.0008 * gnoise(uv * 190.0, ivec2(190), 106);
  float joint = smoothstep(0.0014, 0.0042, edge);
  float broom = vnoise(vec2(uv.x * 6.0, uv.y * 420.0), ivec2(6, 420), 104);
  vec2 pw = worley(uv * 140.0, ivec2(140), 105);
  float pit = (1.0 - smoothstep(0.06, 0.22, pw.x)) * step(0.78, pw.y);
  float grain = vnoise(uv * 400.0, ivec2(400), 107);
  float h = 0.72 + 0.10 * wav + 0.07 * (broom - 0.5) + (j.y - 0.5) * 0.14 + 0.05 * (grain - 0.5);
  h -= 0.22 * pit;
  h = mix(0.08, h, joint);
  h = mix(h, 0.02, slabCrack(uv));
  return sat(h);
}
void S(vec2 uv, float h, out vec3 col, out float rough, out float ao){
  vec2 j = slabJoint(uv);
  float edge = j.x + 0.0012 * gnoise(uv * 70.0, ivec2(70), 103);
  float joint = smoothstep(0.0014, 0.0042, edge);
  col = vec3(0.40, 0.385, 0.36) * (0.84 + 0.30 * j.y);
  col *= 0.80 + 0.40 * fbm01(uv * 4.0, ivec2(4), 5, 121);
  // exposed fine aggregate speckle
  float sp = vnoise(uv * 380.0, ivec2(380), 122);
  col *= 0.90 + 0.22 * smoothstep(0.55, 0.9, sp) - 0.18 * smoothstep(0.35, 0.05, sp);
  // damp / dirt stains
  float st = smoothstep(0.52, 0.78, fbm01(uv * 3.0 + 4.1, ivec2(3), 5, 123));
  col = mix(col, col * vec3(0.50, 0.47, 0.42), st * 0.75);
  // rust bleed
  float rs = smoothstep(0.70, 0.82, fbm01(uv * 6.0 + 9.3, ivec2(6), 4, 124));
  col = mix(col, vec3(0.30, 0.15, 0.06), rs * 0.45);
  // dirt creeping out of the joints
  float nearJ = 1.0 - smoothstep(0.0, 0.03, j.x + 0.012 * fbm(uv * 20.0, ivec2(20), 3, 125));
  col = mix(col, vec3(0.11, 0.10, 0.08), nearJ * 0.55);
  vec3 jc = mix(vec3(0.045, 0.04, 0.032), vec3(0.05, 0.075, 0.03), smoothstep(0.5, 0.8, vnoise(uv * 9.0, ivec2(9), 126)));
  col = mix(jc, col, joint);
  float c = slabCrack(uv);
  col = mix(col, vec3(0.03, 0.028, 0.025), c);
  rough = mix(0.86, 0.70, st * 0.6);
  rough = mix(0.95, rough, joint);
  ao = mix(0.45, 1.0, joint) * mix(1.0, 0.5, c) * (0.8 + 0.2 * smoothstep(0.3, 0.7, h));
}`;

// ------------------------------------------------------------------ 2 cast concrete wall
G[2] = /* glsl */`
vec3 formPanel(vec2 uv){
  vec2 p = uv * 2.0; vec2 f = fract(p); vec2 d2 = min(f, 1.0 - f);
  return vec3(min(d2.x, d2.y) * 0.5, h1(wrapi(ivec2(floor(p)), ivec2(2)), 201), 0.0);
}
float tieHole(vec2 uv){
  vec2 q = fract(uv * 4.0 + 0.5) - 0.5;
  return length(q) / 4.0;
}
float H(vec2 uv){
  vec3 pn = formPanel(uv);
  float seam = 1.0 - smoothstep(0.0, 0.0035, pn.x + 0.0008 * gnoise(uv * 90.0, ivec2(90), 202));
  float r = tieHole(uv);
  float hole = 1.0 - smoothstep(0.0028, 0.0052, r);
  vec2 bw = worley(uv * 85.0, ivec2(85), 203);
  float bug = (1.0 - smoothstep(0.03, 0.05 + 0.2 * bw.y * bw.y, bw.x)) * step(0.55, bw.y);
  vec2 bw2 = worley(uv * 230.0, ivec2(230), 204);
  float bug2 = (1.0 - smoothstep(0.05, 0.25, bw2.x)) * step(0.7, bw2.y);
  float und = fbm(uv * 5.0, ivec2(5), 4, 205);
  float ply = vnoise(vec2(uv.x * 5.0, uv.y * 260.0), ivec2(5, 260), 206);
  float grain = vnoise(uv * 460.0, ivec2(460), 207);
  float h = 0.70 + (pn.y - 0.5) * 0.10 + 0.08 * und + 0.035 * (ply - 0.5) + 0.05 * (grain - 0.5);
  h += 0.10 * seam;
  h -= 0.50 * bug + 0.16 * bug2;
  h = mix(h, 0.05, hole);
  return sat(h);
}
void S(vec2 uv, float h, out vec3 col, out float rough, out float ao){
  vec3 pn = formPanel(uv);
  float r = tieHole(uv);
  float hole = 1.0 - smoothstep(0.0028, 0.0052, r);
  col = vec3(0.37, 0.36, 0.34) * (0.88 + 0.22 * pn.y);
  col *= 0.78 + 0.44 * fbm01(uv * 3.0, ivec2(3), 5, 211);
  col *= 0.93 + 0.14 * vnoise(uv * 300.0, ivec2(300), 212);
  // vertical weathering streaks (v runs up the wall)
  float s1 = fbm01(vec2(uv.x * 22.0, uv.y * 1.0), ivec2(22, 1), 4, 213);
  float s2 = fbm01(vec2(uv.x * 60.0, uv.y * 2.0), ivec2(60, 2), 3, 214);
  float dark = smoothstep(0.52, 0.75, s1) * (0.6 + 0.4 * s2);
  col = mix(col, col * vec3(0.42, 0.40, 0.37), dark * 0.7);
  float lime = smoothstep(0.66, 0.85, fbm01(vec2(uv.x * 34.0 + 3.0, uv.y * 1.0), ivec2(34, 1), 4, 215));
  col = mix(col, vec3(0.62, 0.61, 0.58), lime * 0.35);
  // rust runs below the tie holes
  vec2 q = fract(uv * 4.0 + 0.5) - 0.5;
  float run = smoothstep(0.035, 0.0, abs(q.x + 0.006 * gnoise(uv * 30.0, ivec2(30), 216))) * smoothstep(0.02, -0.02, q.y) * exp(q.y * 5.0);
  col = mix(col, vec3(0.28, 0.13, 0.05), run * 0.55 * step(0.35, h1(wrapi(ivec2(floor(uv * 4.0 + 0.5)), ivec2(4)), 217)));
  col = mix(col, vec3(0.03, 0.025, 0.02), hole);
  float seam = 1.0 - smoothstep(0.0, 0.006, pn.x);
  col = mix(col, col * 0.75, seam * 0.5);
  vec2 bw = worley(uv * 85.0, ivec2(85), 203);
  float bug = (1.0 - smoothstep(0.03, 0.05 + 0.2 * bw.y * bw.y, bw.x)) * step(0.55, bw.y);
  col = mix(col, col * 0.45, bug);
  rough = 0.88 - 0.12 * dark;
  ao = (1.0 - 0.6 * bug) * (1.0 - 0.7 * hole) * (0.82 + 0.18 * smoothstep(0.3, 0.7, h));
}`;

// ------------------------------------------------------------------ 3 brick
G[3] = /* glsl */`
const vec2 BN = vec2(9.0, 26.0);
void brickCell(vec2 uv, out vec2 loc, out ivec2 id){
  vec2 p = uv * BN;
  float row = floor(p.y);
  p.x += 0.5 * mod(row, 2.0);
  id = wrapi(ivec2(floor(p)), ivec2(BN));
  loc = fract(p) - 0.5;
}
float brickD(vec2 uv, vec2 loc, ivec2 id){
  vec2 size = vec2(2.0) / BN;
  vec2 hs = (0.5 - abs(loc)) * size;
  float d = min(hs.x, hs.y) - 0.0052;
  d += 0.0022 * gnoise(uv * 55.0, ivec2(55), 301) + 0.0012 * gnoise(uv * 160.0, ivec2(160), 302);
  // a few broken corners
  float chip = step(0.72, h1(id, 303));
  vec2 cr = (0.5 - abs(loc)) * size;
  d -= chip * 0.012 * smoothstep(0.03, 0.0, length(cr) - 0.004) * (0.5 + h1(id, 304));
  return d;
}
float H(vec2 uv){
  vec2 loc; ivec2 id; brickCell(uv, loc, id);
  float d = brickD(uv, loc, id);
  float m = smoothstep(0.0, 0.0035, d);
  float face = 0.80 + 0.14 * (h1(id, 305) - 0.5) + 0.09 * fbm(uv * 40.0, ivec2(40), 4, 306) + dot(loc, (h2(id, 307) - 0.5) * 0.10);
  vec2 pw = worley(uv * 190.0, ivec2(190), 308);
  face -= 0.16 * (1.0 - smoothstep(0.05, 0.22, pw.x)) * step(0.6, pw.y);
  face *= 0.86 + 0.14 * smoothstep(0.0, 0.008, d);
  float mortar = 0.30 + 0.10 * vnoise(uv * 300.0, ivec2(300), 309) + 0.06 * fbm(uv * 30.0, ivec2(30), 3, 310);
  return sat(mix(mortar, face, m));
}
void S(vec2 uv, float h, out vec3 col, out float rough, out float ao){
  vec2 loc; ivec2 id; brickCell(uv, loc, id);
  float d = brickD(uv, loc, id);
  float m = smoothstep(0.0, 0.0035, d);
  float k = h1(id, 311), k2 = h1(id, 312);
  vec3 bc = mix(vec3(0.27, 0.070, 0.040), vec3(0.36, 0.125, 0.058), k);
  bc = mix(bc, vec3(0.19, 0.075, 0.048), step(0.62, k2) * 0.8);
  bc = mix(bc, vec3(0.085, 0.038, 0.034), step(0.86, k2));
  bc = mix(bc, vec3(0.40, 0.21, 0.13), step(0.93, k));
  bc *= 0.82 + 0.36 * fbm01(uv * 26.0, ivec2(26), 4, 313);
  bc *= 0.90 + 0.20 * vnoise(uv * 330.0, ivec2(330), 314);
  // kiln scorch along one side of some bricks
  bc = mix(bc, bc * 0.5, smoothstep(0.1, 0.5, loc.x * (k2 - 0.5) * 4.0) * 0.5);
  // soot and efflorescence in big soft patches
  float soot = smoothstep(0.45, 0.8, fbm01(uv * 2.0, ivec2(2), 5, 315));
  float eff = smoothstep(0.62, 0.84, fbm01(uv * 4.0 + 5.5, ivec2(4), 5, 316)) * (0.5 + 0.5 * vnoise(uv * 90.0, ivec2(90), 317));
  bc = mix(bc, bc * 0.48, soot * 0.6);
  bc = mix(bc, vec3(0.55, 0.53, 0.50), eff * 0.42);
  vec3 mc = vec3(0.33, 0.315, 0.285) * (0.75 + 0.4 * vnoise(uv * 240.0, ivec2(240), 318));
  mc = mix(mc, mc * 0.5, soot * 0.6);
  col = mix(mc, bc, m);
  rough = mix(0.95, 0.80 + 0.10 * k, m);
  ao = mix(0.55, 1.0, smoothstep(-0.001, 0.007, d)) * (0.85 + 0.15 * smoothstep(0.3, 0.8, h));
}`;

// ------------------------------------------------------------------ 4 painted plaster with damage
G[4] = /* glsl */`
float plasterLoss(vec2 uv){
  float n = fbm01(uv * 3.0, ivec2(3), 5, 401) + 0.10 * fbm(uv * 24.0, ivec2(24), 3, 402);
  return n;
}
float plasterCrack(vec2 uv){
  vec2 q = uv + 0.02 * vec2(fbm(uv * 9.0, ivec2(9), 3, 403), fbm(uv * 9.0 + 2.3, ivec2(9), 3, 404));
  vec3 v = voronoi(q * 6.0, ivec2(6), 405, 1.0);
  return (1.0 - smoothstep(0.0, 0.006, v.x)) * smoothstep(0.42, 0.62, fbm01(uv * 2.0 + 0.7, ivec2(2), 3, 406));
}
float H(vec2 uv){
  float loss = smoothstep(0.66, 0.675, plasterLoss(uv));
  float stucco = fbm(uv * 60.0, ivec2(60), 4, 407) * 0.5 + 0.5 * (vnoise(uv * 260.0, ivec2(260), 408) - 0.5);
  float trowel = fbm(vec2(uv.x * 4.0, uv.y * 14.0), ivec2(4, 14), 3, 409);
  float h = 0.78 + 0.07 * stucco + 0.05 * trowel;
  // paint blisters at the rim of the lost areas
  float rim = smoothstep(0.60, 0.66, plasterLoss(uv)) * (1.0 - loss);
  h += 0.06 * rim * vnoise(uv * 50.0, ivec2(50), 410);
  float under = 0.18 + 0.16 * fbm01(uv * 80.0, ivec2(80), 4, 411) + 0.10 * vnoise(uv * 300.0, ivec2(300), 412);
  h = mix(h, under, loss);
  h = mix(h, 0.1, plasterCrack(uv) * (1.0 - loss));
  return sat(h);
}
void S(vec2 uv, float h, out vec3 col, out float rough, out float ao){
  float pl = plasterLoss(uv);
  float loss = smoothstep(0.66, 0.675, pl);
  float rim = smoothstep(0.60, 0.66, pl) * (1.0 - loss);
  float v = 0.50 * (0.90 + 0.14 * fbm01(uv * 5.0, ivec2(5), 4, 421));
  // chalking and sun fade keep the paint a pure grey so it can be tinted later
  v *= 0.94 + 0.10 * vnoise(uv * 120.0, ivec2(120), 422);
  col = vec3(v);
  // grime streaks (coloured, so not tinted)
  float s1 = fbm01(vec2(uv.x * 26.0, uv.y * 1.0), ivec2(26, 1), 4, 423);
  float grime = smoothstep(0.55, 0.8, s1) * (0.5 + 0.5 * fbm01(uv * 7.0, ivec2(7), 3, 424));
  col = mix(col, vec3(0.13, 0.115, 0.09), grime * 0.55);
  // flaking second coat
  float flake = smoothstep(0.56, 0.58, fbm01(uv * 9.0 + 3.1, ivec2(9), 4, 425) + 0.25 * rim);
  col = mix(col, vec3(0.44, 0.40, 0.33), flake * 0.8 * (1.0 - grime * 0.5));
  col = mix(col, vec3(0.60, 0.585, 0.55), rim * 0.5);
  vec3 under = vec3(0.30, 0.265, 0.22) * (0.7 + 0.6 * fbm01(uv * 40.0, ivec2(40), 4, 426));
  under *= 0.85 + 0.3 * vnoise(uv * 280.0, ivec2(280), 427);
  col = mix(col, under, loss);
  float c = plasterCrack(uv) * (1.0 - loss);
  col = mix(col, vec3(0.05, 0.045, 0.04), c);
  rough = mix(0.78, 0.95, max(loss, grime * 0.6));
  ao = mix(1.0, 0.7, loss) * (1.0 - 0.5 * c) * (0.85 + 0.15 * smoothstep(0.2, 0.7, h));
}`;

// ------------------------------------------------------------------ 5 corrugated container steel
G[5] = /* glsl */`
float corr(float u){
  float t = abs(fract(u * 8.0) - 0.5) * 2.0;
  float l = 1.0 - clamp((t - 0.27) / 0.46, 0.0, 1.0);
  return mix(l, smoothstep(0.0, 1.0, l), 0.6);
}
float contRust(vec2 uv){
  float n = 0.62 * fbm01(uv * 4.0, ivec2(4), 5, 501) + 0.38 * fbm01(uv * 17.0, ivec2(17), 4, 502);
  // water sits in the recessed flutes: rust starts there
  n += 0.07 * (1.0 - corr(uv.x)) + 0.05 * vnoise(uv * 110.0, ivec2(110), 503);
  return n;
}
float H(vec2 uv){
  float dent = fbm(uv * 3.0, ivec2(3), 3, 504);
  float h = 0.08 + 0.80 * corr(uv.x) + 0.07 * dent;
  float r = smoothstep(0.70, 0.73, contRust(uv));
  h += r * (0.015 * vnoise(uv * 240.0, ivec2(240), 505) - 0.012);
  h += 0.004 * gnoise(uv * 330.0, ivec2(330), 506);
  return sat(h);
}
void S(vec2 uv, float h, out vec3 col, out float rough, out float ao){
  float rn = contRust(uv);
  float r = smoothstep(0.70, 0.73, rn);
  float halo = smoothstep(0.62, 0.71, rn) * (1.0 - r);
  float v = 0.50 * (0.88 + 0.20 * fbm01(uv * 2.0, ivec2(2), 4, 511));
  v *= 0.95 + 0.08 * vnoise(vec2(uv.x * 90.0, uv.y * 3.0), ivec2(90, 3), 512);
  col = vec3(v);
  // rust weeping down the panel
  float drip = smoothstep(0.58, 0.82, fbm01(vec2(uv.x * 46.0, uv.y * 1.0), ivec2(46, 1), 4, 513)) * (0.4 + 0.6 * fbm01(uv * 5.0, ivec2(5), 3, 514));
  col = mix(col, vec3(0.30, 0.13, 0.045), drip * 0.42);
  col = mix(col, vec3(0.33, 0.15, 0.05), halo * 0.7);
  float k = fbm01(uv * 30.0, ivec2(30), 4, 515);
  vec3 rc = mix(vec3(0.085, 0.035, 0.02), vec3(0.33, 0.13, 0.035), k);
  rc = mix(rc, vec3(0.42, 0.22, 0.07), smoothstep(0.65, 0.9, vnoise(uv * 140.0, ivec2(140), 516)) * 0.6);
  col = mix(col, rc, r);
  // handling scratches down to primer / bare steel
  float sc = scratchLayer(uv, ivec2(1, 0), 160.0, 0.012, 517) + scratchLayer(uv, ivec2(3, 1), 60.0, 0.008, 518);
  col = mix(col, vec3(0.24, 0.085, 0.055), sat(sc) * 0.8 * (1.0 - r));
  // dirt in the flutes
  col = mix(col, vec3(0.10, 0.09, 0.075), (1.0 - corr(uv.x)) * 0.20 * fbm01(uv * 6.0, ivec2(6), 3, 519));
  rough = mix(0.46 + 0.16 * fbm01(uv * 8.0, ivec2(8), 3, 520), 0.93, max(r, halo * 0.6));
  rough = mix(rough, 0.6, drip * 0.5);
  ao = 0.72 + 0.28 * corr(uv.x);
}`;

// ------------------------------------------------------------------ 6 weathered wood planks
G[6] = /* glsl */`
const float PN = 8.0;
void plankInfo(vec2 uv, out float row, out float id, out float px, out float py){
  float y = uv.y * PN; row = floor(y); id = h1(ivec2(3, int(row)), 601);
  px = uv.x + floor(id * 16.0) / 16.0; py = fract(y) - 0.5;
}
float knot(vec2 uv, float row, float px, out float kd){
  vec2 kp = vec2(px * 3.0, uv.y * PN);
  ivec2 ci = ivec2(floor(kp));
  vec2 o = vec2(h1(wrapi(ci, ivec2(3, 8)), 602), 0.5 + 0.3 * (h1(wrapi(ci, ivec2(3, 8)), 603) - 0.5));
  vec2 dv = (fract(kp) - o) * vec2(0.4 / 3.0, 0.15) * 1.0;
  kd = length(dv * vec2(1.0, 2.2));
  return step(0.55, h1(wrapi(ci, ivec2(3, 8)), 604));
}
float woodRings(vec2 uv, float row, float id, float px, float py){
  float kd; float hasK = knot(uv, row, px, kd);
  float warp = 0.9 * fbm(vec2(px * 2.0, uv.y * PN * 1.5), ivec2(2, 12), 3, 605);
  float ph = (py * 5.0 + id * 9.0 + warp) + hasK * 1.4 * exp(-kd * kd * 900.0);
  return 0.5 + 0.5 * sin(6.2832 * ph);
}
float H(vec2 uv){
  float row, id, px, py; plankInfo(uv, row, id, px, py);
  float rings = woodRings(uv, row, id, px, py);
  float fib = vnoise(vec2(px * 9.0, uv.y * PN * 46.0), ivec2(9, 368), 606);
  float fib2 = vnoise(vec2(px * 30.0, uv.y * PN * 110.0), ivec2(30, 880), 607);
  float gap = smoothstep(0.5, 0.455, abs(py) + 0.01 * gnoise(vec2(px * 20.0, row), ivec2(20, 8), 608));
  float split = scratchLayer(vec2(px, uv.y), ivec2(1, 0), 96.0, 0.02, 609);
  float h = 0.62 + 0.14 * (rings - 0.5) + 0.16 * (fib - 0.5) + 0.08 * (fib2 - 0.5) + (id - 0.5) * 0.14;
  h -= 0.35 * split;
  // butt joint + nails
  float bx = fract(px + 0.5 * id) - 0.5;
  float butt = 1.0 - smoothstep(0.0, 0.003, abs(bx));
  h = mix(h, 0.05, butt);
  vec2 nq = vec2((abs(bx) - 0.018) * 1.2, (abs(py) - 0.27) * 0.15);
  float nail = 1.0 - smoothstep(0.0035, 0.0048, length(nq));
  h = mix(h, 0.72, nail);
  h = mix(0.0, h, gap);
  return sat(h);
}
void S(vec2 uv, float h, out vec3 col, out float rough, out float ao){
  float row, id, px, py; plankInfo(uv, row, id, px, py);
  float rings = woodRings(uv, row, id, px, py);
  float kd; float hasK = knot(uv, row, px, kd);
  float fib = vnoise(vec2(px * 9.0, uv.y * PN * 46.0), ivec2(9, 368), 606);
  float fib2 = vnoise(vec2(px * 30.0, uv.y * PN * 110.0), ivec2(30, 880), 607);
  vec3 light = vec3(0.36, 0.25, 0.14), dark = vec3(0.15, 0.085, 0.045);
  col = mix(light, dark, smoothstep(0.25, 0.9, rings) * 0.75);
  col *= 0.78 + 0.34 * fib + 0.16 * (fib2 - 0.5);
  col *= 0.80 + 0.45 * h1(ivec2(5, int(row)), 611);
  col = mix(col, vec3(0.06, 0.032, 0.018), hasK * smoothstep(0.022, 0.006, kd));
  // silver-grey weathering, heavier on some boards
  float wth = smoothstep(0.30, 0.75, fbm01(vec2(px * 3.0, uv.y * 4.0), ivec2(3, 4), 4, 612) * 0.7 + 0.5 * h1(ivec2(7, int(row)), 613));
  float lum = dot(col, vec3(0.3, 0.5, 0.2));
  col = mix(col, vec3(lum) * vec3(1.02, 1.0, 0.95) * 1.15, wth * 0.75);
  // dirt and damp
  col *= 0.80 + 0.30 * fbm01(uv * 5.0, ivec2(5), 4, 614);
  float bx = fract(px + 0.5 * id) - 0.5;
  vec2 nq = vec2((abs(bx) - 0.018) * 1.2, (abs(py) - 0.27) * 0.15);
  float nl = length(nq);
  float nail = 1.0 - smoothstep(0.0035, 0.0048, nl);
  float stain = smoothstep(0.016, 0.004, nl);
  col = mix(col, vec3(0.16, 0.075, 0.03), stain * 0.55);
  col = mix(col, vec3(0.10, 0.07, 0.055), nail);
  float gap = smoothstep(0.5, 0.455, abs(py));
  float split = scratchLayer(vec2(px, uv.y), ivec2(1, 0), 96.0, 0.02, 609);
  col = mix(col, vec3(0.025, 0.018, 0.012), split * 0.8);
  col = mix(vec3(0.012, 0.010, 0.008), col, gap);
  rough = mix(0.84, 0.72, rings * 0.4); rough = mix(rough, 0.55, nail);
  ao = mix(0.35, 1.0, smoothstep(0.5, 0.40, abs(py))) * (1.0 - 0.5 * split);
}`;

// ------------------------------------------------------------------ 7 painted sheet metal
G[7] = /* glsl */`
float pmChip(vec2 uv){
  return fbm01(uv * 7.0, ivec2(7), 5, 701) + 0.16 * (vnoise(uv * 46.0, ivec2(46), 702) - 0.5) + 0.08 * (vnoise(uv * 150.0, ivec2(150), 703) - 0.5);
}
float H(vec2 uv){
  float chip = smoothstep(0.685, 0.69, pmChip(uv));
  float peel = 0.03 * gnoise(uv * 280.0, ivec2(280), 704) + 0.05 * fbm(uv * 30.0, ivec2(30), 3, 705);
  float dent = fbm(uv * 2.0, ivec2(2), 3, 706);
  float h = 0.66 + peel + 0.22 * dent;
  float under = 0.42 + 0.22 * dent + 0.14 * vnoise(uv * 200.0, ivec2(200), 707);
  h = mix(h, under, chip);
  h -= 0.10 * sat(scratchLayer(uv, ivec2(2, 1), 70.0, 0.01, 708));
  return sat(h);
}
void S(vec2 uv, float h, out vec3 col, out float rough, out float ao){
  float cn = pmChip(uv);
  float chip = smoothstep(0.685, 0.69, cn);
  float halo = smoothstep(0.62, 0.685, cn) * (1.0 - chip);
  float v = 0.50 * (0.90 + 0.16 * fbm01(uv * 3.0, ivec2(3), 4, 711));
  col = vec3(v);
  float dust = fbm01(uv * 5.0 + 1.1, ivec2(5), 5, 712);
  col = mix(col, vec3(0.16, 0.145, 0.12), smoothstep(0.5, 0.85, dust) * 0.35);
  float drip = smoothstep(0.62, 0.84, fbm01(vec2(uv.x * 38.0, uv.y * 1.0), ivec2(38, 1), 4, 713));
  col = mix(col, vec3(0.26, 0.12, 0.045), drip * 0.30);
  col = mix(col, vec3(0.32, 0.14, 0.05), halo * 0.55);
  vec3 rc = mix(vec3(0.07, 0.035, 0.022), vec3(0.30, 0.12, 0.035), fbm01(uv * 40.0, ivec2(40), 4, 714));
  col = mix(col, rc, chip);
  float sc = sat(scratchLayer(uv, ivec2(2, 1), 70.0, 0.01, 708) + scratchLayer(uv, ivec2(1, -3), 40.0, 0.008, 715));
  col = mix(col, vec3(0.42, 0.44, 0.48), sc * 0.7 * (1.0 - chip));
  rough = 0.36 + 0.22 * smoothstep(0.3, 0.8, dust);
  rough = mix(rough, 0.92, max(chip, halo * 0.5));
  rough = mix(rough, 0.3, sc * (1.0 - chip));
  ao = 1.0 - 0.25 * chip;
}`;

// ------------------------------------------------------------------ 8 galvanised steel
G[8] = /* glsl */`
float H(vec2 uv){
  vec3 v = voronoi(uv * 34.0, ivec2(34), 801, 1.0);
  float h = 0.5 + 0.25 * (v.y - 0.5) + 0.15 * fbm(uv * 8.0, ivec2(8), 3, 802);
  h -= 0.25 * sat(scratchLayer(uv, ivec2(1, 1), 90.0, 0.012, 803));
  return sat(h);
}
void S(vec2 uv, float h, out vec3 col, out float rough, out float ao){
  vec3 v = voronoi(uv * 34.0, ivec2(34), 801, 1.0);
  float f = fract(v.y * 13.37);
  col = vec3(0.60, 0.615, 0.635) * (0.72 + 0.40 * v.y);
  col *= 0.94 + 0.06 * smoothstep(0.0, 0.05, v.x);
  float wr = smoothstep(0.55, 0.8, fbm01(uv * 6.0, ivec2(6), 5, 811));
  col = mix(col, vec3(0.50, 0.50, 0.49), wr * 0.6);
  float grime = smoothstep(0.5, 0.85, fbm01(vec2(uv.x * 20.0, uv.y * 2.0), ivec2(20, 2), 4, 812));
  col = mix(col, vec3(0.10, 0.09, 0.075), grime * 0.45);
  float rs = smoothstep(0.74, 0.8, fbm01(uv * 9.0 + 4.0, ivec2(9), 4, 813));
  col = mix(col, vec3(0.28, 0.12, 0.04), rs * 0.8);
  rough = 0.26 + 0.24 * f;
  rough = mix(rough, 0.75, max(wr * 0.7, max(grime * 0.6, rs)));
  ao = 1.0;
}`;

// ------------------------------------------------------------------ 9 roll-up shutter
G[9] = /* glsl */`
float slat(float v){
  float y = fract(v * 16.0);
  float prof = pow(sat(sin(3.14159 * y)), 0.55);
  return prof * smoothstep(0.0, 0.06, y) * smoothstep(1.0, 0.94, y);
}
float H(vec2 uv){
  float dent = fbm(uv * 2.0, ivec2(2), 4, 901);
  float h = 0.10 + 0.72 * slat(uv.y) + 0.14 * dent + 0.01 * gnoise(uv * 300.0, ivec2(300), 902);
  return sat(h);
}
void S(vec2 uv, float h, out vec3 col, out float rough, out float ao){
  float sl = slat(uv.y);
  float v = 0.50 * (0.86 + 0.22 * fbm01(uv * 3.0, ivec2(3), 4, 911));
  col = vec3(v);
  float rn = 0.78 * fbm01(uv * 4.0, ivec2(4), 5, 912) + 0.14 * fbm01(uv * 22.0, ivec2(22), 3, 913) + 0.16 * (1.0 - sl);
  float r = smoothstep(0.66, 0.71, rn);
  float streak = smoothstep(0.55, 0.82, fbm01(vec2(uv.x * 40.0, uv.y * 1.0), ivec2(40, 1), 4, 914));
  col = mix(col, vec3(0.115, 0.10, 0.08), streak * 0.5);
  col = mix(col, vec3(0.09, 0.08, 0.065), (1.0 - smoothstep(0.0, 0.5, sl)) * 0.75);
  vec3 rc = mix(vec3(0.08, 0.035, 0.02), vec3(0.32, 0.13, 0.04), fbm01(uv * 36.0, ivec2(36), 4, 915));
  col = mix(col, rc, r);
  float sc = sat(scratchLayer(uv, ivec2(1, 0), 120.0, 0.014, 916));
  col = mix(col, vec3(0.40, 0.42, 0.45), sc * 0.5 * (1.0 - r));
  rough = mix(0.50, 0.92, max(r, streak * 0.5));
  ao = 0.45 + 0.55 * smoothstep(0.0, 0.6, sl);
}`;

// ------------------------------------------------------------------ 10 steel-framed factory window
G[10] = /* glsl */`
const vec2 WN = vec2(6.0, 4.0);
void paneInfo(vec2 uv, out vec2 loc, out ivec2 id, out float frame){
  vec2 p = uv * WN; id = wrapi(ivec2(floor(p)), ivec2(WN)); loc = fract(p) - 0.5;
  vec2 size = vec2(2.4) / WN;
  vec2 dm = (0.5 - abs(loc)) * size;
  frame = 1.0 - smoothstep(0.016, 0.019, min(dm.x, dm.y));
}
float paneHole(vec2 loc, ivec2 id, vec2 uv){
  vec2 c = (h2(id, 1001) - 0.5) * 0.4;
  vec2 d = loc - c;
  float a = atan(d.y, d.x);
  float rr = 0.10 + 0.10 * h1(id, 1002) + 0.13 * abs(sin(a * 1.5 + 6.28 * h1(id, 1003))) + 0.08 * abs(sin(a * 3.5 + 6.28 * h1(id, 1004))) + 0.03 * sin(a * 9.0 + uv.x * 40.0);
  return smoothstep(rr + 0.01, rr - 0.01, length(d));
}
float H(vec2 uv){
  vec2 loc; ivec2 id; float fr; paneInfo(uv, loc, id, fr);
  float state = h1(id, 1005);
  float h = 0.30 + dot(loc, (h2(id, 1006) - 0.5) * 0.22);
  h += 0.012 * fbm(uv * 20.0, ivec2(20), 2, 1007);
  if (state > 0.64 && state < 0.72) h = mix(h, 0.0, paneHole(loc, id, uv));
  float fh = 0.92 + 0.05 * vnoise(uv * 200.0, ivec2(200), 1008);
  return sat(mix(h, fh, fr));
}
void S(vec2 uv, float h, out vec3 col, out float rough, out float ao){
  vec2 loc; ivec2 id; float fr; paneInfo(uv, loc, id, fr);
  float state = h1(id, 1005);
  vec2 size = vec2(2.4) / WN;
  vec2 dm = (0.5 - abs(loc)) * size;
  float corner = 1.0 - smoothstep(0.0, 0.09, min(dm.x, dm.y));
  float dust = 0.55 * fbm01(uv * 9.0, ivec2(9), 5, 1011) + 0.5 * corner + 0.35 * smoothstep(0.1, -0.5, loc.y) + 0.3 * h1(id, 1012);
  float streak = smoothstep(0.5, 0.8, fbm01(vec2(uv.x * 50.0, uv.y * 2.0), ivec2(50, 2), 3, 1013));
  dust = sat(dust * 0.55 + streak * 0.15);
  vec3 glass = mix(vec3(0.012, 0.016, 0.017), vec3(0.20, 0.185, 0.16), dust * dust * 0.8);
  rough = 0.035 + 0.5 * dust * dust;
  if (state > 0.64 && state < 0.72) {
    float hole = paneHole(loc, id, uv);
    glass = mix(glass, vec3(0.004), hole); rough = mix(rough, 1.0, hole);
  } else if (state >= 0.72 && state < 0.79) {
    // painted over from the inside
    vec3 pc = mix(vec3(0.26, 0.27, 0.24), vec3(0.11, 0.16, 0.18), step(0.5, h1(id, 1014)));
    float pm = smoothstep(0.25, 0.4, fbm01(uv * 14.0, ivec2(14), 4, 1015) + 0.3);
    glass = mix(glass, pc * (0.8 + 0.3 * vnoise(uv * 60.0, ivec2(60), 1016)), pm * 0.9); rough = mix(rough, 0.25, pm * 0.5);
  } else if (state >= 0.90) {
    glass = mix(glass, vec3(0.13, 0.125, 0.11), 0.7); rough = max(rough, 0.5);
  }
  vec3 fc = vec3(0.045, 0.062, 0.055) * (0.7 + 0.6 * fbm01(uv * 12.0, ivec2(12), 3, 1017));
  float fr_rust = smoothstep(0.5, 0.62, fbm01(uv * 18.0, ivec2(18), 4, 1018));
  fc = mix(fc, vec3(0.22, 0.09, 0.03), fr_rust * 0.8);
  col = mix(glass, fc, fr);
  rough = mix(rough, 0.7, fr);
  ao = mix(1.0 - 0.6 * smoothstep(0.03, 0.0, min(dm.x, dm.y) - 0.018), 1.0, fr);
}`;

// ------------------------------------------------------------------ 11 gravel / compacted dirt
G[11] = /* glsl */`
float H(vec2 uv){
  vec3 a = voronoi(uv * 26.0, ivec2(26), 1101, 1.0);
  vec3 b = voronoi(uv * 64.0, ivec2(64), 1102, 1.0);
  vec3 c = voronoi(uv * 150.0, ivec2(150), 1103, 1.0);
  float sa = sqrt(sat(a.x * 2.4)) * step(0.60, a.y);
  float sb = sqrt(sat(b.x * 2.4)) * step(0.35, b.y);
  float sc = sqrt(sat(c.x * 2.4));
  float base = 0.25 + 0.18 * fbm(uv * 4.0, ivec2(4), 4, 1104);
  float h = base + 0.12 * sc;
  h = max(h, base + 0.30 * sb);
  h = max(h, base + 0.55 * sa);
  return sat(h);
}
void S(vec2 uv, float h, out vec3 col, out float rough, out float ao){
  vec3 a = voronoi(uv * 26.0, ivec2(26), 1101, 1.0);
  vec3 b = voronoi(uv * 64.0, ivec2(64), 1102, 1.0);
  vec3 c = voronoi(uv * 150.0, ivec2(150), 1103, 1.0);
  float ma = smoothstep(0.0, 0.08, a.x) * step(0.60, a.y);
  float mb = smoothstep(0.0, 0.08, b.x) * step(0.35, b.y);
  vec3 sand = vec3(0.24, 0.20, 0.145) * (0.7 + 0.6 * fbm01(uv * 6.0, ivec2(6), 4, 1111));
  vec3 c3 = mix(vec3(0.16, 0.15, 0.14), vec3(0.38, 0.35, 0.31), c.y);
  col = mix(sand, c3, 0.55 * smoothstep(0.0, 0.15, c.x));
  vec3 c2 = mix(vec3(0.14, 0.135, 0.13), vec3(0.42, 0.40, 0.37), fract(b.y * 3.7));
  c2 = mix(c2, vec3(0.30, 0.17, 0.11), step(0.85, fract(b.y * 9.1)));
  col = mix(col, c2, mb);
  vec3 c1 = mix(vec3(0.17, 0.165, 0.16), vec3(0.45, 0.43, 0.40), fract(a.y * 5.3));
  col = mix(col, c1 * (0.85 + 0.3 * vnoise(uv * 300.0, ivec2(300), 1112)), ma);
  float damp = smoothstep(0.45, 0.75, fbm01(uv * 2.0, ivec2(2), 4, 1113));
  col *= mix(1.0, 0.6, damp);
  rough = 0.9 - 0.2 * damp;
  ao = 0.55 + 0.45 * smoothstep(0.2, 0.6, h);
}`;

// ------------------------------------------------------------------ 12 rubber / polymer
G[12] = /* glsl */`
float H(vec2 uv){
  return sat(0.5 + 0.3 * (vnoise(uv * 180.0, ivec2(180), 1201) - 0.5) + 0.2 * fbm(uv * 20.0, ivec2(20), 3, 1202));
}
void S(vec2 uv, float h, out vec3 col, out float rough, out float ao){
  float scuff = smoothstep(0.55, 0.85, fbm01(uv * 6.0, ivec2(6), 5, 1211));
  col = mix(vec3(0.022, 0.022, 0.024), vec3(0.10, 0.095, 0.09), scuff * 0.6);
  col *= 0.85 + 0.3 * vnoise(uv * 90.0, ivec2(90), 1212);
  rough = 0.62 + 0.25 * scuff + 0.08 * (h - 0.5);
  ao = 1.0;
}`;

// ------------------------------------------------------------------ 13 hazard-striped concrete
G[13] = /* glsl */`
float hzWear(vec2 uv){
  return fbm01(uv * 5.0, ivec2(5), 5, 1301) + 0.35 * (vnoise(uv * 70.0, ivec2(70), 1302) - 0.5) + 0.2 * (vnoise(uv * 220.0, ivec2(220), 1303) - 0.5);
}
float H(vec2 uv){
  vec2 bw = worley(uv * 50.0, ivec2(50), 1304);
  float bug = (1.0 - smoothstep(0.04, 0.16, bw.x)) * step(0.6, bw.y);
  float h = 0.6 + 0.12 * fbm(uv * 6.0, ivec2(6), 4, 1305) + 0.08 * (vnoise(uv * 240.0, ivec2(240), 1306) - 0.5);
  h -= 0.4 * bug;
  h += 0.10 * (1.0 - smoothstep(0.64, 0.68, hzWear(uv)));
  return sat(h);
}
void S(vec2 uv, float h, out vec3 col, out float rough, out float ao){
  float wn = hzWear(uv);
  float paint = 1.0 - smoothstep(0.64, 0.68, wn);
  vec3 conc = vec3(0.36, 0.35, 0.33) * (0.75 + 0.5 * fbm01(uv * 4.0, ivec2(4), 5, 1311));
  conc *= 0.92 + 0.16 * vnoise(uv * 260.0, ivec2(260), 1312);
  float s = fract((uv.x + uv.y) * 3.0);
  float stripe = smoothstep(0.0, 0.012, s) * smoothstep(0.5, 0.488, s);
  vec3 pc = mix(vec3(0.028, 0.027, 0.026), vec3(0.62, 0.40, 0.018), stripe);
  pc *= 0.75 + 0.4 * fbm01(uv * 9.0, ivec2(9), 4, 1313);
  float grime = smoothstep(0.5, 0.8, fbm01(vec2(uv.x * 14.0, uv.y * 2.0), ivec2(14, 2), 4, 1314));
  pc = mix(pc, vec3(0.10, 0.09, 0.07), grime * 0.5);
  col = mix(conc, pc, paint);
  rough = mix(0.88, 0.58, paint);
  vec2 bw = worley(uv * 50.0, ivec2(50), 1304);
  ao = 1.0 - 0.5 * (1.0 - smoothstep(0.04, 0.16, bw.x)) * step(0.6, bw.y);
}`;

// ------------------------------------------------------------------ 14 heavy rust
G[14] = /* glsl */`
float H(vec2 uv){
  vec3 v = voronoi(uv * 14.0 + 0.6 * vec2(fbm(uv * 8.0, ivec2(8), 3, 1401), fbm(uv * 8.0 + 2.0, ivec2(8), 3, 1402)), ivec2(14), 1403, 1.0);
  float plate = 0.45 + 0.28 * (v.y - 0.5) * smoothstep(0.0, 0.05, v.x);
  float h = plate + 0.20 * fbm(uv * 30.0, ivec2(30), 4, 1404) + 0.12 * (vnoise(uv * 240.0, ivec2(240), 1405) - 0.5);
  vec2 pw = worley(uv * 120.0, ivec2(120), 1406);
  h -= 0.25 * (1.0 - smoothstep(0.05, 0.3, pw.x)) * step(0.5, pw.y);
  return sat(h);
}
void S(vec2 uv, float h, out vec3 col, out float rough, out float ao){
  float a = fbm01(uv * 5.0, ivec2(5), 5, 1411);
  float b = fbm01(uv * 22.0 + 3.0, ivec2(22), 4, 1412);
  float c = vnoise(uv * 180.0, ivec2(180), 1413);
  vec3 dk = vec3(0.050, 0.026, 0.018), br = vec3(0.17, 0.065, 0.028), og = vec3(0.36, 0.15, 0.04), yl = vec3(0.44, 0.25, 0.08);
  col = mix(dk, br, smoothstep(0.25, 0.55, a));
  col = mix(col, og, smoothstep(0.45, 0.8, b) * 0.85);
  col = mix(col, yl, smoothstep(0.75, 0.95, c) * smoothstep(0.4, 0.7, b) * 0.6);
  // patches of surviving mill scale
  float scale = smoothstep(0.62, 0.68, fbm01(uv * 4.0 + 8.0, ivec2(4), 4, 1414));
  col = mix(col, vec3(0.040, 0.042, 0.050), scale * 0.85);
  col *= 0.75 + 0.5 * h;
  rough = mix(0.94, 0.50, scale * 0.8);
  ao = 0.7 + 0.3 * smoothstep(0.2, 0.6, h);
}`;

// ================================================================== test-facility set
// ------------------------------------------------------------------ 15 enamelled wall panel (paint = grey)
G[15] = /* glsl */`
float H(vec2 uv){
  float h = 0.5 + 0.10 * fbm(uv * 3.0, ivec2(3), 3, 1501) + 0.05 * gnoise(uv * 160.0, ivec2(160), 1502);
  h -= 0.10 * sat(scratchLayer(uv, ivec2(3, 1), 60.0, 0.006, 1503));
  return sat(h);
}
void S(vec2 uv, float h, out vec3 col, out float rough, out float ao){
  float v = 0.5 * (0.97 + 0.05 * fbm01(uv * 2.0, ivec2(2), 4, 1511));
  float sm = fbm01(uv * 5.0, ivec2(5), 5, 1512);
  float wipe = fbm01(vec2(uv.x * 3.0, uv.y * 24.0), ivec2(3, 24), 4, 1513);
  float sc = sat(scratchLayer(uv, ivec2(3, 1), 60.0, 0.006, 1503));
  float scuff = smoothstep(0.80, 0.86, fbm01(uv * 7.0 + 3.0, ivec2(7), 4, 1514)) * smoothstep(0.5, 0.7, wipe);
  v *= 1.0 - 0.10 * sc - 0.22 * scuff;
  col = vec3(v);
  rough = 0.20 + 0.16 * smoothstep(0.45, 0.8, sm) + 0.08 * (wipe - 0.5);
  rough = mix(rough, 0.55, max(sc, scuff));
  ao = 1.0;
}`;

// ------------------------------------------------------------------ 16 perforated acoustic panel
G[16] = /* glsl */`
float dpHole(vec2 uv){
  vec2 q = uv * 48.0; q.x += 0.5 * mod(floor(q.y), 2.0);
  return 1.0 - smoothstep(0.20, 0.27, length(fract(q) - 0.5));
}
float H(vec2 uv){ return sat(0.72 - 0.62 * dpHole(uv) + 0.05 * (vnoise(uv * 200.0, ivec2(200), 1601) - 0.5)); }
void S(vec2 uv, float h, out vec3 col, out float rough, out float ao){
  float hole = dpHole(uv);
  col = vec3(0.058, 0.060, 0.066) * (0.88 + 0.24 * fbm01(uv * 4.0, ivec2(4), 4, 1611));
  col *= 0.92 + 0.16 * vnoise(uv * 180.0, ivec2(180), 1612);
  col = mix(col, vec3(0.005), hole);
  rough = mix(0.58, 0.95, hole);
  ao = 1.0 - 0.7 * hole;
}`;

// ------------------------------------------------------------------ 17 ground and sealed concrete floor
G[17] = /* glsl */`
float lfCrack(vec2 uv){
  vec3 v = voronoi(uv * 3.0 + 0.22 * vec2(fbm(uv * 6.0, ivec2(6), 3, 1701), fbm(uv * 6.0 + 3.0, ivec2(6), 3, 1702)), ivec2(3), 1703, 1.0);
  return (1.0 - smoothstep(0.0, 0.004, v.x)) * smoothstep(0.66, 0.74, fbm01(uv * 2.0 + 0.7, ivec2(2), 3, 1706)) * 0.7;
}
float lfJoint(vec2 uv){
  vec2 j = abs(fract(uv * 2.0) - 0.5);
  return 1.0 - smoothstep(0.002, 0.0042, min(j.x, j.y));
}
float H(vec2 uv){
  float h = 0.62 + 0.07 * fbm(uv * 8.0, ivec2(8), 4, 1704) + 0.03 * (vnoise(uv * 300.0, ivec2(300), 1705) - 0.5);
  return sat(h - 0.5 * lfJoint(uv) - 0.3 * lfCrack(uv));
}
void S(vec2 uv, float h, out vec3 col, out float rough, out float ao){
  float m1 = fbm01(uv * 3.0, ivec2(3), 5, 1711), m2 = fbm01(uv * 11.0 + 2.0, ivec2(11), 4, 1712);
  vec3 base = mix(vec3(0.235, 0.235, 0.232), vec3(0.365, 0.36, 0.345), m1 * 0.6 + m2 * 0.4);
  vec2 w = worley(uv * 90.0, ivec2(90), 1713);
  float agg = 1.0 - smoothstep(0.10, 0.22, w.x);
  base = mix(base, mix(vec3(0.15, 0.14, 0.13), vec3(0.50, 0.48, 0.44), w.y), agg * 0.42);
  float sc = smoothstep(0.62, 0.9, fbm01(vec2(uv.x * 2.0, uv.y * 40.0), ivec2(2, 40), 4, 1714)) * smoothstep(0.4, 0.7, fbm01(uv * 3.0 + 5.0, ivec2(3), 3, 1715));
  base = mix(base, vec3(0.07), sc * 0.35);
  float line = max(lfJoint(uv), lfCrack(uv) * 0.8);
  col = mix(base, vec3(0.03), line);
  rough = 0.09 + 0.13 * m2 + 0.25 * sc;
  rough = mix(rough, 0.9, line);
  ao = 1.0 - 0.6 * line;
}`;

// ------------------------------------------------------------------ 18 rubber-granulate running track (paint = grey)
G[18] = /* glsl */`
float H(vec2 uv){
  vec2 w = worley(uv * 120.0, ivec2(120), 1801);
  return sat(0.30 + 0.95 * w.x + 0.10 * fbm(uv * 6.0, ivec2(6), 3, 1802));
}
void S(vec2 uv, float h, out vec3 col, out float rough, out float ao){
  vec2 w = worley(uv * 120.0, ivec2(120), 1801);
  float v = 0.5 * (0.80 + 0.32 * w.y) * (0.92 + 0.16 * fbm01(uv * 4.0, ivec2(4), 4, 1811));
  v = mix(v, 0.07, step(0.88, fract(w.y * 7.31)) * 0.8);
  float wear = smoothstep(0.55, 0.85, fbm01(vec2(uv.x * 2.0, uv.y * 9.0), ivec2(2, 9), 4, 1812));
  v *= 1.0 - 0.16 * wear;
  col = vec3(v);
  rough = 0.86 - 0.12 * wear;
  ao = 0.72 + 0.28 * smoothstep(0.0, 0.25, w.x);
}`;

// ------------------------------------------------------------------ 19 smoked glass
G[19] = /* glsl */`
float H(vec2 uv){ return 0.5 + 0.2 * fbm(uv * 2.0, ivec2(2), 2, 1901); }
void S(vec2 uv, float h, out vec3 col, out float rough, out float ao){
  float sm = smoothstep(0.52, 0.86, fbm01(uv * 6.0, ivec2(6), 5, 1911));
  float dust = vnoise(uv * 240.0, ivec2(240), 1912) * fbm01(uv * 3.0 + 1.0, ivec2(3), 3, 1913);
  col = vec3(0.010, 0.014, 0.018) + vec3(0.03, 0.03, 0.028) * dust * 0.5 + vec3(0.012) * sm;
  rough = 0.025 + 0.10 * sm;
  ao = 1.0;
}`;

// ------------------------------------------------------------------ 20 luminaire diffuser (paint = grey; glows in the world shader)
G[20] = /* glsl */`
float lgCell(vec2 uv){ vec2 g = abs(fract(uv * 60.0) - 0.5); return 1.0 - 2.0 * max(g.x, g.y); }
float H(vec2 uv){ return sat(0.25 + 0.6 * lgCell(uv)); }
void S(vec2 uv, float h, out vec3 col, out float rough, out float ao){
  col = vec3(0.5 * (0.955 + 0.06 * lgCell(uv)));
  rough = 0.32; ao = 1.0;
}`;

// ------------------------------------------------------------------ 21 clean enamel on metal (paint = grey)
G[21] = /* glsl */`
float enChip(vec2 uv){ return fbm01(uv * 14.0, ivec2(14), 4, 2101) + 0.2 * (vnoise(uv * 90.0, ivec2(90), 2102) - 0.5); }
float H(vec2 uv){
  float h = 0.6 + 0.06 * fbm(uv * 4.0, ivec2(4), 3, 2103) + 0.04 * gnoise(uv * 220.0, ivec2(220), 2104);
  h -= 0.12 * sat(scratchLayer(uv, ivec2(2, 1), 70.0, 0.008, 2105));
  h -= 0.2 * smoothstep(0.80, 0.815, enChip(uv));
  return sat(h);
}
void S(vec2 uv, float h, out vec3 col, out float rough, out float ao){
  float chip = smoothstep(0.80, 0.815, enChip(uv));
  float sc = sat(scratchLayer(uv, ivec2(2, 1), 70.0, 0.008, 2105));
  float v = 0.5 * (0.96 + 0.06 * fbm01(uv * 3.0, ivec2(3), 4, 2111)) * (1.0 + 0.10 * sc);
  col = mix(vec3(v), vec3(0.34, 0.39, 0.46), chip);
  rough = 0.28 + 0.14 * fbm01(uv * 6.0, ivec2(6), 4, 2112);
  rough = mix(rough, 0.42, max(chip, sc));
  ao = 1.0;
}`;

// ------------------------------------------------------------------ 22 brushed stainless steel
G[22] = /* glsl */`
float stBrush(vec2 uv){ return 0.6 * vnoise(vec2(uv.x * 4.0, uv.y * 400.0), ivec2(4, 400), 2201) + 0.4 * vnoise(vec2(uv.x * 9.0, uv.y * 170.0), ivec2(9, 170), 2202); }
float H(vec2 uv){ return sat(0.5 + 0.4 * (stBrush(uv) - 0.5) + 0.08 * fbm(uv * 5.0, ivec2(5), 3, 2203)); }
void S(vec2 uv, float h, out vec3 col, out float rough, out float ao){
  float br = stBrush(uv);
  float sm = smoothstep(0.5, 0.85, fbm01(uv * 5.0, ivec2(5), 5, 2211));
  col = vec3(0.56, 0.57, 0.585) * (0.9 + 0.2 * br);
  col = mix(col, vec3(0.40, 0.40, 0.40), sm * 0.25);
  rough = 0.22 + 0.10 * br + 0.16 * sm;
  ao = 1.0;
}`;

// ------------------------------------------------------------------ 23 fair-faced concrete (formwork panels, tie holes)
G[23] = /* glsl */`
float lcJoint(vec2 uv){
  float jx = abs(fract(uv.x + 0.5) - 0.5), jy = abs(fract(uv.y * 2.0 + 0.5) - 0.5) * 0.5;
  return 1.0 - smoothstep(0.0012, 0.0035, min(jx, jy));
}
float lcTie(vec2 uv){ return 1.0 - smoothstep(0.034, 0.044, length(fract(uv * 4.0 + vec2(0.0, 0.5)) - 0.5)); }
float lcBug(vec2 uv){ vec2 bw = worley(uv * 44.0, ivec2(44), 2301); return (1.0 - smoothstep(0.03, 0.11, bw.x)) * step(0.74, bw.y); }
float H(vec2 uv){
  float h = 0.62 + 0.10 * fbm(uv * 5.0, ivec2(5), 4, 2302) + 0.05 * (vnoise(uv * 200.0, ivec2(200), 2303) - 0.5);
  return sat(h - 0.16 * lcJoint(uv) - 0.5 * lcTie(uv) - 0.3 * lcBug(uv));
}
void S(vec2 uv, float h, out vec3 col, out float rough, out float ao){
  vec3 base = vec3(0.405, 0.40, 0.385) * (0.82 + 0.30 * fbm01(uv * 3.0, ivec2(3), 5, 2311));
  base *= 0.95 + 0.10 * fbm01(uv * 17.0, ivec2(17), 3, 2312);
  base *= 0.95 + 0.10 * h1(wrapi(ivec2(floor(uv * vec2(1.0, 2.0))), ivec2(1, 2)), 2313);
  float pit = max(lcTie(uv) * 0.85, lcBug(uv) * 0.7);
  col = mix(base, base * 0.42, max(lcJoint(uv) * 0.55, pit));
  rough = 0.60 + 0.16 * fbm01(uv * 7.0, ivec2(7), 4, 2314);
  ao = 1.0 - 0.6 * pit;
}`;

export const MATERIAL_GLSL = G;

// Shared detail texture: R mid-frequency blotches, G fine grain, B vertical streaks, A large soft patches.
export const DETAIL_GLSL = /* glsl */`
vec4 detailTex(vec2 uv){
  float r = fbm01(uv * 6.0, ivec2(6), 6, 9001);
  float g = 0.5 * vnoise(uv * 128.0, ivec2(128), 9002) + 0.5 * vnoise(uv * 256.0, ivec2(256), 9003);
  float b = 0.6 * fbm01(vec2(uv.x * 40.0, uv.y * 2.0), ivec2(40, 2), 4, 9004) + 0.4 * fbm01(vec2(uv.x * 96.0, uv.y * 3.0), ivec2(96, 3), 3, 9005);
  float a = fbm01(uv * 3.0 + 0.5, ivec2(3), 5, 9006);
  return vec4(r, g, b, a);
}`;
