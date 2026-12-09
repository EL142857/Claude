// Loads the facility modelled in Blender (blender/build_lab.py -> assets/lab.bin + lab.json, embedded
// at build time) and prepares it for the engine: world-space texture coordinates, and a tessellation
// fine enough for the per-vertex relativistic warp.
import { MATERIALS, MAT } from '../render/materials.glsl.js';

function decodeBase64(s) {
  const bin = atob(s), u = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i);
  return u.buffer;
}

class Grow {
  constructor(Type, n) { this.a = new Type(n); this.n = 0; }
  need(k) { if (this.n + k > this.a.length) { const b = new this.a.constructor(Math.max(this.a.length * 2, this.n + k)); b.set(this.a); this.a = b; } }
  push3(x, y, z) { this.need(3); const a = this.a, n = this.n; a[n] = x; a[n + 1] = y; a[n + 2] = z; this.n = n + 3; }
  push2(x, y) { this.need(2); this.a[this.n++] = x; this.a[this.n++] = y; }
  push(x) { this.need(1); this.a[this.n++] = x; }
  done() { return this.a.slice(0, this.n); }
}

// One exported section -> engine geometry, with every triangle split until no edge is longer than maxEdge.
export function buildGeometry(buf, sec, matNames, maxEdge) {
  const { nv, ni, offset } = sec;
  const sp = new Float32Array(buf, offset, nv * 3);
  const sn = new Int8Array(buf, offset + nv * 12, nv * 4);
  const st = new Uint8Array(buf, offset + nv * 16, nv * 4);
  const si = new Uint32Array(buf, offset + nv * 20, ni);
  const matOf = matNames.map((n) => MAT[n]);

  const pos = new Grow(Float32Array, nv * 6), nrm = new Grow(Float32Array, nv * 6), uv = new Grow(Float32Array, nv * 4);
  const mat = new Grow(Float32Array, nv * 2), tint = new Grow(Float32Array, nv * 6);
  // 1. texture axis per triangle (box projection); vertices are duplicated where triangles disagree
  const remap = new Map();
  let tris = new Uint32Array(ni);
  const vert = (v, axis) => {
    const key = v * 3 + axis; let i = remap.get(key);
    if (i !== undefined) return i;
    i = mat.n; remap.set(key, i);
    const x = sp[v * 3], y = sp[v * 3 + 1], z = sp[v * 3 + 2];
    const m = matOf[st[v * 4 + 3]], tl = MATERIALS[m].tile;
    pos.push3(x, y, z);
    const nx = sn[v * 4], ny = sn[v * 4 + 1], nz = sn[v * 4 + 2], l = Math.hypot(nx, ny, nz) || 1;
    nrm.push3(nx / l, ny / l, nz / l);
    if (axis === 1) uv.push2(x / tl[0], z / tl[1]); else if (axis === 0) uv.push2(z / tl[0], y / tl[1]); else uv.push2(x / tl[0], y / tl[1]);
    mat.push(m); tint.push3(st[v * 4] / 255, st[v * 4 + 1] / 255, st[v * 4 + 2] / 255);
    return i;
  };
  for (let t = 0; t < ni; t += 3) {
    let a = si[t], b = si[t + 1], c = si[t + 2];
    const ux = sp[b * 3] - sp[a * 3], uy = sp[b * 3 + 1] - sp[a * 3 + 1], uz = sp[b * 3 + 2] - sp[a * 3 + 2];
    const vx = sp[c * 3] - sp[a * 3], vy = sp[c * 3 + 1] - sp[a * 3 + 1], vz = sp[c * 3 + 2] - sp[a * 3 + 2];
    const gx = uy * vz - uz * vy, gy = uz * vx - ux * vz, gz = ux * vy - uy * vx;
    const ax = Math.abs(gx), ay = Math.abs(gy), az = Math.abs(gz);
    const axis = ay >= ax && ay >= az ? 1 : ax >= az ? 0 : 2;
    // winding must agree with the shading normal
    if (gx * sn[a * 4] + gy * sn[a * 4 + 1] + gz * sn[a * 4 + 2] < 0) { const q = b; b = c; c = q; }
    if (a === b || b === c || a === c || ax + ay + az < 1e-12) { tris[t] = tris[t + 1] = tris[t + 2] = 0; continue; }   // collapsed on export
    tris[t] = vert(a, axis); tris[t + 1] = vert(b, axis); tris[t + 2] = vert(c, axis);
  }
  // 2. split long edges
  const mid = new Map(), e2 = maxEdge * maxEdge;
  const len2 = (a, b) => { const p = pos.a; const dx = p[a * 3] - p[b * 3], dy = p[a * 3 + 1] - p[b * 3 + 1], dz = p[a * 3 + 2] - p[b * 3 + 2]; return dx * dx + dy * dy + dz * dz; };
  const midpoint = (a, b) => {
    const key = a < b ? a * 4194304 + b : b * 4194304 + a; let i = mid.get(key);
    if (i !== undefined) return i;
    i = mat.n; mid.set(key, i);
    const p = pos.a, n = nrm.a, u = uv.a, tc = tint.a;
    pos.push3((p[a * 3] + p[b * 3]) / 2, (p[a * 3 + 1] + p[b * 3 + 1]) / 2, (p[a * 3 + 2] + p[b * 3 + 2]) / 2);
    const nx = n[a * 3] + n[b * 3], ny = n[a * 3 + 1] + n[b * 3 + 1], nz = n[a * 3 + 2] + n[b * 3 + 2], l = Math.hypot(nx, ny, nz) || 1;
    nrm.push3(nx / l, ny / l, nz / l);
    uv.push2((u[a * 2] + u[b * 2]) / 2, (u[a * 2 + 1] + u[b * 2 + 1]) / 2);
    mat.push(mat.a[a]); tint.push3(tc[a * 3], tc[a * 3 + 1], tc[a * 3 + 2]);
    return i;
  };
  // Every edge is cut at dyadic points until its pieces are no longer than maxEdge. The cut depends only
  // on the edge itself, so triangles that share an edge agree and the surface stays watertight under
  // the warp. Fat triangles split 1:4; slivers are zipped into a ladder so the count stays linear.
  const out = new Grow(Uint32Array, tris.length * 4), stack = [];
  const chain = (a, b, list) => { if (len2(a, b) <= e2) return; const m = midpoint(a, b); chain(a, m, list); list.push(m); chain(m, b, list); };
  const zip = (A, D) => {          // ladder between two polylines running the same way; (A0, A1, D0) is front-facing
    const la = A.length - 1, ld = D.length - 1;
    for (let i = 0, j = 0; i < la || j < ld;) {
      if (i === la || (j < ld && len2(A[i], D[j + 1]) < len2(A[i + 1], D[j]))) { out.push3(A[i], D[j + 1], D[j]); j++; }
      else { out.push3(A[i], A[i + 1], D[j]); i++; }
    }
  };
  for (let t = 0; t < tris.length; t += 3) {
    if (tris[t] === tris[t + 1]) continue;
    // a long thin quad (two consecutive triangles sharing their diagonal): one ladder between its long sides
    if (t + 5 < tris.length) {
      let a = tris[t], b = tris[t + 1], c = tris[t + 2]; const u = tris[t + 3], v = tris[t + 4], w = tris[t + 5];
      const inT = (x) => x === a || x === b || x === c;
      const d = !inT(u) ? u : !inT(v) ? v : !inT(w) ? w : -1;
      if (d >= 0 && u !== v && inT(u) + inT(v) + inT(w) === 2) {
        const has = (x) => x === u || x === v || x === w;
        if (!has(b)) { /* shared edge is ca */ } else if (!has(c)) { const q = a; a = c; c = b; b = q; } else { const q = a; a = b; b = c; c = q; }
        // quad a, b, c, d (shared diagonal a-c)
        const sAB = len2(a, b), sBC = len2(b, c), sCD = len2(c, d), sDA = len2(d, a);
        let done = false;
        if (sBC <= e2 && sDA <= e2 && (sAB > e2 || sCD > e2)) { const A = [a], D = [d]; chain(a, b, A); A.push(b); chain(d, c, D); D.push(c); zip(A, D); done = true; }
        else if (sAB <= e2 && sCD <= e2 && (sBC > e2 || sDA > e2)) { const A = [b], D = [a]; chain(b, c, A); A.push(c); chain(a, d, D); D.push(d); zip(A, D); done = true; }
        if (done) { t += 3; continue; }
      }
    }
    stack.push(tris[t], tris[t + 1], tris[t + 2]);
    while (stack.length) {
      let c = stack.pop(), b = stack.pop(), a = stack.pop();
      const m0 = len2(a, b) > e2, m1 = len2(b, c) > e2, m2 = len2(c, a) > e2, k = (m0 ? 1 : 0) + (m1 ? 1 : 0) + (m2 ? 1 : 0);
      if (k === 0) { out.push3(a, b, c); continue; }
      if (k === 3) {
        const ab = midpoint(a, b), bc = midpoint(b, c), ca = midpoint(c, a);
        stack.push(a, ab, ca, ab, b, bc, ca, bc, c, ab, bc, ca);
        continue;
      }
      if (k === 2) {
        if (!m0) { const q = a; a = b; b = c; c = q; } else if (!m1) { const q = a; a = c; c = b; b = q; }   // short edge -> ca, apex b
        const A = [a], C = [c]; chain(a, b, A); A.push(b); chain(c, b, C); C.push(b);
        const la = A.length - 1, lc = C.length - 1;
        let i = 0, j = 0;
        for (;;) {
          if (i === la - 1 && j === lc - 1) { out.push3(A[i], b, C[j]); break; }
          if (i === la - 1 || (j < lc - 1 && len2(A[i], C[j + 1]) < len2(A[i + 1], C[j]))) { out.push3(A[i], C[j + 1], C[j]); j++; }
          else { out.push3(A[i], A[i + 1], C[j]); i++; }
        }
        continue;
      }
      if (m1) { const q = a; a = b; b = c; c = q; } else if (m2) { const q = a; a = c; c = b; b = q; }        // long edge -> ab
      const A = [a]; chain(a, b, A); A.push(b);
      for (let i = 0; i + 1 < A.length; i++) out.push3(A[i], A[i + 1], c);
    }
  }
  tris = out.done();
  const n = mat.n;
  const span = new Float32Array(n * 2); for (let i = 0; i < n; i++) span[i * 2 + 1] = 7;
  return { position: pos.done(), normal: nrm.done(), uv: uv.done(), mat: mat.done(), tint: tint.done(), span, index: tris };
}

// Sample points for the light bake: each vertex nudged off its surface and away from the border of its face.
function samplePoints(g) {
  const p = g.position, nr = g.normal, ix = g.index, n = p.length / 3;
  const acc = new Float32Array(n * 3), cnt = new Uint16Array(n);
  for (let t = 0; t < ix.length; t += 3) {
    const a = ix[t], b = ix[t + 1], c = ix[t + 2];
    const cx = (p[a * 3] + p[b * 3] + p[c * 3]) / 3, cy = (p[a * 3 + 1] + p[b * 3 + 1] + p[c * 3 + 1]) / 3, cz = (p[a * 3 + 2] + p[b * 3 + 2] + p[c * 3 + 2]) / 3;
    for (const v of [a, b, c]) { acc[v * 3] += cx - p[v * 3]; acc[v * 3 + 1] += cy - p[v * 3 + 1]; acc[v * 3 + 2] += cz - p[v * 3 + 2]; cnt[v]++; }
  }
  const s = new Float32Array(n * 3);
  for (let v = 0; v < n; v++) {
    const k = cnt[v] || 1; let dx = acc[v * 3] / k, dy = acc[v * 3 + 1] / k, dz = acc[v * 3 + 2] / k;
    const l = Math.hypot(dx, dy, dz), f = l > 1e-5 ? Math.min(0.04, l * 0.5) / l : 0;
    s[v * 3] = p[v * 3] + dx * f + nr[v * 3] * 0.03; s[v * 3 + 1] = p[v * 3 + 1] + dy * f + nr[v * 3 + 1] * 0.03; s[v * 3 + 2] = p[v * 3 + 2] + dz * f + nr[v * 3 + 2] * 0.03;
  }
  return s;
}

export function loadLab(metaJson, binBase64, { edge = 0.9, propEdge = 0.5 } = {}) {
  const meta = typeof metaJson === 'string' ? JSON.parse(metaJson) : metaJson;
  const buf = typeof binBase64 === 'string' ? decodeBase64(binBase64) : binBase64;
  const g = buildGeometry(buf, meta.level, meta.materials, edge);
  const n = g.position.length / 3, faces = [];
  for (let s = 0; s < n; s += 1536) faces.push({ start: s, nu: Math.min(n, s + 1536) - s - 1, nv: -1 });
  const props = {};
  for (const [name, sec] of Object.entries(meta.props)) props[name] = buildGeometry(buf, sec, meta.materials, propEdge);
  return { ...g, sample: samplePoints(g), faces, solids: meta.solids, info: meta.info, props, materials: meta.materials, emit: meta.emit };
}
