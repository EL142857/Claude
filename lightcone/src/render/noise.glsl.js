// Tileable procedural noise toolbox (GLSL ES 3.0). Every function takes an integer
// period so that textures baked on the unit square wrap seamlessly.
export const NOISE_GLSL = /* glsl */`
float sat(float x){ return clamp(x, 0.0, 1.0); }
vec3 sat3(vec3 x){ return clamp(x, 0.0, 1.0); }
float remap(float x, float a, float b){ return clamp((x - a) / (b - a), 0.0, 1.0); }

uint hu(uint x){ x ^= x >> 16; x *= 0x7feb352dU; x ^= x >> 15; x *= 0x846ca68bU; x ^= x >> 16; return x; }
uint hu2(ivec2 p, int s){ return hu(uint(p.x) * 0x9E3779B1U ^ hu(uint(p.y) * 0x85EBCA77U ^ uint(s) * 0xC2B2AE3DU)); }
float h1(ivec2 p, int s){ return float(hu2(p, s) >> 8) * (1.0 / 16777216.0); }
vec2 h2(ivec2 p, int s){ uint a = hu2(p, s); uint b = hu(a ^ 0x68E31DA4U); return vec2(float(a >> 8), float(b >> 8)) * (1.0 / 16777216.0); }
vec3 h3(ivec2 p, int s){ uint a = hu2(p, s); uint b = hu(a ^ 0x68E31DA4U); uint c = hu(b ^ 0xB5297A4DU); return vec3(float(a >> 8), float(b >> 8), float(c >> 8)) * (1.0 / 16777216.0); }
ivec2 wrapi(ivec2 i, ivec2 per){ return ((i % per) + per) % per; }

// value noise, 0..1
float vnoise(vec2 p, ivec2 per, int s){
  ivec2 i = ivec2(floor(p)); vec2 f = fract(p);
  vec2 u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
  float a = h1(wrapi(i, per), s), b = h1(wrapi(i + ivec2(1, 0), per), s);
  float c = h1(wrapi(i + ivec2(0, 1), per), s), d = h1(wrapi(i + ivec2(1, 1), per), s);
  return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

// gradient noise, roughly -1..1
float gnoise(vec2 p, ivec2 per, int s){
  ivec2 i = ivec2(floor(p)); vec2 f = fract(p);
  vec2 u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
  vec2 ga = h2(wrapi(i, per), s) * 2.0 - 1.0;
  vec2 gb = h2(wrapi(i + ivec2(1, 0), per), s) * 2.0 - 1.0;
  vec2 gc = h2(wrapi(i + ivec2(0, 1), per), s) * 2.0 - 1.0;
  vec2 gd = h2(wrapi(i + ivec2(1, 1), per), s) * 2.0 - 1.0;
  float a = dot(ga, f), b = dot(gb, f - vec2(1, 0)), c = dot(gc, f - vec2(0, 1)), d = dot(gd, f - vec2(1, 1));
  return 1.6 * mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

// fractal sums. fbm: signed (~-1..1); fbm01: 0..1
float fbm(vec2 p, ivec2 per, int oct, int s){
  float a = 0.5, sum = 0.0, n = 0.0;
  for (int i = 0; i < oct; i++) { sum += a * gnoise(p, per, s + i * 7); n += a; p *= 2.0; per *= 2; a *= 0.5; }
  return sum / n;
}
float fbm01(vec2 p, ivec2 per, int oct, int s){ return sat(fbm(p, per, oct, s) * 0.5 + 0.5); }
float ridged(vec2 p, ivec2 per, int oct, int s){
  float a = 0.5, sum = 0.0, n = 0.0;
  for (int i = 0; i < oct; i++) { float v = 1.0 - abs(gnoise(p, per, s + i * 7)); sum += a * v * v; n += a; p *= 2.0; per *= 2; a *= 0.5; }
  return sum / n;
}

// Voronoi with true border distance (after I. Quilez). Returns (edgeDist, cellId, F1).
vec3 voronoi(vec2 x, ivec2 per, int seed, float jit){
  ivec2 n = ivec2(floor(x)); vec2 f = fract(x);
  vec2 mr = vec2(0.0); ivec2 mg = ivec2(0); float md = 8.0; float id = 0.0;
  for (int j = -1; j <= 1; j++) for (int i = -1; i <= 1; i++) {
    ivec2 g = ivec2(i, j);
    vec2 o = (h2(wrapi(n + g, per), seed) - 0.5) * jit + 0.5;
    vec2 r = vec2(g) + o - f;
    float d = dot(r, r);
    if (d < md) { md = d; mr = r; mg = g; id = h1(wrapi(n + g, per), seed + 17); }
  }
  float f1 = sqrt(md);
  md = 8.0;
  for (int j = -2; j <= 2; j++) for (int i = -2; i <= 2; i++) {
    ivec2 g = mg + ivec2(i, j);
    vec2 o = (h2(wrapi(n + g, per), seed) - 0.5) * jit + 0.5;
    vec2 r = vec2(g) + o - f;
    vec2 dr = r - mr;
    if (dot(dr, dr) > 0.00001) md = min(md, dot(0.5 * (mr + r), normalize(dr)));
  }
  return vec3(md, id, f1);
}

// cheap F1 only
vec2 worley(vec2 x, ivec2 per, int seed){
  ivec2 n = ivec2(floor(x)); vec2 f = fract(x);
  float md = 8.0; float id = 0.0;
  for (int j = -1; j <= 1; j++) for (int i = -1; i <= 1; i++) {
    ivec2 g = ivec2(i, j);
    vec2 o = h2(wrapi(n + g, per), seed);
    vec2 r = vec2(g) + o - f;
    float d = dot(r, r);
    if (d < md) { md = d; id = h1(wrapi(n + g, per), seed + 17); }
  }
  return vec2(sqrt(md), id);
}

// Thin scratch lines: strongly anisotropic noise in a lattice-preserving rotated frame
// (integer rotation keeps the unit torus periodic).
float scratchLayer(vec2 uv, ivec2 rot, float freq, float thin, int seed){
  vec2 q = vec2(float(rot.x) * uv.x - float(rot.y) * uv.y, float(rot.y) * uv.x + float(rot.x) * uv.y);
  int F = int(freq);
  int F2 = max(1, F / 8);
  float n = vnoise(vec2(q.x * float(F), q.y * 2.0), ivec2(F, 2), seed);
  float m = vnoise(vec2(q.x * float(F2), q.y * 7.0), ivec2(F2, 7), seed + 5);
  float line = 1.0 - smoothstep(0.0, thin, abs(n - 0.5));
  return line * smoothstep(0.55, 0.8, m);
}
`;
