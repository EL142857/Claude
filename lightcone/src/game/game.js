// The game: a firing range where light is slow. Everything is simulated in the yard's rest
// frame; what the player *sees* is reconstructed each frame from light-travel delay.
import * as THREE from 'three';
import { REL, addVelocity, unaberrate } from '../physics/relativity.js';
import { Tracer } from '../world/bake.js';
import { Player, GEARS } from './player.js';
import { Prop, buildTargetPlate, buildTargetBase, buildSentryBase, buildSentryHead, buildSled, buildGun } from './props.js';
import { Glow } from './tracers.js';
import { Clock } from './displays.js';
import { Sound } from './audio.js';
import { Hud } from './hud.js';
import { initTouch } from './touch.js';
import { NUM_FLASH, NUM_HITS } from '../render/chunks.glsl.js';

const AMMO = [
  { name: '亚光速弹', beta: 0.5, color: [34, 19, 7], kind: 0, width: 0.03 },
  { name: '高速弹', beta: 0.9, color: [34, 28, 15], kind: 0, width: 0.03 },
  { name: '光脉冲', beta: 1.0, color: [10, 36, 22], kind: 2, width: 0.045 },
];
const C_STEPS = [20, 40, 10];
const SLED_BETA = 0.7, FIRE_RATE = 7.5, SENTRY_BETA = 0.9;
const V = () => new THREE.Vector3();
const _a = V(), _b = V(), _c = V(), _d = V(), _m = new THREE.Matrix4(), _m2 = new THREE.Matrix4(), _q = new THREE.Quaternion(), _e = new THREE.Euler();
const ZERO = V();

export function startGame(engine, params) {
  const api = window.__lc, info = engine.info, S = engine.shared;
  const qName = api.qName || 'high';
  const hud = new Hud(document.getElementById('ui'), qName, GEARS);
  const sound = new Sound();
  const tracer = new Tracer(engine.mapData.solids);
  const player = new Player(info, engine.mapData.solids);
  const glow = new Glow(engine);
  const canvas = engine.canvas;

  const G = {
    t: 0, mode: 'world', slow: false, ownView: true, minkOwn: false, marks: false, sentriesOn: true,
    ammo: 0, cIdx: 0, score: 0, paused: true, lastHurt: -100, fireClock: 0, recoil: 0, ads: 0,
    bullets: [], events: [], flashes: [], hitI: 0, flashI: 2, muzzleI: 0, fps: 60,
  };

  // ------------------------------------------------------------------ world objects
  const targets = info.targets.map(([x, y, z, f], i) => {
    const nx = f, nz = f === 0 ? (z > 0 ? -1 : 1) : 0;
    const rot = Math.atan2(nx, nz);
    const base = new Prop(engine, buildTargetBase, { edge: 0.5 });
    base.matrix.makeRotationY(rot).setPosition(x, y, z); base.light(x, y + 1, z);
    const plate = new Prop(engine, buildTargetPlate, { edge: 0.25 });
    plate.light(x, y + 1, z);
    return { id: i + 1, pos: new THREE.Vector3(x, y + 0.115, z), n: new THREE.Vector3(nx, 0, nz), rot, plate, hits: [], center: new THREE.Vector3(x, y + 1.2, z) };
  });
  // the plate's lean (radians) at world time t, from its record of hits
  const plateAngle = (tg, t) => {
    let h = -Infinity;
    for (const x of tg.hits) if (x <= t && x > h) h = x;
    const s = t - h;
    if (!(s < 8)) return 0;
    if (s < 0.25) return 1.5 * (s / 0.25) ** 2;
    if (s < 7.2) return 1.5 - 0.12 * Math.exp(-(s - 0.25) * 6) * Math.abs(Math.sin((s - 0.25) * 22));
    const k = (s - 7.2) / 0.8; return 1.5 * (1 - k * k * (3 - 2 * k));
  };
  const plateUp = (tg, t) => plateAngle(tg, t) < 0.05;

  const sentries = info.sentries.map((p, i) => {
    const base = new Prop(engine, buildSentryBase, { edge: 0.4 });
    base.matrix.makeTranslation(p.x, p.y, p.z); base.light(p.x, p.y + 1, p.z);
    const head = new Prop(engine, buildSentryHead, { edge: 0.3 });
    head.light(p.x, p.y + 1.3, p.z);
    return { id: i + 1, pivot: new THREE.Vector3(p.x, p.y + 1.24, p.z), yaw: i * 1.3, pitch: 0, hp: 3, deadT: -Infinity, cool: 1 + i * 0.4, burst: 0, tracking: false, head, base };
  });
  const sentryDead = (s, t) => t >= s.deadT && t < s.deadT + 18;

  // sled: shuttles along its rails at constant speed, reversing at the buffers
  const sd = info.sled, SA = sd.x0 + 7, SB = sd.x1 - 7, SSPAN = SB - SA;
  const sledState = (t, out) => {
    const v = SLED_BETA * REL.c;
    let ph = (t * v) % (2 * SSPAN); if (ph < 0) ph += 2 * SSPAN;
    out.x = ph < SSPAN ? SA + ph : SB - (ph - SSPAN); out.dir = ph < SSPAN ? 1 : -1;
    return out;
  };
  const sledX = (t) => sledState(t, _ss).x; const _ss = { x: 0, dir: 1 };
  const sled = new Prop(engine, buildSled, { edge: 0.3 });
  const sledPlate = new Prop(engine, buildTargetPlate, { edge: 0.25 });
  const sledTarget = { id: 'S', hits: [], n: new THREE.Vector3(0, 0, -1), local: new THREE.Vector3(2.35, 0.36, 0) };
  const sledClocks = [
    new Clock(engine, { x: -0.2, y: 0.77, z: -0.095, nx: 0, nz: -1, w: 2.0, h: 0.62 }, [3, 22, 9]),
    new Clock(engine, { x: -0.2, y: 0.77, z: 0.095, nx: 0, nz: 1, w: 2.0, h: 0.62 }, [3, 22, 9]),
  ];
  const clocks = info.clocks.map((d) => new Clock(engine, d));

  const gun = new Prop(engine, buildGun, { viewmodel: true });
  gun.u.uPropVis.value = 0.7;

  // ------------------------------------------------------------------ helpers
  // Solve t_r + |x(t_r) - eye| / c = t for a path with speed < c (monotone, so bisection is safe).
  const retard = (xOf, eye, t, y, z) => {
    const c = REL.c; let lo = t - 600 / c, hi = t;
    for (let i = 0; i < 34; i++) {
      const m = (lo + hi) / 2, x = xOf(m);
      if (m + Math.hypot(x - eye.x, y - eye.y, z - eye.z) / c > t) hi = m; else lo = m;
    }
    return lo;
  };
  const event = (kind, t, pos, data = {}) => { const e = { kind, t, x: pos.x, y: pos.y, z: pos.z, seen: false, ...data }; G.events.push(e); return e; };
  const lightAt = (t, pos, rgb, dur, slot) => {
    const i = slot !== undefined ? slot : (G.flashI = 2 + ((G.flashI - 1) % (NUM_FLASH - 2)));
    G.flashes[i] = { t };
    S.uFlashPos.value[i].set(pos.x, pos.y, pos.z, 0); S.uFlashCol.value[i].set(rgb[0], rgb[1], rgb[2], REL.c * dur);
  };
  const scar = (t, pos) => { const i = G.hitI = (G.hitI + 1) % NUM_HITS; S.uHits.value[i].set(pos.x, pos.y, pos.z, 0); S.uHits.value[i].t0 = t; };

  function reset(full = true) {
    G.t = 0; player.tau = 0; G.bullets.length = 0; G.events.length = 0; G.flashes.length = 0; G.score = 0; G.fireClock = 0;
    glow.clear();
    for (const v of S.uHits.value) { v.set(0, -1000, 0, -1); v.t0 = undefined; }
    for (const v of S.uFlashCol.value) v.w = 0;
    for (const tg of targets) tg.hits.length = 0; sledTarget.hits.length = 0;
    for (const s of sentries) { s.hp = 3; s.deadT = -Infinity; s.cool = 1 + s.id * 0.4; s.burst = 0; }
    if (full) player.respawn(0);
  }

  // ------------------------------------------------------------------ shooting
  function spawnBullet(t, origin, u, enemy, ammo, owner) {
    const c = REL.c;
    let speed = u.length(); if (speed > c) { u.multiplyScalar(c / speed); speed = c; }
    const d = u.clone().multiplyScalar(1 / speed);
    let L = tracer.trace(origin.x, origin.y, origin.z, d.x, d.y, d.z, 420, false);
    const hitStatic = L !== Infinity; if (!hitStatic) L = 420;
    const b = {
      t0: t, x0: origin.clone(), u: u.clone(), d, speed, L, t1: t + L / speed, hitStatic, enemy, owner, ammo, alive: true,
      n: new THREE.Vector3(tracer.hnx || 0, tracer.hny || 0, tracer.hnz || 0),
    };
    b.end = origin.clone().addScaledVector(d, L);
    // the visible streak starts a little ahead of the muzzle
    const lead = Math.min(enemy ? 0 : 1.2, L * 0.5);
    b.trail = glow.trail(t + lead / speed, _d.copy(origin).addScaledVector(d, lead), b.end, speed, _a.fromArray(enemy ? [36, 6, 3] : ammo.color), ammo.width, ammo.kind === 2 ? 0.9 : 0.55);
    G.bullets.push(b);
    if (G.bullets.length > 80) G.bullets.shift();
    return b;
  }

  function fire() {
    const a = AMMO[G.ammo], c = REL.c;
    // muzzle velocity is defined in the shooter's rest frame; the yard sees the relativistic sum
    _a.copy(player.fwd).multiplyScalar(a.beta * c);
    const u = addVelocity(_a, player.vel, V());
    const o = _b.copy(player.eye); o.y -= 0.06;
    const b = spawnBullet(G.t, o, u, false, a, null);
    event('fire', G.t, o, { seen: true });
    G.recoil = 1; sound.shot(a.kind);
    G.lastShot = { beta: b.speed / c, own: a.beta };
    // muzzle flash: a puff of light left behind in the yard
    unaberrate(_c.copy(player.fwd), player.vel, _d);
    _c.copy(player.eye).addScaledVector(_d, 1.0); _c.y -= 0.1;
    glow.flash(G.t, _c, _a.set(60, 36, 14), 0.16, 0.022);
    lightAt(G.t, _c, [420, 260, 110], 0.04, G.muzzleI = 1 - G.muzzleI);
  }

  function endBullet(b, t, s, what) {
    b.alive = false; b.L = s; b.t1 = t; b.end.copy(b.x0).addScaledVector(b.d, s);
    b.trail.u.uB.value.copy(b.end);
    const laser = b.ammo.kind === 2;
    if (what) {
      glow.flash(t, b.end, _a.set(70, 52, 26), 0.42, 0.05);
      lightAt(t, b.end, laser ? [260, 520, 330] : [520, 380, 170], 0.05);
    }
  }

  // ray segment [s0,s1] of bullet b against a plate hinged at P with normal n; halfW along the plate
  function hitPlate(b, s0, s1, P, n, halfW) {
    const dn = b.d.dot(n); if (Math.abs(dn) < 1e-5) return -1;
    const s = (_a.copy(P).sub(b.x0).dot(n)) / dn;
    if (s < s0 || s > s1) return -1;
    _a.copy(b.x0).addScaledVector(b.d, s).sub(P);
    const lat = _a.x * n.z - _a.z * n.x, h = _a.y;
    if (h > 0.6 && h < 1.5 && Math.abs(lat) < halfW) return s;
    if (h >= 1.5 && h < 1.82 && Math.abs(lat) < halfW * 0.5) return s;
    return -1;
  }

  function stepBullets(t, dt, eye0) {
    const c = REL.c;
    for (const b of G.bullets) {
      if (!b.alive) continue;
      const s0 = (t - b.t0) * b.speed, s1 = Math.min((t + dt - b.t0) * b.speed, b.L);
      let best = Infinity, what = null, who = null;
      if (!b.enemy) {
        for (const tg of targets) {
          if (!plateUp(tg, t)) continue;
          const s = hitPlate(b, s0, s1, tg.pos, tg.n, 0.34);
          if (s >= 0 && s < best) { best = s; what = 'target'; who = tg; }
        }
        sledState(t + dt / 2, _ss);
        if (plateUp(sledTarget, t)) {
          _c.set(_ss.x + sledTarget.local.x * Math.sqrt(1 - SLED_BETA * SLED_BETA), sd.y + sledTarget.local.y, sd.z);
          const s = hitPlate(b, s0, s1, _c, sledTarget.n, 0.34 * Math.sqrt(1 - SLED_BETA * SLED_BETA));
          if (s >= 0 && s < best) { best = s; what = 'sled'; who = sledTarget; }
        }
        for (const q of sentries) {
          if (sentryDead(q, t)) continue;
          _a.copy(q.pivot).sub(b.x0); const tc = _a.dot(b.d), d2 = _a.lengthSq() - tc * tc;
          if (d2 > 0.2) continue;
          const s = tc - Math.sqrt(0.2 - d2);
          if (s >= s0 && s <= s1 && s < best) { best = s; what = 'sentry'; who = q; }
        }
      } else {
        // against the player: closest approach of the two motions over this step (horizontal), then height
        const p0x = b.x0.x + b.d.x * s0 - eye0.x, p0z = b.x0.z + b.d.z * s0 - eye0.z;
        const p1x = b.x0.x + b.d.x * s1 - player.eye.x, p1z = b.x0.z + b.d.z * s1 - player.eye.z;
        const ex = p1x - p0x, ez = p1z - p0z, l2 = ex * ex + ez * ez;
        const k = l2 > 1e-9 ? Math.max(0, Math.min(1, -(p0x * ex + p0z * ez) / l2)) : 0;
        const dx = p0x + ex * k, dz = p0z + ez * k;
        if (dx * dx + dz * dz < 0.2) {
          const s = s0 + (s1 - s0) * k, y = b.x0.y + b.d.y * s - player.pos.y;
          if (y > 0 && y < 1.85 && s1 > s0) { best = s; what = 'player'; }
        }
      }
      if (what) {
        const th = b.t0 + best / b.speed;
        endBullet(b, th, best, what);
        if (what === 'target' || what === 'sled') {
          who.hits.push(th); if (who.hits.length > 6) who.hits.shift();
          event('hit', th, b.end, { label: what === 'sled' ? '滑车上的靶' : '靶 #' + who.id, score: 1 });
        } else if (what === 'sentry') {
          who.hp--;
          if (who.hp <= 0) { who.deadT = th; who.hp = 3; event('hit', th, b.end, { label: '哨兵 #' + who.id + ' 被击毁', score: 3 }); }
          else event('hit', th, b.end, { label: '哨兵 #' + who.id + ' 中弹', score: 0 });
        } else if (what === 'player') {
          player.health -= 22; G.lastHurt = th; sound.hurt();
          const age = th - b.t0;
          if (player.health <= 0) {
            hud.banner(`你被击中了 —— 这发子弹是 ${age.toFixed(2)} s 前从哨兵 #${b.owner.id} 射出的`, 4200);
            hud.log(`<b class="red">阵亡</b> · 哨兵 #${b.owner.id} 瞄准的是你 ${(b.aimDelay || 0).toFixed(2)} s 前的位置`, 'bad');
            player.respawn(th);
          }
        }
      } else if (s1 >= b.L) {
        endBullet(b, b.t1, b.L, b.hitStatic);
        if (b.hitStatic) {
          scar(b.t1, b.end);
          event('impact', b.t1, b.end, { enemy: b.enemy });
        }
      }
    }
  }

  // ------------------------------------------------------------------ sentries
  function stepSentries(t, dt) {
    const c = REL.c;
    for (const q of sentries) {
      if (sentryDead(q, t)) { q.pitch += (-0.55 - q.pitch) * Math.min(1, dt * 4); q.tracking = false; continue; }
      q.cool -= dt; q.tracking = false;
      let seen = G.sentriesOn ? player.seenFrom(q.pivot.x, q.pivot.y, q.pivot.z, t) : null;
      if (seen) {
        _a.set(seen.x - q.pivot.x, seen.y - q.pivot.y, seen.z - q.pivot.z);
        const dist = _a.length();
        // short range, and never into the spawn apron
        if (dist > 70 || dist < 1 || (seen.x < info.spawn.x + 14 && Math.abs(seen.z - info.spawn.z) < 9)) seen = null;
        else { _a.multiplyScalar(1 / dist); if (tracer.trace(q.pivot.x, q.pivot.y, q.pivot.z, _a.x, _a.y, _a.z, dist, true) < dist - 0.4) seen = null; }
        if (seen) {
          // it can only aim at the image that light has delivered: where the player *was*
          q.tracking = true;
          const yaw = Math.atan2(-_a.x, -_a.z), pitch = Math.asin(Math.max(-1, Math.min(1, _a.y)));
          let dy = yaw - q.yaw; dy = Math.atan2(Math.sin(dy), Math.cos(dy));
          const rate = 3.2 * dt;
          q.yaw += Math.max(-rate, Math.min(rate, dy)); q.pitch += Math.max(-rate, Math.min(rate, pitch - q.pitch));
          if (Math.abs(dy) < 0.03 && Math.abs(pitch - q.pitch) < 0.03 && q.cool <= 0) {
            const cp = Math.cos(q.pitch);
            _b.set(-Math.sin(q.yaw) * cp, Math.sin(q.pitch), -Math.cos(q.yaw) * cp);
            const o = _c.copy(q.pivot).addScaledVector(_b, 1.1); o.y += 0.05;
            const b = spawnBullet(t, o, _d.copy(_b).multiplyScalar(SENTRY_BETA * c), true, AMMO[1], q);
            b.aimDelay = t - seen.t;
            glow.flash(t, o, _a.set(70, 30, 10), 0.3, 0.03);
            lightAt(t, o, [380, 200, 80], 0.04);
            event('efire', t, o, { vol: Math.max(0.15, 1 - dist / 90) });
            q.burst++; q.cool = q.burst % 3 === 0 ? 1.7 : 0.16;
          }
        }
      }
      if (!seen) { q.yaw += Math.sin(t * 0.5 + q.id) * 0.5 * dt; q.pitch += (0 - q.pitch) * Math.min(1, dt * 2); }
    }
  }

  // ------------------------------------------------------------------ input
  const keys = new Set(); api.keys = keys;
  let mouseDown = false, rmb = false, locked = false, lookDrag = false;
  const play = () => {
    sound.start(); hud.menu(false); G.paused = false;
    try { const p = canvas.requestPointerLock && canvas.requestPointerLock(); if (p && p.catch) p.catch(() => {}); } catch (e) { /* sandboxed: drag to look instead */ }
  };
  hud.el.menu.addEventListener('click', play);
  // touch: the on-screen controls appear the first time the screen is touched
  const touch = { mx: 0, mz: 0, fire: false, jump: false, ads: false };
  const ui = document.getElementById('ui');
  const pad = initTouch(ui, {
    state: touch,
    look: (dx, dy) => { if (!G.paused) { const k = 0.0046 * (1 - 0.55 * G.ads); player.look(dx * k, dy * k); } },
    key: (code) => {
      if (G.paused) return;
      if (code === 'Ammo') { G.ammo = (G.ammo + 1) % AMMO.length; sound.click(); hud.banner('弹种：' + AMMO[G.ammo].name, 1200); }
      else if (toggles[code]) toggles[code]();
    },
  });
  const isTouch = () => ui.classList.contains('touch');
  window.addEventListener('pointerdown', (e) => {
    if (e.pointerType === 'touch' && !isTouch()) ui.classList.add('touch');
    else if (e.pointerType === 'mouse' && isTouch()) { ui.classList.remove('touch'); pad.release(); }
  }, { passive: true, capture: true });
  window.addEventListener('touchstart', () => { if (!isTouch()) ui.classList.add('touch'); }, { passive: true, capture: true });
  if (navigator.maxTouchPoints > 1 && !window.matchMedia('(pointer: fine)').matches) ui.classList.add('touch');
  canvas.addEventListener('mousedown', (e) => {
    if (G.paused || isTouch()) return;
    if (!locked) { try { const p = canvas.requestPointerLock && canvas.requestPointerLock(); if (p && p.catch) p.catch(() => {}); } catch (err) { /* ignore */ } lookDrag = true; }
    if (e.button === 0) mouseDown = true; if (e.button === 2) rmb = true;
  });
  window.addEventListener('mouseup', (e) => { if (e.button === 0) mouseDown = false; if (e.button === 2) rmb = false; lookDrag = false; });
  canvas.addEventListener('contextmenu', (e) => e.preventDefault());
  document.addEventListener('pointerlockchange', () => {
    const was = locked; locked = document.pointerLockElement === canvas;
    if (was && !locked && !G.paused) { G.paused = true; hud.menu(true); mouseDown = false; }
  });
  window.addEventListener('mousemove', (e) => {
    if (G.paused || !(locked || lookDrag)) return;
    const k = 0.0021 * (1 - 0.55 * G.ads);
    player.look((e.movementX || 0) * k, (e.movementY || 0) * k);
  });
  window.addEventListener('wheel', (e) => { if (!G.paused) { player.gear = Math.max(0, Math.min(GEARS.length - 1, player.gear + (e.deltaY < 0 ? 1 : -1))); sound.click(); } }, { passive: true });
  const toggles = {
    KeyQ: () => { player.gear = Math.max(0, player.gear - 1); sound.click(); },
    KeyE: () => { player.gear = Math.min(GEARS.length - 1, player.gear + 1); sound.click(); },
    Digit1: () => { G.ammo = 0; sound.click(); }, Digit2: () => { G.ammo = 1; sound.click(); }, Digit3: () => { G.ammo = 2; sound.click(); },
    KeyV: () => { G.ownView = !G.ownView; hud.banner(G.ownView ? '画面：你的参考系（光行差 + 多普勒）' : '画面：场地参考系（同一位置的静止观察者所见）'); },
    KeyM: () => { G.minkOwn = !G.minkOwn; },
    KeyX: () => { G.marks = !G.marks; hud.banner(G.marks ? '菱形标记 = 物体此刻的真实位置（你还看不到）' : '已隐藏“此刻”标记'); },
    KeyT: () => { G.mode = G.mode === 'world' ? 'proper' : 'world'; hud.banner(G.mode === 'world' ? '时基：场地时间（你的表变慢）' : '时基：你的固有时（世界加速 γ 倍）'); },
    KeyZ: () => { G.slow = !G.slow; hud.banner(G.slow ? '慢动作 ×0.2' : '正常速度'); },
    KeyC: () => { G.cIdx = (G.cIdx + 1) % C_STEPS.length; REL.c = C_STEPS[G.cIdx]; reset(true); hud.banner(`光速改为 c = ${REL.c} m/s，实验重置`); },
    KeyG: () => { G.sentriesOn = !G.sentriesOn; hud.banner(G.sentriesOn ? '哨兵：开启' : '哨兵：关闭（和平模式）'); },
    KeyB: () => { const p = engine.post.params; p.doppler = p.doppler ? 0 : 1; hud.banner(p.doppler ? '多普勒变色：开' : '多普勒变色：关'); },
    KeyN: () => { const p = engine.post.params; p.beam = p.beam === 0.4 ? 1 : p.beam === 1 ? 0 : 0.4; hud.banner(p.beam === 1 ? '前灯效应：物理真实（亮度 ∝ D⁴）' : p.beam ? '前灯效应：压缩显示（亮度 ∝ D^1.6，便于观察）' : '前灯效应：关'); },
    KeyR: () => { player.respawn(G.t); hud.banner('已回到出生点'); },
    KeyH: () => { G.paused = true; hud.menu(true); pad.release(); if (document.exitPointerLock) document.exitPointerLock(); },
  };
  window.addEventListener('keydown', (e) => {
    if (e.code === 'Tab' || e.code === 'Space' || e.code.startsWith('Arrow')) e.preventDefault();
    if (G.paused) { if (e.code === 'Enter' || e.code === 'Space') play(); return; }
    if (!e.repeat && toggles[e.code]) toggles[e.code]();
    keys.add(e.code);
  });
  window.addEventListener('keyup', (e) => keys.delete(e.code));
  window.addEventListener('blur', () => { keys.clear(); mouseDown = false; });
  window.addEventListener('resize', () => engine.resize());

  // ------------------------------------------------------------------ simulation
  const input = { mx: 0, mz: 0, jump: false, boost: false };
  const eye0 = V();
  function simulate(dtWorld) {
    const n = Math.max(1, Math.ceil(dtWorld / (1 / 120)));
    const dt = dtWorld / n;
    input.mx = (keys.has('KeyD') ? 1 : 0) - (keys.has('KeyA') ? 1 : 0) + touch.mx;
    input.mz = (keys.has('KeyW') ? 1 : 0) - (keys.has('KeyS') ? 1 : 0) + touch.mz;
    input.jump = keys.has('Space') || touch.jump; input.boost = keys.has('ShiftLeft') || keys.has('ShiftRight');
    const firing = mouseDown || keys.has('KeyF') || touch.fire;
    for (let i = 0; i < n; i++) {
      eye0.copy(player.eye);
      const g = player.gamma;
      player.update(G.t, dt, input);
      // the gun cycles on the shooter's own clock
      G.fireClock -= dt / g;
      if (firing && G.fireClock <= 0) { fire(); G.fireClock = 1 / FIRE_RATE; }
      stepSentries(G.t, dt);
      stepBullets(G.t, dt, eye0);
      G.t += dt;
    }
    if (G.t - G.lastHurt > 4) player.health = Math.min(100, player.health + 9 * dtWorld);
    // events whose light has just reached the eye
    const c = REL.c, e = player.eye;
    for (const ev of G.events) {
      if (ev.seen) continue;
      const dist = Math.hypot(ev.x - e.x, ev.y - e.y, ev.z - e.z);
      if (c * (G.t - ev.t) < dist) continue;
      ev.seen = true;
      const lag = G.t - ev.t;
      if (ev.kind === 'hit') {
        G.score += ev.score || 0; hud.hit(); sound.clank(Math.max(0.25, 1 - dist / 120));
        hud.log(`<b>看见命中</b> · ${ev.label} <span class="num dim">· 事件发生在 ${lag.toFixed(2)} s 前 · 光程 ${dist.toFixed(1)} m</span>`);
      } else if (ev.kind === 'impact') sound.thud(Math.max(0, 0.8 - dist / 60));
      else if (ev.kind === 'efire') sound.enemyShot(ev.vol);
    }
    while (G.events.length && G.t - G.events[0].t > 45) G.events.shift();
  }

  // ------------------------------------------------------------------ per-frame presentation
  const eyeV = V(), obsVel = V(), sc = V(), sb = V(), tmpP = V();
  const project = (wp) => {
    // world point -> CSS pixel, through the same aberration the renderer applies
    const b = S.uBeta.value, g = S.uGamma.value;
    _a.copy(wp).sub(eyeV); const r = _a.length();
    _b.copy(_a).addScaledVector(b, (g * g / (g + 1)) * _a.dot(b) + g * r).normalize().multiplyScalar(r).add(eyeV);
    _b.project(engine.camera);
    if (_b.z > 1 || _b.z < -1) return null;
    return { x: (_b.x * 0.5 + 0.5) * canvas.clientWidth, y: (-_b.y * 0.5 + 0.5) * canvas.clientHeight };
  };

  function present(dtReal) {
    const t = G.t, c = REL.c;
    eyeV.copy(player.eye);
    obsVel.copy(G.ownView ? player.vel : ZERO);
    G.ads += ((rmb || touch.ads ? 1 : 0) - G.ads) * Math.min(1, dtReal * 12);
    const fov = 70 - 34 * G.ads;
    if (Math.abs(engine.camera.fov - fov) > 0.01) { engine.camera.fov = fov; engine.camera.updateProjectionMatrix(); }
    engine.setObserver(eyeV, obsVel, player.quat);

    // targets: each is seen as it was one light-travel time ago
    for (const tg of targets) {
      const tr = t - tg.center.distanceTo(eyeV) / c;
      _m.makeRotationY(tg.rot); _m2.makeRotationX(-plateAngle(tg, tr));
      tg.plate.matrix.multiplyMatrices(_m, _m2).setPosition(tg.pos);
    }
    for (const q of sentries) {
      const tr = t - q.pivot.distanceTo(eyeV) / c, dead = sentryDead(q, tr);
      _e.set(dead ? -0.55 : q.pitch, q.yaw, 0, 'YXZ');
      q.head.matrix.makeRotationFromEuler(_e).setPosition(q.pivot);
      q.head.u.uPropEmis.value.set(...(dead ? [0, 0, 0] : q.tracking ? [14, 0.8, 0.3] : [0.3, 2.2, 0.6]));
    }
    // sled: find the emission event on its worldline, then hand the shader the uniform motion it was in
    const tr = retard(sledX, eyeV, t, sd.y + 0.6, sd.z);
    sledState(tr, _ss);
    const v = _ss.dir * SLED_BETA * c;
    sc.set(_ss.x + v * (t - tr), sd.y, sd.z); sb.set(_ss.dir * SLED_BETA, 0, 0);
    sled.matrix.makeTranslation(sc.x, sc.y, sc.z); sled.motion(sc, sb); sled.light(_ss.x, 1.4, sd.z);
    const tauSled = tr * Math.sqrt(1 - SLED_BETA * SLED_BETA);
    for (const k of sledClocks) { k.u.uModel.value.makeTranslation(sc.x, sc.y, sc.z).multiply(k.local); k.u.uPropCenter.value.copy(sc); k.u.uPropBeta.value.copy(sb); k.u.uValue.value = tauSled; }
    _m.makeTranslation(sc.x + sledTarget.local.x, sc.y + sledTarget.local.y, sc.z); _m2.makeRotationY(Math.PI);
    _m.multiply(_m2); _m2.makeRotationX(-plateAngle(sledTarget, tr));
    sledPlate.matrix.multiplyMatrices(_m, _m2); sledPlate.motion(sc, sb); sledPlate.light(_ss.x, 1.4, sd.z);
    for (const k of clocks) k.u.uValue.value = t - k.center.distanceTo(eyeV) / c;

    // gun
    G.recoil *= Math.exp(-dtReal * 16);
    const cam = engine.camera, vc = engine.viewCamera;
    vc.position.copy(cam.position); vc.quaternion.copy(cam.quaternion); vc.updateMatrixWorld(true);
    const sway = Math.sin(player.bob) * 0.004 * Math.min(1, player.beta * 3) * (1 - G.ads);
    _m.makeTranslation(0.165 * (1 - G.ads) + sway, -0.205 + 0.107 * G.ads + Math.abs(sway) * 0.6, -0.50 + 0.12 * G.ads + 0.035 * G.recoil);
    _e.set(0.05 * G.recoil + 0.012 * (1 - G.ads), 0.055 * (1 - G.ads), -0.03 * (1 - G.ads), 'YXZ'); _m2.makeRotationFromEuler(_e); _m.multiply(_m2);
    gun.matrix.multiplyMatrices(cam.matrixWorld, _m);
    gun.light(eyeV.x, eyeV.y, eyeV.z, 0.75);

    glow.update(t, c);
    // each bullet is seen where it was when the light now arriving left it
    glow.beginHeads();
    for (const b of G.bullets) {
      if (b.t0 + b.x0.distanceTo(eyeV) / c > t || b.t1 + b.end.distanceTo(eyeV) / c < t) continue;
      let lo = 0, hi = b.L;
      for (let i = 0; i < 22; i++) {
        const m = (lo + hi) / 2;
        if (b.t0 + m / b.speed + _a.copy(b.x0).addScaledVector(b.d, m).distanceTo(eyeV) / c > t) hi = m; else lo = m;
      }
      if (lo < 1.5 && !b.enemy) continue;
      glow.head(_a.copy(b.x0).addScaledVector(b.d, lo), _b.fromArray(b.enemy ? [60, 9, 4] : b.ammo.color).multiplyScalar(b.enemy ? 0.8 : 0.9), eyeV);
    }
    glow.endHeads();
    for (let i = 0; i < NUM_FLASH; i++) { const f = G.flashes[i]; if (f) { const w = (t - f.t) * c; S.uFlashPos.value[i].w = w; if (w > 420) { S.uFlashCol.value[i].w = 0; G.flashes[i] = null; } } }
    for (const h of S.uHits.value) if (h.t0 !== undefined) h.w = Math.min(1e5, (t - h.t0) * c);
    engine.post.params.hurt = Math.max(0, 1 - (t - G.lastHurt) / 1.2) * 0.8 + (player.health < 40 ? 0.25 : 0);
    sound.wind(player.beta);

    // readouts
    const beta = player.beta, gm = player.gamma;
    hud.set('h-t', t.toFixed(2) + ' s'); hud.set('h-tau', player.tau.toFixed(2) + ' s'); hud.set('h-dt', (t - player.tau).toFixed(2) + ' s');
    hud.set('h-c', c + ' m/s'); hud.set('h-mode', (G.mode === 'world' ? '场地时间' : '你的固有时') + (G.slow ? ' ×0.2' : ''));
    hud.set('h-view', G.ownView ? '你的参考系' : '场地参考系');
    hud.set('h-beta', beta.toFixed(beta > 0.99 ? 4 : 3)); hud.set('h-gamma', gm.toFixed(2));
    const gi = input.boost ? GEARS.length - 1 : player.gear;
    if (hud._gi !== gi) { hud._gi = gi; hud.gear(gi); hud.set('h-gear', GEARS[gi] + 'c'); }
    hud.set('h-score', String(G.score)); hud.set('h-fps', String(Math.round(G.fps)));
    hud.el['h-hp'].style.width = Math.max(0, player.health) + '%';
    const a = AMMO[G.ammo];
    hud.set('h-ammo', a.name); hud.set('h-mu', a.beta === 1 ? 'c' : a.beta.toFixed(2) + 'c');
    hud.set('h-wu', G.lastShot ? `${G.lastShot.own === 1 ? 'c' : G.lastShot.own.toFixed(2) + 'c'} ⊕ 你的速度 = ${G.lastShot.beta.toFixed(4)}c` : '—');
    hud.set('h-frame', G.minkOwn ? `时空图 · 你的参考系 (βx = ${(player.vel.x / c).toFixed(2)})` : '时空图 · 场地参考系');

    if (G.marks) {
      const list = [];
      sledState(t, _ss); let p = project(tmpP.set(_ss.x, sd.y + 1.0, sd.z)); if (p) list.push({ ...p, label: '滑车 · 此刻' });
      for (const b of G.bullets) if (b.alive && list.length < 9) { p = project(tmpP.copy(b.x0).addScaledVector(b.d, (t - b.t0) * b.speed)); if (p) list.push({ ...p, label: b.enemy ? '敌弹 · 此刻' : '子弹 · 此刻' }); }
      hud.setMarks(list);
    } else if (hud.marks.length) hud.setMarks([]);

    G.mk = (G.mk || 0) + 1;
    if (G.mk % 2 === 0) {
      const hist = []; const H = player.history;
      for (let i = H.length - 1; i >= 0; i -= 6) hist.push(H[i]);
      hud.minkowski({
        t, px: eyeV.x, bx: player.vel.x / c, own: G.minkOwn, history: hist, sled: sledX, sentries: sentries.map((q) => q.pivot),
        bullets: G.bullets.map((b) => ({ x0: b.x0.x, t0: b.t0, ux: b.u.x, t1: b.t1, enemy: b.enemy })),
        events: G.events,
      });
    }
  }

  // ------------------------------------------------------------------ loop + test hooks
  let last = performance.now();
  function frame(now) {
    const ms = now - last; last = now;
    const dtReal = Math.min(0.05, ms / 1000);
    G.fps += (1000 / Math.max(1, ms) - G.fps) * 0.05;
    if (!G.paused) {
      // keyboard look (fallback when the mouse cannot be captured)
      const lx = (keys.has('ArrowRight') ? 1 : 0) - (keys.has('ArrowLeft') ? 1 : 0), ly = (keys.has('ArrowDown') ? 1 : 0) - (keys.has('ArrowUp') ? 1 : 0);
      if (lx || ly) player.look(lx * dtReal * 1.9, ly * dtReal * 1.3);
      const scale = (G.slow ? 0.2 : 1) * (G.mode === 'proper' ? player.gamma : 1);
      simulate(dtReal * scale);
      engine.adapt(ms);
      G.played = (G.played || 0) + dtReal;
      if (!G.warned && G.played > 8 && G.fps < 22 && qName !== 'low') { G.warned = true; hud.banner('帧率偏低：按 H 打开菜单，可切换到更低的画质档', 6000); }
    }
    present(dtReal);
    engine.render(dtReal);
    if (!api.manual) requestAnimationFrame(frame);
  }

  Object.assign(api, {
    game: G, player, hud, sentries, targets,
    // teleport: eye position, view angles and velocity (fractions of c)
    set: (x, y, z, yaw, pitch, bx = 0, by = 0, bz = 0) => {
      player.pos.set(x, y - 1.65, z); player.yaw = yaw; player.pitch = pitch;
      const b2 = Math.min(0.999999, bx * bx + by * by + bz * bz), g = 1 / Math.sqrt(1 - b2);
      player.w.set(bx * g, 0, bz * g); player.vel.set(bx, by, bz).multiplyScalar(REL.c); player.bob = 0; player._orient();
    },
    snap: () => { engine.post.first = true; },
    frame: (n = 1) => { for (let i = 0; i < n; i++) { present(1 / 60); engine.render(1 / 60); } },
    // advance the simulation by `sec` of world time in n steps, then draw
    sim: (sec, n = 1) => { for (let i = 0; i < n; i++) simulate(sec / n); present(1 / 60); engine.render(1 / 60); },
    fire, reset, play,
  });
  api.manual = params.has('manual');
  reset(true);
  if (params.has('autostart')) { hud.menu(false); G.paused = false; }
  present(1 / 60); engine.render(1 / 60);
  if (!api.manual) requestAnimationFrame(frame);
}
