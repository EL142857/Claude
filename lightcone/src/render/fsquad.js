import * as THREE from 'three';

const tri = new THREE.BufferGeometry();
tri.setAttribute('position', new THREE.BufferAttribute(new Float32Array([-1, -1, 0, 3, -1, 0, -1, 3, 0]), 3));
const cam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
const mesh = new THREE.Mesh(tri, null);
mesh.frustumCulled = false;

export const FS_VERT = /* glsl */`
in vec3 position;
out vec2 vUv;
void main(){ vUv = position.xy * 0.5 + 0.5; gl_Position = vec4(position.xy, 0.0, 1.0); }`;

export function fsMaterial(fragment, uniforms = {}, defines = {}) {
  return new THREE.RawShaderMaterial({
    glslVersion: THREE.GLSL3, vertexShader: FS_VERT,
    fragmentShader: 'precision highp float;\nprecision highp int;\nprecision highp sampler2DArray;\n' + fragment,
    uniforms, defines, depthTest: false, depthWrite: false,
  });
}

// Render a full-screen pass with `material` into `target` (null = canvas).
export function fsRender(renderer, material, target = null, layer = 0) {
  const prev = renderer.getRenderTarget();
  mesh.material = material;
  renderer.setRenderTarget(target, layer);
  renderer.render(mesh, cam);
  renderer.setRenderTarget(prev);
}
