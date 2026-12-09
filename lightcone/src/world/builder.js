// Builds the static world as one finely tessellated mesh. The tessellation matters:
// relativistic aberration bends straight edges, and the bend is applied per vertex.
import { MATERIALS, MAT } from '../render/materials.glsl.js';

// Rough mean albedo of each surface (linear), used for bounce light in the GI bake.
const AVG = {
  asphalt: [0.075, 0.073, 0.07], slab: [0.33, 0.32, 0.29], concwall: [0.31, 0.30, 0.28], brick: [0.22, 0.085, 0.05],
  plaster: [0.46, 0.45, 0.42], container: [0.42, 0.38, 0.33], wood: [0.24, 0.19, 0.13], paintmetal: [0.45, 0.44, 0.42],
  galv: [0.5, 0.5, 0.52], shutter: [0.42, 0.40, 0.37], window: [0.05, 0.05, 0.05], gravel: [0.25, 0.22, 0.18],
  rubber: [0.03, 0.03, 0.03], hazard: [0.28, 0.22, 0.08], rust: [0.19, 0.085, 0.04],
  panel: [0.5, 0.5, 0.5], darkpanel: [0.06, 0.06, 0.065], labfloor: [0.30, 0.30, 0.29], track: [0.5, 0.5, 0.5], glass: [0.03, 0.035, 0.04],
  light: [0.5, 0.5, 0.5], enamel: [0.5, 0.5, 0.5], steel: [0.55, 0.56, 0.58], labconc: [0.36, 0.355, 0.34],
};
const TINTABLE = new Set(['plaster', 'container', 'paintmetal', 'shutter', 'panel', 'track', 'light', 'enamel']);

function hash01(n) { let x = Math.sin(n * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); }

export class WorldBuilder {
  constructor(maxEdge = 0.6) {
    this.maxEdge = maxEdge;
    this.pos = []; this.nrm = []; this.uv = []; this.mat = []; this.tint = []; this.span = []; this.idx = [];
    this.faces = [];   // { start, nu, nv } vertex grids, for the bake's hole filling
    this.solids = [];  // occluders / colliders
    this._seed = 1;
  }

  get vertexCount() { return this.pos.length / 3; }

  _solid(s) { this.solids.push(s); return s; }

  // Push a triangle, choosing the winding that agrees with the stored normal of its first vertex.
  _tri(i0, i1, i2) {
    const p = this.pos, n = this.nrm;
    const ux = p[i1 * 3] - p[i0 * 3], uy = p[i1 * 3 + 1] - p[i0 * 3 + 1], uz = p[i1 * 3 + 2] - p[i0 * 3 + 2];
    const vx = p[i2 * 3] - p[i0 * 3], vy = p[i2 * 3 + 1] - p[i0 * 3 + 1], vz = p[i2 * 3 + 2] - p[i0 * 3 + 2];
    const d = (uy * vz - uz * vy) * n[i0 * 3] + (uz * vx - ux * vz) * n[i0 * 3 + 1] + (ux * vy - uy * vx) * n[i0 * 3 + 2];
    if (d >= 0) this.idx.push(i0, i1, i2); else this.idx.push(i0, i2, i1);
  }

  // Box given in the local frame {x, z, rot} (rot in radians about the vertical axis).
  boxL(f, lx0, y0, lz0, lx1, y1, lz1, mat, opts = {}) {
    const lcx = (lx0 + lx1) / 2, lcz = (lz0 + lz1) / 2, c = Math.cos(f.rot), s = Math.sin(f.rot);
    const wx = f.x + lcx * c + lcz * s, wz = f.z - lcx * s + lcz * c;
    const hx = (lx1 - lx0) / 2, hz = (lz1 - lz0) / 2;
    return this.box(wx - hx, y0, wz - hz, wx + hx, y1, wz + hz, mat, { ...opts, rotY: f.rot, uvSeed: opts.uvSeed !== undefined ? opts.uvSeed : (f.seed || 0) });
  }
  cylL(f, lx, lz, a0, a1, r, mat, opts = {}) {
    const c = Math.cos(f.rot), s = Math.sin(f.rot);
    return this.cylinder(f.x + lx * c + lz * s, f.z - lx * s + lz * c, a0, a1, r, mat, opts);
  }

  _albedo(matId, tint) {
    const name = MATERIALS[matId].name; const a = AVG[name];
    if (tint && TINTABLE.has(name)) return [a[0] * tint[0] * 2, a[1] * tint[1] * 2, a[2] * tint[2] * 2];
    return a;
  }

  // Emit a planar grid. o: origin, eu/ev: edge vectors (world), n: normal, uv0/duv: texture mapping.
  _grid(o, eu, ev, n, lenU, lenV, matId, tint, uvO, uvU, uvV, span, edge) {
    const nu = Math.max(1, Math.ceil(lenU / edge)), nv = Math.max(1, Math.ceil(lenV / edge));
    const start = this.vertexCount;
    const T = tint || [0.5, 0.5, 0.5];
    for (let j = 0; j <= nv; j++) {
      const fv = j / nv;
      for (let i = 0; i <= nu; i++) {
        const fu = i / nu;
        this.pos.push(o[0] + eu[0] * fu + ev[0] * fv, o[1] + eu[1] * fu + ev[1] * fv, o[2] + eu[2] * fu + ev[2] * fv);
        this.nrm.push(n[0], n[1], n[2]);
        this.uv.push(uvO[0] + uvU * fu, uvO[1] + uvV * fv);
        this.mat.push(matId);
        this.tint.push(T[0], T[1], T[2]);
        this.span.push(span[0], span[1]);
      }
    }
    // winding: make the triangle normal agree with n
    const cx = eu[1] * ev[2] - eu[2] * ev[1], cy = eu[2] * ev[0] - eu[0] * ev[2], cz = eu[0] * ev[1] - eu[1] * ev[0];
    const flip = cx * n[0] + cy * n[1] + cz * n[2] < 0;
    const w = nu + 1;
    for (let j = 0; j < nv; j++) for (let i = 0; i < nu; i++) {
      const a = start + j * w + i, b = a + 1, c = a + w, d = c + 1;
      if (flip) this.idx.push(a, c, b, b, c, d); else this.idx.push(a, b, c, b, d, c);
    }
    this.faces.push({ start, nu, nv });
  }

  // Axis-aligned box, optionally rotated about the vertical axis through its centre.
  // opts: tint [r,g,b] (0.5 = neutral), rotY, skip (chars from "xXyYzZ": lower = min side),
  //       collide, bake, edge, uvSeed, mats { x|X|y|Y|z|Z: matId }, span [yMin,yMax]
  box(x0, y0, z0, x1, y1, z1, mat, opts = {}) {
    const { tint = null, rotY = 0, skip = '', collide = true, bake = true, mats = null } = opts;
    const edge = opts.edge || this.maxEdge;
    const cx = (x0 + x1) / 2, cz = (z0 + z1) / 2, hx = (x1 - x0) / 2, hz = (z1 - z0) / 2;
    const c = Math.cos(rotY), s = Math.sin(rotY);
    const W = (lx, y, lz) => [cx + lx * c + lz * s, y, cz - lx * s + lz * c];
    const D = (lx, ly, lz) => [lx * c + lz * s, ly, -lx * s + lz * c];
    const span = opts.span || [y0, y1];
    const seed = opts.uvSeed || 0;
    const ou = seed ? hash01(seed) * 7 : 0, ov = seed ? hash01(seed + 0.5) * 7 : 0;
    const face = (key, o, eu, ev, n, lu, lv, ua, va) => {
      if (skip.includes(key)) return;
      const m = mats && mats[key] !== undefined ? mats[key] : mat;
      const tl = MATERIALS[m].tile;
      const uvO = [ua / tl[0] + ou, va / tl[1] + ov], uvU = lu / tl[0], uvV = lv / tl[1];
      this._grid(o, eu, ev, n, lu, lv, m, tint, uvO, uvU, uvV, span, edge);
    };
    const dx = x1 - x0, dy = y1 - y0, dz = z1 - z0;
    // side faces: u runs horizontally (absolute coordinate so neighbours line up), v = height
    face('X', W(hx, y0, -hz), D(0, 0, dz), [0, dy, 0], D(1, 0, 0), dz, dy, z0, y0);
    face('x', W(-hx, y0, -hz), D(0, 0, dz), [0, dy, 0], D(-1, 0, 0), dz, dy, z0 + 0.37, y0);
    face('Z', W(-hx, y0, hz), D(dx, 0, 0), [0, dy, 0], D(0, 0, 1), dx, dy, x0, y0);
    face('z', W(-hx, y0, -hz), D(dx, 0, 0), [0, dy, 0], D(0, 0, -1), dx, dy, x0 + 0.53, y0);
    face('Y', W(-hx, y1, -hz), D(dx, 0, 0), D(0, 0, dz), [0, 1, 0], dx, dz, x0, z0);
    face('y', W(-hx, y0, -hz), D(dx, 0, 0), D(0, 0, dz), [0, -1, 0], dx, dz, x0, z0);
    if (collide || bake) {
      this._solid({ kind: 0, cx, cy: (y0 + y1) / 2, cz, hx, hy: dy / 2, hz, c, s, collide, bake, albedo: this._albedo(mat, tint), mat });
    }
    return this;
  }

  // Cylinder. axis 'y' (default), 'x' or 'z'. (a0,a1) is the extent along the axis,
  // (p,q) the centre in the other two coordinates (for axis y: p=x, q=z; x: p=y, q=z; z: p=x, q=y).
  cylinder(p, q, a0, a1, r, mat, opts = {}) {
    const { tint = null, axis = 'y', caps = 'both', collide = true, bake = true } = opts;
    const edge = opts.edge || this.maxEdge;
    const seg = Math.max(8, Math.min(48, Math.ceil((2 * Math.PI * r) / Math.min(edge, Math.max(0.05, r * 0.42)))));
    const len = a1 - a0, nv = Math.max(1, Math.ceil(len / edge));
    const tl = MATERIALS[mat].tile, T = tint || [0.5, 0.5, 0.5];
    const seed = this._seed++; const ou = hash01(seed) * 5, ov = hash01(seed + 0.5) * 5;
    const P = (ca, sa, rr, a) => axis === 'y' ? [p + ca * rr, a, q + sa * rr] : axis === 'x' ? [a, p + ca * rr, q + sa * rr] : [p + ca * rr, q + sa * rr, a];
    const N = (ca, sa, al) => axis === 'y' ? [ca, al, sa] : axis === 'x' ? [al, ca, sa] : [ca, sa, al];
    const span = axis === 'y' ? [a0, a1] : [p - r, p + r];
    const start = this.vertexCount;
    for (let j = 0; j <= nv; j++) {
      const a = a0 + (len * j) / nv;
      for (let i = 0; i <= seg; i++) {
        const th = (i / seg) * Math.PI * 2, ca = Math.cos(th), sa = Math.sin(th);
        this.pos.push(...P(ca, sa, r, a)); this.nrm.push(...N(ca, sa, 0));
        this.uv.push(ou + (th * r) / tl[0], ov + a / tl[1]);
        this.mat.push(mat); this.tint.push(T[0], T[1], T[2]); this.span.push(span[0], span[1]);
      }
    }
    const w = seg + 1;
    for (let j = 0; j < nv; j++) for (let i = 0; i < seg; i++) {
      const a = start + j * w + i, b = a + 1, c = a + w, d = c + 1;
      this._tri(a, b, c); this._tri(b, d, c);
    }
    this.faces.push({ start, nu: seg, nv });
    const cap = (a, sign) => {
      const rings = Math.max(1, Math.ceil(r / edge));
      const s0 = this.vertexCount;
      this.pos.push(...P(0, 0, 0, a)); this.nrm.push(...N(0, 0, sign));
      this.uv.push(ou, ov); this.mat.push(mat); this.tint.push(T[0], T[1], T[2]); this.span.push(span[0], span[1]);
      for (let k = 1; k <= rings; k++) for (let i = 0; i <= seg; i++) {
        const th = (i / seg) * Math.PI * 2, ca = Math.cos(th), sa = Math.sin(th), rr = (r * k) / rings;
        this.pos.push(...P(ca, sa, rr, a)); this.nrm.push(...N(0, 0, sign));
        this.uv.push(ou + (ca * rr) / tl[0], ov + (sa * rr) / tl[1]);
        this.mat.push(mat); this.tint.push(T[0], T[1], T[2]); this.span.push(span[0], span[1]);
      }
      const tri = (i0, i1, i2) => this._tri(i0, i1, i2);
      for (let i = 0; i < seg; i++) tri(s0, s0 + 1 + i, s0 + 2 + i);
      for (let k = 1; k < rings; k++) for (let i = 0; i < seg; i++) {
        const a0_ = s0 + 1 + (k - 1) * w + i, b0 = a0_ + 1, c0 = a0_ + w, d0 = c0 + 1;
        tri(a0_, c0, b0); tri(b0, c0, d0);
      }
      this.faces.push({ start: s0, nu: this.vertexCount - s0 - 1, nv: 0 });
    };
    if (caps === 'both' || caps === 'top') cap(a1, 1);
    if (caps === 'both' || caps === 'bottom') cap(a0, -1);
    if (collide || bake) {
      const albedo = this._albedo(mat, tint);
      if (axis === 'y') this._solid({ kind: 1, cx: p, cy: (a0 + a1) / 2, cz: q, r, hy: len / 2, hx: r, hz: r, c: 1, s: 0, collide, bake, albedo, mat });
      else if (axis === 'x') this._solid({ kind: 0, cx: (a0 + a1) / 2, cy: p, cz: q, hx: len / 2, hy: r, hz: r, c: 1, s: 0, collide, bake, albedo, mat });
      else this._solid({ kind: 0, cx: p, cy: q, cz: (a0 + a1) / 2, hx: r, hy: r, hz: len / 2, c: 1, s: 0, collide, bake, albedo, mat });
    }
    return this;
  }

  // Flat ground sheet (no solid: the ground plane y=0 is handled analytically).
  ground(x0, z0, x1, z1, y, mat, edge, tint = null) {
    const tl = MATERIALS[mat].tile;
    this._grid([x0, y, z0], [x1 - x0, 0, 0], [0, 0, z1 - z0], [0, 1, 0], x1 - x0, z1 - z0, mat, tint,
      [x0 / tl[0], z0 / tl[1]], (x1 - x0) / tl[0], (z1 - z0) / tl[1], [y, y], edge);
  }

  finish() {
    return {
      position: new Float32Array(this.pos), normal: new Float32Array(this.nrm), uv: new Float32Array(this.uv),
      mat: new Float32Array(this.mat), tint: new Float32Array(this.tint), span: new Float32Array(this.span),
      index: new Uint32Array(this.idx), faces: this.faces, solids: this.solids,
    };
  }
}

export { MAT };
