import test from 'node:test';
import assert from 'node:assert/strict';
import { Vector3 } from 'three';
import { REL, gammaOf, addVelocity, boost, aberrate, unaberrate, doppler, lookback, Worldline } from '../src/physics/relativity.js';

const near = (a, b, eps = 1e-9) => assert.ok(Math.abs(a - b) < eps, `${a} != ${b}`);

test('velocity addition: collinear', () => {
  REL.c = 20;
  const u = addVelocity(new Vector3(0.9 * 20, 0, 0), new Vector3(0.9 * 20, 0, 0));
  near(u.x / 20, 1.8 / 1.81);
});

test('velocity addition never exceeds c', () => {
  REL.c = 20;
  for (let i = 0; i < 2000; i++) {
    const r = () => Math.random() * 2 - 1;
    const a = new Vector3(r(), r(), r()).normalize().multiplyScalar(Math.random() * 0.9999 * 20);
    const b = new Vector3(r(), r(), r()).normalize().multiplyScalar(Math.random() * 0.9999 * 20);
    assert.ok(addVelocity(a, b).length() < 20);
  }
});

test('velocity addition agrees with boosting a worldline', () => {
  REL.c = 20;
  const v = new Vector3(9, 2, -5);
  const uP = new Vector3(-3, 12, 7);
  const u = addVelocity(uP, v);
  // a particle moving with u in S: displacement (u dt, dt). In S' it must move with uP.
  const dx = new Vector3();
  const dtP = boost(u.clone().multiplyScalar(2), 2, v, dx);
  near(dx.x / dtP, uP.x, 1e-9); near(dx.y / dtP, uP.y, 1e-9); near(dx.z / dtP, uP.z, 1e-9);
});

test('boost preserves the interval', () => {
  REL.c = 20;
  const v = new Vector3(11, -7, 3);
  const dx = new Vector3(5, 9, -4), dt = 1.3;
  const o = new Vector3();
  const dtP = boost(dx, dt, v, o);
  near(400 * dt * dt - dx.lengthSq(), 400 * dtP * dtP - o.lengthSq(), 1e-8);
});

test('aberration: null vectors stay null, round trip, forward compression', () => {
  REL.c = 20;
  const v = new Vector3(0.9 * 20, 0, 0);
  const d = new Vector3(3, 4, 12);
  const a = aberrate(d, v);
  const back = unaberrate(a, v);
  near(back.x, d.x, 1e-9); near(back.y, d.y, 1e-9); near(back.z, d.z, 1e-9);
  // classic formula cosθ' = (cosθ + β)/(1 + β cosθ) for direction TO the source
  const cos = d.x / d.length();
  const cosP = a.x / a.length();
  near(cosP, (cos + 0.9) / (1 + 0.9 * cos), 1e-12);
});

test('doppler: head-on and receding', () => {
  REL.c = 20;
  const v = new Vector3(0.6 * 20, 0, 0);
  near(doppler(new Vector3(1, 0, 0), v), 2);     // sqrt((1+β)/(1-β)) = 2
  near(doppler(new Vector3(-1, 0, 0), v), 0.5);
  // co-moving source and observer: no shift in any direction
  near(doppler(new Vector3(0.3, 0.5, -0.2).normalize(), v, v), 1);
});

test('lookback lands on the past light cone', () => {
  REL.c = 20;
  const q = new Vector3(30, 2, -11), w = new Vector3(15, 0, 6);
  const s = lookback(q, w);
  const e = q.clone().addScaledVector(w, -s);
  near(e.length(), 20 * s, 1e-9);
  assert.ok(s > 0);
});

test('worldline retarded time across kinks', () => {
  REL.c = 20;
  const wl = new Worldline(0, new Vector3(0, 0, 0), new Vector3(15, 0, 0));
  wl.kink(2, new Vector3(-15, 0, 0));
  wl.kink(4, new Vector3(0, 0, 10));
  const xo = new Vector3(50, 0, 20);
  for (const to of [1, 3, 4.5, 6, 9]) {
    const { t } = wl.retardedTime(xo, to);
    const p = wl.positionAt(t);
    near(p.distanceTo(xo), 20 * (to - t), 1e-7);
  }
});

test('gamma', () => {
  REL.c = 20;
  near(gammaOf(new Vector3(0.6 * 20, 0, 0)), 1.25);
});
