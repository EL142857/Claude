// Post-processing: relativistic Doppler shift + searchlight effect (per pixel, from the
// Doppler factor stored in the HDR buffer's alpha), bloom, eye adaptation, filmic tone map.
import * as THREE from 'three';
import { fsMaterial, fsRender } from './fsquad.js';
import { makeDopplerLUT, DOPPLER_LOG_RANGE } from './spectrum.js';

const GRADE = /* glsl */`
in vec2 vUv; out vec4 o;
uniform sampler2D tScene; uniform sampler2D tLUT; uniform mat3 uAinv; uniform float uDoppler, uBeam;
void main(){
  vec4 s = texture(tScene, vUv);
  vec3 rgb = max(s.rgb, 0.0);
  float D = clamp(s.a, 0.034, 30.0);
  float D4 = D * D * D * D;
  vec3 c = uAinv * rgb;                       // band weights: blue, green, red
  float uvR = pow(clamp(c.x / max(c.y, 1e-4), 0.35, 2.4), 0.8);
  float irR = pow(clamp(c.z / max(c.y, 1e-4), 0.35, 2.4), 0.8);
  float x = (log2(D) + ${DOPPLER_LOG_RANGE}.0) / ${2 * DOPPLER_LOG_RANGE}.0;
  vec3 sh = texture(tLUT, vec2(x, 0.1)).rgb * c.x + texture(tLUT, vec2(x, 0.3)).rgb * c.y + texture(tLUT, vec2(x, 0.5)).rgb * c.z
          + texture(tLUT, vec2(x, 0.7)).rgb * max(c.x, 0.0) * uvR + texture(tLUT, vec2(x, 0.9)).rgb * max(c.z, 0.0) * irR;
  sh = max(sh, 0.0);
  // the shifted colour can leave the sRGB gamut: keep some of its luminance as white rather than clipping to black
  vec3 col = mix(rgb * D4, sh, uDoppler);
  // searchlight effect: uBeam = 1 keeps the physical brightness change, lower values compress it
  // (0 leaves only the colour shift)
  float l0 = dot(rgb, vec3(0.2126, 0.7152, 0.0722)), l1 = dot(col, vec3(0.2126, 0.7152, 0.0722));
  col *= pow(clamp(l1 / max(l0, 1e-5), 1e-4, 1e4), uBeam - 1.0);
  o = vec4(min(col, vec3(4000.0)), 1.0);
  if (any(isnan(o)) || any(isinf(o))) o = vec4(0.0, 0.0, 0.0, 1.0);
}`;

const DOWN = /* glsl */`
in vec2 vUv; out vec4 o; uniform sampler2D tSrc; uniform vec2 uPx; uniform float uFirst;
float lum(vec3 c){ return dot(c, vec3(0.2126, 0.7152, 0.0722)); }
void main(){
  vec3 a = texture(tSrc, vUv + uPx * vec2(-2, 2)).rgb, b = texture(tSrc, vUv + uPx * vec2(0, 2)).rgb, c = texture(tSrc, vUv + uPx * vec2(2, 2)).rgb;
  vec3 d = texture(tSrc, vUv + uPx * vec2(-2, 0)).rgb, e = texture(tSrc, vUv).rgb, f = texture(tSrc, vUv + uPx * vec2(2, 0)).rgb;
  vec3 g = texture(tSrc, vUv + uPx * vec2(-2, -2)).rgb, h = texture(tSrc, vUv + uPx * vec2(0, -2)).rgb, i = texture(tSrc, vUv + uPx * vec2(2, -2)).rgb;
  vec3 j = texture(tSrc, vUv + uPx * vec2(-1, 1)).rgb, k = texture(tSrc, vUv + uPx * vec2(1, 1)).rgb, l = texture(tSrc, vUv + uPx * vec2(-1, -1)).rgb, m = texture(tSrc, vUv + uPx * vec2(1, -1)).rgb;
  vec3 r;
  if (uFirst > 0.5) {
    // Karis average on the first step kills fireflies from tiny very bright highlights
    vec3 g0 = (j + k + l + m) * 0.25, g1 = (a + b + d + e) * 0.25, g2 = (b + c + e + f) * 0.25, g3 = (d + e + g + h) * 0.25, g4 = (e + f + h + i) * 0.25;
    float w0 = 1.0 / (1.0 + lum(g0)), w1 = 1.0 / (1.0 + lum(g1)), w2 = 1.0 / (1.0 + lum(g2)), w3 = 1.0 / (1.0 + lum(g3)), w4 = 1.0 / (1.0 + lum(g4));
    r = (g0 * w0 * 0.5 + (g1 * w1 + g2 * w2 + g3 * w3 + g4 * w4) * 0.125) / (w0 * 0.5 + (w1 + w2 + w3 + w4) * 0.125);
  } else {
    r = e * 0.125 + (a + c + g + i) * 0.03125 + (b + d + f + h) * 0.0625 + (j + k + l + m) * 0.125;
  }
  o = vec4(r, 1.0);
}`;

const UP = /* glsl */`
in vec2 vUv; out vec4 o; uniform sampler2D tSrc; uniform vec2 uPx;
void main(){
  vec3 r = texture(tSrc, vUv).rgb * 4.0;
  r += (texture(tSrc, vUv + uPx * vec2(1, 0)).rgb + texture(tSrc, vUv + uPx * vec2(-1, 0)).rgb + texture(tSrc, vUv + uPx * vec2(0, 1)).rgb + texture(tSrc, vUv + uPx * vec2(0, -1)).rgb) * 2.0;
  r += texture(tSrc, vUv + uPx * vec2(1, 1)).rgb + texture(tSrc, vUv + uPx * vec2(-1, 1)).rgb + texture(tSrc, vUv + uPx * vec2(1, -1)).rgb + texture(tSrc, vUv + uPx * vec2(-1, -1)).rgb;
  o = vec4(r / 16.0, 1.0);
}`;

const ADAPT = /* glsl */`
in vec2 vUv; out vec4 o; uniform sampler2D tSrc; uniform sampler2D tPrev; uniform float uRate; uniform float uKey; uniform vec2 uRange;
void main(){
  // log-average luminance, centre weighted, ignoring what is black next to the rest of the frame
  // (near c the whole world is squeezed into a bright disc ahead and the surround goes dark)
  float am = 0.0, wa = 0.0;
  for (int j = 0; j < 8; j++) for (int i = 0; i < 8; i++) {
    vec2 uv = (vec2(float(i), float(j)) + 0.5) / 8.0;
    float w = 1.0 - 0.6 * length(uv - 0.5);
    am += min(dot(texture(tSrc, uv).rgb, vec3(0.2126, 0.7152, 0.0722)), 2000.0) * w; wa += w;
  }
  am /= wa;
  float sum = 0.0, wsum = 1e-4;
  for (int j = 0; j < 8; j++) for (int i = 0; i < 8; i++) {
    vec2 uv = (vec2(float(i), float(j)) + 0.5) / 8.0;
    float l = min(dot(texture(tSrc, uv).rgb, vec3(0.2126, 0.7152, 0.0722)), 2000.0);
    float w = (1.0 - 0.6 * length(uv - 0.5)) * smoothstep(0.015 * am, 0.15 * am, l);
    sum += log(max(l, 1e-4)) * w; wsum += w;
  }
  float target = clamp(uKey / max(exp(sum / wsum), 1e-4), uRange.x, uRange.y);
  float prev = texture(tPrev, vec2(0.5)).r;
  float e = prev <= 0.0 ? target : exp(mix(log(prev), log(target), uRate));
  o = vec4(e, e, e, 1.0);
}`;

const COMPOSITE = /* glsl */`
in vec2 vUv; out vec4 o;
uniform sampler2D tScene; uniform sampler2D tBloom; uniform sampler2D tExp; uniform float uBloom; uniform float uTime; uniform float uExpBias; uniform vec2 uRes;
uniform float uHurt;
vec3 rrtOdt(vec3 v){ vec3 a = v * (v + 0.0245786) - 0.000090537; vec3 b = v * (0.983729 * v + 0.4329510) + 0.238081; return a / b; }
vec3 aces(vec3 c){
  const mat3 inM = mat3(0.59719, 0.07600, 0.02840, 0.35458, 0.90834, 0.13383, 0.04823, 0.01566, 0.83777);
  const mat3 outM = mat3(1.60475, -0.10208, -0.00327, -0.53108, 1.10813, -0.07276, -0.07367, -0.00605, 1.07602);
  return clamp(outM * rrtOdt(inM * c), 0.0, 1.0);
}
float hash(vec2 p){ vec3 p3 = fract(vec3(p.xyx) * 0.1031); p3 += dot(p3, p3.yzx + 33.33); return fract((p3.x + p3.y) * p3.z); }
void main(){
  vec2 d = vUv - 0.5;
  float r2 = dot(d, d);
  // slight lateral chromatic aberration towards the corners
  vec2 off = d * r2 * 0.006;
  vec3 c = vec3(texture(tScene, vUv + off).r, texture(tScene, vUv).g, texture(tScene, vUv - off).b);
  vec3 bloom = texture(tBloom, vUv).rgb;
  c = mix(c, bloom, uBloom);
  float ex = texture(tExp, vec2(0.5)).r * uExpBias;
  c *= ex;
  c *= mix(1.0, 0.62, smoothstep(0.12, 0.62, r2));          // vignette
  c = aces(c * 0.85);
  // gentle grade: a touch more contrast and warmth
  c = pow(c, vec3(1.03, 1.0, 0.985));
  c = mix(c, vec3(dot(c, vec3(0.2126, 0.7152, 0.0722))), -0.06);
  c = mix(c, vec3(0.55, 0.0, 0.0), uHurt * smoothstep(0.05, 0.5, r2));
  vec3 srgb = mix(c * 12.92, 1.055 * pow(max(c, 0.0), vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
  float n = hash(gl_FragCoord.xy + fract(uTime) * 91.7);
  srgb += (n - 0.5) * (0.035 * (1.0 - dot(srgb, vec3(0.333)) * 0.6));   // film grain, stronger in shadows
  o = vec4(srgb, 1.0);
}`;

export class Post {
  constructor(renderer, w, h, msaa) {
    this.renderer = renderer;
    const lut = makeDopplerLUT();
    this.params = { doppler: 1, beam: 0.4, bloom: 0.045, key: 0.19, expBias: 1.0, minExp: 0.004, maxExp: 0.9, hurt: 0 };
    this.matGrade = fsMaterial(GRADE, { tScene: { value: null }, tLUT: { value: lut.tex }, uAinv: { value: lut.ainv }, uDoppler: { value: 1 }, uBeam: { value: 1 } });
    this.matDown = fsMaterial(DOWN, { tSrc: { value: null }, uPx: { value: new THREE.Vector2() }, uFirst: { value: 0 } });
    this.matUp = fsMaterial(UP, { tSrc: { value: null }, uPx: { value: new THREE.Vector2() } });
    this.matUp.blending = THREE.CustomBlending; this.matUp.blendSrc = THREE.OneFactor; this.matUp.blendDst = THREE.OneFactor; this.matUp.transparent = true;
    this.matAdapt = fsMaterial(ADAPT, { tSrc: { value: null }, tPrev: { value: null }, uRate: { value: 1 }, uKey: { value: 0.19 }, uRange: { value: new THREE.Vector2(0.004, 0.9) } });
    this.matComp = fsMaterial(COMPOSITE, { tScene: { value: null }, tBloom: { value: null }, tExp: { value: null }, uBloom: { value: 0.045 }, uTime: { value: 0 }, uExpBias: { value: 1 }, uRes: { value: new THREE.Vector2() }, uHurt: { value: 0 } });
    const one = () => new THREE.WebGLRenderTarget(1, 1, { type: THREE.HalfFloatType, depthBuffer: false, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter });
    this.expA = one(); this.expB = one();
    this.msaa = msaa;
    this.first = true;
    this.resize(w, h);
  }

  resize(w, h) {
    this.w = w; this.h = h;
    for (const rt of [this.sceneRT, this.gradeRT, ...(this.mips || [])]) if (rt) rt.dispose();
    const hdr = { type: THREE.HalfFloatType, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter };
    this.sceneRT = new THREE.WebGLRenderTarget(w, h, { ...hdr, samples: this.msaa, depthBuffer: true });
    this.gradeRT = new THREE.WebGLRenderTarget(w, h, { ...hdr, depthBuffer: false });
    this.mips = [];
    let mw = w, mh = h;
    for (let i = 0; i < 7; i++) {
      mw = Math.max(2, mw >> 1); mh = Math.max(2, mh >> 1);
      this.mips.push(new THREE.WebGLRenderTarget(mw, mh, { ...hdr, depthBuffer: false }));
      if (mw <= 8 || mh <= 8) break;
    }
  }

  // Runs the chain from sceneRT to the canvas. dt in seconds (for eye adaptation).
  render(dt, time) {
    const r = this.renderer, P = this.params;
    this.matGrade.uniforms.tScene.value = this.sceneRT.texture;
    this.matGrade.uniforms.uDoppler.value = P.doppler; this.matGrade.uniforms.uBeam.value = P.beam;
    fsRender(r, this.matGrade, this.gradeRT);
    // bloom pyramid
    let src = this.gradeRT;
    for (let i = 0; i < this.mips.length; i++) {
      const u = this.matDown.uniforms;
      u.tSrc.value = src.texture; u.uPx.value.set(1 / src.width, 1 / src.height); u.uFirst.value = i === 0 ? 1 : 0;
      fsRender(r, this.matDown, this.mips[i]); src = this.mips[i];
    }
    // exposure from the smallest level, before the pyramid is recombined
    const ua = this.matAdapt.uniforms;
    ua.tSrc.value = this.mips[this.mips.length - 1].texture; ua.tPrev.value = this.expA.texture;
    ua.uRate.value = this.first ? 1 : 1 - Math.exp(-dt * 2.2); ua.uKey.value = P.key; ua.uRange.value.set(P.minExp, P.maxExp);
    fsRender(r, this.matAdapt, this.expB);
    [this.expA, this.expB] = [this.expB, this.expA];
    this.first = false;
    const ac = r.autoClear; r.autoClear = false;
    for (let i = this.mips.length - 1; i > 0; i--) {
      const u = this.matUp.uniforms; u.tSrc.value = this.mips[i].texture; u.uPx.value.set(1 / this.mips[i].width, 1 / this.mips[i].height);
      fsRender(r, this.matUp, this.mips[i - 1]);
    }
    r.autoClear = ac;
    const uc = this.matComp.uniforms;
    uc.tScene.value = this.gradeRT.texture; uc.tBloom.value = this.mips[0].texture; uc.tExp.value = this.expA.texture;
    uc.uBloom.value = P.bloom / this.mips.length * 1.0; uc.uTime.value = time; uc.uExpBias.value = P.expBias; uc.uHurt.value = P.hurt;
    fsRender(r, this.matComp, null);
  }
}
