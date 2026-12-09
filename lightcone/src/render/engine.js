// Frame orchestration: owns the renderer, shared uniforms, world mesh, sky, shadow maps,
// mirror reflection pass and post chain.
import * as THREE from 'three';
import { generateMaterialTextures } from './texgen.js';
import { bakeSky, makeSkyDome } from './sky.js';
import { makeWorldMaterial, makeWorldGeometry } from './worldMaterial.js';
import { SunShadow } from './shadow.js';
import { Post } from './post.js';
import { NUM_FLASH, NUM_HITS } from './chunks.glsl.js';
import { MATERIALS } from './materials.glsl.js';
import { buildMap } from '../world/map.js';
import { bakeGI } from '../world/bake.js';
import { REL } from '../physics/relativity.js';

export const QUALITY = {
  test:   { tex: 256,  sky: 128,  shadow: 1024, dynShadow: 512,  shadowQ: 1, pom: true,  msaa: 0, refl: true,  scale: 1.0, rays: 10, probe: 64, reflScale: 0.5 },
  low:    { tex: 512,  sky: 512,  shadow: 2048, dynShadow: 1024, shadowQ: 1, pom: false, msaa: 0, refl: false, scale: 0.75, rays: 24, probe: 128, reflScale: 0.5 },
  medium: { tex: 1024, sky: 1024, shadow: 4096, dynShadow: 1024, shadowQ: 1, pom: true,  msaa: 2, refl: true,  scale: 0.85, rays: 32, probe: 256, reflScale: 0.5 },
  high:   { tex: 1024, sky: 1024, shadow: 4096, dynShadow: 2048, shadowQ: 2, pom: true,  msaa: 4, refl: true,  scale: 1.0, rays: 32, probe: 256, reflScale: 0.75 },
  ultra:  { tex: 2048, sky: 2048, shadow: 8192, dynShadow: 2048, shadowQ: 2, pom: true,  msaa: 4, refl: true,  scale: 1.0, rays: 48, probe: 512, reflScale: 1.0 },
};

export class Engine {
  constructor(canvas, quality) {
    this.q = quality;
    this.canvas = canvas;
    const r = this.renderer = new THREE.WebGLRenderer({ canvas, antialias: false, alpha: false, depth: false, stencil: false, powerPreference: 'high-performance' });
    r.autoClear = false;
    r.setPixelRatio(1);
    r.debug.checkShaderErrors = true;
    this.shaderErrors = [];
    r.debug.onShaderError = (gl, prog, vs, fs) => {
      const msg = (gl.getShaderInfoLog(vs) || '') + (gl.getShaderInfoLog(fs) || '') + (gl.getProgramInfoLog(prog) || '');
      this.shaderErrors.push(msg); console.error('shader error', msg.slice(0, 1500));
    };
    this.scene = new THREE.Scene();          // main view
    this.reflScene = new THREE.Scene();      // mirrored world for wet-ground reflections
    this.viewScene = new THREE.Scene();      // first-person weapon
    this.camera = new THREE.PerspectiveCamera(70, 16 / 9, 0.08, 6000);
    this.viewCamera = new THREE.PerspectiveCamera(52, 16 / 9, 0.02, 20);
    this.sunDir = new THREE.Vector3(-0.50, 0.40, 0.66).normalize();
    this.dynScale = 1;
    this.frameMs = 16;
    this.time = 0;
  }

  // level (optional): { data, sunDir, shadowBox, probes: [{ pos, min, max }], materials, wet, gloss, grime, vary, emit,
  //   fog, groundAlbedo, indoor: { cell, heights, aoDist, ambient }, sunScale, label }. Without it the freight yard is built.
  async init(progress, level = null) {
    const r = this.renderer, q = this.q;
    const L = this.level = {
      shadowBox: { x0: -86, x1: 86, y0: -0.5, y1: 20, z0: -68, z1: 64 }, probes: [{ pos: [0.37, 3, 0.29], min: [-81, -0.2, -46], max: [81, 30, 46] }],
      materials: MATERIALS.slice(0, 15).map((m) => m.name), wet: 0.5, gloss: 0, grime: 1, vary: 1, emit: 0, fog: 0.00055, groundAlbedo: [0.07, 0.07, 0.068],
      indoor: null, sunScale: 1, label: '构建场景 · building the yard', ...(level || {}),
    };
    if (L.sunDir) this.sunDir.fromArray(L.sunDir).normalize();
    const step = (label, f) => { progress(label, f); return new Promise((res) => setTimeout(res, 0)); };

    await step('生成程序化材质 · synthesising materials', 0.02);
    this.tex = await generateMaterialTextures(r, q.tex, (f, name) => progress('生成程序化材质 · ' + name, 0.02 + f * 0.28), L.materials);

    await step('大气散射 · atmosphere', 0.32);
    const sky = this.sky = bakeSky(r, { size: q.sky, sunDir: this.sunDir });

    await step(L.label, 0.40);
    const data = this.mapData = L.data || buildMap();
    this.info = data.info;
    if (L.sunScale !== 1) sky.sunE = sky.sunE.map((v) => v * L.sunScale);

    await step('全局光照烘焙 · baking global illumination', 0.44);
    const env = { skyData: sky.skyData, skyW: sky.skyW, skyH: sky.skyH, sunDir: this.sunDir.toArray(), sunE: sky.sunE, groundAlbedo: L.groundAlbedo, ambientE: L.indoor ? L.indoor.ambient : sky.ambientE, indoor: L.indoor, aoDist: L.indoor ? L.indoor.aoDist : 0 };
    const bake = await bakeGI(data, env, { rays: q.rays, workerSrc: typeof __BAKE_WORKER__ !== 'undefined' ? __BAKE_WORKER__ : null, onProgress: (f) => progress('全局光照烘焙 · baking global illumination', 0.44 + f * 0.44) });
    this.probes = bake.probes;

    await step('阴影与反射 · shadows and reflections', 0.90);
    const shadow = this.shadow = new SunShadow(this.sunDir, L.shadowBox, q.shadow, q.dynShadow);
    const zero4 = (n) => Array.from({ length: n }, () => new THREE.Vector4(0, -1000, 0, -1));
    const sunE = new THREE.Vector3().fromArray(sky.sunE);
    const S = this.shared = {
      uObsPos: { value: new THREE.Vector3() }, uBeta: { value: new THREE.Vector3() }, uGamma: { value: 1 }, uAberr: { value: 1 },
      uSunDir: { value: this.sunDir }, uSunE: { value: sunE },
      uShadowMat: { value: shadow.matrix }, uShadowMap: { value: shadow.staticRT.depthTexture }, uShadowDyn: { value: shadow.dynRT.depthTexture },
      uShadowTexel: { value: shadow.texel }, uShadowSpan: { value: shadow.span }, uShadowDepth: { value: shadow.depth },
      uEnvCube: { value: sky.cube }, uEnvMaxLod: { value: sky.maxLod }, uEnvBox: { value: 0 }, uEnvGain: { value: 1 },
      uEnvBoxMin: { value: new THREE.Vector3() }, uEnvBoxMax: { value: new THREE.Vector3() }, uEnvPos: { value: new THREE.Vector3() },
      uGrime: { value: L.grime }, uVar: { value: L.vary }, uEmit: { value: L.emit }, uGloss: { value: L.gloss },
      uFlashPos: { value: zero4(NUM_FLASH) }, uFlashCol: { value: zero4(NUM_FLASH) },
      uHits: { value: zero4(NUM_HITS) },
      uFogColor: { value: new THREE.Vector3().fromArray(sky.fogColor) }, uFogSun: { value: new THREE.Vector3().fromArray(sky.fogSun) }, uFogDensity: { value: L.fog },
      uRefl: { value: null }, uInvRes: { value: new THREE.Vector2(1, 1) }, uWet: { value: L.wet }, uReflMaxLod: { value: 5 },
      uC: { value: REL.c }, uDebug: { value: 0 },
    };
    const geo = this.worldGeo = makeWorldGeometry(data, bake.gi);
    shadow.addStatic(geo);
    if (L.indoor) {
      // the shell behind the wall cladding is not modelled, so its collision boxes close the shadow map
      const boxes = data.solids.filter((s) => s.kind === 0 && s.bake !== false && !s.emit && s.c === 1);
      const pos = new Float32Array(boxes.length * 24), idx = new Uint32Array(boxes.length * 36);
      const F = [0, 1, 3, 0, 3, 2, 4, 6, 7, 4, 7, 5, 0, 4, 5, 0, 5, 1, 2, 3, 7, 2, 7, 6, 0, 2, 6, 0, 6, 4, 1, 5, 7, 1, 7, 3];
      boxes.forEach((s, i) => {
        for (let k = 0; k < 8; k++) pos.set([s.cx + (k & 1 ? s.hx : -s.hx), s.cy + (k & 2 ? s.hy : -s.hy), s.cz + (k & 4 ? s.hz : -s.hz)], i * 24 + k * 3);
        for (let k = 0; k < 36; k++) idx[i * 36 + k] = i * 8 + F[k];
      });
      const g = new THREE.BufferGeometry();
      g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setIndex(new THREE.BufferAttribute(idx, 1));
      shadow.addStatic(g);
    }
    shadow.renderStatic(r);
    shadow.renderDynamic(r);

    this.worldMat = makeWorldMaterial(S, this.tex, { pom: q.pom, shadowQ: q.shadowQ, useRefl: q.refl });
    this.world = new THREE.Mesh(geo, this.worldMat); this.world.frustumCulled = false;
    this.scene.add(this.world);
    // sun disc radiance (clamped so the half-float buffer and the bloom stay sane)
    const sunL = sunE.clone().multiplyScalar(1 / (Math.PI * 0.00465 * 0.00465)).clampScalar(0, 30000);
    this.skyDome = makeSkyDome(S, sky.cube); this.skyDome.material.uniforms.uSunL.value.copy(sunL);
    this.scene.add(this.skyDome);
    if (q.refl) {
      this.reflMat = makeWorldMaterial(S, this.tex, { pom: false, shadowQ: 0, reflect: true });
      const m = new THREE.Mesh(geo, this.reflMat); m.frustumCulled = false; this.reflScene.add(m);
      const sd = makeSkyDome(S, sky.cube); sd.material.uniforms.uMirror.value = -1; sd.material.uniforms.uSunL.value.copy(sunL);
      this.reflScene.add(sd);
    }

    // local reflection probes: each section of the level as seen from inside it, at rest
    await step('环境探针 · reflection probe', 0.95);
    this.probeMat = makeWorldMaterial(S, this.tex, { pom: false, shadowQ: 1 });
    this.probeSet = L.probes.map((d) => ({ pos: new THREE.Vector3().fromArray(d.pos), min: new THREE.Vector3().fromArray(d.min), max: new THREE.Vector3().fromArray(d.max), rt: null, cam: null }));
    this.activeProbe = -1;
    this.useProbe(0);

    this.post = new Post(r, 4, 4, q.msaa);
    this.resize();
    await step('就绪 · ready', 1);
  }

  // Render one section into its reflection cube, with relativity switched off.
  captureProbe(i = Math.max(0, this.activeProbe)) {
    const r = this.renderer, S = this.shared, sky = this.sky, P = this.probeSet[i];
    if (!P.rt) {
      P.rt = new THREE.WebGLCubeRenderTarget(this.q.probe, { type: THREE.HalfFloatType, generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter });
      P.cam = new THREE.CubeCamera(0.2, 4000, P.rt); P.cam.position.copy(P.pos);
    }
    const save = { pos: S.uObsPos.value.clone(), beta: S.uBeta.value.clone(), gamma: S.uGamma.value, aberr: S.uAberr.value, cube: S.uEnvCube.value, lod: S.uEnvMaxLod.value, box: S.uEnvBox.value };
    S.uObsPos.value.copy(P.pos); S.uBeta.value.set(0, 0, 0); S.uGamma.value = 1; S.uAberr.value = 0;
    S.uEnvCube.value = sky.cube; S.uEnvMaxLod.value = sky.maxLod; S.uEnvBox.value = 0;
    S.uEnvGain.value = this.level.indoor ? 0 : 1;          // indoors the sky must not stand in for the room
    this.world.material = this.probeMat;
    const hidden = this.scene.children.filter((o) => o !== this.world && o !== this.skyDome && o.visible);
    for (const o of hidden) o.visible = false;
    const ac = r.autoClear; r.autoClear = true;
    P.cam.update(r, this.scene);
    r.autoClear = ac;
    for (const o of hidden) o.visible = true;
    this.world.material = this.worldMat;
    S.uObsPos.value.copy(save.pos); S.uBeta.value.copy(save.beta); S.uGamma.value = save.gamma; S.uAberr.value = save.aberr;
    S.uEnvCube.value = save.cube; S.uEnvMaxLod.value = save.lod; S.uEnvBox.value = save.box; S.uEnvGain.value = 1;
  }

  useProbe(i) {
    if (i === this.activeProbe) return;
    const P = this.probeSet[i], S = this.shared;
    if (!P.rt) this.captureProbe(i);
    this.activeProbe = i;
    S.uEnvCube.value = P.rt.texture; S.uEnvMaxLod.value = Math.log2(this.q.probe); S.uEnvBox.value = 1;
    S.uEnvBoxMin.value.copy(P.min); S.uEnvBoxMax.value.copy(P.max); S.uEnvPos.value.copy(P.pos);
  }

  // Switch to the reflection probe of the section that contains p (captured on first use).
  selectProbe(p) {
    const set = this.probeSet; if (set.length < 2) return;
    const cur = set[this.activeProbe], m = 0.6;
    if (cur && p.x > cur.min.x - m && p.x < cur.max.x + m && p.z > cur.min.z - m && p.z < cur.max.z + m) return;
    for (let i = 0; i < set.length; i++) {
      const q = set[i];
      if (p.x >= q.min.x && p.x <= q.max.x && p.z >= q.min.z && p.z <= q.max.z) { this.useProbe(i); return; }
    }
  }

  resize() {
    const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
    const cw = Math.max(2, Math.floor(this.canvas.clientWidth * dpr)), ch = Math.max(2, Math.floor(this.canvas.clientHeight * dpr));
    this.renderer.setSize(cw, ch, false);
    this.cw = cw; this.ch = ch;
    this._allocate();
    this.camera.aspect = this.viewCamera.aspect = cw / ch;
    this.camera.updateProjectionMatrix(); this.viewCamera.updateProjectionMatrix();
  }

  _allocate() {
    const s = this.q.scale * this.dynScale;
    const w = Math.max(2, Math.round(this.cw * s)), h = Math.max(2, Math.round(this.ch * s));
    if (this.post && (w !== this.post.w || h !== this.post.h)) {
      this.post.resize(w, h);
      if (this.q.refl) {
        if (this.reflRT) this.reflRT.dispose();
        const rs = this.q.reflScale || 0.5, rw = Math.max(2, Math.round(w * rs)), rh = Math.max(2, Math.round(h * rs));
        this.reflRT = new THREE.WebGLRenderTarget(rw, rh, { type: THREE.HalfFloatType, depthBuffer: true, generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter, magFilter: THREE.LinearFilter });
        this.shared.uRefl.value = this.reflRT.texture;
        this.shared.uReflMaxLod.value = Math.floor(Math.log2(Math.min(rw, rh))) - 1;
      }
      this.shared.uInvRes.value.set(1 / w, 1 / h);
    }
  }

  // Observer state: eye position, velocity (world frame) and view orientation (observer frame).
  setObserver(pos, vel, quat) {
    const S = this.shared, c = REL.c;
    S.uObsPos.value.copy(pos);
    S.uBeta.value.copy(vel).multiplyScalar(1 / c);
    const b2 = Math.min(S.uBeta.value.lengthSq(), 0.999999);
    S.uGamma.value = 1 / Math.sqrt(1 - b2);
    S.uC.value = c;
    this.camera.position.copy(pos); this.camera.quaternion.copy(quat); this.camera.updateMatrixWorld(true);
  }

  render(dt) {
    const r = this.renderer;
    this.time += dt;
    this.shadow.renderDynamic(r);
    if (this.q.refl && this.reflRT) {
      r.setRenderTarget(this.reflRT); r.clear(true, true, false);
      r.render(this.reflScene, this.camera);
    }
    r.setRenderTarget(this.post.sceneRT); r.clear(true, true, false);
    r.render(this.scene, this.camera);
    if (this.viewScene.children.length) { r.clearDepth(); r.render(this.viewScene, this.viewCamera); }
    r.setRenderTarget(null);
    this.post.render(dt, this.time);
  }

  // Dynamic resolution: nudge the internal scale to hold the frame-time budget.
  adapt(frameMs) {
    this.frameMs += (frameMs - this.frameMs) * 0.05;
    this._acc = (this._acc || 0) + 1;
    if (this._acc < 45) return;
    this._acc = 0;
    let s = this.dynScale;
    if (this.frameMs > 22 && s > 0.5) s = Math.max(0.5, s - 0.1);
    else if (this.frameMs < 13.5 && s < 1) s = Math.min(1, s + 0.05);
    if (s !== this.dynScale) { this.dynScale = s; this._allocate(); }
  }
}
