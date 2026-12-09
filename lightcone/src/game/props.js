// Moving / animated objects. Each is a small mesh built with the same builder and shaded by
// the same surface shader as the yard, plus a per-object transform, velocity (for light-delay
// and length contraction in the vertex shader) and an ambient cube sampled from the baked probes.
import * as THREE from 'three';
import { WorldBuilder, MAT } from '../world/builder.js';
import { makeWorldMaterial, makeWorldGeometry, makePropDepthMaterial } from '../render/worldMaterial.js';
import { sampleProbe } from '../world/bake.js';

const _amb = new Float32Array(18);

export class Prop {
  constructor(engine, build, { edge = 0.3, shadow = true, viewmodel = false } = {}) {
    // build: a recipe for the box/cylinder builder, or ready-made geometry (a prop modelled in Blender)
    let data = build;
    if (typeof build === 'function') { const b = new WorldBuilder(edge); build(b, MAT); data = b.finish(); }
    this.engine = engine;
    this.geometry = makeWorldGeometry(data, null);
    this.material = makeWorldMaterial(engine.shared, engine.tex, { pom: false, shadowQ: viewmodel ? 0 : 1, prop: true, viewmodel });
    this.u = this.material.uniforms;
    this.mesh = new THREE.Mesh(this.geometry, this.material); this.mesh.frustumCulled = false;
    (viewmodel ? engine.viewScene : engine.scene).add(this.mesh);
    if (shadow && !viewmodel) {
      this.shadowMesh = new THREE.Mesh(this.geometry, makePropDepthMaterial(engine.shared, this.u, engine.shadow.matrix));
      this.shadowMesh.frustumCulled = false; engine.shadow.dynScene.add(this.shadowMesh);
    }
    this.matrix = this.u.uModel.value;
  }

  set visible(v) { this.mesh.visible = v; if (this.shadowMesh) this.shadowMesh.visible = v; }

  // Ambient light from the baked probe grid at a world position.
  light(x, y, z, vis = 0.8) {
    sampleProbe(this.engine.probes, x, y, z, _amb);
    const a = this.u.uAmbCube.value;
    for (let i = 0; i < 6; i++) a[i].set(_amb[i * 3], _amb[i * 3 + 1], _amb[i * 3 + 2]);
    this.u.uPropVis.value = vis;
  }

  // Uniform motion: centre at the present world time and velocity / c.
  motion(center, beta) { this.u.uPropCenter.value.copy(center); this.u.uPropBeta.value.copy(beta); }
}

// ------------------------------------------------------------------ geometry recipes
const STEEL = [0.5, 0.5, 0.5], RED = [0.62, 0.07, 0.05], WHITE = [0.8, 0.8, 0.78], DARK = [0.09, 0.09, 0.1], YEL = [0.7, 0.5, 0.05], OLIVE = [0.2, 0.23, 0.15];

// Knock-down steel plate, hinged at the base (local origin = hinge, faces +z).
export function buildTargetPlate(b, M) {
  const o = { collide: false, bake: false };
  b.box(-0.05, 0.0, -0.03, 0.05, 0.62, 0.03, M.galv, o);                               // post
  b.box(-0.34, 0.62, -0.018, 0.34, 1.50, 0.018, M.paintmetal, { ...o, tint: WHITE });   // torso plate
  b.box(-0.20, 0.80, 0.018, 0.20, 1.20, 0.024, M.paintmetal, { ...o, tint: RED, skip: 'z' });
  b.box(-0.08, 0.92, 0.024, 0.08, 1.08, 0.030, M.paintmetal, { ...o, tint: WHITE, skip: 'z' });
  b.box(-0.17, 1.50, -0.018, 0.17, 1.82, 0.018, M.paintmetal, { ...o, tint: WHITE });   // head plate
  b.box(-0.09, 1.58, 0.018, 0.09, 1.74, 0.024, M.paintmetal, { ...o, tint: RED, skip: 'z' });
}
export function buildTargetBase(b, M) {
  const o = { collide: false, bake: false };
  b.box(-0.45, 0.0, -0.32, 0.45, 0.07, 0.32, M.rust, o);
  b.box(-0.40, 0.07, -0.06, -0.30, 0.16, 0.06, M.galv, o);
  b.box(0.30, 0.07, -0.06, 0.40, 0.16, 0.06, M.galv, o);
  b.cylinder(0.115, 0, -0.42, 0.42, 0.028, M.galv, { ...o, axis: 'x' });
}

// Sentry gun: tripod base (static) and a head that yaws/pitches (local origin = pivot, barrel along -z).
export function buildSentryBase(b, M) {
  const o = { collide: false, bake: false };
  b.cylinder(0, 0, 0.0, 0.06, 0.42, M.paintmetal, { ...o, tint: OLIVE });
  b.cylinder(0, 0, 0.06, 1.02, 0.085, M.paintmetal, { ...o, tint: OLIVE });
  b.cylinder(0, 0, 1.02, 1.10, 0.16, M.galv, o);
  b.box(-0.22, 0.06, -0.22, 0.22, 0.42, 0.22, M.paintmetal, { ...o, tint: OLIVE });
  b.box(-0.225, 0.14, -0.10, -0.22, 0.34, 0.10, M.hazard, { ...o, skip: 'XyYzZ' });
}
export function buildSentryHead(b, M) {
  const o = { collide: false, bake: false };
  b.box(-0.19, -0.10, -0.30, 0.19, 0.22, 0.34, M.paintmetal, { ...o, tint: OLIVE });   // housing
  b.box(-0.21, -0.02, -0.12, -0.19, 0.14, 0.20, M.galv, o);
  b.box(0.19, -0.02, -0.12, 0.21, 0.14, 0.20, M.galv, o);
  b.cylinder(-0.07, 0.05, -1.05, -0.30, 0.028, M.rubber, { ...o, axis: 'z' });         // twin barrels
  b.cylinder(0.07, 0.05, -1.05, -0.30, 0.028, M.rubber, { ...o, axis: 'z' });
  b.box(-0.11, 0.0, -0.74, 0.11, 0.10, -0.66, M.galv, o);
  b.box(-0.05, 0.22, -0.16, 0.05, 0.30, 0.06, M.rubber, o);                             // sensor pod
  b.cylinder(0, 0.26, -0.20, -0.16, 0.034, M.window, { ...o, axis: 'z' });              // lens (emissive)
  b.box(-0.26, -0.06, 0.06, -0.19, 0.16, 0.30, M.galv, o);                              // ammo box
}

// Rocket sled, rest length 9 m, local x = direction of travel, origin at mid-length on the rail head.
export function buildSled(b, M) {
  const o = { collide: false, bake: false };
  b.box(-4.5, 0.10, -0.78, 4.5, 0.30, 0.78, M.paintmetal, { ...o, tint: YEL });        // deck
  b.box(-4.5, 0.30, -0.80, 4.5, 0.36, 0.80, M.galv, o);
  for (const x of [-3.4, -1.1, 1.1, 3.4]) {                                             // bogies
    b.box(x - 0.45, -0.02, -0.86, x + 0.45, 0.10, -0.58, M.rubber, o);
    b.box(x - 0.45, -0.02, 0.58, x + 0.45, 0.10, 0.86, M.rubber, o);
  }
  for (let i = -4; i <= 4; i++) b.box(i - 0.25, 0.12, 0.781, i + 0.25, 0.28, 0.786, i % 2 ? M.hazard : M.paintmetal, { ...o, tint: DARK, skip: 'xXyYz' });
  for (let i = -4; i <= 4; i++) b.box(i - 0.25, 0.12, -0.786, i + 0.25, 0.28, -0.781, i % 2 ? M.hazard : M.paintmetal, { ...o, tint: DARK, skip: 'xXyYZ' });
  b.box(3.2, 0.36, -0.7, 4.4, 1.25, 0.7, M.container, { ...o, tint: [0.12, 0.25, 0.5] });   // nose fairing
  b.box(4.4, 0.36, -0.5, 4.5, 0.95, 0.5, M.hazard, o);
  b.cylinder(0.92, -0.36, -4.9, -3.1, 0.30, M.galv, { ...o, axis: 'x' });               // motors
  b.cylinder(0.92, 0.36, -4.9, -3.1, 0.30, M.galv, { ...o, axis: 'x' });
  b.cylinder(0.92, -0.36, -5.15, -4.9, 0.22, M.rust, { ...o, axis: 'x' });
  b.cylinder(0.92, 0.36, -5.15, -4.9, 0.22, M.rust, { ...o, axis: 'x' });
  b.box(-3.1, 0.36, -0.72, -2.9, 1.35, 0.72, M.galv, o);
  for (const x of [-2.2, -0.2, 1.8]) {                                                  // ruler posts every 2 m: watch them bunch up
    b.box(x - 0.04, 0.36, -0.04, x + 0.04, 1.7, 0.04, M.galv, o);
  }
  b.box(-2.3, 1.7, -0.06, 1.9, 1.78, 0.06, M.hazard, o);
  b.box(-1.25, 0.36, -0.12, 0.85, 0.42, 0.12, M.rubber, o);                             // clock plinth
  b.box(-1.25, 0.42, -0.09, 0.85, 1.12, 0.09, M.rubber, o);
}

// First-person carbine. Local frame: -z forward, +y up, origin near the grip.
export function buildGun(b, M) {
  const o = { collide: false, bake: false, edge: 0.2 };
  const G = [0.10, 0.10, 0.11], T = [0.30, 0.27, 0.20], K = [0.06, 0.06, 0.065];
  b.box(-0.026, -0.040, -0.26, 0.026, 0.040, 0.16, M.paintmetal, { ...o, tint: G });           // receiver
  b.box(-0.022, 0.040, -0.24, 0.022, 0.052, 0.12, M.paintmetal, { ...o, tint: K });             // top rail
  for (let i = 0; i < 9; i++) b.box(-0.022, 0.052, -0.235 + i * 0.04, 0.022, 0.058, -0.215 + i * 0.04, M.paintmetal, { ...o, tint: K, skip: 'y' });
  b.cylinder(0, 0.004, -0.60, -0.26, 0.031, M.paintmetal, { ...o, axis: 'z', tint: T });        // handguard
  b.box(-0.012, 0.030, -0.60, 0.012, 0.046, -0.26, M.paintmetal, { ...o, tint: K, skip: 'y' });
  for (let i = 0; i < 4; i++) b.box(-0.033, -0.006, -0.56 + i * 0.075, 0.033, 0.014, -0.52 + i * 0.075, M.rubber, o);   // vents
  b.cylinder(0, 0.004, -0.83, -0.60, 0.0115, M.paintmetal, { ...o, axis: 'z', tint: K });       // barrel
  b.cylinder(0, 0.004, -0.93, -0.83, 0.019, M.paintmetal, { ...o, axis: 'z', tint: K });        // muzzle brake
  b.cylinder(0, 0.004, -0.905, -0.885, 0.0215, M.rubber, { ...o, axis: 'z' });
  b.box(-0.019, -0.19, -0.005, 0.019, -0.040, 0.048, M.rubber, o);                              // grip
  b.box(-0.021, -0.24, -0.185, 0.021, -0.040, -0.115, M.paintmetal, { ...o, tint: K });         // magazine
  b.box(-0.016, -0.075, -0.10, 0.016, -0.040, -0.005, M.paintmetal, { ...o, tint: K });         // trigger guard
  b.cylinder(0, 0.0, 0.16, 0.36, 0.021, M.paintmetal, { ...o, axis: 'z', tint: K });            // buffer tube
  b.box(-0.022, -0.085, 0.24, 0.022, 0.030, 0.43, M.paintmetal, { ...o, tint: T });             // stock
  b.box(-0.025, -0.090, 0.43, 0.025, 0.034, 0.445, M.rubber, o);
  b.cylinder(0, 0.098, -0.22, 0.02, 0.019, M.paintmetal, { ...o, axis: 'z', tint: K });         // scope tube
  b.cylinder(0, 0.098, -0.30, -0.22, 0.026, M.paintmetal, { ...o, axis: 'z', tint: K });        // objective bell
  b.cylinder(0, 0.098, 0.02, 0.07, 0.024, M.rubber, { ...o, axis: 'z' });                       // eyepiece
  b.box(-0.011, 0.058, -0.17, 0.011, 0.082, -0.14, M.paintmetal, { ...o, tint: K });            // ring mounts
  b.box(-0.011, 0.058, -0.06, 0.011, 0.082, -0.03, M.paintmetal, { ...o, tint: K });
  b.box(-0.014, 0.117, -0.11, 0.014, 0.128, -0.08, M.paintmetal, { ...o, tint: K });            // elevation turret
  b.box(-0.004, 0.046, -0.595, 0.004, 0.075, -0.58, M.paintmetal, { ...o, tint: K });           // front sight
}
