// The level: "Kessel Yard", a freight yard built entirely from code.
// x runs east, z runs south, y up. Playable area is x in [-80, 80], z in [-45, 45].
import { WorldBuilder, MAT } from './builder.js';

const M = MAT;
const PAINT = {
  maroon: [0.26, 0.045, 0.035], blue: [0.035, 0.10, 0.26], green: [0.045, 0.17, 0.10], orange: [0.50, 0.17, 0.035],
  yellow: [0.55, 0.38, 0.045], white: [0.56, 0.56, 0.54], teal: [0.03, 0.19, 0.21], grey: [0.22, 0.23, 0.24],
  red: [0.38, 0.035, 0.028], sand: [0.42, 0.34, 0.22], dkgreen: [0.05, 0.09, 0.07], ochre: [0.47, 0.37, 0.20],
  steel: [0.16, 0.17, 0.18], cream: [0.50, 0.46, 0.36], black: [0.03, 0.03, 0.032], navy: [0.03, 0.05, 0.12],
};
const CONT_COLORS = ['maroon', 'blue', 'green', 'orange', 'white', 'teal', 'grey', 'red', 'yellow', 'navy'];
const deg = (d) => (d * Math.PI) / 180;
let seedCounter = 100;
const nextSeed = () => ++seedCounter;
function rnd(n) { const x = Math.sin(n * 91.345 + 47.853) * 43758.5453; return x - Math.floor(x); }

const CL = 6.06, CW = 2.44, CH = 2.59;

function container(b, x, z, rotDeg, y0, colorName, flipDoor = false) {
  const f = { x, z, rot: deg(rotDeg), seed: nextSeed() };
  const tint = PAINT[colorName];
  const hx = CL / 2, hz = CW / 2, y1 = y0 + CH;
  const doorKey = flipDoor ? 'x' : 'X';
  // corrugated body, inset behind the frame
  b.boxL(f, -hx + 0.03, y0 + 0.02, -hz + 0.035, hx - 0.03, y1 - 0.02, hz - 0.035, M.container,
    { tint, skip: y0 < 0.05 ? 'y' : '', mats: { [doorKey]: M.paintmetal }, edge: 0.55 });
  const fr = { tint, collide: false, bake: false, edge: 0.7 };
  // corner posts
  for (const sx of [-1, 1]) for (const sz of [-1, 1]) {
    b.boxL(f, sx * hx - (sx > 0 ? 0.15 : 0), y0, sz * hz - (sz > 0 ? 0.15 : 0), sx * hx + (sx > 0 ? 0 : 0.15), y1, sz * hz + (sz > 0 ? 0 : 0.15), M.paintmetal, fr);
  }
  // long rails and end rails, top and bottom
  for (const sz of [-1, 1]) {
    b.boxL(f, -hx + 0.15, y0, sz * hz - (sz > 0 ? 0.06 : 0), hx - 0.15, y0 + 0.14, sz * hz + (sz > 0 ? 0 : 0.06), M.paintmetal, { ...fr, skip: 'y' });
    b.boxL(f, -hx + 0.15, y1 - 0.11, sz * hz - (sz > 0 ? 0.06 : 0), hx - 0.15, y1, sz * hz + (sz > 0 ? 0 : 0.06), M.paintmetal, fr);
  }
  for (const sx of [-1, 1]) {
    b.boxL(f, sx * hx - (sx > 0 ? 0.06 : 0), y0, -hz + 0.15, sx * hx + (sx > 0 ? 0 : 0.06), y0 + 0.14, hz - 0.15, M.paintmetal, { ...fr, skip: 'y' });
    b.boxL(f, sx * hx - (sx > 0 ? 0.06 : 0), y1 - 0.11, -hz + 0.15, sx * hx + (sx > 0 ? 0 : 0.06), y1, hz - 0.15, M.paintmetal, fr);
  }
  // door hardware
  const dx = flipDoor ? -1 : 1;
  const xr = dx * (hx - 0.02);
  for (const lz of [-0.78, -0.30, 0.30, 0.78]) {
    b.boxL(f, Math.min(xr, xr + dx * 0.045), y0 + 0.12, lz - 0.018, Math.max(xr, xr + dx * 0.045), y1 - 0.1, lz + 0.018, M.galv, { collide: false, bake: false, edge: 0.7 });
    b.boxL(f, Math.min(xr, xr + dx * 0.06), y0 + 1.0, lz - 0.05, Math.max(xr, xr + dx * 0.06), y0 + 1.06, lz + 0.14, M.galv, { collide: false, bake: false });
  }
  b.boxL(f, Math.min(xr, xr + dx * 0.012), y0 + 0.14, -0.012, Math.max(xr, xr + dx * 0.012), y1 - 0.11, 0.012, M.rubber, { collide: false, bake: false, edge: 1 });
}

function stack(b, x, z, rotDeg, levels, ci) {
  for (let l = 0; l < levels; l++) {
    const jx = l ? (rnd(ci * 7 + l) - 0.5) * 0.12 : 0, jr = l ? (rnd(ci * 3 + l) - 0.5) * 1.6 : 0;
    container(b, x + jx, z + jx * 0.5, rotDeg + jr, l * CH, CONT_COLORS[(ci * 3 + l * 5 + Math.floor(rnd(ci + l * 13) * 3)) % CONT_COLORS.length], rnd(ci * 11 + l) > 0.5);
  }
}

function crate(b, x, z, size, rotDeg, y0 = 0) {
  const f = { x, z, rot: deg(rotDeg), seed: nextSeed() };
  const h = size / 2, y1 = y0 + size, t = 0.022, w = 0.09;
  b.boxL(f, -h, y0, -h, h, y1, h, M.wood, { skip: y0 < 0.01 ? 'y' : '', edge: 0.5 });
  const o = { collide: false, bake: false, uvSeed: f.seed + 3 };
  for (const sx of [-1, 1]) for (const sz of [-1, 1]) {
    b.boxL(f, sx * (h + t) - (sx > 0 ? w : 0), y0, sz * (h + t) - (sz > 0 ? w : 0), sx * (h + t) + (sx > 0 ? 0 : w), y1 + t, sz * (h + t) + (sz > 0 ? 0 : w), M.wood, o);
  }
  for (const yy of [y0, y1 - w]) {
    for (const sz of [-1, 1]) b.boxL(f, -h - t + w, yy, sz * (h + t) - (sz > 0 ? t : 0), h + t - w, yy + w, sz * (h + t) + (sz > 0 ? 0 : t), M.wood, { ...o, uvSeed: f.seed + 5 });
    for (const sx of [-1, 1]) b.boxL(f, sx * (h + t) - (sx > 0 ? t : 0), yy, -h - t + w, sx * (h + t) + (sx > 0 ? 0 : t), yy + w, h + t - w, M.wood, { ...o, uvSeed: f.seed + 7 });
  }
}

function barrel(b, x, z, colorName, y0 = 0) {
  const tint = PAINT[colorName];
  b.cylinder(x, z, y0, y0 + 0.88, 0.285, M.paintmetal, { tint, caps: 'top', edge: 0.45 });
  for (const yy of [0.0, 0.29, 0.58, 0.85]) b.cylinder(x, z, y0 + yy, y0 + yy + 0.03, 0.297, M.paintmetal, { tint, caps: 'top', collide: false, bake: false });
}

function jersey(b, x, z, rotDeg, len = 3, mat = M.concwall) {
  const f = { x, z, rot: deg(rotDeg), seed: nextSeed() };
  const h = len / 2;
  b.boxL(f, -h, 0, -0.30, h, 0.22, 0.30, mat, { skip: 'y' });
  b.boxL(f, -h, 0.22, -0.20, h, 0.48, 0.20, mat, { skip: 'y', collide: false, bake: false });
  b.boxL(f, -h, 0.48, -0.12, h, 0.82, 0.12, mat, { skip: 'y' });
}

function pallets(b, x, z, rotDeg, n) {
  const f = { x, z, rot: deg(rotDeg), seed: nextSeed() };
  const o = { collide: false, bake: false };
  for (let i = 0; i < n; i++) {
    const y = i * 0.145, j = (rnd(f.seed + i) - 0.5) * 0.05;
    for (const lz of [-0.45, 0, 0.45]) b.boxL(f, -0.6 + j, y + 0.022, lz - 0.05, 0.6 + j, y + 0.122, lz + 0.05, M.wood, { ...o, uvSeed: f.seed + i });
    b.boxL(f, -0.6 + j, y + 0.122, -0.5, 0.6 + j, y + 0.145, 0.5, M.wood, { ...o, uvSeed: f.seed + i + 9 });
    for (const lx of [-0.5, 0, 0.5]) b.boxL(f, lx - 0.06 + j, y, -0.5, lx + 0.06 + j, y + 0.022, 0.5, M.wood, { ...o, skip: i === 0 ? 'y' : '' });
  }
  b.solids.push({ kind: 0, cx: x, cy: n * 0.0725, cz: z, hx: 0.6, hy: n * 0.0725, hz: 0.5, c: Math.cos(f.rot), s: Math.sin(f.rot), collide: true, bake: true, albedo: [0.24, 0.19, 0.13], mat: M.wood });
}

function mast(b, x, z, armDx, armDz) {
  b.box(x - 0.3, 0, z - 0.3, x + 0.3, 0.35, z + 0.3, M.concwall, { skip: 'y' });
  b.cylinder(x, z, 0.35, 10.5, 0.085, M.galv, { caps: 'top' });
  const ax0 = Math.min(x, x + armDx * 2.2) - (armDx ? 0 : 0.05), ax1 = Math.max(x, x + armDx * 2.2) + (armDx ? 0 : 0.05);
  const az0 = Math.min(z, z + armDz * 2.2) - (armDz ? 0 : 0.05), az1 = Math.max(z, z + armDz * 2.2) + (armDz ? 0 : 0.05);
  b.box(ax0, 10.3, az0, ax1, 10.4, az1, M.galv, { collide: false, bake: false });
  const lx = x + armDx * 2.0, lz = z + armDz * 2.0;
  b.box(lx - 0.32, 10.16, lz - 0.2, lx + 0.32, 10.3, lz + 0.2, M.paintmetal, { tint: PAINT.steel, collide: false, bake: false });
}

// Perimeter wall segment along x (axis 'x') or z, with pilasters and coping.
function wallRun(b, a0, a1, fixed, axis, inward, h = 5) {
  const t = 0.6;
  const lo = inward > 0 ? fixed - t : fixed, hi = inward > 0 ? fixed : fixed + t;
  const mk = (u0, u1, w0, w1, y0, y1, mat, opts) => axis === 'x' ? b.box(u0, y0, w0, u1, y1, w1, mat, opts) : b.box(w0, y0, u0, w1, y1, u1, mat, opts);
  mk(a0, a1, lo, hi, 0, h, M.concwall, { skip: 'y' });
  mk(a0, a1, lo - 0.08, hi + 0.08, h, h + 0.18, M.slab, { collide: false, bake: false });
  const n = Math.round((a1 - a0) / 8);
  for (let i = 0; i <= n; i++) {
    const u = a0 + ((a1 - a0) * i) / n;
    const p0 = inward > 0 ? hi : lo - 0.16, p1 = inward > 0 ? hi + 0.16 : lo;
    mk(Math.max(a0, u - 0.4), Math.min(a1, u + 0.4), p0, p1, 0, h, M.concwall, { skip: 'y', collide: false, bake: false, uvSeed: 40 + i });
  }
}

function warehouseNorth(b) {
  const zf = -45, H = 10.6, X0 = -80, X1 = 10;
  // body behind the facade
  b.box(X0, 0, -65, X1, H, zf - 0.5, M.brick, { skip: 'yZ', edge: 1.2, mats: { Y: M.gravel } });
  // parapet
  b.box(X0 - 0.1, H, zf - 0.6, X1 + 0.1, H + 0.28, zf + 0.5, M.slab, { collide: false, edge: 0.9 });
  const piece = (x0, y0, x1, y1, mat = M.brick, opts = {}) => b.box(x0, y0, zf - 0.5, x1, y1, zf, mat, { skip: 'z', ...opts });
  const doorTints = [PAINT.dkgreen, PAINT.grey, PAINT.navy, PAINT.dkgreen, PAINT.maroon, PAINT.grey, PAINT.dkgreen];
  for (let k = 0; k < 9; k++) {
    const xb = X0 + k * 10;
    // pilaster
    b.box(xb - (k === 0 ? 0 : 0.5), 0, zf, xb + 0.5, H, zf + 0.45, M.brick, { skip: 'yz', uvSeed: 11 + k });
    b.box(xb - (k === 0 ? 0 : 0.55), 0, zf, xb + 0.55, 0.9, zf + 0.5, M.concwall, { skip: 'yz', collide: false, bake: false });
    // downpipe on every second pilaster
    if (k % 2 === 1) {
      b.cylinder(xb + 0.2, zf + 0.53, 0.25, H - 0.2, 0.065, M.rust, { caps: 'none', collide: false, bake: false, edge: 0.8 });
      for (const yy of [2, 5, 8]) b.box(xb + 0.1, yy, zf + 0.45, xb + 0.3, yy + 0.05, zf + 0.61, M.galv, { collide: false, bake: false });
    }
    const p0 = xb + 0.5, p1 = xb + 9.5;
    const dock = k >= 1 && k <= 6;
    // lower wall with door opening
    let dw = 0, dy0 = 0, dy1 = 0;
    if (dock) { dw = 4.0; dy0 = 1.2; dy1 = 5.2; } else if (k === 7) { dw = 5.0; dy0 = 0; dy1 = 4.6; }
    const yTopLow = 6.25;
    if (dw > 0) {
      const dc = (p0 + p1) / 2, d0 = dc - dw / 2, d1 = dc + dw / 2;
      piece(p0, 0, d0, yTopLow); piece(d1, 0, p1, yTopLow);
      piece(d0, dy1 + 0.3, d1, yTopLow, M.brick, { skip: 'zxX' });
      if (dy0 > 0) piece(d0, 0, d1, dy0, M.brick, { skip: 'zxX' });
      // steel lintel and frame
      b.box(d0 - 0.15, dy1, zf - 0.5, d1 + 0.15, dy1 + 0.3, zf + 0.03, M.rust, { skip: 'z', collide: false, bake: false });
      b.box(d0 - 0.02, dy0, zf - 0.32, d0 + 0.1, dy1, zf + 0.02, M.rust, { collide: false, bake: false });
      b.box(d1 - 0.1, dy0, zf - 0.32, d1 + 0.02, dy1, zf + 0.02, M.rust, { collide: false, bake: false });
      // shutter, recessed
      b.box(d0, dy0, zf - 0.45, d1, dy1, zf - 0.27, M.shutter, { tint: doorTints[k % doorTints.length], skip: 'zxXyY', uvSeed: 60 + k });
      if (dock) for (const bx of [d0 + 0.5, d1 - 0.8]) b.box(bx, 0.62, -41.0, bx + 0.3, 1.12, -40.86, M.rubber, { collide: false, bake: false });
    } else {
      piece(p0, 0, p1, yTopLow);
      // personnel door + conduit box
      const dc = p0 + 2.2;
      b.box(dc - 0.55, 0, zf, dc + 0.55, 2.15, zf + 0.05, M.paintmetal, { tint: PAINT.dkgreen, skip: 'yz', collide: false, bake: false, uvSeed: 70 + k });
      b.box(dc - 0.68, 0, zf, dc - 0.55, 2.28, zf + 0.09, M.rust, { skip: 'yz', collide: false, bake: false });
      b.box(dc + 0.55, 0, zf, dc + 0.68, 2.28, zf + 0.09, M.rust, { skip: 'yz', collide: false, bake: false });
      b.box(dc - 0.68, 2.15, zf, dc + 0.68, 2.28, zf + 0.09, M.rust, { skip: 'z', collide: false, bake: false });
      b.box(p0 + 5.0, 1.1, zf, p0 + 5.7, 2.1, zf + 0.22, M.paintmetal, { tint: PAINT.grey, skip: 'z', collide: false, bake: false, uvSeed: 80 + k });
      b.cylinder(p0 + 5.35, zf + 0.1, 2.1, yTopLow, 0.03, M.galv, { caps: 'none', collide: false, bake: false, edge: 1.2 });
    }
    // window band: sill, three windows, piers, lintel
    const wy0 = 6.4, wy1 = 8.8;
    piece(p0, yTopLow, p1, wy0, M.slab, { skip: 'zxX', collide: false });
    b.box(p0, yTopLow, zf, p1, wy0 - 0.02, zf + 0.09, M.slab, { skip: 'zxX', collide: false, bake: false });
    const wx = [0.6, 3.3, 6.0];
    let cur = p0;
    for (let i = 0; i < 3; i++) {
      const w0 = p0 + wx[i], w1 = w0 + 2.4;
      piece(cur, wy0, w0, wy1, M.brick, { collide: false });
      b.box(w0, wy0, zf - 0.34, w1, wy1, zf - 0.22, M.window, { skip: 'zxXyY', collide: false, bake: false, uvSeed: 200 + k * 3 + i });
      cur = w1;
    }
    piece(cur, wy0, p1, wy1, M.brick, { collide: false });
    piece(p0, wy1, p1, wy1 + 0.28, M.slab, { skip: 'zxX', collide: false });
    piece(p0, wy1 + 0.28, p1, H, M.brick, { skip: 'zxX', collide: false });
  }
  b.box(X1 - 0.5, 0, zf, X1, H, zf + 0.45, M.brick, { skip: 'yz' });

  // loading dock
  b.box(-70, 0, -45, -10, 1.2, -41, M.concwall, { skip: 'yz', mats: { Y: M.slab } });
  b.box(-70, 1.02, -41, -10, 1.2, -40.96, M.hazard, { skip: 'z', collide: false, bake: false });
  for (let k = 0; k < 6; k++) { // stairs at both ends
    b.box(-71.8 + 0.3 * k, 0, -44.6, -70, 0.2 * (k + 1), -42.4, M.concwall, { skip: 'yX', mats: { Y: M.slab }, uvSeed: 90 + k });
    b.box(-10, 0, -44.6, -8.2 - 0.3 * k, 0.2 * (k + 1), -42.4, M.concwall, { skip: 'yx', mats: { Y: M.slab }, uvSeed: 96 + k });
  }
  // canopy over the dock
  b.box(-70.5, 5.42, -45, -9.5, 5.54, -40.3, M.container, { tint: [0.20, 0.23, 0.22], skip: 'z', collide: false, edge: 0.8 });
  b.box(-70.5, 5.30, -40.42, -9.5, 5.56, -40.3, M.rust, { collide: false, bake: false, edge: 0.9 });
  for (let k = 1; k <= 7; k++) {
    const xb = -80 + k * 10;
    b.box(xb - 0.07, 5.22, -44.55, xb + 0.07, 5.42, -40.4, M.rust, { collide: false, bake: false });
    b.box(xb - 0.05, 4.2, -44.55, xb + 0.05, 5.22, -44.45, M.rust, { collide: false, bake: false });
  }
  // dock clutter
  crate(b, -64, -43.2, 1.0, 8, 1.2); crate(b, -62.7, -43.5, 1.0, -4, 1.2); crate(b, -63.4, -43.3, 0.8, 20, 2.2);
  barrel(b, -44, -43.6, 'blue', 1.2); barrel(b, -43.3, -43.9, 'blue', 1.2); barrel(b, -43.5, -43.1, 'red', 1.2);
  crate(b, -24, -43.4, 1.2, 3, 1.2); pallets(b, -33, -43.2, 4, 5);
}

function officeSouth(b) {
  const zf = 45, H = 8.5, X0 = -20, X1 = 40, tint = PAINT.ochre;
  b.box(X0, 0, zf + 0.5, X1, H, 60, M.plaster, { tint, skip: 'yz', edge: 1.2, mats: { Y: M.gravel } });
  b.box(X0 - 0.12, H, zf - 0.14, X1 + 0.12, H + 0.3, zf + 0.6, M.slab, { collide: false, edge: 0.9 });
  const piece = (x0, y0, x1, y1, mat = M.plaster, opts = {}) => b.box(x0, y0, zf, x1, y1, zf + 0.5, mat, { tint: mat === M.plaster ? tint : null, skip: 'Z', ...opts });
  // plinth
  b.box(X0, 0, zf - 0.07, X1, 0.9, zf, M.concwall, { skip: 'yZ', collide: false, bake: false });
  const rows = [[1.5, 3.9], [5.0, 7.4]];
  piece(X0, 0, X1, rows[0][0]);
  piece(X0, rows[0][1], X1, rows[1][0]);
  piece(X0, rows[1][1], X1, H);
  for (const [y0, y1] of rows) {
    let cur = X0;
    for (let i = 0; i < 10; i++) {
      const w0 = X0 + 1.8 + i * 6, w1 = w0 + 2.4;
      const isDoor = y0 < 2 && i === 5;
      piece(cur, y0, w0, y1, M.plaster, { collide: false });
      if (isDoor) {
        piece(w0, y0, w1, y1, M.plaster, { collide: false, skip: 'ZxX' });
      } else {
        b.box(w0, y0, zf + 0.2, w1, y1, zf + 0.32, M.window, { skip: 'ZxXyY', collide: false, bake: false, uvSeed: 300 + i + (y0 > 2 ? 20 : 0) });
        b.box(w0 - 0.08, y0 - 0.12, zf - 0.06, w1 + 0.08, y0, zf + 0.3, M.slab, { collide: false, bake: false });
      }
      cur = w1;
    }
    piece(cur, y0, X1, y1, M.plaster, { collide: false });
  }
  // entrance door, step and canopy
  const dx = X0 + 1.8 + 5 * 6 + 1.2;
  b.box(dx - 0.6, 0, zf - 0.05, dx + 0.6, 2.2, zf, M.paintmetal, { tint: PAINT.navy, skip: 'yZ', collide: false, bake: false, uvSeed: 77 });
  b.box(dx - 1.1, 0, zf - 1.2, dx + 1.1, 0.18, zf, M.slab, { skip: 'yZ' });
  b.box(dx - 1.3, 2.5, zf - 1.3, dx + 1.3, 2.62, zf, M.slab, { skip: 'Z', collide: false });
  // roof plant
  b.box(4, H + 0.3, 50, 7, H + 1.7, 52.5, M.paintmetal, { tint: PAINT.grey, edge: 1.0, collide: false });
  b.box(22, H + 0.3, 51, 24.4, H + 1.5, 53, M.galv, { edge: 1.0, collide: false });
  b.cylinder(30, 54, H + 0.3, H + 3.4, 1.3, M.rust, { edge: 0.9, collide: false });
  // wall services
  b.cylinder(-4.9, zf - 0.09, 0.2, H, 0.06, M.rust, { caps: 'none', collide: false, bake: false, edge: 0.9 });
  b.cylinder(25.3, zf - 0.09, 0.2, H, 0.06, M.rust, { caps: 'none', collide: false, bake: false, edge: 0.9 });
  b.box(1.0, 1.0, zf - 0.25, 1.8, 2.2, zf, M.paintmetal, { tint: PAINT.grey, skip: 'Z', collide: false, bake: false, uvSeed: 78 });
}

function gantry(b, x) {
  const R = M.rust, Y = { tint: PAINT.yellow };
  for (const sz of [-1, 1]) {
    for (const dx of [-2.2, 2.2]) {
      b.box(x + dx - 0.22, 0, sz * 11 - 0.22, x + dx + 0.22, 8.4, sz * 11 + 0.22, M.paintmetal, { ...Y, skip: 'y', uvSeed: 31 });
      b.box(x + dx - 0.45, 0, sz * 11 - 0.45, x + dx + 0.45, 0.3, sz * 11 + 0.45, M.concwall, { skip: 'y' });
    }
    b.box(x - 2.5, 8.4, sz * 11 - 0.3, x + 2.5, 8.9, sz * 11 + 0.3, M.paintmetal, { ...Y, uvSeed: 32 });
    b.box(x - 2.42, 4.0, sz * 11 - 0.08, x + 2.42, 4.25, sz * 11 + 0.08, R, { collide: false });
  }
  for (const dx of [-1.6, 1.6]) {
    b.box(x + dx - 0.25, 8.9, -12.2, x + dx + 0.25, 9.9, 12.2, M.paintmetal, { ...Y, uvSeed: 33, edge: 0.7 });
    b.box(x + dx - 0.3, 9.9, -12.2, x + dx + 0.3, 9.98, 12.2, R, { collide: false, bake: false, edge: 0.9 });
  }
  // trolley, cable and hook block
  b.box(x - 1.9, 9.98, 2.4, x + 1.9, 10.7, 4.6, M.paintmetal, { tint: PAINT.grey, uvSeed: 34 });
  b.box(x - 0.03, 5.2, 3.47, x + 0.03, 9.98, 3.53, M.rubber, { collide: false, bake: false, edge: 1.0 });
  b.box(x - 0.28, 4.6, 3.3, x + 0.28, 5.2, 3.7, M.paintmetal, { ...Y, uvSeed: 35, collide: false });
}

function tank(b, x, z, r, h, tint) {
  b.cylinder(x, z, 0, 0.5, r + 0.5, M.concwall, { caps: 'top', edge: 0.8 });
  b.cylinder(x, z, 0.5, h, r, M.paintmetal, { tint, caps: 'top', edge: 0.7 });
  for (let y = 2.5; y < h; y += 2.4) b.cylinder(x, z, y, y + 0.06, r + 0.02, M.rust, { caps: 'none', collide: false, bake: false, edge: 0.8 });
  // ladder
  const lx = x - r - 0.12;
  b.box(lx - 0.02, 0.5, z - 0.26, lx + 0.02, h + 0.9, z - 0.22, M.galv, { collide: false, bake: false, edge: 1 });
  b.box(lx - 0.02, 0.5, z + 0.22, lx + 0.02, h + 0.9, z + 0.26, M.galv, { collide: false, bake: false, edge: 1 });
  for (let y = 0.8; y < h + 0.8; y += 0.3) b.box(lx - 0.015, y, z - 0.22, lx + 0.015, y + 0.03, z + 0.22, M.galv, { collide: false, bake: false });
}

function gate(b, x, inward) {
  // sliding steel gate across z in [-5, 5]
  const x0 = inward > 0 ? x : x - 0.6, x1 = inward > 0 ? x + 0.6 : x;
  const gx0 = inward > 0 ? x + 0.55 : x - 0.67, gx1 = gx0 + 0.12;
  b.box(gx0, 0.12, -5.6, gx1, 4.3, 5.6, M.paintmetal, { tint: PAINT.dkgreen, uvSeed: 21 });
  for (let z = -5.2; z <= 5.21; z += 1.3) b.box(gx0 - 0.05, 0.12, z - 0.05, gx1 + 0.05, 4.3, z + 0.05, M.paintmetal, { tint: PAINT.dkgreen, collide: false, bake: false, uvSeed: 22 });
  for (const y of [0.12, 2.2, 4.2]) b.box(gx0 - 0.05, y, -5.6, gx1 + 0.05, y + 0.1, 5.6, M.paintmetal, { tint: PAINT.dkgreen, collide: false, bake: false, uvSeed: 23 });
  b.box(x0 - 0.1, 0, -6.3, x1 + 0.1, 5.6, -5.5, M.concwall, { skip: 'y' });
  b.box(x0 - 0.1, 0, 5.5, x1 + 0.1, 5.6, 6.3, M.concwall, { skip: 'y' });
  b.box(gx0 - 0.1, 0, -6, gx1 + 0.1, 0.12, 6, M.rust, { skip: 'y', collide: false, bake: false });
  for (const z of [-3.3, 0, 3.3]) {
    const bx = inward > 0 ? x + 2.4 : x - 2.4;
    b.cylinder(bx, z, 0, 1.0, 0.11, M.hazard, { caps: 'top' });
  }
}

function signBoard(b, x, z, facing) {
  // a steel board on two posts; the live clock face is drawn by a dynamic material in front of it
  for (const dz of [-2.6, 2.6]) b.box(x - 0.1, 0, z + dz - 0.1, x + 0.1, 8.2, z + dz + 0.1, M.rust, { skip: 'y' });
  b.box(x - 0.08, 5.6, z - 3.3, x + 0.08, 8.0, z + 3.3, M.paintmetal, { tint: PAINT.black, uvSeed: 55 });
}

function backdrop(b) {
  // Low-detail surroundings beyond the wall. Not collidable; coarse tessellation.
  const o = (extra = {}) => ({ collide: false, bake: false, edge: 5, ...extra });
  const blocks = [
    [-150, -120, 40, 26, 22, M.concwall], [-95, -150, 30, 30, 34, M.plaster], [-30, -110, 50, 24, 16, M.brick],
    [60, -130, 44, 30, 28, M.concwall], [130, -100, 36, 36, 40, M.plaster], [150, 30, 30, 50, 18, M.brick],
    [-160, 20, 34, 60, 14, M.concwall], [-140, 110, 50, 30, 24, M.plaster], [-40, 120, 40, 28, 30, M.concwall],
    [40, 110, 60, 24, 12, M.brick], [110, 130, 30, 30, 36, M.concwall], [220, -40, 40, 40, 52, M.plaster],
    [-240, -60, 44, 44, 46, M.concwall], [0, -200, 80, 30, 20, M.plaster], [-220, 140, 50, 40, 30, M.brick],
  ];
  blocks.forEach(([x, z, w, d, h, m], i) => {
    const tint = m === M.plaster ? [0.36 + 0.1 * rnd(i), 0.34 + 0.08 * rnd(i + 1), 0.30 + 0.06 * rnd(i + 2)] : null;
    b.box(x - w / 2, 0, z - d / 2, x + w / 2, h, z + d / 2, m, o({ tint, skip: 'y', uvSeed: 500 + i }));
    // window bands as inset strips
    for (let y = 4; y < h - 3; y += 3.6) {
      b.box(x - w / 2 - 0.05, y, z - d / 2 + 1.5, x + w / 2 + 0.05, y + 1.8, z + d / 2 - 1.5, M.window, o({ skip: 'yYzZ', uvSeed: 520 + i }));
      b.box(x - w / 2 + 1.5, y, z - d / 2 - 0.05, x + w / 2 - 1.5, y + 1.8, z + d / 2 + 0.05, M.window, o({ skip: 'yYxX', uvSeed: 540 + i }));
    }
  });
  // storage tanks behind the north-east wall
  b.cylinder(42, -58, 0, 15, 7.5, M.paintmetal, { tint: PAINT.white, caps: 'top', collide: false, bake: true, edge: 1.5 });
  b.cylinder(60, -57, 0, 12, 6.5, M.rust, { caps: 'top', collide: false, bake: true, edge: 1.5 });
  b.cylinder(74, -60, 0, 17, 5.0, M.paintmetal, { tint: PAINT.cream, caps: 'top', collide: false, bake: true, edge: 1.5 });
  // ship-to-shore cranes on the eastern horizon
  for (const [cx, cz] of [[190, -30], [205, 35], [180, 95]]) {
    const R = M.paintmetal, t = { tint: [0.42, 0.10, 0.05] };
    for (const dx of [-9, 9]) for (const dz of [-8, 8]) b.box(cx + dx - 1, 0, cz + dz - 1, cx + dx + 1, 46, cz + dz + 1, R, o({ ...t, skip: 'y', uvSeed: 600 }));
    b.box(cx - 10, 44, cz - 9, cx + 10, 47, cz + 9, R, o({ ...t, uvSeed: 601 }));
    b.box(cx - 46, 47, cz - 1.6, cx + 30, 50, cz + 1.6, R, o({ ...t, uvSeed: 602 }));
    b.box(cx - 2, 50, cz - 1.2, cx + 2, 72, cz + 1.2, R, o({ ...t, uvSeed: 603 }));
    b.box(cx - 6, 20, cz - 9, cx - 4, 22, cz + 9, R, o({ ...t, uvSeed: 604 }));
    b.box(cx + 4, 20, cz - 9, cx + 6, 22, cz + 9, R, o({ ...t, uvSeed: 604 }));
    b.box(cx - 5, 50, cz - 3, cx + 5, 55, cz + 3, M.paintmetal, o({ tint: PAINT.white, uvSeed: 605 }));
  }
}

export function buildMap() {
  const b = new WorldBuilder(0.6);

  // ground: fine grid in the yard, coarse apron outside
  b.ground(-84, -49, 84, 49, 0, M.asphalt, 0.5);
  b.ground(-720, -720, 720, 720, -0.06, M.gravel, 16);

  warehouseNorth(b);
  officeSouth(b);

  // perimeter walls
  wallRun(b, 10, 80.6, -45, 'x', -1);         // north-east
  wallRun(b, -80.6, -20, 45, 'x', 1, 4.6);    // south-west
  wallRun(b, 40, 80.6, 45, 'x', 1, 4.6);      // south-east
  wallRun(b, -45, -6.3, -80, 'z', -1);        // west
  wallRun(b, 6.3, 45, -80, 'z', -1);
  wallRun(b, -45, -6.3, 80, 'z', 1);          // east
  wallRun(b, 6.3, 45, 80, 'z', 1);
  gate(b, -80, 1); gate(b, 80, -1);

  // pavements
  b.box(-80, 0, -41, -72, 0.14, -36.5, M.slab, { skip: 'y' });
  b.box(-8, 0, -41, 10, 0.14, -36.5, M.slab, { skip: 'y' });
  b.box(-20, 0, 41.5, 40, 0.14, 45, M.slab, { skip: 'yZ' });
  b.box(10, 0, -45, 80, 0.14, -42.5, M.slab, { skip: 'yz' });

  // sled track along the avenue's south edge
  b.box(-77, 0, 7.5, 77, 0.07, 9.3, M.slab, { skip: 'y', edge: 0.6 });
  for (const z of [7.95, 8.85]) b.box(-77, 0.07, z - 0.035, 77, 0.19, z + 0.035, M.galv, { skip: 'y', collide: false, bake: false, edge: 0.6 });
  for (const x of [-77.4, 77.4]) b.box(x - 0.4, 0, 7.4, x + 0.4, 1.1, 9.4, M.hazard, { skip: 'y' });

  // --- container stacks -------------------------------------------------
  const stacks = [
    // north block
    [-55, -12, 0, 2], [-48.7, -12.1, 0, 1], [-55, -14.7, 0, 1],
    [-36, -25, 90, 2], [-33.3, -25, 90, 2], [-30.6, -24.6, 87, 1],
    [-14, -14, 0, 2], [-14, -16.65, 1.5, 2], [-7.6, -14.2, 0, 1],
    [8, -29, 90, 1], [10.8, -29, 90, 2],
    [28, -13.5, 0, 2], [34.3, -13.5, 0, 2], [28, -16.2, 0, 1],
    [54, -19, 33, 1],
    // south block
    [-60, 14.5, 0, 1], [-60, 17.2, 0, 2], [-40, 29, 90, 2], [-37.3, 29, 90, 1],
    [-10, 13.5, 0, 2], [-3.6, 13.6, -2, 1], [18, 27, 90, 2], [20.7, 27, 90, 2], [23.4, 27.4, 93, 1],
    [44, 13.5, 0, 2], [50.3, 13.5, 0, 1], [63, 31, 18, 1],
  ];
  stacks.forEach(([x, z, r, n], i) => stack(b, x, z, r, n, i + 1));
  // a third tier bridging two stacks
  container(b, 31.1, -13.5, 0.8, CH * 2, 'white');
  // row against the south-west wall
  for (let i = 0; i < 7; i++) stack(b, -73 + i * 6.3, 42.4, (rnd(i) - 0.5) * 1.2, 1 + Math.floor(rnd(i * 5 + 2) * 2.6), 40 + i);

  // --- loose cover ------------------------------------------------------
  // crate steps up to the roof of stack [-14,-14]
  crate(b, -19.2, -11.2, 1.0, 5); crate(b, -18.3, -13.1, 1.2, -8); crate(b, -18.4, -13.0, 0.75, 12, 1.2);
  crate(b, -44, -6.9, 1.2, 12); crate(b, -42.6, -7.3, 1.0, -6); crate(b, -43.4, -7.0, 0.8, 30, 1.2);
  crate(b, 20, 7.0, 1.2, 4); crate(b, 21.4, 6.6, 1.2, -3); crate(b, 20.6, 6.8, 1.0, 16, 1.2);
  crate(b, 4, -8.2, 1.0, 22); crate(b, -26, 20, 1.2, 40); crate(b, -27.5, 21, 1.0, 10);
  crate(b, 56, 5.9, 1.2, -10); crate(b, 38, -31, 1.2, 6); crate(b, 39.4, -31.3, 1.0, -14); crate(b, 38.6, -31.1, 1.0, 9, 1.2);
  crate(b, -66, -6.6, 1.2, 0); crate(b, 66, -8, 1.2, 25); crate(b, -52, 30, 1.2, 14); crate(b, 34, 34, 1.2, -20); crate(b, 35.3, 34.6, 0.8, 5);
  const barrels = [[-46.5, -7.8, 'blue'], [-41.2, -6.2, 'red'], [5.6, -7.6, 'blue'], [5.1, -8.6, 'yellow'], [22.9, 6.9, 'red'], [-25, 21.6, 'blue'],
    [57.6, 5.4, 'blue'], [58.1, 6.1, 'blue'], [57.4, 6.4, 'red'], [30, -31.5, 'yellow'], [-70, 20, 'red'], [-70.6, 20.6, 'blue'], [-69.8, 20.8, 'blue'],
    [12, 35, 'red'], [70, -20, 'blue'], [70.5, -19.3, 'yellow'], [-8, 30, 'blue'], [-58, -30, 'red'], [-57.3, -30.4, 'red']];
  barrels.forEach(([x, z, c]) => barrel(b, x, z, c));
  const jb = [[-62, -6.4, 0], [-30, -6.4, 0], [-26.9, -6.4, 0], [14, -6.4, 0], [46, -6.5, 2], [49.1, -6.4, 0], [-48, 6.4, 0], [-16, 6.4, 0], [34, 6.5, -2], [64, 6.4, 0],
    [0, -20, 90], [0, -23.1, 90], [-45, 20, 70], [30, 20, 15], [60, -32, 80], [-20, 34, 0], [-16.9, 34, 0]];
  jb.forEach(([x, z, r], i) => jersey(b, x, z, r, 3, i % 4 === 0 ? M.hazard : M.concwall));
  pallets(b, -50, -30, 12, 6); pallets(b, -48.5, -30.4, -4, 3); pallets(b, 24, -33, 80, 5); pallets(b, 50, 28, 30, 7); pallets(b, -30, 10.6, 3, 4); pallets(b, 8, 20, 50, 5);

  // --- structures ----------------------------------------------------------
  gantry(b, 14);
  tank(b, 62, -33, 4.2, 8.5, PAINT.white);
  // guard booth by the west gate
  b.box(-76, 0, -15, -72.4, 2.8, -11.4, M.plaster, { tint: PAINT.cream, skip: 'y', uvSeed: 91 });
  b.box(-76.25, 2.8, -15.25, -72.15, 2.95, -11.15, M.slab, {});
  b.box(-72.4, 1.0, -14.4, -72.34, 2.2, -12.0, M.window, { skip: 'xyYzZ', collide: false, bake: false, uvSeed: 92 });
  b.box(-75.2, 0, -11.4, -74.2, 2.1, -11.34, M.paintmetal, { tint: PAINT.navy, skip: 'yz', collide: false, bake: false, uvSeed: 93 });
  // pipe rack along the north-east wall
  for (let x = 14; x <= 78; x += 8) {
    b.box(x - 0.08, 0, -44.2, x + 0.08, 3.6, -44.04, M.rust, { skip: 'y', collide: false });
    b.box(x - 0.08, 3.5, -45, x + 0.08, 3.62, -43.2, M.rust, { collide: false, bake: false });
  }
  b.cylinder(3.85, -43.95, 12, 79, 0.2, M.paintmetal, { tint: PAINT.sand, axis: 'x', edge: 0.7, collide: false });
  b.cylinder(3.78, -43.48, 12, 79, 0.11, M.rust, { axis: 'x', edge: 0.7, collide: false, bake: false });
  b.cylinder(3.9, -44.5, 12, 79, 0.16, M.galv, { axis: 'x', edge: 0.7, collide: false, bake: false });
  // light masts
  mast(b, -64, -7.2, 0, 1); mast(b, -32, 10.2, 0, -1); mast(b, 0, -7.2, 0, 1); mast(b, 34, 10.2, 0, -1); mast(b, 66, -7.2, 0, 1);
  mast(b, -40, -36, 0, 1); mast(b, 30, -40, 0, 1); mast(b, 56, 38, 0, -1); mast(b, -66, 34, 0, -1);
  // clock boards (faces added by the game)
  signBoard(b, 78.2, 0, -1); signBoard(b, -78.2, 0, 1);

  backdrop(b);

  const data = b.finish();
  data.info = {
    bounds: { x0: -80, x1: 80, z0: -45, z1: 45 },
    spawn: { x: -70, y: 0, z: 0, yaw: -Math.PI / 2 },
    clocks: [
      { x: 78.1, y: 6.8, z: 0, nx: -1, nz: 0, w: 6.0, h: 2.0 },
      { x: -78.1, y: 6.8, z: 0, nx: 1, nz: 0, w: 6.0, h: 2.0 },
      { x: 12.15, y: 9.4, z: 0, nx: -1, nz: 0, w: 5.0, h: 0.8 },
      { x: 15.85, y: 9.4, z: 0, nx: 1, nz: 0, w: 5.0, h: 0.8 },
    ],
    sled: { z: 8.4, x0: -74, x1: 74, y: 0.19 },
    targets: [
      [-50, 0, -4, 1], [-20, 0, 4.5, 1], [10, 0, -3, -1], [40, 0, 3, -1], [70, 0, -2, -1], [-36, 0, -32, 0], [-5, 0, -34, 0], [20, 0, -22, -1],
      [45, 0, -34, -1], [-64, 0, 28, 1], [-20, 0, 26, 0], [6, 0, 38, 0], [52, 0, 22, -1], [72, 0, 38, -1], [-55, 1.2, -43, 0], [-18, 1.2, -43, 0],
      [-14, CH * 2, -15.3, 0], [31, CH * 3, -13.5, 0],
    ],
    sentries: [
      { x: 72, y: 0, z: -6 }, { x: -30, y: 1.2, z: -42.5 }, { x: 44, y: CH * 2, z: 13.5 }, { x: -10, y: CH * 2, z: 13.5 }, { x: 66, y: 0, z: 30 }, { x: -60, y: CH * 2, z: 17.2 },
    ],
    paint: PAINT,
  };
  return data;
}
