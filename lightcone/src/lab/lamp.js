// Signal lamps: monochromatic lights whose colour, as drawn, is the wavelength the runner actually
// receives (the Doppler factor is applied to the wavelength itself, exactly, not to an RGB triple).
import * as THREE from 'three';
import { REL_GLSL } from '../render/chunks.glsl.js';

const VERT = /* glsl */`
precision highp float;
in vec3 position; in vec2 uv;
uniform mat4 viewMatrix, projectionMatrix, uModel;
${REL_GLSL}
out vec2 vUv;
void main(){
  vUv = uv;
  gl_Position = projectionMatrix * viewMatrix * vec4(relApparent((uModel * vec4(position, 1.0)).xyz), 1.0);
}`;

const FRAG = /* glsl */`
precision highp float;
uniform vec3 uColor;
in vec2 vUv;
layout(location = 0) out vec4 outColor;
void main(){
  float r = length(vUv - 0.5) * 2.0;
  if (r > 1.0) discard;
  // fresnel lens: concentric prisms, brighter towards the bulb
  float rings = 0.78 + 0.22 * cos(r * 58.0);
  float core = mix(1.0, 0.42, smoothstep(0.0, 0.95, r));
  vec3 glass = vec3(0.012, 0.013, 0.015) * (0.6 + 0.4 * rings);
  outColor = vec4(glass + uColor * rings * core, 1.0);   // alpha 1: the colour is already as received
}`;

export class Lamp {
  // def: { pos: [x, y, z], face: -1 | 1 } (faces along x); lambda0 in nm
  constructor(engine, def, lambda0, radius = 0.56) {
    const S = engine.shared;
    this.pos = new THREE.Vector3().fromArray(def.pos);
    this.lambda0 = lambda0;
    const mat = new THREE.RawShaderMaterial({
      glslVersion: THREE.GLSL3, vertexShader: VERT, fragmentShader: FRAG,
      uniforms: { uObsPos: S.uObsPos, uBeta: S.uBeta, uGamma: S.uGamma, uAberr: S.uAberr, uModel: { value: new THREE.Matrix4() }, uColor: { value: new THREE.Vector3() } },
    });
    const m = new THREE.Mesh(new THREE.PlaneGeometry(radius * 2, radius * 2, 6, 6), mat); m.frustumCulled = false;
    mat.uniforms.uModel.value.makeRotationY(def.face * Math.PI / 2).setPosition(this.pos.x, this.pos.y, this.pos.z);
    engine.scene.add(m);
    this.lens = mat.uniforms.uColor.value;
  }

  // rgb: linear colour of the received wavelength; power: brightness factor
  set(rgb, power) {
    this.lens.set(rgb[0], rgb[1], rgb[2]).multiplyScalar(power);   // the bloom pass supplies the glow
  }
}
