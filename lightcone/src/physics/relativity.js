// Special-relativity core. All quantities live in the world rest frame S unless noted.
// Units: metres, seconds. The speed of light is REL.c (deliberately small so that
// a human-scale map is relativistic).
import { Vector3 } from 'three';

export const REL = { c: 20 };

const _a = new Vector3();
const _b = new Vector3();

export function gammaOf(v) {
  const b2 = v.lengthSq() / (REL.c * REL.c);
  return 1 / Math.sqrt(Math.max(1e-12, 1 - b2));
}

// Relativistic velocity addition. `uPrime` is a velocity measured in a frame S'
// that moves with velocity `v` relative to S. Returns the same velocity measured in S.
export function addVelocity(uPrime, v, out = new Vector3()) {
  const c2 = REL.c * REL.c;
  const v2 = v.lengthSq();
  if (v2 < 1e-12) return out.copy(uPrime);
  const g = 1 / Math.sqrt(1 - v2 / c2);
  const dot = uPrime.dot(v);
  const denom = 1 + dot / c2;
  // u = [ u'/γ + v (1 + γ/(γ+1) · u'·v/c²) ] / (1 + u'·v/c²)
  const k = 1 + (g / (g + 1)) * (dot / c2);
  _a.copy(uPrime).multiplyScalar(1 / g);
  _b.copy(v).multiplyScalar(k);
  return out.copy(_a).add(_b).multiplyScalar(1 / denom);
}

// Lorentz boost of a displacement four-vector (dx, dt) from S into the frame
// moving with velocity v. Returns dt'; writes dx' into outX.
export function boost(dx, dt, v, outX = new Vector3()) {
  const c2 = REL.c * REL.c;
  const v2 = v.lengthSq();
  if (v2 < 1e-12) { outX.copy(dx); return dt; }
  const g = 1 / Math.sqrt(1 - v2 / c2);
  const dv = dx.dot(v);
  const k = ((g - 1) / v2) * dv - g * dt;
  const dtP = g * (dt - dv / c2);
  outX.copy(dx).addScaledVector(v, k);
  return dtP;
}

// Apparent (observer-frame) displacement of a light source whose emission event sits
// at world displacement d from the observer event, on the observer's past light cone.
// This is the aberration formula written as a boost of the null vector (d, -|d|/c).
export function aberrate(d, v, out = new Vector3()) {
  boost(d, -d.length() / REL.c, v, out);
  return out;
}

// Inverse: direction seen in the observer frame -> direction in the world frame.
export function unaberrate(dPrime, v, out = new Vector3()) {
  _a.copy(v).multiplyScalar(-1);
  const save = _a.clone();
  boost(dPrime, -dPrime.length() / REL.c, save, out);
  return out;
}

// Doppler factor D = ν_observed / ν_emitted for light arriving from world direction
// n (unit, pointing from observer to source). Observer velocity vObs, source velocity vSrc.
export function doppler(n, vObs, vSrc = null) {
  const c = REL.c;
  let D = gammaOf(vObs) * (1 + vObs.dot(n) / c);
  if (vSrc) D /= gammaOf(vSrc) * (1 + vSrc.dot(n) / c);
  return D;
}

// Solve for the emission event of a uniformly moving point: where was it when it
// emitted the light that reaches the observer now? `q` is the point's position *now*
// (world-simultaneous with the observer event) relative to the observer, `w` its velocity.
// Returns s >= 0, the look-back time: the light left at t_now - s from q - w s.
export function lookback(q, w) {
  const c = REL.c;
  const a = c * c - w.lengthSq();
  const b = q.dot(w);
  const disc = b * b + a * q.lengthSq();
  return (-b + Math.sqrt(Math.max(0, disc))) / a;
}

// A piecewise-linear worldline. Segment i starts at time t[i], position x[i], with
// constant velocity v[i] until t[i+1] (or tEnd). Before tStart / after tEnd the
// object does not exist (birth and death events).
export class Worldline {
  constructor(t0, x0, v0) {
    this.t = [t0];
    this.x = [x0.clone()];
    this.v = [v0.clone()];
    this.tStart = t0;
    this.tEnd = Infinity;
  }

  // Change velocity at time t (must be >= last segment start).
  kink(t, v) {
    const p = this.positionAt(t);
    this.t.push(t); this.x.push(p); this.v.push(v.clone());
  }

  end(t) { this.tEnd = t; }

  segmentAt(t) {
    let i = this.t.length - 1;
    while (i > 0 && this.t[i] > t) i--;
    return i;
  }

  positionAt(t, out = new Vector3()) {
    const i = this.segmentAt(t);
    return out.copy(this.x[i]).addScaledVector(this.v[i], t - this.t[i]);
  }

  velocityAt(t) { return this.v[this.segmentAt(t)]; }

  // Drop segments that end before tMin (keeps memory bounded for long-lived objects).
  prune(tMin) {
    while (this.t.length > 2 && this.t[1] < tMin) {
      this.t.shift(); this.x.shift(); this.v.shift();
    }
  }

  // Intersection of this worldline with the past light cone of the event (xo, to).
  // Because |v| < c the function f(t) = t + |x(t) - xo|/c - to is strictly increasing,
  // so the root is unique. Returns { t, seg } (unclamped by birth/death; caller checks).
  retardedTime(xo, to) {
    const c = REL.c;
    // find segment: last segment whose start event is inside/on the past light cone
    let i = this.t.length - 1;
    while (i > 0) {
      const f = this.t[i] + _a.copy(this.x[i]).sub(xo).length() / c - to;
      if (f <= 0) break;
      i--;
    }
    // position at time `to` if it had always moved on segment i
    _a.copy(this.x[i]).addScaledVector(this.v[i], to - this.t[i]).sub(xo);
    const s = lookback(_a, this.v[i]);
    return { t: to - s, seg: i };
  }
}
