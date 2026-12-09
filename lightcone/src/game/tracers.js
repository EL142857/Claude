// Things that glow: bullet trails and flashes. Both are drawn from the *world-frame* record
// of what happened (a straight path flown at a known speed; a flash at a place and time) and
// the shader works out, per pixel, whether that light has reached the eye yet.
import * as THREE from 'three';
import { REL_GLSL } from '../render/chunks.glsl.js';
import { REL } from '../physics/relativity.js';
const REL_C = () => REL.c;

const SEG = 96;

const TRAIL_VERT = /* glsl */`
precision highp float;
in vec2 aP;                      // x: 0..1 along the path, y: side (-1 / +1)
uniform mat4 viewMatrix, projectionMatrix;
uniform vec3 uA, uB;             // path start and end (world)
uniform float uWidth;
${REL_GLSL}
out float vS; out float vSide; out vec3 vWorld;
void main(){
  vec3 wp = mix(uA, uB, aP.x);
  vec3 dir = normalize(uB - uA);
  vec3 p0 = relApparent(wp), p1 = relApparent(wp + dir * 0.25);
  vec3 toEye = uObsPos - p0;
  float dist = length(toEye);
  vec3 side = normalize(cross(p1 - p0, toEye) + vec3(1e-6, 2e-6, 0.0));
  float w = clamp(dist * 0.0050, dist * 0.0015, max(uWidth, dist * 0.0015));   // thin up close, never below about a pixel
  vS = aP.x; vSide = aP.y; vWorld = wp;
  gl_Position = projectionMatrix * viewMatrix * vec4(p0 + side * aP.y * w, 1.0);
}`;

const TRAIL_FRAG = /* glsl */`
precision highp float;
uniform vec3 uA, uB;
uniform float uAge;              // world time since the shot
uniform float uSpeed;            // bullet speed (world frame)
uniform float uC;
uniform vec3 uColor;
uniform float uFade;             // glow decay time of the wake
uniform vec3 uObsPos;
in float vS; in float vSide; in vec3 vWorld;
layout(location = 0) out vec4 outColor;
void main(){
  float L = length(uB - uA);
  float te = vS * L / uSpeed;                          // when the bullet was here
  float seen = uAge - te - length(vWorld - uObsPos) / uC;   // how long ago (for the eye) that was
  if (seen < 0.0) discard;                             // its light is still on the way
  float head = exp(-seen / 0.010);
  float wake = exp(-seen / uFade) * 0.11;
  float prof = exp(-vSide * vSide * mix(5.0, 14.0, head));
  vec3 col = uColor * (head * 3.4 + wake) * prof;
  outColor = vec4(col, 0.0);
}`;

const FLASH_VERT = /* glsl */`
precision highp float;
in vec2 aP;
uniform mat4 viewMatrix, projectionMatrix;
uniform vec3 uPos; uniform float uSize;
${REL_GLSL}
out vec2 vP;
void main(){
  vec4 v = viewMatrix * vec4(relApparent(uPos), 1.0);
  float s = max(uSize, -v.z * 0.004);
  v.xy += aP * s; vP = aP;
  gl_Position = projectionMatrix * v;
}`;

const FLASH_FRAG = /* glsl */`
precision highp float;
uniform vec3 uPos; uniform vec3 uObsPos; uniform float uAgeC; uniform float uC; uniform vec3 uColor; uniform float uLife; uniform float uSeed;
in vec2 vP;
layout(location = 0) out vec4 outColor;
void main(){
  float seen = (uAgeC - length(uPos - uObsPos)) / uC;
  if (seen < 0.0 || seen > uLife * 6.0) discard;
  float k = exp(-seen / uLife);
  float r = length(vP), a = atan(vP.y, vP.x);
  float rays = 0.55 + 0.45 * sin(a * 7.0 + uSeed * 40.0) * sin(a * 3.0 - uSeed * 17.0);
  float core = exp(-r * r * 26.0) * 2.2 + exp(-r * 5.0 / max(rays, 0.05)) * 0.45;
  outColor = vec4(uColor * core * k * (1.0 - smoothstep(0.8, 1.0, r)), 0.0);
}`;

function additive(mat) {
  mat.transparent = true; mat.depthWrite = false; mat.blending = THREE.CustomBlending;
  mat.blendSrc = THREE.OneFactor; mat.blendDst = THREE.OneFactor;
  mat.blendSrcAlpha = THREE.ZeroFactor; mat.blendDstAlpha = THREE.OneFactor;   // keep the Doppler factor stored in alpha
  return mat;
}

export class Glow {
  constructor(engine, nTrails = 72, nFlashes = 24) {
    const S = engine.shared;
    const rel = { uObsPos: S.uObsPos, uBeta: S.uBeta, uGamma: S.uGamma, uAberr: S.uAberr, uC: S.uC };
    const strip = new Float32Array((SEG + 1) * 4), idx = [];
    for (let i = 0; i <= SEG; i++) { strip.set([i / SEG, -1, i / SEG, 1], i * 4); if (i < SEG) idx.push(i * 2, i * 2 + 1, i * 2 + 2, i * 2 + 1, i * 2 + 3, i * 2 + 2); }
    const tg = new THREE.BufferGeometry(); tg.setAttribute('aP', new THREE.BufferAttribute(strip, 2)); tg.setIndex(idx);
    this.trails = [];
    for (let i = 0; i < nTrails; i++) {
      const m = additive(new THREE.RawShaderMaterial({
        glslVersion: THREE.GLSL3, vertexShader: TRAIL_VERT, fragmentShader: TRAIL_FRAG, side: THREE.DoubleSide,
        uniforms: { ...rel, uA: { value: new THREE.Vector3() }, uB: { value: new THREE.Vector3() }, uAge: { value: 0 }, uSpeed: { value: 1 }, uColor: { value: new THREE.Vector3() }, uWidth: { value: 0.03 }, uFade: { value: 0.5 } },
      }));
      const mesh = new THREE.Mesh(tg, m); mesh.frustumCulled = false; mesh.visible = false; mesh.renderOrder = 10;
      engine.scene.add(mesh);
      this.trails.push({ mesh, u: m.uniforms, t0: 0, tDie: -1 });
    }
    const qg = new THREE.BufferGeometry();
    qg.setAttribute('aP', new THREE.BufferAttribute(new Float32Array([-1, -1, 1, -1, 1, 1, -1, 1]), 2)); qg.setIndex([0, 1, 2, 0, 2, 3]);
    this.flashes = [];
    for (let i = 0; i < nFlashes; i++) {
      const m = additive(new THREE.RawShaderMaterial({
        glslVersion: THREE.GLSL3, vertexShader: FLASH_VERT, fragmentShader: FLASH_FRAG, side: THREE.DoubleSide,
        uniforms: { ...rel, uPos: { value: new THREE.Vector3() }, uSize: { value: 0.5 }, uAgeC: { value: 0 }, uColor: { value: new THREE.Vector3() }, uLife: { value: 0.05 }, uSeed: { value: 0 } },
      }));
      const mesh = new THREE.Mesh(qg, m); mesh.frustumCulled = false; mesh.visible = false; mesh.renderOrder = 11;
      engine.scene.add(mesh);
      this.flashes.push({ mesh, u: m.uniforms, t0: 0, tDie: -1 });
    }
    // bullet heads: a small glint at the position each bullet is *seen* at
    this.heads = [];
    for (let i = 0; i < 48; i++) {
      const m = additive(new THREE.RawShaderMaterial({
        glslVersion: THREE.GLSL3, vertexShader: FLASH_VERT, fragmentShader: FLASH_FRAG, side: THREE.DoubleSide,
        uniforms: { ...rel, uPos: { value: new THREE.Vector3() }, uSize: { value: 0.028 }, uAgeC: { value: 0 }, uColor: { value: new THREE.Vector3() }, uLife: { value: 1e4 }, uSeed: { value: i * 0.37 } },
      }));
      const mesh = new THREE.Mesh(qg, m); mesh.frustumCulled = false; mesh.visible = false; mesh.renderOrder = 12;
      engine.scene.add(mesh);
      this.heads.push({ mesh, u: m.uniforms });
    }
    this.ti = 0; this.fi = 0; this.hi = 0;
  }

  // Start a trail from a (at time t0) towards b at the given speed. Returns the slot so the end can be moved.
  trail(t0, a, b, speed, color, width = 0.03, fade = 0.5) {
    const s = this.trails[this.ti]; this.ti = (this.ti + 1) % this.trails.length;
    s.t0 = t0; s.u.uA.value.copy(a); s.u.uB.value.copy(b); s.u.uSpeed.value = speed; s.u.uColor.value.copy(color);
    s.u.uWidth.value = width; s.u.uFade.value = fade; s.mesh.visible = true;
    s.tDie = t0 + a.distanceTo(b) / speed + 400 / REL_C() + fade * 8;
    return s;
  }

  flash(t0, pos, color, size = 0.5, life = 0.05) {
    const s = this.flashes[this.fi]; this.fi = (this.fi + 1) % this.flashes.length;
    s.t0 = t0; s.u.uPos.value.copy(pos); s.u.uColor.value.copy(color); s.u.uSize.value = size; s.u.uLife.value = life; s.u.uSeed.value = Math.random();
    s.mesh.visible = true; s.tDie = t0 + 400 / REL_C() + life * 8;
    return s;
  }

  update(t, c) {
    for (const s of this.trails) if (s.mesh.visible) { s.u.uAge.value = t - s.t0; if (t > s.tDie) s.mesh.visible = false; }
    for (const s of this.flashes) if (s.mesh.visible) { s.u.uAgeC.value = (t - s.t0) * c; if (t > s.tDie) s.mesh.visible = false; }
  }

  // call between beginHeads() and endHeads() once per visible bullet
  beginHeads() { this.hi = 0; }
  head(pos, color, eye) {
    if (this.hi >= this.heads.length) return;
    const h = this.heads[this.hi++];
    h.u.uPos.value.copy(pos); h.u.uColor.value.copy(color); h.u.uAgeC.value = pos.distanceTo(eye) + 1e-3; h.mesh.visible = true;
  }
  endHeads() { for (let i = this.hi; i < this.heads.length; i++) this.heads[i].mesh.visible = false; }

  clear() { for (const s of this.trails) s.mesh.visible = false; for (const s of this.flashes) s.mesh.visible = false; }
}
