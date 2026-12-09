// Bakes every surface material from pure maths into two texture arrays:
//   texA: rgb = albedo (sRGB encoded), a = height
//   texB: rg = tangent-space normal, b = roughness, a = cavity/AO
import * as THREE from 'three';
import { NOISE_GLSL } from './noise.glsl.js';
import { MATERIALS, MATERIAL_GLSL, DETAIL_GLSL } from './materials.glsl.js';
import { fsMaterial, fsRender } from './fsquad.js';

const MAIN = /* glsl */`
in vec2 vUv; out vec4 outColor;
uniform vec2 uNormalK; uniform float uTexel;
void main(){
  vec2 uv = vUv;
  float h = H(uv);
  vec3 col; float rough, ao; S(uv, h, col, rough, ao);
#ifdef OUT_A
  outColor = vec4(max(col, 0.0), h);
#else
  float e = uTexel;
  vec2 g = vec2(H(uv + vec2(e, 0.0)) - H(uv - vec2(e, 0.0)), H(uv + vec2(0.0, e)) - H(uv - vec2(0.0, e))) / (2.0 * e) * uNormalK;
  vec3 n = normalize(vec3(-g, 1.0));
  outColor = vec4(n.xy * 0.5 + 0.5, clamp(rough, 0.03, 1.0), clamp(ao, 0.0, 1.0));
#endif
}`;

// `used`: optional list of material names; only those are synthesised (others get no layer).
export async function generateMaterialTextures(renderer, size, onProgress = () => {}, used = null) {
  const ids = MATERIALS.map((m, i) => i).filter((i) => !used || used.includes(MATERIALS[i].name));
  const n = ids.length;
  const layerOf = MATERIALS.map((m, i) => Math.max(0, ids.indexOf(i)));
  const aniso = Math.min(8, renderer.capabilities.getMaxAnisotropy());
  const mk = (srgb) => {
    const rt = new THREE.WebGLArrayRenderTarget(size, size, n, { depthBuffer: false });
    const t = rt.texture;
    t.format = THREE.RGBAFormat; t.type = THREE.UnsignedByteType;
    t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
    t.wrapS = t.wrapT = THREE.RepeatWrapping;
    t.minFilter = THREE.LinearMipmapLinearFilter; t.magFilter = THREE.LinearFilter;
    t.generateMipmaps = true; t.anisotropy = aniso;
    return rt;
  };
  const rtA = mk(true), rtB = mk(false);
  for (let i = 0; i < n; i++) {
    const m = MATERIALS[ids[i]];
    const uniforms = {
      uNormalK: { value: new THREE.Vector2(m.heightM / m.tile[0], m.heightM / m.tile[1]) },
      uTexel: { value: 1 / size },
    };
    const src = NOISE_GLSL + MATERIAL_GLSL[ids[i]] + MAIN;
    const matA = fsMaterial(src, uniforms, { OUT_A: 1 });
    const matB = fsMaterial(src, uniforms);
    fsRender(renderer, matA, rtA, i);
    fsRender(renderer, matB, rtB, i);
    matA.dispose(); matB.dispose();
    onProgress((i + 1) / (n + 1), m.name);
    await new Promise((r) => setTimeout(r, 0));
  }
  // shared detail noise
  const dsz = Math.min(512, size);
  const rtD = new THREE.WebGLRenderTarget(dsz, dsz, { depthBuffer: false });
  const d = rtD.texture;
  d.wrapS = d.wrapT = THREE.RepeatWrapping; d.minFilter = THREE.LinearMipmapLinearFilter; d.generateMipmaps = true; d.anisotropy = aniso;
  const matD = fsMaterial(NOISE_GLSL + DETAIL_GLSL + `in vec2 vUv; out vec4 outColor; void main(){ outColor = detailTex(vUv); }`);
  fsRender(renderer, matD, rtD);
  matD.dispose();
  onProgress(1, 'detail');
  return { texA: rtA.texture, texB: rtB.texture, detail: rtD.texture, size, layerOf };
}
