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

// Luminaires: solids with an `emit` radiance. Each is sampled as a rectangle on its thinnest axis.
function makeEmitters(S) {
  const out = [];
  for (const s of S) {
    if (!s.emit) continue;
    const thin = s.hy <= s.hx && s.hy <= s.hz ? 1 : s.hx <= s.hz ? 0 : 2;
    const ext = [s.hx, s.hy, s.hz], cen = [s.cx, s.cy, s.cz];
    const ua = thin === 0 ? 2 : 0, va = thin === 1 ? 2 : 1;
    const nu = Math.min(4, Math.max(1, Math.round((2 * ext[ua]) / 1.5))), nv = Math.min(4, Math.max(1, Math.round((2 * ext[va]) / 1.5)));
    const pts = [];
    for (let i = 0; i < nu; i++) for (let j = 0; j < nv; j++) {
      const q = cen.slice();
      q[ua] += ((i + 0.5) / nu * 2 - 1) * ext[ua]; q[va] += ((j + 0.5) / nv * 2 - 1) * ext[va];
      pts.push(q);
    }
    const n = [0, 0, 0]; n[thin] = 1;
    out.push({ cx: s.cx, cy: s.cy, cz: s.cz, n, thin, half: ext[thin], pts, dA: (4 * ext[ua] * ext[va]) / pts.length, emit: s.emit, range2: 30 * 30 });
  }
  return out;
}

// Irradiance-volume lookup (ambient cubes on a grid): irradiance on a surface with normal n near (x, y, z).
export function volumeLookup(v, x, y, z, nx, ny, nz, out) {
  const i = Math.max(0, Math.min(v.gx - 1, Math.round((x - v.x0) / v.cell)));
  const j = Math.max(0, Math.min(v.gz - 1, Math.round((z - v.z0) / v.cell)));
  const H = v.heights; let h = 0, bd = Infinity;
  for (let k = 0; k < H.length; k++) { const d = Math.abs(H[k] - y); if (d < bd) { bd = d; h = k; } }
  let o = ((h * v.gz + j) * v.gx + i) * 18;
  for (let k = h - 1; v.data[o] < 0 && k >= 0; k--) o = ((k * v.gz + j) * v.gx + i) * 18;
  const d = v.data;
  if (d[o] < 0) return false;
  const ax = nx * nx, ay = ny * ny, az = nz * nz;
  const px = o + (nx > 0 ? 0 : 3), py = o + (ny > 0 ? 6 : 9), pz = o + (nz > 0 ? 12 : 15);
  out[0] = ax * d[px] + ay * d[py] + az * d[pz];
  out[1] = ax * d[px + 1] + ay * d[py + 1] + az * d[pz + 1];
  out[2] = ax * d[px + 2] + ay * d[py + 2] + az * d[pz + 2];
  return true;
}

// Gather irradiance at a point with normal n. Returns false if the point is buried in geometry.
// Outdoors: sky + one bounce of sun. Indoors (env.volume / env.aoDist / emissive solids): direct light from
// luminaires by explicit sampling, sky through openings, and bounces read from the irradiance volume.
function makeShader(tracer, env, sky) {
  const [sx, sy, sz] = env.sunDir, sunE = env.sunE, amb = env.ambientE, gAlb = env.groundAlbedo;
  const S = tracer.S, sk = [0, 0, 0], ev = [0, 0, 0];
  const EM = makeEmitters(S), aoD = env.aoDist || 0, indoor = !!env.indoor;
  return (dirs, n, ox, oy, oz, nx, ny, nz, out) => {
    const vol = env.volume || null;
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
      if (aoD && t > aoD) vis++;
      const hi = tracer.hit;
      if (hi >= 0 && S[hi].emit) continue;              // luminaires are sampled explicitly below
      const alb = hi === -2 ? gAlb : S[hi].albedo;
      const hnx = tracer.hnx, hny = tracer.hny, hnz = tracer.hnz;
      const hx = ox + dx * t, hy = oy + dy * t, hz = oz + dz * t;
      const ndl = hnx * sx + hny * sy + hnz * sz;
      let er, eg, eb;
      if (indoor) {
        if (vol && volumeLookup(vol, hx + hnx * 1.1, hy + hny * 1.1, hz + hnz * 1.1, hnx, hny, hnz, ev)) { er = ev[0]; eg = ev[1]; eb = ev[2]; }
        else { er = amb[0]; eg = amb[1]; eb = amb[2]; }
      } else { er = amb[0] * 0.45; eg = amb[1] * 0.45; eb = amb[2] * 0.45; }
      if (ndl > 0 && tracer.trace(hx + hnx * 0.02, hy + hny * 0.02, hz + hnz * 0.02, sx, sy, sz, 400, true) === Infinity) {
        er += sunE[0] * ndl; eg += sunE[1] * ndl; eb += sunE[2] * ndl;
      }
      r += (alb[0] * er) / PI; g += (alb[1] * eg) / PI; b += (alb[2] * eb) / PI;
    }
    const w = PI / n;
    r *= w; g *= w; b *= w;
    for (let e = 0; e < EM.length; e++) {
      const E = EM[e];
      const cdx = E.cx - ox, cdy = E.cy - oy, cdz = E.cz - oz;
      if (cdx * cdx + cdy * cdy + cdz * cdz > E.range2) continue;
      const pts = E.pts, en = E.n;
      for (let q = 0; q < pts.length; q++) {
        let dx = pts[q][0] - ox, dy = pts[q][1] - oy, dz = pts[q][2] - oz;
        const side = dx * en[0] + dy * en[1] + dz * en[2] > 0 ? -1 : 1;      // sample the face that looks at us
        dx += en[0] * side * (E.half + 0.01); dy += en[1] * side * (E.half + 0.01); dz += en[2] * side * (E.half + 0.01);
        const d2 = dx * dx + dy * dy + dz * dz, d = Math.sqrt(d2);
        const cosS = (nx * dx + ny * dy + nz * dz) / d; if (cosS <= 0) continue;
        const cosE = Math.abs(en[0] * dx + en[1] * dy + en[2] * dz) / d;
        if (tracer.trace(ox, oy, oz, dx / d, dy / d, dz / d, d - 0.02, true) !== Infinity) continue;
        const f = (cosS * cosE * E.dA) / Math.max(d2, 0.5);
        r += E.emit[0] * f; g += E.emit[1] * f; b += E.emit[2] * f;
      }
    }
    out[0] = r; out[1] = g; out[2] = b; out[3] = vis / n;
    return inside < n * 0.6;
  };
}

export const faceCount = (nu, nv) => (nv < 0 ? nu + 1 : (nu + 1) * (nv + 1));

// Bake faces [f0, f1). `faces` is a flat Int32Array of (start, nu, nv). Writes into gi (4 floats per
// vertex, indexed relative to vBase). env: { skyData, skyW, skyH, sunDir, sunE, groundAlbedo, ambientE }.
export function bakeFaces(pos, nrm, faces, solids, env, f0, f1, gi, vBase, rays = 32) {
  const tracer = new Tracer(solids);
  const shade = makeShader(tracer, env, makeSky(env.skyData, env.skyW, env.skyH));
  const set = hemisphereSet(rays);
  const tmp = [0, 0, 0, 0];
  for (let fi = f0; fi < f1; fi++) {
    const start = faces[fi * 3], nu = faces[fi * 3 + 1], nv = faces[fi * 3 + 2];
    if (nv < 0) {
      // loose vertices (arbitrary meshes): positions are pre-offset sample points; buried ones are flagged for the caller
      for (let i = 0; i <= nu; i++) {
        const vi = start + i, v = vi * 3, o = (vi - vBase) * 4;
        const ok = shade(set, rays, pos[v], Math.max(pos[v + 1], 0.004), pos[v + 2], nrm[v], nrm[v + 1], nrm[v + 2], tmp);
        gi[o] = tmp[0]; gi[o + 1] = tmp[1]; gi[o + 2] = tmp[2]; gi[o + 3] = ok ? tmp[3] : -1;
      }
      continue;
    }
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

// Indoor irradiance volume: ambient cubes on a grid, restricted to the given boxes. Each pass adds a bounce.
export async function bakeVolume(solids, env, bounds, { cell = 2.5, heights = [1.2, 3.4, 5.8], boxes = [], passes = 3, rays = 12, onProgress = () => {} } = {}) {
  const tracer = new Tracer(solids);
  const b = bounds;
  const gx = Math.ceil((b.x1 - b.x0) / cell) + 1, gz = Math.ceil((b.z1 - b.z0) / cell) + 1;
  const mk = () => new Float32Array(gx * gz * heights.length * 18).fill(-1);
  const set = hemisphereSet(rays), tmp = [0, 0, 0, 0];
  const AX = [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]];
  const pts = [];
  for (let h = 0; h < heights.length; h++) for (let j = 0; j < gz; j++) for (let i = 0; i < gx; i++) {
    const x = b.x0 + i * cell, y = heights[h], z = b.z0 + j * cell;
    if (!boxes.some((q) => x > q.min[0] + 0.3 && x < q.max[0] - 0.3 && y > q.min[1] && y < q.max[1] - 0.2 && z > q.min[2] + 0.3 && z < q.max[2] - 0.3)) continue;
    if (tracer.trace(x, y, z, 0.31, 0.9, 0.3, 50, false) === 0) continue;      // inside a solid
    pts.push([((h * gz + j) * gx + i) * 18, x, y, z]);
  }
  let prev = null;
  const lenv = { ...env, volume: null };
  for (let pass = 0; pass < passes; pass++) {
    lenv.volume = prev ? { data: prev, gx, gz, cell, heights, x0: b.x0, z0: b.z0 } : null;
    const shade = makeShader(tracer, lenv, makeSky(env.skyData, env.skyW, env.skyH));
    const data = mk();
    for (let k = 0; k < pts.length; k++) {
      const [o, x, y, z] = pts[k];
      for (let a = 0; a < 6; a++) {
        shade(set, rays, x, y, z, AX[a][0], AX[a][1], AX[a][2], tmp);
        data[o + a * 3] = tmp[0]; data[o + a * 3 + 1] = tmp[1]; data[o + a * 3 + 2] = tmp[2];
      }
      if (k % 400 === 399) { onProgress((pass + k / pts.length) / passes); await new Promise((r) => setTimeout(r, 0)); }
    }
    prev = data;
  }
  return { data: prev, gx, gz, cell, heights, x0: b.x0, z0: b.z0 };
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
  // indoor levels: an irradiance volume supplies the bounces (and lights moving objects afterwards)
  if (env.indoor) {
    const volume = await bakeVolume(geo.solids.filter((s) => s.bake), env, geo.info.bounds, { ...env.indoor, onProgress: (f) => onProgress(f * 0.2) });
    env = { ...env, volume };
    const outer = onProgress; onProgress = (f) => outer(0.2 + f * 0.8);
  }
  const position = geo.sample || geo.position;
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
        acc += faceCount(faces[f * 3 + 1], faces[f * 3 + 2]);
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
          w.postMessage({ type: 'init', position, normal: geo.normal, faces, solids, env, rays });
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
      bakeFaces(position, geo.normal, faces, solids, env, f, Math.min(nf, f + step), gi, 0, rays);
      onProgress(Math.min(1, (f + step) / nf));
      await new Promise((r) => setTimeout(r, 0));
    }
  }
  if (geo.sample) fillLoose(gi, geo.index);
  const probes = env.volume || bakeProbes(solids, env, geo.info.bounds);
  return { gi, probes };
}

// Vertices that were buried in geometry (alpha < 0) take the mean of their valid triangle neighbours.
function fillLoose(gi, index) {
  const n = gi.length / 4;
  for (let pass = 0; pass < 6; pass++) {
    const acc = new Float32Array(n * 5); let changed = false;
    for (let t = 0; t < index.length; t += 3) {
      for (let k = 0; k < 3; k++) {
        const v = index[t + k]; if (gi[v * 4 + 3] >= 0) continue;
        for (let q = 1; q < 3; q++) {
          const u = index[t + (k + q) % 3]; if (gi[u * 4 + 3] < 0) continue;
          acc[v * 5] += gi[u * 4]; acc[v * 5 + 1] += gi[u * 4 + 1]; acc[v * 5 + 2] += gi[u * 4 + 2]; acc[v * 5 + 3] += gi[u * 4 + 3]; acc[v * 5 + 4]++;
        }
      }
    }
    for (let v = 0; v < n; v++) {
      const c = acc[v * 5 + 4]; if (!c) continue;
      gi[v * 4] = (acc[v * 5] / c) * 0.9; gi[v * 4 + 1] = (acc[v * 5 + 1] / c) * 0.9; gi[v * 4 + 2] = (acc[v * 5 + 2] / c) * 0.9; gi[v * 4 + 3] = (acc[v * 5 + 3] / c) * 0.9;
      changed = true;
    }
    if (!changed) break;
  }
  for (let v = 0; v < n; v++) if (gi[v * 4 + 3] < 0) { gi[v * 4] = gi[v * 4 + 1] = gi[v * 4 + 2] = 0.05; gi[v * 4 + 3] = 0; }
}

// Nearest lookup of the ambient cube at a position. Fills 18 floats (6 directions x rgb).
export function sampleProbe(p, x, y, z, out) {
  const i = Math.max(0, Math.min(p.gx - 1, Math.round((x - p.x0) / p.cell)));
  const j = Math.max(0, Math.min(p.gz - 1, Math.round((z - p.z0) / p.cell)));
  let h = 0, bd = Infinity;
  for (let k = 0; k < p.heights.length; k++) { const d = Math.abs(p.heights[k] - y); if (d < bd) { bd = d; h = k; } }
  let o = ((h * p.gz + j) * p.gx + i) * 18;
  for (let k = h - 1; p.data[o] < 0 && k >= 0; k--) o = ((k * p.gz + j) * p.gx + i) * 18;
  if (p.data[o] < 0) {
    // empty cell (inside a wall): nearest filled neighbour on the same level
    for (const [di, dj] of [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [-1, -1], [1, -1], [-1, 1]]) {
      const ii = i + di, jj = j + dj; if (ii < 0 || jj < 0 || ii >= p.gx || jj >= p.gz) continue;
      const q = ((h * p.gz + jj) * p.gx + ii) * 18; if (p.data[q] >= 0) { o = q; break; }
    }
  }
  for (let k = 0; k < 18; k++) out[k] = Math.max(0, p.data[o + k]);
  return out;
}
