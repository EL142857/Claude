// Physically based sky: single-scattering Rayleigh/Mie atmosphere with ozone, a lit cloud
// deck, cirrus and hazy mountain ridges. Baked once into a cube map; at run time the dome
// is drawn per pixel through the inverse aberration, so it stays exact at any speed.
import * as THREE from 'three';
import { fsMaterial, fsRender } from './fsquad.js';
import { REL_GLSL } from './chunks.glsl.js';

export const SUN_I0 = 22.0;

const SKY_FN = /* glsl */`
#define PI 3.14159265
uniform vec3 uSun;
uniform float uTurb;
uniform float uCover;
const float RE = 6360e3, RA = 6440e3;
const vec3 BR = vec3(5.802e-6, 13.558e-6, 33.1e-6);
const float HR = 8300.0, HM = 1200.0;
const vec3 BO = vec3(0.650e-6, 1.881e-6, 0.085e-6);
float ozoneD(float h){ return max(0.0, 1.0 - abs(h - 25000.0) / 15000.0); }
vec2 rsi(vec3 ro, vec3 rd, float R){
  float b = dot(ro, rd), c = dot(ro, ro) - R * R, d = b * b - c;
  if (d < 0.0) return vec2(1e9, -1e9);
  d = sqrt(d); return vec2(-b - d, -b + d);
}
vec3 transmit(vec3 od){ float bm = 3.996e-6 * uTurb; return exp(-(BR * od.x + bm * 1.11 * od.y + BO * od.z)); }
vec3 opticalDepth(vec3 p, vec3 dir, float len){
  const int N = 8; float ds = len / float(N); vec3 od = vec3(0.0);
  for (int i = 0; i < N; i++) {
    vec3 q = p + dir * ((float(i) + 0.5) * ds); float h = max(length(q) - RE, 0.0);
    od += vec3(exp(-h / HR), exp(-h / HM), ozoneD(h)) * ds;
  }
  return od;
}
vec3 sunTransmittance(){
  vec3 ro = vec3(0.0, RE + 30.0, 0.0);
  return transmit(opticalDepth(ro, uSun, rsi(ro, uSun, RA).y));
}
// in-scattered radiance for unit solar irradiance
vec3 atmosphere(vec3 rd){
  vec3 ro = vec3(0.0, RE + 30.0, 0.0);
  float tmax = rsi(ro, rd, RA).y;
  vec2 tg = rsi(ro, rd, RE); if (tg.x > 0.0) tmax = min(tmax, tg.x);
  const int N = 26;
  vec3 sumR = vec3(0.0), sumM = vec3(0.0), od = vec3(0.0);
  float mu = dot(rd, uSun);
  float pr = 3.0 / (16.0 * PI) * (1.0 + mu * mu);
  float g = 0.80;
  float pm = 3.0 / (8.0 * PI) * ((1.0 - g * g) * (1.0 + mu * mu)) / ((2.0 + g * g) * pow(1.0 + g * g - 2.0 * g * mu, 1.5));
  float tPrev = 0.0;
  for (int i = 0; i < N; i++) {
    float t1 = tmax * pow(float(i + 1) / float(N), 2.0);
    float ds = t1 - tPrev, tm = 0.5 * (t1 + tPrev); tPrev = t1;
    vec3 p = ro + rd * tm; float h = max(length(p) - RE, 0.0);
    vec3 dens = vec3(exp(-h / HR), exp(-h / HM), ozoneD(h)) * ds;
    od += dens * 0.5;
    vec2 tgl = rsi(p, uSun, RE);
    float lit = (tgl.x > 0.0 && tgl.y > 0.0) ? 0.0 : 1.0;
    vec3 T = transmit(od + opticalDepth(p, uSun, rsi(p, uSun, RA).y)) * lit;
    sumR += T * dens.x; sumM += T * dens.y;
    od += dens * 0.5;
  }
  float bm = 3.996e-6 * uTurb;
  // crude multiple-scattering lift: brightens and slightly whitens the sky
  vec3 ms = sumR * BR * 0.045 + sumM * bm * 0.02;
  return sumR * BR * pr * 1.12 + sumM * bm * pm + ms;
}

float chash(vec2 p){ p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float cvn(vec2 p){
  vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(chash(i), chash(i + vec2(1, 0)), f.x), mix(chash(i + vec2(0, 1)), chash(i + vec2(1, 1)), f.x), f.y);
}
float cfbm(vec2 p){
  float a = 0.5, s = 0.0; mat2 m = mat2(1.6, 1.2, -1.2, 1.6);
  for (int i = 0; i < 6; i++) { s += a * cvn(p); p = m * p + 7.3; a *= 0.5; }
  return s;
}
float cloudDensity(vec2 q){
  float base = cfbm(q * 0.11 + vec2(3.1, 1.7));
  float det = cfbm(q * 0.42 + vec2(9.2, 4.4));
  float d = base * 0.68 + det * 0.42;
  return smoothstep(uCover, uCover + 0.30, d);
}

vec3 skyRadiance(vec3 rd, float I0){
  rd = normalize(rd);
  vec3 up = vec3(rd.x, max(rd.y, 0.0015), rd.z); up = normalize(up);
  vec3 sky = atmosphere(up) * I0;
  vec3 sunCol = sunTransmittance() * I0;
  vec3 horizon = atmosphere(normalize(vec3(rd.x, 0.02, rd.z))) * I0;
  vec3 zenith = atmosphere(vec3(0.0, 1.0, 0.0)) * I0;
  vec3 ro = vec3(0.0, RE + 30.0, 0.0);
  vec3 col = sky;
  if (rd.y > 0.0) {
    // cirrus
    float tc = rsi(ro, up, RE + 9000.0).y; vec2 qc = (ro + up * tc).xz / 1000.0;
    float ci = cfbm(qc * vec2(0.05, 0.16) + 11.0) * cfbm(qc * 0.021 + 5.0);
    ci = smoothstep(0.22, 0.55, ci) * 0.55 * exp(-tc / 90000.0);
    float mu = max(dot(up, uSun), 0.0);
    col = mix(col, sunCol * (0.12 + 0.5 * pow(mu, 6.0)) + zenith * 1.2, ci);
    // cumulus deck
    float t = rsi(ro, up, RE + 2300.0).y; vec2 q = (ro + up * t).xz / 1000.0;
    float d = cloudDensity(q);
    if (d > 0.001) {
      vec2 sd = normalize(uSun.xz + 1e-4);
      float sh = 0.0;
      for (int k = 1; k <= 5; k++) sh += cloudDensity(q + sd * (float(k) * 0.45));
      float lightT = exp(-sh * 0.75);
      float silver = pow(mu, 10.0) * (1.0 - d) * 2.2;
      vec3 lit = sunCol / PI * (0.20 + 1.9 * lightT + silver);
      vec3 amb = (zenith * 2.6 + horizon * 0.8) * (0.55 + 0.45 * (1.0 - d));
      vec3 cc = lit * 0.82 + amb * 0.55;
      // darker, bluer bases where the deck is thick
      cc = mix(cc, amb * 0.42 + sunCol / PI * 0.10, smoothstep(0.55, 1.0, d) * (1.0 - lightT) * 0.85);
      float alpha = smoothstep(0.0, 0.55, d);
      float fade = exp(-t / 38000.0);
      col = mix(col, mix(horizon, cc, fade), alpha * mix(0.25, 1.0, fade));
    }
  }
  // distant ridges, washed out by haze
  float el = asin(clamp(rd.y, -1.0, 1.0));
  vec2 cs = normalize(rd.xz + 1e-5);
  vec3 rock = (sunCol * 0.05 * (0.5 + 0.5 * max(dot(vec3(cs.x, 0.0, cs.y), -uSun), 0.0)) + zenith * 0.25) * vec3(0.9, 1.0, 1.1);
  for (int k = 0; k < 3; k++) {
    float fk = float(k);
    float hgt = (0.026 - 0.008 * fk) + (0.034 - 0.009 * fk) * (cfbm(cs * (2.2 + 1.9 * fk) + 17.0 * fk) - 0.35);
    hgt += 0.004 * cfbm(cs * 40.0 + fk * 3.0);
    float haze = 0.80 - 0.20 * fk;
    float m = smoothstep(hgt + 0.0012, hgt - 0.0012, el);
    col = mix(col, mix(rock, horizon, haze), m);
  }
  // below the horizon: hazy ground
  if (rd.y < 0.0) col = mix(col, horizon * vec3(0.55, 0.52, 0.48), smoothstep(0.0, -0.02, rd.y)) * mix(1.0, 0.5, smoothstep(0.0, -0.5, rd.y));
  return col;
}
`;

const FACE_DIR = /* glsl */`
vec3 faceDir(int f, vec2 st){
  float u = st.x * 2.0 - 1.0, v = st.y * 2.0 - 1.0;
  if (f == 0) return vec3(1.0, -v, -u);
  if (f == 1) return vec3(-1.0, -v, u);
  if (f == 2) return vec3(u, 1.0, v);
  if (f == 3) return vec3(u, -1.0, -v);
  if (f == 4) return vec3(u, -v, 1.0);
  return vec3(-u, -v, -1.0);
}`;

export function bakeSky(renderer, { size = 1024, sunDir, turbidity = 2.6, cover = 0.47 }) {
  const cube = new THREE.WebGLCubeRenderTarget(size, { type: THREE.HalfFloatType, generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter, magFilter: THREE.LinearFilter, depthBuffer: false });
  const uniforms = { uSun: { value: sunDir.clone() }, uTurb: { value: turbidity }, uCover: { value: cover }, uFace: { value: 0 }, uI0: { value: SUN_I0 } };
  const mat = fsMaterial(SKY_FN + FACE_DIR + /* glsl */`
    in vec2 vUv; out vec4 o; uniform int uFace; uniform float uI0;
    void main(){ o = vec4(min(skyRadiance(faceDir(uFace, vUv), uI0), vec3(500.0)), 1.0); }`, uniforms);
  for (let f = 0; f < 6; f++) { uniforms.uFace.value = f; fsRender(renderer, mat, cube, f); }
  mat.dispose();
  const maxLod = Math.log2(size);

  // blurred equirect read-back for the GI bake; one extra pixel row holds the sun colour
  const W = 64, H = 32;
  const rt = new THREE.WebGLRenderTarget(W, H + 1, { depthBuffer: false, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter });
  const m2 = fsMaterial(SKY_FN + /* glsl */`
    in vec2 vUv; out vec4 o; uniform samplerCube uCube; uniform float uLod; uniform float uI0; uniform float uRows;
    // shared-exponent encoding, so the read-back works on 8-bit targets (float read-back is not universal)
    vec4 rgbe(vec3 c){ float m = max(max(c.r, c.g), max(c.b, 1e-6)); float e = ceil(log2(m)); return vec4(c / exp2(e), (e + 128.0) / 255.0); }
    void main(){
      float row = floor(vUv.y * (uRows + 1.0));
      if (row >= uRows) { o = rgbe(sunTransmittance() * uI0); return; }
      float v = (row + 0.5) / uRows;              // 0 = zenith
      float th = v * PI, ph = vUv.x * 2.0 * PI;
      vec3 d = vec3(sin(th) * cos(ph), cos(th), sin(th) * sin(ph));
      o = rgbe(textureLod(uCube, d, uLod).rgb);
    }`, { ...uniforms, uCube: { value: cube.texture }, uLod: { value: Math.max(0, maxLod - 4) }, uRows: { value: H } });
  fsRender(renderer, m2, rt);
  const raw = new Uint8Array(W * (H + 1) * 4);
  renderer.readRenderTargetPixels(rt, 0, 0, W, H + 1, raw);
  const buf = new Float32Array(W * (H + 1) * 4);
  for (let i = 0; i < raw.length; i += 4) { const k = Math.pow(2, raw[i + 3] - 128) / 255; buf[i] = raw[i] * k; buf[i + 1] = raw[i + 1] * k; buf[i + 2] = raw[i + 2] * k; }
  m2.dispose(); rt.dispose();
  const skyData = new Float32Array(W * H * 3);
  for (let j = 0; j < H; j++) for (let i = 0; i < W; i++) {
    const s = (j * W + i) * 4, d = (j * W + i) * 3;
    skyData[d] = buf[s]; skyData[d + 1] = buf[s + 1]; skyData[d + 2] = buf[s + 2];
  }
  const so = H * W * 4;
  const sunE = [buf[so], buf[so + 1], buf[so + 2]];
  // mean irradiance on an unoccluded horizontal surface, and fog colours from the horizon
  const amb = [0, 0, 0], fog = [0, 0, 0], fogSun = [0, 0, 0]; let fw = 0, best = -2;
  for (let j = 0; j < H / 2; j++) {
    const th = ((j + 0.5) / H) * Math.PI, w = Math.cos(th) * Math.sin(th) * (Math.PI / H) * ((2 * Math.PI) / W);
    for (let i = 0; i < W; i++) {
      const d = (j * W + i) * 3;
      for (let k = 0; k < 3; k++) amb[k] += skyData[d + k] * w;
      if (j >= H / 2 - 3) {
        for (let k = 0; k < 3; k++) fog[k] += skyData[d + k]; fw++;
        const ph = ((i + 0.5) / W) * 2 * Math.PI;
        const dot = Math.cos(ph) * sunDir.x + Math.sin(ph) * sunDir.z;
        if (dot > best && j === H / 2 - 2) { best = dot; for (let k = 0; k < 3; k++) fogSun[k] = skyData[d + k]; }
      }
    }
  }
  for (let k = 0; k < 3; k++) fog[k] /= fw;
  return { cube: cube.texture, maxLod, skyData, skyW: W, skyH: H, sunE, ambientE: amb, fogColor: fog, fogSun };
}

// Run-time sky dome: a full-screen triangle at the far plane.
export function makeSkyDome(shared, skyTex) {
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(new Float32Array([-1, -1, 0, 3, -1, 0, -1, 3, 0]), 3));
  const mat = new THREE.RawShaderMaterial({
    glslVersion: THREE.GLSL3,
    uniforms: {
      ...shared,
      uSky: { value: skyTex }, uInvProj: { value: new THREE.Matrix4() }, uCamRot: { value: new THREE.Matrix3() },
      uMirror: { value: 1 }, uSunL: { value: new THREE.Vector3() },
    },
    vertexShader: /* glsl */`
      in vec3 position; out vec2 vNdc;
      void main(){ vNdc = position.xy; gl_Position = vec4(position.xy, 1.0, 1.0); }`,
    fragmentShader: /* glsl */`
      precision highp float;
      ${REL_GLSL}
      uniform samplerCube uSky; uniform mat4 uInvProj; uniform mat3 uCamRot; uniform float uMirror;
      uniform vec3 uSunDir; uniform vec3 uSunL;
      in vec2 vNdc; out vec4 outColor;
      void main(){
        vec4 v = uInvProj * vec4(vNdc, 1.0, 1.0);
        vec3 dp = normalize(uCamRot * (v.xyz / v.w));
        vec3 n = relWorldDir(dp);
        float D = mix(1.0, uGamma * (1.0 + dot(uBeta, n)), uAberr);
        n.y *= uMirror;
        vec3 col = texture(uSky, n).rgb;
        // solar disc with limb darkening
        float mu = dot(n, uSunDir);
        float ang = acos(clamp(mu, -1.0, 1.0));
        float disc = smoothstep(0.0052, 0.0044, ang);
        float limb = 1.0 - 0.6 * (1.0 - sqrt(max(0.0, 1.0 - (ang * ang) / (0.0052 * 0.0052))));
        col += uSunL * disc * limb;
        col += uSunL * 2.0e-5 / (ang * ang * 900.0 + 0.004);   // aureole
        outColor = vec4(col, D);
      }`,
    depthWrite: false, depthFunc: THREE.LessEqualDepth,
  });
  const mesh = new THREE.Mesh(geo, mat);
  mesh.frustumCulled = false; mesh.renderOrder = 10;
  mesh.onBeforeRender = (renderer, scene, camera) => {
    mat.uniforms.uInvProj.value.copy(camera.projectionMatrixInverse);
    mat.uniforms.uCamRot.value.setFromMatrix4(camera.matrixWorld);
  };
  return mesh;
}
