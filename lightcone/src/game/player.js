// First-person controller with relativistic dynamics. The stick commands a celerity
// (w = gamma * beta, the spatial part of the four-velocity over c): pushing harder always
// adds momentum but the speed only creeps towards c.
import { Vector3, Quaternion, Euler } from 'three';
import { REL } from '../physics/relativity.js';

export const GEARS = [0.2, 0.5, 0.8, 0.95, 0.99, 0.999];
const RADIUS = 0.36, HEIGHT = 1.78, EYE = 1.65, STEP = 0.5, GRAVITY = 16, JUMP = 5.6;
const _e = new Euler(0, 0, 0, 'YXZ');

export class Player {
  constructor(info, solids) {
    this.info = info;
    this.solids = solids.filter((s) => s.collide);
    this.pos = new Vector3(); this.vel = new Vector3(); this.w = new Vector3();
    this.eye = new Vector3(); this.quat = new Quaternion(); this.fwd = new Vector3();
    this.yaw = 0; this.pitch = 0; this.vy = 0; this.onGround = true;
    this.gear = 1; this.tau = 0; this.health = 100; this.bob = 0; this.odometer = 0;
    this.history = [];   // { t, x, y, z } samples of the eye, for anything that has to *see* the player
    this.respawn(0);
  }

  respawn(t) {
    const s = this.info.spawn;
    this.pos.set(s.x, s.y, s.z); this.vel.set(0, 0, 0); this.w.set(0, 0, 0); this.vy = 0;
    this.yaw = s.yaw; this.pitch = 0; this.health = 100; this.history.length = 0;
    this._orient();
    this.history.push({ t, x: this.eye.x, y: this.eye.y, z: this.eye.z });
  }

  get beta() { return this.vel.length() / REL.c; }
  get gamma() { const b = Math.min(this.beta, 0.99999); return 1 / Math.sqrt(1 - b * b); }

  look(dx, dy) {
    this.yaw -= dx; this.pitch = Math.max(-1.45, Math.min(1.45, this.pitch - dy));
  }

  _orient() {
    _e.set(this.pitch, this.yaw, 0);
    this.quat.setFromEuler(_e);
    this.fwd.set(0, 0, -1).applyQuaternion(this.quat);
    this.eye.set(this.pos.x, this.pos.y + EYE + Math.sin(this.bob) * 0.022 * Math.min(1, this.w.length() * 3), this.pos.z);
  }

  // Highest walkable surface under the feet (0 = yard floor).
  _floor(x, y, z) {
    let top = 0;
    for (const s of this.solids) {
      const t = s.cy + s.hy;
      if (s.off || t > y + STEP || t <= top) continue;
      const rx = x - s.cx, rz = z - s.cz;
      if (s.kind === 0) {
        const lx = rx * s.c - rz * s.s, lz = rx * s.s + rz * s.c;
        if (Math.abs(lx) < s.hx + RADIUS * 0.6 && Math.abs(lz) < s.hz + RADIUS * 0.6) top = t;
      } else if (rx * rx + rz * rz < (s.r + RADIUS * 0.6) ** 2) top = t;
    }
    return top;
  }

  // Push the body cylinder out of everything it overlaps. Returns true if it touched a wall.
  _resolve() {
    const p = this.pos; let hit = false;
    const b = this.info.bounds;
    for (let pass = 0; pass < 2; pass++) for (const s of this.solids) {
      const top = s.cy + s.hy, bot = s.cy - s.hy;
      if (s.off || top <= p.y + STEP || bot >= p.y + HEIGHT) continue;   // off: an open door
      const rx = p.x - s.cx, rz = p.z - s.cz;
      if (s.kind === 0) {
        const lx = rx * s.c - rz * s.s, lz = rx * s.s + rz * s.c;
        const qx = Math.max(-s.hx, Math.min(s.hx, lx)), qz = Math.max(-s.hz, Math.min(s.hz, lz));
        let dx = lx - qx, dz = lz - qz; const d2 = dx * dx + dz * dz;
        if (d2 >= RADIUS * RADIUS) continue;
        let push;
        if (d2 > 1e-10) { const d = Math.sqrt(d2); push = RADIUS - d; dx /= d; dz /= d; }
        else {   // centre is inside: leave through the nearest face
          const ex = s.hx - Math.abs(lx), ez = s.hz - Math.abs(lz);
          if (ex < ez) { dx = Math.sign(lx) || 1; dz = 0; push = ex + RADIUS; } else { dx = 0; dz = Math.sign(lz) || 1; push = ez + RADIUS; }
        }
        const wx = dx * s.c + dz * s.s, wz = -dx * s.s + dz * s.c;
        p.x += wx * push; p.z += wz * push; this._slide(wx, wz); hit = true;
      } else {
        const d2 = rx * rx + rz * rz, R = s.r + RADIUS;
        if (d2 >= R * R) continue;
        const d = Math.sqrt(d2) || 1e-4;
        p.x += (rx / d) * (R - d); p.z += (rz / d) * (R - d); this._slide(rx / d, rz / d); hit = true;
      }
    }
    if (p.x < b.x0 + 0.6) { p.x = b.x0 + 0.6; this._slide(1, 0); }
    if (p.x > b.x1 - 0.6) { p.x = b.x1 - 0.6; this._slide(-1, 0); }
    if (p.z < b.z0 + 0.6) { p.z = b.z0 + 0.6; this._slide(0, 1); }
    if (p.z > b.z1 - 0.6) { p.z = b.z1 - 0.6; this._slide(0, -1); }
    return hit;
  }

  _slide(nx, nz) {
    const d = this.w.x * nx + this.w.z * nz;
    if (d < 0) { this.w.x -= d * nx; this.w.z -= d * nz; }
  }

  // dt: world-frame time step. input: { mx, mz (stick, camera frame), jump, boost }
  update(t, dt, input) {
    const c = REL.c;
    // commanded celerity
    const gear = input.boost ? GEARS.length - 1 : this.gear;
    const bt = input.beta !== undefined ? input.beta : GEARS[gear], wMax = bt / Math.sqrt(1 - bt * bt);   // input.beta: cruise speed set directly
    const sy = Math.sin(this.yaw), cy = Math.cos(this.yaw);
    let wx = -sy * input.mz + cy * input.mx, wz = -cy * input.mz - sy * input.mx;   // mz: forward, mx: right
    const wl = Math.hypot(wx, wz);
    if (wl > 1) { wx /= wl; wz /= wl; }
    wx *= wMax; wz *= wMax;
    // thrust: a proper acceleration that scales with the selected gear, so every gear spools up in about a second
    const k = (this.onGround ? (wl > 0.01 ? 2.4 : 5.0) : 0.5) * dt;
    const f = Math.min(1, k * this.gamma);   // proper-time response: a fast pilot's second is short
    this.w.x += (wx - this.w.x) * f; this.w.z += (wz - this.w.z) * f;
    if (wl < 0.01 && this.w.lengthSq() < 1e-4) this.w.set(0, 0, 0);

    if (this.onGround && input.jump) { this.vy = JUMP; this.onGround = false; }
    if (!this.onGround) this.vy -= GRAVITY * dt;

    // celerity -> velocity
    const w2 = this.w.x * this.w.x + this.w.z * this.w.z;
    const g = Math.sqrt(1 + w2);
    let vx = (this.w.x / g) * c, vz = (this.w.z / g) * c, vy = this.vy;
    const lim = 0.9995 * c, hs = Math.hypot(vx, vz);
    const vyMax = Math.sqrt(Math.max(0, lim * lim - hs * hs));
    vy = Math.max(-vyMax, Math.min(vyMax, vy));

    // move in sub-steps small enough that nothing is tunnelled through
    const dist = Math.hypot(vx, vy, vz) * dt, n = Math.max(1, Math.ceil(dist / 0.22));
    const p = this.pos;
    for (let i = 0; i < n; i++) {
      p.x += (vx * dt) / n; p.z += (vz * dt) / n; p.y += (vy * dt) / n;
      this._resolve();
      const fl = this._floor(p.x, p.y, p.z);
      if (p.y <= fl) { p.y = fl; if (this.vy < 0) this.vy = 0; this.onGround = true; }
      else if (this.onGround && p.y - fl < STEP && this.vy <= 0) p.y = fl;   // stick to steps and ramps going down
      else this.onGround = false;
    }
    // what the collision left of the motion is the real velocity
    const wg = Math.sqrt(1 + this.w.x * this.w.x + this.w.z * this.w.z);
    this.vel.set((this.w.x / wg) * c, this.onGround ? 0 : vy, (this.w.z / wg) * c);
    const sp = this.vel.length();
    if (sp > lim) this.vel.multiplyScalar(lim / sp);
    this.tau += dt / this.gamma;
    this.odometer += sp * dt;
    if (this.onGround) this.bob += Math.min(sp, 7) * dt * 1.9;
    this._orient();
    const h = this.history;
    h.push({ t: t + dt, x: this.eye.x, y: this.eye.y - 0.45, z: this.eye.z });
    while (h.length > 2 && h[1].t < t - 30) h.shift();
  }

  // Where does an observer at (ox,oy,oz) see the player at world time t? Light-delayed
  // lookup in the recorded history. Returns the history sample (or null if no light has arrived yet).
  seenFrom(ox, oy, oz, t) {
    const h = this.history, c = REL.c;
    for (let i = h.length - 1; i >= 0; i--) {
      const s = h[i];
      if (s.t + Math.hypot(s.x - ox, s.y - oy, s.z - oz) / c <= t) return s;
    }
    return null;
  }
}

export { RADIUS as PLAYER_RADIUS, HEIGHT as PLAYER_HEIGHT };
