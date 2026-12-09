// Seven-segment LED clocks. A clock is seen showing the time at which the light now
// arriving left it, so the reading depends on where you stand and how you move.
import * as THREE from 'three';
import { REL_GLSL } from '../render/chunks.glsl.js';

const VERT = /* glsl */`
precision highp float;
in vec3 position; in vec2 uv;
uniform mat4 viewMatrix, projectionMatrix, uModel;
uniform vec3 uPropBeta, uPropCenter;
${REL_GLSL}
out vec2 vUv; out vec3 vWorld;
void main(){
  vec3 p = (uModel * vec4(position, 1.0)).xyz;
  float b2 = dot(uPropBeta, uPropBeta);
  if (b2 > 1e-7) {
    vec3 bh = uPropBeta * inversesqrt(b2);
    vec3 off = p - uPropCenter; off -= (1.0 - sqrt(1.0 - b2)) * dot(off, bh) * bh;
    float s; p = relRetard(uPropCenter + off, uPropBeta, s);
  }
  vUv = uv; vWorld = p;
  gl_Position = projectionMatrix * viewMatrix * vec4(relApparent(p), 1.0);
}`;

const FRAG = /* glsl */`
precision highp float; precision highp int;
${REL_GLSL}
uniform vec3 uPropBeta;
uniform float uValue;      // seconds
uniform float uAspect;     // board width / height
uniform vec3 uColor;
in vec2 vUv; in vec3 vWorld;
layout(location = 0) out vec4 outColor;
const int MASK[10] = int[10](0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F);
float sd(vec2 p, vec2 a, vec2 b){ vec2 pa = p - a, ba = b - a; return length(pa - ba * clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0)); }
// p in a 1 x 2 cell. Returns (lit, any-segment) coverage.
vec2 digit(vec2 p, int d){
  int m = MASK[d];
  vec2 A = vec2(0.24, 1.76), B = vec2(0.76, 1.76), C = vec2(0.76, 1.0), D = vec2(0.76, 0.24), E = vec2(0.24, 0.24), F = vec2(0.24, 1.0);
  float e = 0.075;
  float ds[7];
  ds[0] = sd(p, A + vec2(e, 0), B - vec2(e, 0)); ds[1] = sd(p, B - vec2(0, e), C + vec2(0, e)); ds[2] = sd(p, C - vec2(0, e), D + vec2(0, e));
  ds[3] = sd(p, E + vec2(e, 0), D - vec2(e, 0)); ds[4] = sd(p, F - vec2(0, e), E + vec2(0, e)); ds[5] = sd(p, A - vec2(0, e), F + vec2(0, e));
  ds[6] = sd(p, F + vec2(e, 0), C - vec2(e, 0));
  float lit = 0.0, any = 0.0;
  for (int i = 0; i < 7; i++) {
    float k = 1.0 - smoothstep(0.058, 0.078, ds[i]);
    any = max(any, k); if (((m >> i) & 1) == 1) lit = max(lit, k);
  }
  return vec2(lit, any);
}
void main(){
  // 5 digits + decimal point, fitted to the board
  float cellH = min(0.74, 0.92 * uAspect / 5.4 * 2.0);
  float cellW = cellH * 0.5 / uAspect;
  vec2 q = vec2((vUv.x - 0.5) / cellW + 2.7, (vUv.y - 0.5) / cellH * 2.0 + 1.0);
  float v = mod(max(uValue, 0.0), 1000.0);
  int digs[5];
  int iv = int(floor(v * 100.0 + 0.5)) % 100000;
  digs[4] = iv % 10; digs[3] = (iv / 10) % 10; digs[2] = (iv / 100) % 10; digs[1] = (iv / 1000) % 10; digs[0] = (iv / 10000) % 10;
  vec2 lit = vec2(0.0);
  if (q.y > 0.0 && q.y < 2.0) {
    float x = q.x;
    if (x > 3.0) x -= 0.4;                 // gap for the decimal point
    int i = int(floor(x));
    if (x >= 0.0 && i < 5 && !(q.x > 3.0 && q.x < 3.4)) lit = digit(vec2(fract(x), q.y), digs[i]);
    float dp = 1.0 - smoothstep(0.07, 0.09, length(q - vec2(3.2, 0.26)));
    lit = max(lit, vec2(dp));
  }
  // LED dot matrix structure
  vec2 cell = fract(vec2(q.x * 14.0, q.y * 14.0)) - 0.5;
  float led = 1.0 - smoothstep(0.30, 0.46, length(cell));
  vec3 col = vec3(0.004, 0.004, 0.005) + uColor * (lit.x * (0.35 + 0.65 * led) + lit.y * 0.006);
  outColor = vec4(col, relDopplerMoving(vWorld, uPropBeta));
}`;

export class Clock {
  // def: { x, y, z, nx, nz, w, h } in world space, or local to `model` when moving
  constructor(engine, def, color = [26, 3.2, 0.9]) {
    const S = engine.shared;
    const g = new THREE.PlaneGeometry(def.w, def.h, Math.max(2, Math.round(def.w * 3)), Math.max(1, Math.round(def.h * 3)));
    this.material = new THREE.RawShaderMaterial({
      glslVersion: THREE.GLSL3, vertexShader: VERT, fragmentShader: FRAG,
      uniforms: {
        uObsPos: S.uObsPos, uBeta: S.uBeta, uGamma: S.uGamma, uAberr: S.uAberr,
        uModel: { value: new THREE.Matrix4() }, uPropBeta: { value: new THREE.Vector3() }, uPropCenter: { value: new THREE.Vector3() },
        uValue: { value: 0 }, uAspect: { value: def.w / def.h }, uColor: { value: new THREE.Vector3(...color) },
      },
    });
    this.local = new THREE.Matrix4().makeRotationY(Math.atan2(def.nx, def.nz)).setPosition(def.x, def.y, def.z);
    this.material.uniforms.uModel.value.copy(this.local);
    this.center = new THREE.Vector3(def.x, def.y, def.z);
    this.mesh = new THREE.Mesh(g, this.material); this.mesh.frustumCulled = false;
    engine.scene.add(this.mesh);
    this.u = this.material.uniforms;
  }
}
