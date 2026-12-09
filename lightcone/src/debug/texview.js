// Debug contact sheet: every procedural material, raw albedo and lit.
import * as THREE from 'three';
import { generateMaterialTextures } from '../render/texgen.js';
import { MATERIALS } from '../render/materials.glsl.js';
import { fsMaterial, fsRender } from '../render/fsquad.js';

const q = new URLSearchParams(location.search);
const size = +(q.get('size') || 512);
const only = q.get('only');
const renderer = new THREE.WebGLRenderer({ antialias: false, preserveDrawingBuffer: true });
renderer.setSize(innerWidth, innerHeight);
document.body.appendChild(renderer.domElement);
const errs = [];
renderer.debug.onShaderError = (gl, prog, vs, fs) => {
  errs.push(gl.getShaderInfoLog(fs) || gl.getShaderInfoLog(vs) || gl.getProgramInfoLog(prog));
};
(async () => {
  const t0 = performance.now();
  const tex = await generateMaterialTextures(renderer, size);
  const n = MATERIALS.length;
  const cols = only ? 2 : Math.ceil(Math.sqrt(n * 2 * innerHeight / innerWidth) / 2) * 2 * 1;
  const mat = fsMaterial(/* glsl */`
    in vec2 vUv; out vec4 o;
    uniform sampler2DArray tA, tB; uniform vec2 uGrid; uniform float uN; uniform float uOnly;
    vec3 aces(vec3 x){ return clamp((x*(2.51*x+0.03))/(x*(2.43*x+0.59)+0.14),0.0,1.0); }
    void main(){
      vec2 g = vUv * uGrid; g.y = uGrid.y - g.y;
      vec2 c = floor(g); vec2 f = fract(g); f.y = 1.0 - f.y;
      float idx = c.y * uGrid.x + c.x;
      float layer = floor(idx / 2.0); float lit = mod(idx, 2.0);
      if (uOnly >= 0.0) { layer = uOnly; lit = c.x; }
      if (layer >= uN) { o = vec4(0.05,0.05,0.05,1); return; }
      vec2 uv = f * (uOnly >= 0.0 ? 1.0 : 1.0);
      vec4 A = texture(tA, vec3(uv, layer)); vec4 B = texture(tB, vec3(uv, layer));
      vec3 col = A.rgb;
      if (lit > 0.5) {
        vec3 n; n.xy = B.xy * 2.0 - 1.0; n.z = sqrt(max(0.0, 1.0 - dot(n.xy, n.xy)));
        vec3 L = normalize(vec3(-0.55, 0.45, 0.42)); vec3 V = normalize(vec3(0.3, -0.5, 0.8));
        vec3 Hh = normalize(L + V);
        float nl = max(dot(n, L), 0.0), nh = max(dot(n, Hh), 0.0), nv = max(dot(n, V), 0.05);
        float a = B.z * B.z; float a2 = a * a; float d = nh * nh * (a2 - 1.0) + 1.0;
        float D = a2 / (3.14159 * d * d);
        float spec = D * 0.04 * 0.25 / max(nv * nl, 0.1) * nl;
        col = A.rgb * (nl * 3.0 * vec3(1.0, 0.93, 0.82) + 0.35 * B.a * vec3(0.6, 0.75, 1.0)) + spec * 3.0;
        col = aces(col * 0.9);
      }
      o = vec4(pow(col, vec3(1.0 / 2.2)), 1.0);
    }`, {
    tA: { value: tex.texA }, tB: { value: tex.texB },
    uGrid: { value: new THREE.Vector2(cols, only ? 1 : Math.ceil(n * 2 / cols)) }, uN: { value: n },
    uOnly: { value: only ? +only : -1 },
  });
  fsRender(renderer, mat, null);
  window.__done = { ms: performance.now() - t0, errs };
})().catch((e) => { window.__done = { err: String(e), errs }; });
