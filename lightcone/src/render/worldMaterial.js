// The static-world surface shader: layered procedural PBR materials with parallax
// occlusion mapping, soft sun shadows, baked global illumination, wet ground with planar
// reflections, weathering that follows the geometry, bullet scars and light-speed-delayed
// flash lighting. Geometry is drawn through the relativistic aberration warp.
import * as THREE from 'three';
import { MATERIALS, MAT } from './materials.glsl.js';
import { REL_GLSL, LIGHT_GLSL, NUM_HITS } from './chunks.glsl.js';

const NM = MATERIALS.length;

const VERT = /* glsl */`
precision highp float;
in vec3 position; in vec3 normal; in vec2 uv; in float aMat; in vec3 aTint; in vec2 aSpan; in vec4 aGI;
uniform mat4 viewMatrix, projectionMatrix;
uniform float uMirror;
${REL_GLSL}
#ifdef PROP
uniform mat4 uModel;
uniform vec3 uPropBeta;      // velocity / c of the whole object (zero for slow things)
uniform vec3 uPropCenter;    // its centre at the present world time
#endif
out vec3 vWorld; out vec3 vLocal; out vec3 vNormal; out vec2 vUv; flat out float vMat; out vec3 vTint; out vec2 vSpan; out vec4 vGI;
void main(){
  vec3 p = position, n = normal;
  vLocal = position;
#ifdef PROP
  p = (uModel * vec4(position, 1.0)).xyz; n = mat3(uModel) * normal;
  float b2 = dot(uPropBeta, uPropBeta);
  if (b2 > 1e-7) {
    // a moving body is Lorentz-contracted along its motion, and each point is seen where it
    // was when the light now reaching the eye left it
    vec3 bh = uPropBeta * inversesqrt(b2);
    vec3 off = p - uPropCenter;
    off -= (1.0 - sqrt(1.0 - b2)) * dot(off, bh) * bh;
    float s; p = relRetard(uPropCenter + off, uPropBeta, s);
  }
#endif
  vWorld = p; vNormal = n; vUv = uv; vMat = aMat; vTint = aTint; vSpan = aSpan; vGI = aGI;
#ifdef VIEWMODEL
  gl_Position = projectionMatrix * viewMatrix * vec4(p, 1.0);
#else
  p.y *= uMirror;
  gl_Position = projectionMatrix * viewMatrix * vec4(relApparent(p), 1.0);
#endif
}`;

const FRAG = /* glsl */`
precision highp float; precision highp int; precision highp sampler2DArray;
${REL_GLSL}
${LIGHT_GLSL}
uniform sampler2DArray tA, tB;
uniform sampler2D tDetail;
uniform float uMatMetal[${NM}];
uniform float uMatPom[${NM}];
uniform float uMatLayer[${NM}];
uniform float uGrime;     // how weathered the place is
uniform float uVar;       // large-scale tonal variation
uniform float uEmit;      // radiance of luminaire surfaces per unit paint colour
uniform float uGloss;     // polished floor: planar reflections without standing water
uniform vec4 uHits[${NUM_HITS}];
uniform sampler2D uRefl;
uniform vec2 uInvRes;
uniform float uWet;
uniform float uReflMaxLod;
uniform float uDebug;
#ifdef PROP
uniform vec3 uAmbCube[6];
uniform float uPropVis;
uniform vec3 uPropBeta;
uniform vec3 uPropEmis;
#endif
in vec3 vWorld; in vec3 vLocal; in vec3 vNormal; in vec2 vUv; flat in float vMat; in vec3 vTint; in vec2 vSpan; in vec4 vGI;
layout(location = 0) out vec4 outColor;

mat3 cotangentFrame(vec3 N, vec3 p, vec2 uv){
  vec3 dp1 = dFdx(p), dp2 = dFdy(p); vec2 duv1 = dFdx(uv), duv2 = dFdy(uv);
  vec3 dp2perp = cross(dp2, N), dp1perp = cross(N, dp1);
  vec3 T = dp2perp * duv1.x + dp1perp * duv2.x, B = dp2perp * duv1.y + dp1perp * duv2.y;
  float invmax = inversesqrt(max(max(dot(T, T), dot(B, B)), 1e-20));
  return mat3(T * invmax, B * invmax, N);
}

#if POM
vec2 pomUV(vec2 uv, vec2 dx, vec2 dy, vec3 vts, float layer, float depthUV){
  float nz = max(vts.z, 0.14);
  vec2 maxOff = -vts.xy / nz * depthUV;
  float n = mix(20.0, 7.0, nz);
  float stepH = 1.0 / n, curH = 1.0;
  vec2 dUV = maxOff * stepH, cur = uv;
  float h = textureGrad(tA, vec3(cur, layer), dx, dy).a, prevH = h;
  for (int i = 0; i < 20; i++) {
    if (h >= curH) break;
    prevH = h; curH -= stepH; cur += dUV;
    h = textureGrad(tA, vec3(cur, layer), dx, dy).a;
  }
  float after = h - curH, before = prevH - (curH + stepH);
  return cur - dUV * clamp(after / (after - before + 1e-5), 0.0, 1.0);
}
#endif

// painted road markings, defined in world metres
vec4 markings(vec2 p){
  vec3 white = vec3(0.50, 0.50, 0.47), yellow = vec3(0.52, 0.36, 0.03);
  float m = 0.0; vec3 c = white;
  float ax = step(abs(p.x), 76.5);
  // avenue: dashed centre line, solid edge lines
  float dash = step(fract(p.x / 7.5), 0.4);
  m = max(m, (1.0 - smoothstep(0.065, 0.08, abs(p.y))) * dash * ax);
  m = max(m, (1.0 - smoothstep(0.055, 0.07, abs(abs(p.y) - 5.6))) * ax);
  // stop bars at both ends
  m = max(m, (1.0 - smoothstep(0.20, 0.215, abs(abs(p.x) - 72.0))) * step(abs(p.y), 5.6));
  // sled track warning lines
  float wl = (1.0 - smoothstep(0.05, 0.065, abs(p.y - 7.25))) + (1.0 - smoothstep(0.05, 0.065, abs(p.y - 9.55)));
  if (wl * ax > m) { m = wl * ax; c = yellow; }
  // hatched keep-clear zone in front of the dock
  if (p.x > -70.0 && p.x < -10.0 && p.y > -40.8 && p.y < -38.2) {
    float border = max(step(-38.36, p.y), step(p.y, -40.64));
    float hatch = step(fract((p.x + p.y) / 1.2), 0.22);
    float k = max(border, hatch);
    if (k > m) { m = k; c = yellow; }
  }
  // parking bays in the south-east corner
  if (p.x > 44.0 && p.x < 77.0 && p.y > 36.4 && p.y < 42.0) {
    float bay = 1.0 - smoothstep(0.045, 0.06, abs(fract(p.x / 2.75) - 0.5) * 2.75 - 1.3);
    bay = max(bay, step(p.y, 36.52));
    if (bay > m) { m = bay; c = white; }
  }
  return vec4(c, m);
}

void main(){
  int mi = int(vMat + 0.5);
  float layer = uMatLayer[mi];
  vec3 Ng = normalize(vNormal);
  vec3 eye = uObsPos;
#ifdef REFLECT
  if (vWorld.y < 0.035) discard;
  eye.y = -eye.y;
#endif
  vec3 toEye = eye - vWorld;
  float dist = length(toEye);
  if (!(dist < 1.0e7)) discard;   // guards against degenerate interpolation at w = 0
  vec3 V = toEye / max(dist, 1e-4);
  mat3 TBN = cotangentFrame(Ng, vWorld, vUv);
  vec2 uv = vUv, dx = dFdx(vUv), dy = dFdy(vUv);
#if POM
  float pd = uMatPom[mi];
  if (pd > 0.0 && dist < 16.0) {
    vec3 vts = vec3(dot(V, TBN[0]), dot(V, TBN[1]), dot(V, Ng));
    if (vts.z > 0.0) uv = pomUV(uv, dx, dy, vts, layer, pd * smoothstep(16.0, 9.0, dist));
  }
#endif
  vec4 A = textureGrad(tA, vec3(uv, layer), dx, dy);
  vec4 B = textureGrad(tB, vec3(uv, layer), dx, dy);
  vec3 albedo = A.rgb; float h = A.a;
  vec2 nxy = B.xy * 2.0 - 1.0;
  float rough = B.z, ao = B.a, metal = uMatMetal[mi];

  // per-object paint colour: only the pure-grey (paint) part of the texture takes the tint
  float mx = max(albedo.r, max(albedo.g, albedo.b)), mn = min(albedo.r, min(albedo.g, albedo.b));
  float paint = 1.0 - smoothstep(0.025, 0.09, (mx - mn) / max(mx, 1e-3));
  albedo = mix(albedo, albedo * vTint * 2.0, paint);

  float up = max(Ng.y, 0.0), vert = 1.0 - abs(Ng.y);
#ifdef PROP
  vec3 wp = vLocal; vec3 Nl = normalize(cross(dFdx(vLocal), dFdy(vLocal)));
  vec2 wuv = abs(Nl.y) > 0.5 ? wp.xz : vec2(wp.x + wp.z, wp.y);
#else
  vec3 wp = vWorld;
  vec2 wuv = abs(Ng.y) > 0.5 ? vWorld.xz : vec2(vWorld.x + vWorld.z, vWorld.y);
#endif
  vec4 d1 = texture(tDetail, wuv * 0.047);
  vec4 d2 = texture(tDetail, wuv * 0.0117 + 0.37);
  // break up tiling with large soft variation
  albedo *= mix(1.0, mix(0.74, 1.20, d1.r) * mix(0.86, 1.10, d2.a), uVar);
  rough = clamp(rough * mix(0.90, 1.10, d1.g), 0.03, 1.0);
  // fine grain when close
  float nearK = smoothstep(6.0, 1.0, dist);
  if (nearK > 0.0) {
    vec2 duv = wuv * 5.3; float e = 1.0 / 512.0;
    float g0 = texture(tDetail, duv).g, gx = texture(tDetail, duv + vec2(e, 0.0)).g, gy = texture(tDetail, duv + vec2(0.0, e)).g;
    float micro = (mi == ${MAT.window} || mi == ${MAT.glass} || mi == ${MAT.light}) ? 0.0 : (0.25 + 0.75 * rough);
    albedo *= 1.0 + (g0 - 0.5) * 0.22 * nearK * micro;
    nxy += vec2(g0 - gx, g0 - gy) * 1.6 * nearK * micro;
  }

  // weathering that follows the geometry
  float glassK = (mi == ${MAT.window} || mi == ${MAT.glass}) ? 0.25 : mi == ${MAT.light} ? 0.0 : 1.0;
#ifdef PROP
  glassK = 0.0;
#endif
  float splash = vert * (1.0 - smoothstep(0.0, 0.45 + 0.6 * d1.a, vWorld.y + (d1.r - 0.5) * 0.35)) * step(vSpan.x, 0.3);
#ifdef PROP
  splash = 0.0;
#endif
  float dTop = vSpan.y - wp.y;
  float stn = texture(tDetail, vec2((wp.x + wp.z) * 0.29, wp.y * 0.031)).b;
  float streak = vert * smoothstep(0.42, 0.78, stn) * exp(-dTop * 0.45) * step(1.4, vSpan.y - vSpan.x);
#ifdef PROP
  float occl = 0.0;
#else
  float occl = 1.0 - smoothstep(0.10, 0.70, vGI.a);
#endif
  float dust = up * smoothstep(0.35, 0.8, d1.a) * step(0.25, vWorld.y) * 0.5;
#ifdef PROP
  dust *= 0.4;
#endif
  float dirt = clamp(splash * 0.75 + streak * 0.6 + occl * d1.r * 0.7 + dust, 0.0, 1.0) * glassK * uGrime;
  albedo = mix(albedo, mix(vec3(0.070, 0.058, 0.044), vec3(0.16, 0.14, 0.115), dust), dirt * 0.62);
  rough = mix(rough, 0.93, dirt * 0.6);

  // ground: paint and standing water
  float puddle = 0.0, wet = 0.0;
  bool isGround = up > 0.9 && ((vWorld.y < 0.3 && (mi == ${MAT.asphalt} || mi == ${MAT.slab})) || (vWorld.y < 0.05 && mi == ${MAT.labfloor}));
#ifdef PROP
  isGround = false;
#endif
  if (isGround && uWet > 0.0) {
    if (mi == ${MAT.asphalt}) {
      vec4 mk = markings(vWorld.xz);
      float wear = smoothstep(0.30, 0.62, d1.r * 0.6 + texture(tDetail, vWorld.xz * 0.61).g * 0.55 + (h - 0.5) * 0.35);
      float pm = mk.a * (0.25 + 0.75 * wear);
      albedo = mix(albedo, mk.rgb * mix(0.7, 1.05, d1.g), pm * 0.92);
      rough = mix(rough, 0.62, pm);
    }
    float lvl = d2.a * 0.70 + texture(tDetail, vWorld.xz * 0.083 + 0.21).r * 0.38;
    float depth = (lvl - (1.0 - uWet)) * 7.0 - h * 0.55 - (1.0 - smoothstep(0.2, 0.7, vGI.a)) * 1.2;
    puddle = smoothstep(0.0, 0.10, depth);
    wet = smoothstep(-0.9, 0.0, depth);
    albedo *= mix(1.0, 0.52, wet);
    rough = mix(rough, 0.30, wet * 0.75);
    albedo = mix(albedo, albedo * 0.35 + vec3(0.010, 0.009, 0.007), puddle);
    rough = mix(rough, 0.012, puddle);
    nxy *= 1.0 - puddle;
    ao = mix(ao, 1.0, puddle);
  }

  // bullet scars; only visible once light from the impact has had time to reach the eye
  bool metallic = mi == ${MAT.container} || mi == ${MAT.paintmetal} || mi == ${MAT.galv} || mi == ${MAT.shutter} || mi == ${MAT.rust};
  for (int i = 0; i < ${NUM_HITS}; i++) {
    vec4 hp = uHits[i];
    vec3 dd = vWorld - hp.xyz;
    float r2 = dot(dd, dd);
    if (r2 < 0.02 && hp.w > dist) {
      float r = sqrt(r2);
      float an = texture(tDetail, (dd.xy + dd.zx) * 4.0 + hp.xy * 0.37).g;
      float crater = 1.0 - smoothstep(0.010, 0.017, r);
      float chip = (1.0 - smoothstep(0.022, 0.05 + 0.07 * an, r)) * (1.0 - crater);
      float soot = (1.0 - smoothstep(0.03, 0.13, r)) * 0.35;
      albedo = mix(albedo, albedo * 0.4, soot);
      albedo = mix(albedo, metallic ? vec3(0.56, 0.57, 0.60) : albedo * 1.6 + 0.06, chip);
      albedo = mix(albedo, vec3(0.008), crater);
      rough = mix(rough, metallic ? 0.28 : 0.95, chip); rough = mix(rough, 1.0, crater);
      metal = mix(metal, metallic ? 1.0 : 0.0, chip);
      ao *= 1.0 - 0.8 * crater;
      nxy += normalize(dd.xy + dd.zx + 1e-5) * chip * (metallic ? -0.5 : 0.35);
      puddle *= 1.0 - chip;
    }
  }

  vec3 nt = normalize(vec3(nxy, 1.0));
  vec3 N = normalize(TBN * nt);

  Surface s;
  s.P = vWorld; s.N = N; s.Ng = Ng; s.V = V; s.albedo = albedo; s.rough = rough; s.metal = metal;
  s.ao = ao;
#ifdef PROP
  vec3 n2 = N * N;
  s.ambE = n2.x * (N.x > 0.0 ? uAmbCube[0] : uAmbCube[1]) + n2.y * (N.y > 0.0 ? uAmbCube[2] : uAmbCube[3]) + n2.z * (N.z > 0.0 ? uAmbCube[4] : uAmbCube[5]);
  s.specOcc = uPropVis;
#else
  s.ambE = vGI.rgb * (0.80 + 0.20 * clamp(dot(N, Ng), 0.0, 1.0));
  s.specOcc = 0.15 + 0.85 * sqrt(clamp(vGI.a * 1.15, 0.0, 1.0));
#endif
  vec3 envW, envCol;
  vec3 col = shade(s, envW, envCol);
#ifdef USE_REFL
  float reflK = 0.0;
  if (isGround) reflK = uGloss > 0.0 ? uGloss * (1.0 - smoothstep(0.30, 0.65, rough)) : smoothstep(0.0, 0.5, wet) * (1.0 - smoothstep(0.25, 0.6, rough)) * step(0.02, wet);
  if (reflK > 0.0) {
    // screen-space lookup into the mirrored render; blur with roughness
    vec2 suv = gl_FragCoord.xy * uInvRes + N.xz * 0.012;
    vec3 refl = textureLod(uRefl, suv, clamp(rough * 9.0, 0.0, uReflMaxLod)).rgb;
    envCol = mix(envCol, refl, reflK);
    if (uGloss <= 0.0) envW = mix(envW, envBRDF(vec3(0.02), rough, clamp(dot(N, V), 0.02, 1.0)), puddle);
  }
#endif
  col += envCol * envW;
#ifdef PROP
  if (mi == ${MAT.window} || mi == ${MAT.light}) col += uPropEmis;
#else
  if (mi == ${MAT.light}) col = albedo * uEmit + envCol * envW * 0.3;
#endif
#ifndef VIEWMODEL
  col = applyFog(col, vWorld);
#endif
  if (uDebug > 0.5) {
    if (uDebug < 1.5) col = albedo * 3.0;
    else if (uDebug < 2.5) col = vGI.rgb * 0.3;
    else if (uDebug < 3.5) col = vec3(sunShadow(vWorld, Ng)) * 2.0;
    else if (uDebug < 4.5) col = (N * 0.5 + 0.5) * 2.0;
    else if (uDebug < 5.5) col = vec3(vGI.a) * 2.0;
    else col = envCol;
  }
#if defined(REFLECT) || defined(VIEWMODEL)
  outColor = vec4(col, 1.0);
#elif defined(PROP)
  outColor = vec4(col, relDopplerMoving(vWorld, uPropBeta));
#else
  outColor = vec4(col, relDoppler(vWorld));
#endif
}`;

export function makeWorldMaterial(shared, tex, { pom = true, shadowQ = 2, reflect = false, useRefl = false, prop = false, viewmodel = false } = {}) {
  const defines = { POM: pom ? 1 : 0, SHADOW_Q: shadowQ };
  if (reflect) defines.REFLECT = 1;
  if (useRefl) defines.USE_REFL = 1;
  if (prop) defines.PROP = 1;
  if (viewmodel) defines.VIEWMODEL = 1;
  const own = prop ? {
    uModel: { value: new THREE.Matrix4() }, uPropBeta: { value: new THREE.Vector3() }, uPropCenter: { value: new THREE.Vector3() },
    uAmbCube: { value: Array.from({ length: 6 }, () => new THREE.Vector3(1.5, 1.5, 1.6)) }, uPropVis: { value: 0.8 }, uPropEmis: { value: new THREE.Vector3() },
  } : {};
  return new THREE.RawShaderMaterial({
    glslVersion: THREE.GLSL3, vertexShader: VERT, fragmentShader: FRAG, defines,
    uniforms: {
      ...shared, ...own,
      tA: { value: tex.texA }, tB: { value: tex.texB }, tDetail: { value: tex.detail },
      uMatLayer: { value: tex.layerOf || MATERIALS.map((m, i) => i) },
      uMatMetal: { value: MATERIALS.map((m) => m.metal) },
      uMatPom: { value: MATERIALS.map((m) => (m.heightM >= 0.008 ? m.heightM / m.tile[0] : 0)) },
      uMirror: { value: reflect ? -1 : 1 },
    },
    side: reflect ? THREE.BackSide : THREE.FrontSide,
  });
}

export function makeWorldGeometry(data, gi) {
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(data.position, 3));
  g.setAttribute('normal', new THREE.BufferAttribute(data.normal, 3));
  g.setAttribute('uv', new THREE.BufferAttribute(data.uv, 2));
  g.setAttribute('aMat', new THREE.BufferAttribute(data.mat, 1));
  g.setAttribute('aTint', new THREE.BufferAttribute(data.tint, 3));
  g.setAttribute('aSpan', new THREE.BufferAttribute(data.span, 2));
  if (gi) g.setAttribute('aGI', new THREE.BufferAttribute(gi, 4));
  g.setIndex(new THREE.BufferAttribute(data.index, 1));
  return g;
}

// Depth-only material for a prop's shadow (drawn at its light-delayed position).
export function makePropDepthMaterial(shared, own, shadowVP) {
  return new THREE.RawShaderMaterial({
    glslVersion: THREE.GLSL3, side: THREE.DoubleSide, colorWrite: false,
    uniforms: { uObsPos: shared.uObsPos, uBeta: shared.uBeta, uGamma: shared.uGamma, uAberr: shared.uAberr, uModel: own.uModel, uPropBeta: own.uPropBeta, uPropCenter: own.uPropCenter, uShadowVP: { value: shadowVP } },
    vertexShader: `precision highp float;
      in vec3 position; uniform mat4 uShadowVP; uniform mat4 uModel; uniform vec3 uPropBeta; uniform vec3 uPropCenter;
      ${REL_GLSL}
      void main(){
        vec3 p = (uModel * vec4(position, 1.0)).xyz;
        float b2 = dot(uPropBeta, uPropBeta);
        if (b2 > 1e-7) {
          vec3 bh = uPropBeta * inversesqrt(b2);
          vec3 off = p - uPropCenter; off -= (1.0 - sqrt(1.0 - b2)) * dot(off, bh) * bh;
          float s; p = relRetard(uPropCenter + off, uPropBeta, s);
        }
        gl_Position = uShadowVP * vec4(p, 1.0);
      }`,
    fragmentShader: `precision highp float; out vec4 o; void main(){ o = vec4(1.0); }`,
  });
}
