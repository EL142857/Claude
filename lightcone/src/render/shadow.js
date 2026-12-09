// Sun shadow maps. The static world is rendered once at high resolution; moving objects
// go into a second, smaller map every frame (drawn at their light-delayed positions).
import * as THREE from 'three';

export class SunShadow {
  constructor(sunDir, box, size, dynSize) {
    const cam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0.1, 100);
    const center = new THREE.Vector3((box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2, (box.z0 + box.z1) / 2);
    cam.position.copy(center).addScaledVector(sunDir, 300);
    cam.up.set(0, 1, 0); cam.lookAt(center); cam.updateMatrixWorld(true);
    const inv = cam.matrixWorldInverse.copy(cam.matrixWorld).invert();
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity, z0 = Infinity, z1 = -Infinity;
    const v = new THREE.Vector3();
    for (const x of [box.x0, box.x1]) for (const y of [box.y0, box.y1]) for (const z of [box.z0, box.z1]) {
      v.set(x, y, z).applyMatrix4(inv);
      x0 = Math.min(x0, v.x); x1 = Math.max(x1, v.x); y0 = Math.min(y0, v.y); y1 = Math.max(y1, v.y); z0 = Math.min(z0, v.z); z1 = Math.max(z1, v.z);
    }
    cam.left = x0; cam.right = x1; cam.bottom = y0; cam.top = y1; cam.near = -z1 - 2; cam.far = -z0 + 2;
    cam.updateProjectionMatrix();
    this.camera = cam;
    this.matrix = new THREE.Matrix4().multiplyMatrices(cam.projectionMatrix, cam.matrixWorldInverse);
    this.span = Math.max(x1 - x0, y1 - y0);
    this.depth = cam.far - cam.near;
    const mk = (s) => {
      const rt = new THREE.WebGLRenderTarget(s, s, { format: THREE.RedFormat, type: THREE.UnsignedByteType, depthBuffer: true, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter });
      rt.depthTexture = new THREE.DepthTexture(s, s, THREE.UnsignedIntType);
      rt.depthTexture.minFilter = rt.depthTexture.magFilter = THREE.NearestFilter;
      return rt;
    };
    this.staticRT = mk(size); this.dynRT = mk(dynSize);
    this.texel = new THREE.Vector2(1 / size, 1 / dynSize);
    this.staticScene = new THREE.Scene(); this.dynScene = new THREE.Scene();
    this.uniforms = { uShadowVP: { value: this.matrix } };
    this.staticMat = new THREE.RawShaderMaterial({
      glslVersion: THREE.GLSL3, uniforms: this.uniforms, side: THREE.DoubleSide, colorWrite: false,
      polygonOffset: true, polygonOffsetFactor: 1.2, polygonOffsetUnits: 2.0,
      vertexShader: `in vec3 position; uniform mat4 uShadowVP; void main(){ gl_Position = uShadowVP * vec4(position, 1.0); }`,
      fragmentShader: `precision highp float; out vec4 o; void main(){ o = vec4(1.0); }`,
    });
  }

  addStatic(geometry) {
    const m = new THREE.Mesh(geometry, this.staticMat); m.frustumCulled = false; this.staticScene.add(m);
  }

  renderStatic(renderer) {
    const prev = renderer.getRenderTarget();
    renderer.setRenderTarget(this.staticRT); renderer.clear(true, true, false);
    renderer.render(this.staticScene, this.camera);
    renderer.setRenderTarget(prev);
  }

  renderDynamic(renderer) {
    const prev = renderer.getRenderTarget();
    renderer.setRenderTarget(this.dynRT); renderer.clear(true, true, false);
    if (this.dynScene.children.length) renderer.render(this.dynScene, this.camera);
    renderer.setRenderTarget(prev);
  }
}
