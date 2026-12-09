// Global-illumination bake: for every vertex of the static world, gather sky light and
// one bounce of sunlight over the hemisphere by ray tracing against the level's solids.
// Result per vertex: irradiance (rgb) and sky visibility. Also bakes a grid of ambient
// cubes for lighting moving objects.

const PI = Math.PI;

// ---------------------------------------------------------------- BVH over solids
export class Tracer {
  constructor(solids) {
    this.S = solids.filter((s) => s.bake);
    const n = this.S.length;
    this.bmin = new Float32Array(n * 3); this.bmax = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) {
      const s = this.S[i];
      const ex = Math.abs(s.c) * s.hx + Math.abs(s.s) * s.hz, ez = Math.abs(s.s) * s.hx + Math.abs(s.c) * s.hz;
      this.bmin.set([s.cx - ex, s.cy - s.hy, s.cz - ez], i * 3);
      this.bmax.set([s.cx + ex, s.cy + s.hy, s.cz + ez], i * 3);
    }
    this.order = new Int32Array(n); for (let i = 0; i < n; i++) this.order[i] = i;
    const maxNodes = Math.max(2, 2 * n);
    this.nmin = new Float32Array(maxNodes * 3); this.nmax = new Float32Array(maxNodes * 3);
    this.nleft = new Int32Array(maxNodes); this.nstart = new Int32Array(maxNodes); this.ncount = new Int32Array(maxNodes);
    this.nodes = 0;
    this._build(0, n);
    this.stack = new Int32Array(64);
    // hit record
    this.hit = -1; this.hnx = 0; this.hny = 0; this.hnz = 0;
  }

  // inner nodes: nleft = left child, nstart = right child; leaves: nleft = -1, nstart/ncount = range
  _build(start, end) {
    const id = this.nodes++;
    let mnx = Infinity, mny = Infinity, mnz = Infinity, mxx = -Infinity, mxy = -Infinity, mxz = -Infinity;
    for (let k = start; k < end; k++) {
      const i = this.order[k] * 3;
      mnx = Math.min(mnx, this.bmin[i]); mny = Math.min(mny, this.bmin[i + 1]); mnz = Math.min(mnz, this.bmin[i + 2]);
      mxx = Math.max(mxx, this.bmax[i]); mxy = Math.max(mxy, this.bmax[i + 1]); mxz = Math.max(mxz, this.bmax[i + 2]);
    }
    this.nmin.set([mnx, mny, mnz], id * 3); this.nmax.set([mxx, mxy, mxz], id * 3);
    const count = end - start;
    if (count <= 3) { this.nleft[id] = -1; this.nstart[id] = start; this.ncount[id] = count; return id; }
    const ex = mxx - mnx, ey = mxy - mny, ez = mxz - mnz;
    const ax = ex > ey && ex > ez ? 0 : ey > ez ? 1 : 2;
    const sub = Array.from(this.order.subarray(start, end));
    sub.sort((a, b) => (this.bmin[a * 3 + ax] + this.bmax[a * 3 + ax]) - (this.bmin[b * 3 + ax] + this.bmax[b * 3 + ax]));
    this.order.set(sub, start);
    const mid = (start + end) >> 1;
    this.ncount[id] = 0;
    this.nleft[id] = this._build(start, mid);
    this.nstart[id] = this._build(mid, end);
    return id;
  }

  // Closest hit along the ray, up to tmax. Returns t (Infinity if none); fills this.hit (solid index
  // into this.S, or -2 for the ground plane) and the hit normal. A ray starting inside a solid returns 0.
  trace(ox, oy, oz, dx, dy, dz, tmax, anyHit) {
    let best = tmax; this.hit = -1;
    // ground plane y = 0
    if (dy < -1e-6 && oy > 0) {
      const t = -oy / dy;
      if (t < best) { best = t; this.hit = -2; this.hnx = 0; this.hny = 1; this.hnz = 0; if (anyHit) return best; }
    }
    const idx = 1 / dx, idy = 1 / dy, idz = 1 / dz;
    const stack = this.stack; let sp = 0; stack[sp++] = 0;
    const nmin = this.nmin, nmax = this.nmax;
    while (sp > 0) {
      const id = stack[--sp];
      const b = id * 3;
      let t0 = (nmin[b] - ox) * idx, t1 = (nmax[b] - ox) * idx;
      let tn = Math.min(t0, t1), tf = Math.max(t0, t1);
      t0 = (nmin[b + 1] - oy) * idy; t1 = (nmax[b + 1] - oy) * idy;
      tn = Math.max(tn, Math.min(t0, t1)); tf = Math.min(tf, Math.max(t0, t1));
      t0 = (nmin[b + 2] - oz) * idz; t1 = (nmax[b + 2] - oz) * idz;
      tn = Math.max(tn, Math.min(t0, t1)); tf = Math.min(tf, Math.max(t0, t1));
      if (!(tf >= Math.max(tn, 0)) || tn >= best) continue;
      if (this.nleft[id] >= 0) {
        stack[sp++] = this.nleft[id]; stack[sp++] = this.nstart[id];
        continue;
      }
      const s0 = this.nstart[id], s1 = s0 + this.ncount[id];
      for (let k = s0; k < s1; k++) {
        const si = this.order[k], s = this.S[si];
        // ray in the solid's local frame
        const rx = ox - s.cx, ry = oy - s.cy, rz = oz - s.cz;
        const lx = rx * s.c - rz * s.s, lz = rx * s.s + rz * s.c;
        const ldx = dx * s.c - dz * s.s, ldz = dx * s.s + dz * s.c;
        let t = Infinity, nx = 0, ny = 0, nz = 0;
        if (s.kind === 0) {
          let a0 = (-s.hx - lx) / ldx, a1 = (s.hx - lx) / ldx; if (a0 > a1) { const q = a0; a0 = a1; a1 = q; }
          let b0 = (-s.hy - ry) / dy, b1 = (s.hy - ry) / dy; if (b0 > b1) { const q = b0; b0 = b1; b1 = q; }
          let c0 = (-s.hz - lz) / ldz, c1 = (s.hz - lz) / ldz; if (c0 > c1) { const q = c0; c0 = c1; c1 = q; }
          const near = Math.max(a0, b0, c0), far = Math.min(a1, b1, c1);
          if (!(far >= near) || far < 0) continue;
          if (near <= 0) { t = 0; }
          else {
            t = near;
            if (near === a0) nx = ldx > 0 ? -1 : 1; else if (near === b0) ny = dy > 0 ? -1 : 1; else nz = ldz > 0 ? -1 : 1;
          }
        } else {
          // vertical cylinder
          const A = ldx * ldx + ldz * ldz, B = lx * ldx + lz * ldz, C = lx * lx + lz * lz - s.r * s.r;
          let near = -Infinity, far = Infinity;
          if (A > 1e-12) {
            const disc = B * B - A * C; if (disc < 0) continue;
            const sq = Math.sqrt(disc); near = (-B - sq) / A; far = (-B + sq) / A;
          } else if (C > 0) continue;
          let b0 = (-s.hy - ry) / dy, b1 = (s.hy - ry) / dy; if (b0 > b1) { const q = b0; b0 = b1; b1 = q; }
          const side = near >= b0;
          near = Math.max(near, b0); far = Math.min(far, b1);
          if (!(far >= near) || far < 0) continue;
          if (near <= 0) t = 0;
          else {
            t = near;
            if (side) { nx = (lx + ldx * t) / s.r; nz = (lz + ldz * t) / s.r; } else ny = dy > 0 ? -1 : 1;
          }
        }
        if (t < best) {
          best = t; this.hit = si;
          this.hnx = nx * s.c + nz * s.s; this.hny = ny; this.hnz = -nx * s.s + nz * s.c;
          if (anyHit) return best;
        }
      }
    }
    return this.hit === -1 ? Infinity : best;
  }
}

// ---------------------------------------------------------------- sampling
function hemisphereSet(n) {
  // cosine-weighted directions in tangent space (z = normal), golden-angle spiral
  const out = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) {
    const u = (i + 0.5) / n, r = Math.sqrt(u), th = i * 2.399963229728653;
    out[i * 3] = r * Math.cos(th); out[i * 3 + 1] = r * Math.sin(th); out[i * 3 + 2] = Math.sqrt(1 - u);
  }
  return out;
}

// Sky radiance lookup from a small equirectangular float image (rgb, row 0 = zenith).
export function makeSky(data, w, h) {
  return (dx, dy, dz, out) => {
    const l = Math.hypot(dx, dy, dz);
    const v = Math.acos(Math.max(-1, Math.min(1, dy / l))) / PI;
    let u = Math.atan2(dz, dx) / (2 * PI); u -= Math.floor(u);
    const i = Math.min(w - 1, Math.floor(u * w)), j = Math.min(h - 1, Math.floor(v * h));
    const o = (j * w + i) * 3;
    out[0] = data[o]; out[1] = data[o + 1]; out[2] = data[o + 2];
  };
}

// Gather irradiance at a point with normal n. Returns false if the point is buried in geometry.
function makeShader(tracer, env, sky) {
  const [sx, sy, sz] = env.sunDir, sunE = env.sunE, amb = env.ambientE, gAlb = env.groundAlbedo;
  const S = tracer.S, sk = [0, 0, 0];
  return (dirs, n, ox, oy, oz, nx, ny, nz, out) => {
    let tx, ty, tz;
    if (Math.abs(ny) < 0.99) { const l = Math.hypot(nz, nx); tx = nz / l; ty = 0; tz = -nx / l; } else { tx = 1; ty = 0; tz = 0; }
    const bx = ny * tz - nz * ty, by = nz * tx - nx * tz, bz = nx * ty - ny * tx;
    let r = 0, g = 0, b = 0, vis = 0, inside = 0;
    for (let k = 0; k < n; k++) {
      const a = dirs[k * 3], c = dirs[k * 3 + 1], d = dirs[k * 3 + 2];
      const dx = tx * a + bx * c + nx * d + 1e-9, dy = ty * a + by * c + ny * d + 1e-9, dz = tz * a + bz * c + nz * d + 1e-9;
      const t = tracer.trace(ox, oy, oz, dx, dy, dz, 400, false);
      if (t === Infinity) { sky(dx, dy, dz, sk); r += sk[0]; g += sk[1]; b += sk[2]; vis++; continue; }
      if (t === 0) { inside++; continue; }
      const hi = tracer.hit;
      const alb = hi === -2 ? gAlb : S[hi].albedo;
      const hnx = tracer.hnx, hny = tracer.hny, hnz = tracer.hnz;
      const ndl = hnx * sx + hny * sy + hnz * sz;
      let er = amb[0] * 0.45, eg = amb[1] * 0.45, eb = amb[2] * 0.45;
      if (ndl > 0 && tracer.trace(ox + dx * t + hnx * 0.02, oy + dy * t + hny * 0.02, oz + dz * t + hnz * 0.02, sx, sy, sz, 400, true) === Infinity) {
        er += sunE[0] * ndl; eg += sunE[1] * ndl; eb += sunE[2] * ndl;
      }
      r += (alb[0] * er) / PI; g += (alb[1] * eg) / PI; b += (alb[2] * eb) / PI;
    }
    const w = PI / n;
    out[0] = r * w; out[1] = g * w; out[2] = b * w; out[3] = vis / n;
    return inside < n * 0.6;
  };
}

// Bake faces [f0, f1). `faces` is a flat Int32Array of (start, nu, nv). Writes into gi (4 floats per
// vertex, indexed relative to vBase). env: { skyData, skyW, skyH, sunDir, sunE, groundAlbedo, ambientE }.
export function bakeFaces(pos, nrm, faces, solids, env, f0, f1, gi, vBase, rays = 32) {
  const tracer = new Tracer(solids);
  const shade = makeShader(tracer, env, makeSky(env.skyData, env.skyW, env.skyH));
  const set = hemisphereSet(rays);
  const tmp = [0, 0, 0, 0];
  for (let fi = f0; fi < f1; fi++) {
    const start = faces[fi * 3], nu = faces[fi * 3 + 1], nv = faces[fi * 3 + 2];
    const w = nu + 1, cnt = w * (nv + 1);
    const valid = new Uint8Array(cnt);
    let cx = 0, cy = 0, cz = 0;
    for (let i = 0; i < cnt; i++) { const v = (start + i) * 3; cx += pos[v]; cy += pos[v + 1]; cz += pos[v + 2]; }
    cx /= cnt; cy /= cnt; cz /= cnt;
    for (let i = 0; i < cnt; i++) {
      const vi = start + i, v = vi * 3, o = (vi - vBase) * 4;
      const nx = nrm[v], ny = nrm[v + 1], nz = nrm[v + 2];
      let px = pos[v], py = pos[v + 1], pz = pos[v + 2];
      // pull the sample point slightly towards the face centre so vertices on shared edges
      // do not start exactly inside the neighbouring geometry
      const ddx = cx - px, ddy = cy - py, ddz = cz - pz, dl = Math.hypot(ddx, ddy, ddz);
      if (dl > 1e-5) { const k = Math.min(0.04, dl * 0.5) / dl; px += ddx * k; py += ddy * k; pz += ddz * k; }
      valid[i] = shade(set, rays, px + nx * 0.025, Math.max(py + ny * 0.025, 0.004), pz + nz * 0.025, nx, ny, nz, tmp) ? 1 : 0;
      gi[o] = tmp[0]; gi[o + 1] = tmp[1]; gi[o + 2] = tmp[2]; gi[o + 3] = tmp[3];
    }
    // fill vertices buried in other geometry from valid neighbours (a few dilation passes)
    for (let pass = 0; pass < 8; pass++) {
      let changed = false;
      const snap = valid.slice();
      for (let j = 0; j <= nv; j++) for (let i = 0; i <= nu; i++) {
        const li = j * w + i; if (snap[li]) continue;
        let r = 0, g = 0, b = 0, a = 0, n = 0;
        for (let q = 0; q < 4; q++) {
          const ii = i + (q === 0 ? 1 : q === 1 ? -1 : 0), jj = j + (q === 2 ? 1 : q === 3 ? -1 : 0);
          if (ii < 0 || jj < 0 || ii > nu || jj > nv) continue;
          const lj = jj * w + ii; if (!snap[lj]) continue;
          const o = (start + lj - vBase) * 4; r += gi[o]; g += gi[o + 1]; b += gi[o + 2]; a += gi[o + 3]; n++;
        }
        if (n) { const o = (start + li - vBase) * 4; gi[o] = (r / n) * 0.85; gi[o + 1] = (g / n) * 0.85; gi[o + 2] = (b / n) * 0.85; gi[o + 3] = (a / n) * 0.85; valid[li] = 1; changed = true; }
      }
      if (!changed) break;
    }
  }
}

// Ambient cubes (6 directions x rgb) on a coarse grid, for lighting moving objects.
export function bakeProbes(solids, env, bounds) {
  const tracer = new Tracer(solids);
  const shade = makeShader(tracer, env, makeSky(env.skyData, env.skyW, env.skyH));
  const cell = 4, heights = [1.4, 5.5], b = bounds;
  const gx = Math.ceil((b.x1 - b.x0) / cell) + 1, gz = Math.ceil((b.z1 - b.z0) / cell) + 1;
  const data = new Float32Array(gx * gz * heights.length * 18);
  const set = hemisphereSet(24), tmp = [0, 0, 0, 0];
  const AX = [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]];
  for (let h = 0; h < heights.length; h++) for (let j = 0; j < gz; j++) for (let i = 0; i < gx; i++) {
    const o = ((h * gz + j) * gx + i) * 18;
    const px = Math.min(b.x1 - 0.5, Math.max(b.x0 + 0.5, b.x0 + i * cell)), pz = Math.min(b.z1 - 0.5, Math.max(b.z0 + 0.5, b.z0 + j * cell));
    for (let a = 0; a < 6; a++) {
      shade(set, 24, px, heights[h], pz, AX[a][0], AX[a][1], AX[a][2], tmp);
      data[o + a * 3] = tmp[0]; data[o + a * 3 + 1] = tmp[1]; data[o + a * 3 + 2] = tmp[2];
    }
  }
  return { data, gx, gz, cell, heights, x0: b.x0, z0: b.z0 };
}

export function flattenFaces(faces) {
  const out = new Int32Array(faces.length * 3);
  faces.forEach((f, i) => { out[i * 3] = f.start; out[i * 3 + 1] = f.nu; out[i * 3 + 2] = f.nv; });
  return out;
}

// Orchestrates the bake across web workers (falls back to the calling thread).
// workerSrc: source text of the bundled worker script, or null.
export async function bakeGI(geo, env, { rays = 32, workerSrc = null, onProgress = () => {} } = {}) {
  const N = geo.position.length / 3;
  const gi = new Float32Array(N * 4);
  const faces = flattenFaces(geo.faces);
  const nf = geo.faces.length;
  const solids = geo.solids.filter((s) => s.bake);
  let workers = 0;
  if (workerSrc && typeof Worker !== 'undefined') workers = Math.max(1, Math.min(8, (navigator.hardwareConcurrency || 4) - 1));
  let done = false;
  if (workers > 0) {
    try {
      const url = URL.createObjectURL(new Blob([workerSrc], { type: 'text/javascript' }));
      // split faces into chunks of roughly equal vertex count; more chunks than workers for balance
      const chunks = []; const per = Math.ceil(N / (workers * 6)); let f0 = 0, acc = 0;
      for (let f = 0; f < nf; f++) {
        acc += (faces[f * 3 + 1] + 1) * (faces[f * 3 + 2] + 1);
        if (acc >= per || f === nf - 1) { chunks.push([f0, f + 1]); f0 = f + 1; acc = 0; }
      }
      let next = 0, finished = 0;
      await new Promise((resolve, reject) => {
        let live = 0;
        const spawn = () => {
          const w = new Worker(url); live++;
          w.onerror = (e) => reject(new Error('bake worker: ' + e.message));
          w.onmessage = (ev) => {
            const m = ev.data;
            if (m.type === 'ready') { feed(w); return; }
            gi.set(m.gi, m.vBase * 4);
            finished++; onProgress(finished / chunks.length);
            feed(w);
          };
          w.postMessage({ type: 'init', position: geo.position, normal: geo.normal, faces, solids, env, rays });
        };
        const feed = (w) => {
          if (next >= chunks.length) { w.terminate(); if (--live === 0) resolve(); return; }
          const [a, b] = chunks[next++]; w.postMessage({ type: 'job', f0: a, f1: b });
        };
        for (let i = 0; i < workers; i++) spawn();
      });
      URL.revokeObjectURL(url);
      done = true;
    } catch (e) { console.warn('worker bake failed, falling back', e); }
  }
  if (!done) {
    const step = 96;
    for (let f = 0; f < nf; f += step) {
      bakeFaces(geo.position, geo.normal, faces, solids, env, f, Math.min(nf, f + step), gi, 0, rays);
      onProgress(Math.min(1, (f + step) / nf));
      await new Promise((r) => setTimeout(r, 0));
    }
  }
  const probes = bakeProbes(solids, env, geo.info.bounds);
  return { gi, probes };
}

// Nearest lookup of the ambient cube at a position. Fills 18 floats (6 directions x rgb).
export function sampleProbe(p, x, y, z, out) {
  const i = Math.max(0, Math.min(p.gx - 1, Math.round((x - p.x0) / p.cell)));
  const j = Math.max(0, Math.min(p.gz - 1, Math.round((z - p.z0) / p.cell)));
  const h = y > (p.heights[0] + p.heights[1]) / 2 ? 1 : 0;
  const o = ((h * p.gz + j) * p.gx + i) * 18;
  for (let k = 0; k < 18; k++) out[k] = p.data[o + k];
  return out;
}
