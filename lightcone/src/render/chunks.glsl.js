// Shared GLSL: relativistic optics and physically based lighting.
export const NUM_FLASH = 6;
export const NUM_HITS = 20;

// ---------------------------------------------------------------- relativity
// The observer sits at uObsPos (world frame) moving with velocity uBeta * c.
// Light from a world point d away left it |d|/c ago. Boosting that null displacement
// into the observer's rest frame gives the direction the light is seen to come from
// (aberration). The apparent distance is kept equal to the world distance: only the
// direction matters for the image, and this keeps depth ordering exact along each ray.
export const REL_GLSL = /* glsl */`
uniform vec3 uObsPos;
uniform vec3 uBeta;
uniform float uGamma;
uniform float uAberr;

vec3 relApparent(vec3 wp){
  vec3 d = wp - uObsPos;
  float r = length(d);
  vec3 dp = d + (uGamma * uGamma / (uGamma + 1.0)) * dot(d, uBeta) * uBeta + uGamma * uBeta * r;
  dp = normalize(dp) * r;
  return uObsPos + mix(d, dp, uAberr);
}
// observer-frame direction -> world-frame direction (inverse aberration)
vec3 relWorldDir(vec3 dp){
  vec3 d = dp + (uGamma * uGamma / (uGamma + 1.0)) * dot(dp, uBeta) * uBeta - uGamma * uBeta * length(dp);
  return normalize(mix(dp, d, uAberr));
}
// Doppler factor (observed / emitted frequency) for light from a source at rest in the world
float relDoppler(vec3 wp){
  vec3 d = wp - uObsPos;
  return mix(1.0, uGamma * (1.0 + dot(uBeta, d) / max(length(d), 1e-5)), uAberr);
}
// ... and for a source moving with velocity betaSrc * c
float relDopplerMoving(vec3 wp, vec3 betaSrc){
  vec3 n = normalize(wp - uObsPos);
  float gs = inversesqrt(max(1e-6, 1.0 - dot(betaSrc, betaSrc)));
  return mix(1.0, uGamma * (1.0 + dot(uBeta, n)) / (gs * (1.0 + dot(betaSrc, n))), uAberr);
}
// Where was a point, now at wpNow and moving with velocity betaW * c, when it emitted the
// light arriving at the observer now? s is the look-back distance (c times look-back time).
vec3 relRetard(vec3 wpNow, vec3 betaW, out float s){
  vec3 q = wpNow - uObsPos;
  float a = 1.0 - dot(betaW, betaW);
  float b = dot(q, betaW);
  s = (-b + sqrt(max(0.0, b * b + a * dot(q, q)))) / a;
  s = mix(0.0, s, uAberr);
  return wpNow - betaW * s;
}
`;

// ---------------------------------------------------------------- lighting
export const LIGHT_GLSL = /* glsl */`
#define PI 3.14159265
uniform vec3 uSunDir;
uniform vec3 uSunE;
uniform mat4 uShadowMat;
uniform highp sampler2D uShadowMap;
uniform highp sampler2D uShadowDyn;
uniform vec2 uShadowTexel;      // (1/size static, 1/size dynamic)
uniform float uShadowSpan;      // world metres spanned by the shadow map
uniform float uShadowDepth;     // world metres spanned by its depth range
uniform samplerCube uEnvCube;
uniform float uEnvMaxLod;
uniform vec3 uEnvBoxMin, uEnvBoxMax, uEnvPos;
uniform float uEnvBox;
uniform float uEnvGain;
uniform vec4 uFlashPos[${NUM_FLASH}];   // xyz, w = c * age (distance its light has travelled)
uniform vec4 uFlashCol[${NUM_FLASH}];   // rgb intensity, w = c * duration
uniform vec3 uFogColor;
uniform vec3 uFogSun;
uniform float uFogDensity;

float ign(vec2 p){ return fract(52.9829189 * fract(dot(p, vec2(0.06711056, 0.00583715)))); }

const vec2 POISSON[16] = vec2[16](
  vec2(-0.9420, -0.3991), vec2(0.9456, -0.7689), vec2(-0.0942, -0.9294), vec2(0.3450, 0.2939),
  vec2(-0.9159, 0.4577), vec2(-0.8154, -0.8791), vec2(-0.3828, 0.2768), vec2(0.9748, 0.7565),
  vec2(0.4432, -0.9751), vec2(0.5374, -0.4737), vec2(-0.2650, -0.4189), vec2(0.7920, 0.1909),
  vec2(-0.2419, 0.9971), vec2(-0.8141, 0.9144), vec2(0.1998, 0.7864), vec2(0.1438, -0.1410));

float sunShadow(vec3 wp, vec3 ng){
  float ndl = clamp(dot(ng, uSunDir), 0.0, 1.0);
  vec3 p = wp + ng * (0.035 + 0.10 * (1.0 - ndl));
  vec4 sc = uShadowMat * vec4(p, 1.0);
  vec3 s = sc.xyz * 0.5 + 0.5;
  if (s.x < 0.002 || s.x > 0.998 || s.y < 0.002 || s.y > 0.998 || s.z > 1.0) return 1.0;
  float bias = 0.0006;
  float ang = ign(gl_FragCoord.xy) * 6.2831853;
  mat2 rot = mat2(cos(ang), sin(ang), -sin(ang), cos(ang));
#if SHADOW_Q >= 2
  // PCSS: estimate blocker distance, widen the penumbra with it
  float search = 0.35 / uShadowSpan;
  float bsum = 0.0, bn = 0.0;
  for (int i = 0; i < 8; i++) {
    float d = texture(uShadowMap, s.xy + rot * POISSON[i * 2] * search).r;
    if (d < s.z - bias) { bsum += d; bn += 1.0; }
  }
  if (bn < 0.5) {
    float dd = texture(uShadowDyn, s.xy).r;
    return dd < s.z - bias * 2.0 ? 0.25 : 1.0;
  }
  float gap = (s.z - bsum / bn) * uShadowDepth;           // metres between occluder and receiver
  float rad = clamp(gap * 0.012, 0.03, 0.5) / uShadowSpan + uShadowTexel.x * 0.8;
  float lit = 0.0;
  for (int i = 0; i < 16; i++) lit += step(s.z - bias, texture(uShadowMap, s.xy + rot * POISSON[i] * rad).r);
  lit /= 16.0;
#elif SHADOW_Q == 1
  float rad = uShadowTexel.x * 1.6;
  float lit = 0.0;
  for (int i = 0; i < 8; i++) lit += step(s.z - bias, texture(uShadowMap, s.xy + rot * POISSON[i * 2] * rad).r);
  lit /= 8.0;
#else
  float lit = step(s.z - bias, texture(uShadowMap, s.xy).r);
#endif
  // moving objects: small separate map
  float ld = 0.0;
  for (int i = 0; i < 4; i++) ld += step(s.z - bias * 2.0, texture(uShadowDyn, s.xy + rot * POISSON[i * 4] * uShadowTexel.y * 1.5).r);
  return lit * (ld * 0.25);
}

float D_GGX(float nh, float a){ float a2 = a * a; float d = nh * nh * (a2 - 1.0) + 1.0; return a2 / (PI * d * d + 1e-7); }
float V_SmithGGX(float nv, float nl, float a){
  float a2 = a * a;
  float gv = nl * sqrt(nv * nv * (1.0 - a2) + a2), gl = nv * sqrt(nl * nl * (1.0 - a2) + a2);
  return 0.5 / max(gv + gl, 1e-5);
}
vec3 F_Schlick(vec3 f0, float vh){ float f = pow(1.0 - vh, 5.0); return f0 + (1.0 - f0) * f; }
// Karis' analytic fit of the split-sum environment BRDF
vec3 envBRDF(vec3 f0, float rough, float nv){
  vec4 c0 = vec4(-1.0, -0.0275, -0.572, 0.022), c1 = vec4(1.0, 0.0425, 1.04, -0.04);
  vec4 r = rough * c0 + c1;
  float a004 = min(r.x * r.x, exp2(-9.28 * nv)) * r.x + r.y;
  vec2 ab = vec2(-1.04, 1.04) * a004 + r.zw;
  return f0 * ab.x + ab.y;
}
vec3 envLookup(vec3 P, vec3 R, float rough){
  vec3 dir = R;
  if (uEnvBox > 0.5) {
    // parallax-correct the probe against the yard's bounding box
    vec3 t1 = (uEnvBoxMax - P) / R, t2 = (uEnvBoxMin - P) / R;
    vec3 tm = max(t1, t2);
    float t = min(min(tm.x, tm.y), tm.z);
    dir = mix(R, P + R * t - uEnvPos, 0.75);
  }
  return textureLod(uEnvCube, dir, rough * (1.7 - 0.7 * rough) * uEnvMaxLod).rgb;
}

struct Surface { vec3 P; vec3 N; vec3 Ng; vec3 V; vec3 albedo; float rough; float metal; float ao; vec3 ambE; float specOcc; };

// Flash lights respect light-travel time twice: flash -> surface, then surface -> eye.
vec3 flashLight(Surface s, vec3 diff, vec3 f0, float rObs){
  vec3 sum = vec3(0.0);
  for (int i = 0; i < ${NUM_FLASH}; i++) {
    vec3 L = uFlashPos[i].xyz - s.P;
    float rho = length(L);
    float x = uFlashPos[i].w - rObs - rho;         // how far the pulse front has passed this point (as seen)
    if (x < 0.0 || uFlashCol[i].w <= 0.0) continue;
    float pulse = exp(-x / uFlashCol[i].w);
    if (pulse < 0.002) continue;
    L /= max(rho, 1e-4);
    float nl = max(dot(s.N, L), 0.0) * step(0.0, dot(s.Ng, L) + 0.2);
    float att = 1.0 / (rho * rho + 0.3);
    vec3 H = normalize(L + s.V);
    float a = s.rough * s.rough;
    vec3 spec = F_Schlick(f0, max(dot(s.V, H), 0.0)) * D_GGX(max(dot(s.N, H), 0.0), max(a, 0.05)) * 0.25;
    sum += uFlashCol[i].rgb * pulse * att * nl * (diff / PI + spec);
  }
  return sum;
}

// Direct sun + baked ambient + flashes. Environment specular is returned separately
// (weight and colour) so callers can swap in a planar reflection where they have one.
vec3 shade(Surface s, out vec3 envW, out vec3 envCol){
  float nv = clamp(dot(s.N, s.V), 0.02, 1.0);
  vec3 f0 = mix(vec3(0.04), s.albedo, s.metal);
  vec3 diff = s.albedo * (1.0 - s.metal);
  float a = max(s.rough * s.rough, 0.002);
  float nl = clamp(dot(s.N, uSunDir), 0.0, 1.0);
  vec3 col = vec3(0.0);
  float ngl = dot(s.Ng, uSunDir);
  if (nl > 0.0 && ngl > -0.05) {
    float sh = sunShadow(s.P, s.Ng) * smoothstep(-0.05, 0.08, ngl);
    if (sh > 0.0) {
      vec3 H = normalize(uSunDir + s.V);
      float nh = clamp(dot(s.N, H), 0.0, 1.0), vh = clamp(dot(s.V, H), 0.0, 1.0);
      vec3 F = F_Schlick(f0, vh);
      // widen the lobe slightly: the sun is a disc, and it tames aliasing on glossy puddles
      float as = clamp(a + 0.004, 0.0, 1.0);
      vec3 spec = F * (D_GGX(nh, as) * V_SmithGGX(nv, nl, as));
      col += uSunE * sh * nl * (diff / PI * (1.0 - F) + min(spec, vec3(40.0)));
    }
  }
  col += diff * s.ambE * (s.ao / PI);
  vec3 R = reflect(-s.V, s.N);
  float horizon = clamp(1.0 + 1.5 * dot(R, s.Ng), 0.0, 1.0);
  envCol = envLookup(s.P, R, s.rough);
  envW = envBRDF(f0, s.rough, nv) * (s.specOcc * horizon * horizon * mix(s.ao, 1.0, 0.5) * uEnvGain);
  col += flashLight(s, diff, f0, length(s.P - uObsPos));
  return col;
}

vec3 applyFog(vec3 col, vec3 P){
  vec3 d = P - uObsPos; float r = length(d);
  float h0 = max(uObsPos.y, 0.0), dy = d.y;
  // exponential height fog, integrated analytically along the ray
  float k = 1.0 / 180.0;
  float e = abs(dy) > 0.01 ? (exp(-h0 * k) - exp(-(h0 + dy) * k)) / (dy * k) : exp(-h0 * k);
  float f = 1.0 - exp(-r * uFogDensity * max(e, 0.0));
  float sunAmt = pow(max(dot(d / max(r, 1e-4), uSunDir), 0.0), 6.0);
  return mix(col, mix(uFogColor, uFogSun, sunAmt), f);
}
`;
