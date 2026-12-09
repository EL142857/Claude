import test from 'node:test';
import assert from 'node:assert/strict';
import { buildMap } from '../src/world/map.js';
import { bakeGI, Tracer } from '../src/world/bake.js';

test('map builds, triangles face their normals, bake runs', async () => {
  const t0 = performance.now();
  const geo = buildMap();
  const N = geo.position.length / 3;
  console.log('verts', N, 'tris', geo.index.length / 3, 'solids', geo.solids.length, 'faces', geo.faces.length, 'build ms', (performance.now() - t0).toFixed(0));
  assert.ok(N > 10000);
  // winding check
  let bad = 0;
  const p = geo.position, n = geo.normal, ix = geo.index;
  for (let i = 0; i < ix.length; i += 3) {
    const a = ix[i] * 3, b = ix[i + 1] * 3, c = ix[i + 2] * 3;
    const ux = p[b] - p[a], uy = p[b + 1] - p[a + 1], uz = p[b + 2] - p[a + 2], vx = p[c] - p[a], vy = p[c + 1] - p[a + 1], vz = p[c + 2] - p[a + 2];
    const d = (uy * vz - uz * vy) * n[a] + (uz * vx - ux * vz) * n[a + 1] + (ux * vy - uy * vx) * n[a + 2];
    if (d < -1e-9) bad++;
  }
  assert.equal(bad, 0);
  // tracer sanity: ray straight down from above the yard hits the ground
  const tr = new Tracer(geo.solids);
  assert.ok(Math.abs(tr.trace(0, 5, 0, 1e-9, -1, 1e-9, 100, false) - 5) < 1e-3);
  // ray north from the avenue hits the warehouse facade near z=-45
  const t = tr.trace(-75, 3, 0, 1e-9, 1e-9, -1, 400, false);
  assert.ok(t > 44 && t < 45.6, 'facade t=' + t);
  const t1 = performance.now();
  const env = { skyData: new Float32Array(64 * 32 * 3).fill(0.7), skyW: 64, skyH: 32, sunDir: [-0.55, 0.48, 0.68].map((v) => v / 0.9976), sunE: [10, 8, 6], groundAlbedo: [0.07, 0.07, 0.07], ambientE: [1.5, 2.2, 3.1] };
  const res = await bakeGI(geo, env, { rays: 32 });
  // every vertex must belong to exactly one face grid
  let covered = 0; for (const f of geo.faces) covered += (f.nu + 1) * (f.nv + 1);
  assert.equal(covered, N);
  console.log('bake ms', (performance.now() - t1).toFixed(0));
  let mn = Infinity, mx = 0, nan = 0;
  for (let i = 0; i < res.gi.length; i++) { const v = res.gi[i]; if (!(v === v)) nan++; mn = Math.min(mn, v); mx = Math.max(mx, v); }
  console.log('gi range', mn, mx, 'nan', nan);
  assert.equal(nan, 0);
});
