// The facility modelled in Blender: loading, tessellation and the indoor light bake.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { loadLab } from '../src/lab/level.js';
import { MATERIALS } from '../src/render/materials.glsl.js';
import { Tracer, bakeFaces, flattenFaces, bakeVolume, volumeLookup } from '../src/world/bake.js';

const meta = readFileSync(new URL('../assets/lab.json', import.meta.url), 'utf8');
const bin = readFileSync(new URL('../assets/lab.bin', import.meta.url));
const EDGE = 0.9;
const lab = loadLab(meta, bin.buffer.slice(bin.byteOffset, bin.byteOffset + bin.byteLength), { edge: EDGE });

test('level loads with every material known to the engine', () => {
  assert.ok(lab.position.length / 3 > 100000);
  for (const name of lab.materials) assert.ok(MATERIALS.some((m) => m.name === name), name);
  for (const k of ['doorleaf', 'canister', 'ring', 'beam', 'shutter']) assert.ok(lab.props[k].index.length > 0, k);
  assert.equal(lab.info.doors.length, 9);
  assert.equal(lab.info.lamps.length, 4);
});

test('tessellation: no edge left much longer than the limit, no degenerate triangles', () => {
  const p = lab.position, ix = lab.index;
  let worst = 0, degenerate = 0;
  for (let t = 0; t < ix.length; t += 3) {
    const v = [ix[t], ix[t + 1], ix[t + 2]];
    if (v[0] === v[1] || v[1] === v[2] || v[0] === v[2]) degenerate++;
    for (let k = 0; k < 3; k++) {
      const a = v[k] * 3, b = v[(k + 1) % 3] * 3;
      worst = Math.max(worst, Math.hypot(p[a] - p[b], p[a + 1] - p[b + 1], p[a + 2] - p[b + 2]));
    }
  }
  assert.equal(degenerate, 0);
  assert.ok(worst < EDGE * 1.6, `longest edge ${worst.toFixed(2)} m`);   // ladder rungs may exceed the limit a little
});

test('tessellation is watertight: an edge is cut the same way from both sides', () => {
  // every vertex that lies on the interior of a long original edge must exist in both neighbours;
  // equivalently, the set of positions on the floor/track seam (y = 0.012, z = 1.8) is a regular dyadic set
  const p = lab.position, xs = new Set();
  for (let i = 0; i < p.length; i += 3) if (Math.abs(p[i + 1] - 0.012) < 1e-4 && Math.abs(p[i + 2] - 1.8) < 1e-4 && p[i] >= 0 && p[i] <= 144) xs.add(Math.round(p[i] * 1000));
  const list = [...xs].sort((a, b) => a - b);
  const gaps = list.slice(1).map((x, i) => x - list[i]);
  assert.ok(list.length > 100);
  assert.ok(Math.max(...gaps) - Math.min(...gaps) <= 1, 'uneven cuts along a shared edge (mm): ' + [...new Set(gaps)].join(','));
});

test('paint colours survive the trip from Blender', () => {
  const track = MATERIALS.findIndex((m) => m.name === 'track');
  let n = 0, r = 0, g = 0, b = 0;
  for (let i = 0; i < lab.mat.length; i++) if (lab.mat[i] === track && lab.tint[i * 3] > lab.tint[i * 3 + 2] * 3) { n++; r += lab.tint[i * 3]; g += lab.tint[i * 3 + 1]; b += lab.tint[i * 3 + 2]; }
  assert.ok(n > 1000);
  assert.ok(Math.abs(r / n - 0.40) < 0.01 && Math.abs(g / n - 0.105) < 0.01 && Math.abs(b / n - 0.045) < 0.01);
});

const sky = { skyData: new Float32Array(3 * 8 * 4).fill(1), skyW: 8, skyH: 4, sunDir: [0.35, 0.85, 0.3].map((v) => v / Math.hypot(0.35, 0.85, 0.3)), sunE: [20, 19, 17], groundAlbedo: [0.3, 0.3, 0.29], ambientE: [1.5, 1.5, 1.5], indoor: {}, aoDist: 1.2 };

test('luminaires light the floor under them; a sealed room without one stays dark', () => {
  const solids = lab.solids.filter((s) => s.bake);
  const emitters = solids.filter((s) => s.emit);
  assert.ok(emitters.length >= 40);
  const e = emitters.find((s) => s.cy > 6);                                   // a hall ceiling panel
  const pos = new Float32Array([e.cx, 0.03, e.cz]), nrm = new Float32Array([0, 1, 0]), gi = new Float32Array(4);
  bakeFaces(pos, nrm, flattenFaces([{ start: 0, nu: 0, nv: -1 }]), solids, sky, 0, 1, gi, 0, 16);
  assert.ok(gi[0] > 1.5 && gi[3] >= 0, 'irradiance under a panel: ' + gi[0]);
  const dark = solids.filter((s) => !s.emit);
  const gi2 = new Float32Array(4);
  bakeFaces(new Float32Array([-9, 0.03, 0]), nrm, flattenFaces([{ start: 0, nu: 0, nv: -1 }]), dark, { ...sky, ambientE: [0, 0, 0] }, 0, 1, gi2, 0, 16);
  assert.ok(gi2[0] < gi[0] * 0.1, 'lobby without its lights: ' + gi2[0]);
});

test('irradiance volume: filled inside the halls, empty outside the building', async () => {
  const solids = lab.solids.filter((s) => s.bake);
  const b = { x0: 0, x1: 36, z0: -8, z1: 16 };
  const vol = await bakeVolume(solids, sky, b, { cell: 4, heights: [1.2], boxes: lab.info.probes, passes: 2, rays: 8 });
  const out = [0, 0, 0];
  assert.ok(volumeLookup(vol, 20, 1.2, 0, 0, 1, 0, out) && out[0] > 0.5, 'inside hall 01');
  assert.equal(volumeLookup(vol, 20, 1.2, 12, 0, 1, 0, out), false, 'between the halls');
});

test('a ray cannot leave a hall except through a skylight', () => {
  const tr = new Tracer(lab.solids.filter((s) => s.bake));
  let escaped = 0;
  for (let i = 0; i < 400; i++) {
    const a = i * 2.399963, y = 0.05 + 0.9 * ((i * 0.618) % 1), r = Math.sqrt(1 - y * y);
    const x = 2 + (i % 8);                                                     // bay 0 of hall 01 has no skylight
    if (tr.trace(x, 1.5, 0, r * Math.cos(a) * 0.2, y, r * Math.sin(a) * 0.2, 400, false) === Infinity) escaped++;
  }
  assert.equal(escaped, 0);
});
