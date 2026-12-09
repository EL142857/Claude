// LIGHTCONE LAB — "speed is the key". Three test halls, nine locks, one input that matters: how fast you run.
//   hall 01  colour locks      Doppler shift: run a lamp into the colour the gate wants
//   hall 02  perishable sample time dilation: the sample ages on your clock, not the lab's
//   hall 03  ruler and shed    length contraction and the relativity of simultaneity
// All rules are evaluated in the lab frame from the runner's actual velocity; nothing is scripted per speed.
import * as THREE from 'three';
import { REL } from '../physics/relativity.js';
import { Player } from '../game/player.js';
import { Prop } from '../game/props.js';
import { Glow } from '../game/tracers.js';
import { Clock } from '../game/displays.js';
import { Sound } from '../game/audio.js';
import { initTouch } from '../game/touch.js';
import { NUM_FLASH } from '../render/chunks.glsl.js';
import { LabHud, wavelengthRGB, colourName } from './hud.js';
import { Lamp } from './lamp.js';

const PX = -Math.PI / 2, NX = Math.PI / 2, PZ = Math.PI;      // yaw facing +x, -x, +z
const STEPS = [
  { id: 'lobby', short: '大厅', title: '大厅', text: '穿过正前方的闸门，走进 01 号试验道。跑道上的刻度是米。', cp: [-13, 0, PX] },
  { id: '1A', short: '1A', title: '01 · 色锁 A', text: '墙上的信号灯发红光，闸门只认绿光。朝着灯跑，把它"跑绿"，再穿过黄色扫描拱门。', hint: '提示：迎着光源跑，波长变短。大约 0.15–0.22c。', cp: [4, 0, PX] },
  { id: '1B', short: '1B', title: '01 · 色锁 B', text: '还是红灯。这道闸门要蓝光。', hint: '提示：比上一道更快，大约 0.29–0.35c。', cp: [40, 0, PX] },
  { id: '1C', short: '1C', title: '01 · 色锁 C', text: '这盏灯发的是红外线，站着看它是黑的。把它跑进可见光：闸门要橙红色。', hint: '提示：大约 0.42–0.47c。', cp: [76, 0, PX] },
  { id: '1D', short: '1D', title: '01 · 色锁 D', text: '最后一盏灯在你身后的墙上，发紫外线。背对着它跑，把光"拉长"成绿色。', hint: '提示：远离光源，波长变长。大约 0.35–0.42c，太快会红过头。', cp: [112, 0, PX] },
  { id: 'to2', short: '→02', title: '连接廊', text: '穿过连接廊，去 02 号试验道。', cp: [147.6, 6, PZ] },
  { id: '2A', short: '2A', title: '02 · 保鲜样本 A', text: '样本离开发放台只能活 3.0 秒 —— 按它自己的钟算。把它送到 40 m 外的蓝色接收台。', hint: '提示：你越快，你和样本的钟走得越慢。从发放台后面助跑，0.6c 以上。', cp: [141.5, 20, NX] },
  { id: '2B', short: '2B', title: '02 · 保鲜样本 B', text: '寿命 4.0 秒，接收台在 150 m 外。光走完这段路都要 7.5 秒。', hint: '提示：需要 γβ ≥ 1.9，大约 0.9c 以上，并且带着速度经过发放台。', cp: [141.5, 20, NX] },
  { id: '2C', short: '2C', title: '02 · 保鲜样本 C', text: '寿命 6.0 秒。接收台就在旁边，可它要 14 秒后才开。站着等，样本必死。', hint: '提示：带着样本高速跑个来回再回来。0.95c 以上，14 秒对你只有 4 秒多。', cp: [-12, 20, NX] },
  { id: 'to3', short: '→03', title: '连接廊', text: '穿过连接廊，去 03 号试验道。', cp: [-39.6, 26, PZ] },
  { id: '3A', short: '3A', title: '03 · 标尺过棚', text: '10 m 的标尺要整根装进 6 m 的棚。踩上条纹垫挂尺，带着它沿跑道冲过去 —— 尺到棚正中的瞬间，两端闸刀同时落下。', hint: '提示：运动的尺在实验室参考系里只有 10/γ 米。至少 0.83c。', cp: [-33, 40, PX] },
  { id: '3B', short: '3B', title: '03 · 卡尺', text: '前面两只测头相距 5 m。让标尺在实验室参考系里恰好 5 m（±0.25 m）。', hint: '提示：γ = 2，也就是 0.866c。0.86 或 0.87c。', cp: [74, 40, PX] },
  { id: 'exit', short: '出口', title: '出口', text: '闸门开了。走进出口房间。', cp: [128, 40, PX] },
  { id: 'done', short: '完成', title: '测试完成', text: '九道题全部通过。按 H 可以从菜单跳回任意一题。', cp: [148, 40, PX] },
];
const IDX = Object.fromEntries(STEPS.map((s, i) => [s.id, i]));
const LOCKS = [
  { id: '1A', scan: 's1a', lamp: 'l1a', door: 'g1a', lam0: 650, band: [520, 560] },
  { id: '1B', scan: 's1b', lamp: 'l1b', door: 'g1b', lam0: 650, band: [450, 480] },
  { id: '1C', scan: 's1c', lamp: 'l1c', door: 'g1c', lam0: 1000, band: [600, 640] },
  { id: '1D', scan: 's1d', lamp: 'l1d', door: 'g1d', lam0: 360, band: [520, 560] },
];
const SAMPLES = [
  { id: '2A', disp: 'dA', recv: 'rA', life: 3.0, delay: 0 },
  { id: '2B', disp: 'dB', recv: 'rB', life: 4.0, delay: 0 },
  { id: '2C', disp: 'dC', recv: 'rC', life: 6.0, delay: 14 },
];
const BEAM_L = 10, SHED_FIT = 5.75, CAL_L = 5, CAL_TOL = 0.25, DOOR_T = 0.55;
// a door is open once the puzzle step before it is behind you
const DOOR_AFTER = { g1a: '1B', g1b: '1C', g1c: '1D', g1d: 'to2', h2out: 'to3', h3out: 'exit' };
const DOOR_NEAR = { h1in: 'lobby', h2in: 'to2', h3in: 'to3' };

export function startLab(engine, lab, params) {
  const api = window.__lc, info = lab.info, S = engine.shared, canvas = engine.canvas;
  const ui = document.getElementById('ui');
  const hud = new LabHud(ui, api.qName, STEPS);
  const sound = new Sound();
  const byId = (list) => Object.fromEntries(list.map((o) => [o.id, o]));
  const scans = byId(info.scans), lampDefs = byId(info.lamps), peds = byId(info.pedestals);
  engine.post.params.key = 0.24;

  // ------------------------------------------------------------------ doors
  const doors = {};
  for (const d of info.doors) {
    const solid = { kind: 0, cx: d.x, cy: 1.6, cz: d.z, hx: 0.13, hy: 1.6, hz: 1.5, c: 1, s: 0, r: 0, collide: true, bake: false, off: false };
    lab.solids.push(solid);
    const leaves = [-1, 1].map(() => { const p = new Prop(engine, lab.props.doorleaf, { shadow: false }); p.light(d.x, 1.6, d.z, 0.7); return p; });
    doors[d.id] = { ...d, solid, leaves, t0: -1e9, s0: 0, target: 0, pos: new THREE.Vector3(d.x, 1.6, d.z) };
  }
  const doorAt = (d, t) => { const k = Math.max(0, (t - d.t0) / DOOR_T); return d.target ? Math.min(1, d.s0 + k) : Math.max(0, d.s0 - k); };
  function setDoor(id, open, instant = false) {
    const d = doors[id];
    if (instant) { d.s0 = d.target = open ? 1 : 0; d.t0 = -1e9; return; }
    if (!!d.target === open) return;
    d.s0 = doorAt(d, G.t); d.t0 = G.t; d.target = open ? 1 : 0;
    if (sound.ok()) { sound._burst(0.5, 900, 0.6, 0.12, 'lowpass'); sound._tone(180, 90, 0.45, 0.1, 'triangle'); }
  }

  const player = new Player(info, lab.solids);
  const G = api.game = {
    t: 0, paused: true, step: 0, cruise: 0.2, slow: false, auto: 1, ownView: true, fails: {}, carry: null, fps: 60,
    beam: { attached: false, x: info.beam.x, bx: 0 }, shed: null, cal: null, flashes: new Array(NUM_FLASH).fill(null), lastWarn: -10, done: null,
  };

  // ------------------------------------------------------------------ hall 01: lamps
  const locks = LOCKS.map((l) => ({ ...l, sx: scans[l.scan].x, sz: scans[l.scan].z, lampObj: new Lamp(engine, lampDefs[l.lamp], l.lam0), armed: true }));
  const _n = new THREE.Vector3(), _rgb = [0, 0, 0];
  // Doppler factor for light arriving from a source at rest in the lab at `src`
  const dopplerFrom = (src) => {
    _n.copy(src).sub(player.eye).normalize();
    return player.gamma * (1 + _n.dot(player.vel) / REL.c);
  };

  // ------------------------------------------------------------------ hall 02: stations
  const glow = new Glow(engine, 4, 12);
  const stations = SAMPLES.map((s) => {
    const d = peds[s.disp], r = peds[s.recv];
    const can = new Prop(engine, lab.props.canister, { shadow: false });
    can.matrix.makeTranslation(d.x, 1.26, d.z); can.light(d.x, 1.3, d.z);
    const ring = (p) => { const q = new Prop(engine, lab.props.ring, { shadow: false }); q.matrix.makeTranslation(p.x, 1.08, p.z); q.light(p.x, 1.2, p.z); return q; };
    return { ...s, d, r, can, ringD: ring(d), ringR: ring(r) };
  });
  const held = new Prop(engine, lab.props.canister, { shadow: false, viewmodel: true });
  held.visible = false;
  const boardDef = info.clocks[0];
  const board = new Clock(engine, boardDef, [3, 20, 26]);

  // ------------------------------------------------------------------ hall 03: beam, shed, caliper
  const beam = new Prop(engine, lab.props.beam, { shadow: true });
  const LZ = info.beam.z, shedC = (info.shed.x0 + info.shed.x1) / 2, calC = (info.caliper.x0 + info.caliper.x1) / 2;
  const shutters = [info.shed.x0, info.shed.x1].map((x) => { const p = new Prop(engine, lab.props.shutter, { shadow: false }); p.light(x, 2, LZ); return { p, x, pos: new THREE.Vector3(x, 1.2, LZ) }; });
  const bc = new THREE.Vector3(), bb = new THREE.Vector3();

  function flashLight(slot, x, y, z, rgb) {
    S.uFlashPos.value[slot].set(x, y, z, 0); S.uFlashCol.value[slot].set(rgb[0], rgb[1], rgb[2], 1.6);
    G.flashes[slot] = { t: G.t };
    glow.flash(G.t, _n.set(x, y, z).clone(), new THREE.Vector3(rgb[0], rgb[1], rgb[2]).multiplyScalar(0.05), 0.9, 0.09);
  }

  // ------------------------------------------------------------------ progress
  const stepId = () => STEPS[G.step].id;
  function showStep() {
    const s = STEPS[G.step];
    hud.objective(G.step, s, (G.fails[s.id] || 0) >= 2 ? s.hint : '');
  }
  function advance(to) {
    G.step = Math.max(G.step, IDX[to]);
    showStep();
    for (const [id, after] of Object.entries(DOOR_AFTER)) if (G.step >= IDX[after]) setDoor(id, true);
  }
  function fail(msg) {
    const id = stepId(); G.fails[id] = (G.fails[id] || 0) + 1;
    hud.banner(msg, 'bad', 5200); showStep();
    if (sound.ok()) { sound._tone(160, 110, 0.35, 0.25, 'sawtooth'); }
  }
  function pass(msg, to) {
    hud.banner(msg, 'ok', 6500);
    if (sound.ok()) { sound._tone(660, 660, 0.12, 0.2, 'sine'); sound._tone(990, 990, 0.22, 0.2, 'sine', 0.12); }
    advance(to);
  }
  function place(x, z, yaw) {
    player.pos.set(x, 0, z); player.w.set(0, 0, 0); player.vel.set(0, 0, 0); player.vy = 0; player.yaw = yaw; player.pitch = 0;
    player.history.length = 0; player._orient(); engine.post.first = true;
  }
  // put the world in the state that belongs to step i and stand the runner at its start
  function goto(i) {
    G.step = Math.max(0, Math.min(STEPS.length - 1, i));
    for (const d of info.doors) {
      const after = DOOR_AFTER[d.id], near = DOOR_NEAR[d.id];
      setDoor(d.id, after ? G.step >= IDX[after] : G.step > IDX[near], true);
    }
    for (const l of locks) l.armed = true;
    G.carry = null; G.shed = null; G.cal = null;
    G.beam.attached = G.step >= IDX['3B'] && G.step <= IDX.exit; G.beam.bx = 0;
    const cp = STEPS[G.step].cp; place(cp[0], cp[1], cp[2]);
    G.beam.x = G.beam.attached ? player.pos.x : info.beam.x;
    showStep();
  }

  // ------------------------------------------------------------------ simulation
  const input = { mx: 0, mz: 0, jump: false, beta: 0.2 };
  const keys = new Set(), touch = { mx: 0, mz: 0, jump: false };
  const dist2 = (p, x, z) => (p.x - x) * (p.x - x) + (p.z - z) * (p.z - z);
  const nm = (l) => `${l.toFixed(0)} nm（${colourName(l)}）`;

  function logic(prevX, prevBeamX) {
    const p = player.pos, c = REL.c, id = stepId(), t = G.t;
    // doors that open when you walk up to them
    for (const [did, from] of Object.entries(DOOR_NEAR)) if (G.step >= IDX[from] && !doors[did].target && dist2(p, doors[did].x, doors[did].z) < 49) setDoor(did, true);
    for (const d of Object.values(doors)) d.solid.off = doorAt(d, t) > 0.75;

    if (id === 'lobby' && p.x > 1.2) advance('1A');
    else if (id === 'to2' && p.x < 143.4 && p.z > 14.2) advance('2A');
    else if (id === 'to3' && p.x > -35.4 && p.z > 34.2) advance('3A');
    else if (id === 'exit' && p.x > 145 && p.z > 35) {
      G.done = { t, tau: player.tau };
      pass(`测试完成。实验室的钟走了 ${t.toFixed(1)} s，你的钟只走了 ${player.tau.toFixed(1)} s —— 你比这座楼年轻了 ${(t - player.tau).toFixed(1)} s。`, 'done');
    }

    // hall 01: the scan line reads the wavelength you are receiving at the moment you cross it
    for (const l of locks) {
      if (!l.armed && p.x < l.sx - 1.5) l.armed = true;
      if (!(prevX < l.sx && p.x >= l.sx) || Math.abs(p.z - l.sz) > 2.05 || !l.armed || G.step > IDX[l.id]) continue;
      if (G.step < IDX[l.id]) continue;
      const D = dopplerFrom(l.lampObj.pos), lam = l.lam0 / D;
      if (lam >= l.band[0] && lam <= l.band[1]) {
        pass(`扫描通过：你以 ${player.beta.toFixed(2)}c 收到 ${nm(lam)}。灯发出的一直是 ${l.lam0} nm。`, STEPS[IDX[l.id] + 1].id);
      } else {
        l.armed = false;
        const blue = lam > l.band[1];   // need shorter wavelength
        const toward = l.id !== '1D';
        fail(`闸门没开：你收到 ${nm(lam)}，它要 ${l.band[0]}–${l.band[1]} nm。${blue === toward ? '再快一点' : '慢一点'}，退回拱门后面重跑。`);
      }
    }

    // hall 02: the sample's clock is the runner's proper time
    const st = stations.find((s) => s.id === id);
    if (st) {
      if (!G.carry) {
        if (dist2(p, st.d.x, st.d.z) < 2.2 * 2.2) {
          G.carry = { st, tau0: player.tau, t0: t }; G.lastWarn = t;
          if (sound.ok()) sound._tone(520, 780, 0.12, 0.2, 'triangle');
          hud.banner(st.delay ? `样本已取。接收台 ${st.delay} 秒后开启 —— 看墙上的倒计时。` : '样本已取，计时开始。', '', 2600);
        }
      } else {
        const age = player.tau - G.carry.tau0, world = t - G.carry.t0;
        if (age > st.life) {
          G.carry = null;
          fail(`样本失活：它经历了 ${st.life.toFixed(1)} s。实验室的钟走了 ${world.toFixed(2)} s。回发放台重取。`);
        } else if (dist2(p, st.r.x, st.r.z) < 2.2 * 2.2) {
          if (world < st.delay) {
            if (t - G.lastWarn > 2.5) { G.lastWarn = t; hud.banner(`接收台还没开：还差 ${(st.delay - world).toFixed(1)} s（实验室时间）。别停下。`, '', 2200); }
          } else {
            G.carry = null;
            pass(`送达。实验室的钟走了 ${world.toFixed(2)} s，样本只老了 ${age.toFixed(2)} s（寿命 ${st.life.toFixed(1)} s）。`, STEPS[IDX[st.id] + 1].id);
          }
        }
      }
    }

    // hall 03: the beam rides its rail beside the runner, at the runner's speed
    const B = G.beam, mat = info.beam;
    if (!B.attached && G.step >= IDX['3A'] && G.step <= IDX.exit && p.x > -23.9 && p.x < -22.1 && p.z > 38.3 && p.z < 41.7) {
      B.attached = true;
      if (sound.ok()) sound.clank(0.6);
      hud.banner('标尺挂上了滑车，它会一直跟在你右手边。', '', 2600);
    }
    if (B.attached) {
      B.x = Math.max(-25, Math.min(139, p.x)); B.bx = B.x === p.x ? player.vel.x / c : 0;
      const L = BEAM_L * Math.sqrt(1 - B.bx * B.bx), g = 1 / Math.sqrt(1 - B.bx * B.bx);
      if ((prevBeamX - shedC) * (B.x - shedC) < 0 && Math.abs(B.bx) > 0.02) {
        const ok = L <= SHED_FIT;
        G.shed = { t, ok };
        for (let k = 0; k < 2; k++) flashLight(k, shutters[k].x, 1.6, LZ - 0.9, ok ? [10, 60, 70] : [80, 14, 6]);
        if (sound.ok()) sound.clank(1);
        if (id === '3A') {
          const lag = (g * Math.abs(B.bx) * (info.shed.x1 - info.shed.x0)) / c;
          if (ok) pass(`装进去了：尺在实验室参考系里只有 ${L.toFixed(2)} m。两把闸刀在实验室里同时落下 —— 而在你看来，前门比后门早落了 ${lag.toFixed(2)} s，尺从没被同时关在里面。`, '3B');
          else fail(`闸刀砍在了尺上：它在实验室参考系里还有 ${L.toFixed(2)} m，棚只有 6 m。再快一点，折回去重来。`);
        }
      }
      if ((prevBeamX - calC) * (B.x - calC) < 0 && Math.abs(B.bx) > 0.02 && G.step >= IDX['3B']) {
        const ok = Math.abs(L - CAL_L) <= CAL_TOL;
        G.cal = { t, ok };
        for (let k = 0; k < 2; k++) flashLight(2 + k, k ? info.caliper.x1 : info.caliper.x0, 1.7, LZ, ok ? [10, 60, 70] : [80, 14, 6]);
        if (id === '3B') {
          if (ok) pass(`卡尺读数 ${L.toFixed(2)} m：正好。γ = ${g.toFixed(2)}。`, 'exit');
          else fail(`卡尺读数 ${L.toFixed(2)} m，要 ${CAL_L.toFixed(2)} ± ${CAL_TOL} m。${L > CAL_L ? '再快一点' : '慢一点'}，折回去重测。`);
        }
      }
    }
  }

  function simulate(dtWorld) {
    let left = dtWorld;
    while (left > 1e-7) {
      const dt = Math.min(left, 1 / 120); left -= dt;
      const px = player.pos.x, pbx = G.beam.x;
      player.update(G.t, dt, input);
      G.t += dt;
      logic(px, pbx);
    }
  }

  // ------------------------------------------------------------------ presentation
  const eye = new THREE.Vector3(), ZERO = new THREE.Vector3(), _m = new THREE.Matrix4(), _m2 = new THREE.Matrix4(), _e = new THREE.Euler(), _e2 = new THREE.Vector3();
  const shutterAt = (ev, t) => { if (!ev) return 0; const d = t - ev.t; return d < -0.06 ? 0 : d < 0 ? 1 + d / 0.06 : d < 0.04 ? 1 : Math.max(0, 1 - (d - 0.04) / 0.3); };

  function present(dtReal) {
    const t = G.t, c = REL.c, id = stepId();
    eye.copy(player.eye);
    engine.selectProbe(player.pos);
    engine.setObserver(eye, G.ownView ? player.vel : ZERO, player.quat);

    // doors, as the light now arriving shows them
    for (const d of Object.values(doors)) {
      const s = doorAt(d, t - d.pos.distanceTo(eye) / c);
      d.leaves[0].matrix.makeTranslation(d.x, 0, d.z - 0.75 - 1.47 * s); d.leaves[1].matrix.makeTranslation(d.x, 0, d.z + 0.75 + 1.47 * s);
    }

    // lamps: the received wavelength, exactly
    let cur = null;
    for (const l of locks) {
      const D = dopplerFrom(l.lampObj.pos), lam = l.lam0 / D;
      wavelengthRGB(lam, _rgb);
      l.lampObj.set(_rgb, 7 * Math.min(3, Math.max(0.4, D * D)));
      if (l.id === id) cur = { l, lam };
    }

    // stations
    for (const s of stations) {
      const i = IDX[s.id], active = G.step === i, done = G.step > i, carrying = G.carry && G.carry.st === s;
      s.can.visible = active && !carrying;
      const pulse = 0.75 + 0.25 * Math.sin(t * 5);
      s.can.u.uPropEmis.value.set(3, 9, 8).multiplyScalar(pulse);
      s.ringD.u.uPropEmis.value.set(...(active && !carrying ? [14 * pulse, 7 * pulse, 0.6] : done ? [0.6, 4, 1] : [0.05, 0.05, 0.05]));
      const open = carrying && t - G.carry.t0 - Math.hypot(s.r.x - eye.x, s.r.z - eye.z) / c >= s.delay;
      s.ringR.u.uPropEmis.value.set(...(done ? [0.6, 5, 1] : carrying ? (open ? [1, 6, 16] : [14, 1.2, 0.5]) : active ? [0.4, 2, 5] : [0.05, 0.05, 0.05]));
    }
    held.visible = !!G.carry;
    if (G.carry) {
      const f = Math.max(0, 1 - (player.tau - G.carry.tau0) / G.carry.st.life);
      const cam = engine.camera, vc = engine.viewCamera;
      vc.position.copy(cam.position); vc.quaternion.copy(cam.quaternion); vc.updateMatrixWorld(true);
      _m.makeTranslation(0.25, -0.2 + Math.sin(player.bob) * 0.004, -0.52); _e.set(0.25, 0.3, -0.35); _m2.makeRotationFromEuler(_e); _m.multiply(_m2); _m.scale(_e2.set(0.62, 0.62, 0.62));
      held.matrix.multiplyMatrices(cam.matrixWorld, _m); held.light(eye.x, eye.y, eye.z, 0.7);
      const flick = f < 0.25 ? 0.6 + 0.4 * Math.sin(t * 40) : 1;
      held.u.uPropEmis.value.set(f > 0.5 ? 2 : 12, f > 0.5 ? 9 : f > 0.25 ? 7 : 1.2, f > 0.5 ? 7 : 0.6).multiplyScalar(flick * (0.2 + 0.25 * f));
    }
    // countdown board: shows the reading it had when the light left it
    const stC = stations[2];
    const tr = t - board.center.distanceTo(eye) / c;
    board.u.uValue.value = G.carry && G.carry.st === stC ? Math.max(0, stC.delay - Math.max(0, tr - G.carry.t0)) : G.step > IDX['2C'] ? 0 : stC.delay;

    // beam: contracted in the lab frame, drawn where its light says it is
    const B = G.beam;
    bc.set(B.x, info.beam.y, LZ); bb.set(B.attached ? B.bx : 0, 0, 0);
    beam.matrix.makeTranslation(bc.x, bc.y, bc.z); beam.motion(bc, bb); beam.light(bc.x, 1.2, LZ);
    for (const sh of shutters) sh.p.matrix.makeTranslation(sh.x, 2.0 - 1.9 * shutterAt(G.shed, t - sh.pos.distanceTo(eye) / c), LZ);

    glow.update(t, c); glow.beginHeads(); glow.endHeads();
    for (let i = 0; i < NUM_FLASH; i++) { const f = G.flashes[i]; if (f) { const w = (t - f.t) * c; S.uFlashPos.value[i].w = w; if (w > 300) { S.uFlashCol.value[i].w = 0; G.flashes[i] = null; } } }
    sound.wind(player.beta);

    // readouts
    hud.speed(player.beta, player.gamma, G.cruise);
    hud.set('lh-t', t.toFixed(2) + ' s'); hud.set('lh-tau', player.tau.toFixed(2) + ' s'); hud.set('lh-view', G.ownView ? '你的参考系' : '实验室参考系');
    hud.el['lh-slow'].style.opacity = G.slow || G.auto < 0.9 ? 1 : 0;
    const sampleStep = stations.find((s) => s.id === id);
    if (cur) { hud.instrument('spec'); hud.spectrum(cur.l.lam0, cur.lam, cur.l.band); }
    else if (sampleStep) {
      hud.instrument('sample');
      if (G.carry) hud.sample(player.tau - G.carry.tau0, sampleStep.life, t - G.carry.t0, sampleStep.delay ? `接收台 ${Math.max(0, sampleStep.delay - (t - G.carry.t0)).toFixed(1)} s 后开` : '送到蓝色接收台');
      else hud.sample(0, sampleStep.life, 0, '到琥珀色发放台取样');
    } else if (id === '3A' || id === '3B') {
      hud.instrument('beam');
      const L = BEAM_L * Math.sqrt(1 - B.bx * B.bx);
      if (id === '3A') hud.beam(L, 6, B.attached ? '要装进 6 m 的棚' : '先踩条纹垫挂尺', [0, SHED_FIT]);
      else hud.beam(L, CAL_L, `卡尺要 ${CAL_L} ± ${CAL_TOL} m`, [CAL_L - CAL_TOL, CAL_L + CAL_TOL]);
    } else hud.instrument('');
  }

  // ------------------------------------------------------------------ input
  let locked = false, lookDrag = false;
  const isTouch = () => ui.classList.contains('touch');
  const setCruise = (v) => { G.cruise = Math.round(Math.max(0.02, Math.min(0.99, v)) * 100) / 100; };
  function play() {
    sound.start(); G.paused = false; hud.menu(false);
    if (!isTouch()) { try { const p = canvas.requestPointerLock && canvas.requestPointerLock(); if (p && p.catch) p.catch(() => {}); } catch (e) { /* drag-to-look still works */ } }
  }
  function pause() { G.paused = true; hud.menu(true); if (document.exitPointerLock && locked) document.exitPointerLock(); }
  const toggles = {
    KeyR: () => { goto(G.step); hud.banner('回到本题起点', '', 1200); },
    KeyZ: () => { G.slow = !G.slow; },
    KeyV: () => { G.ownView = !G.ownView; hud.banner(G.ownView ? '画面：你的参考系（你看到的）' : '画面：实验室参考系（关掉光行差）', '', 1800); },
    KeyB: () => { const p = engine.post.params; p.doppler = p.doppler ? 0 : 1; hud.banner(p.doppler ? '多普勒变色：开' : '多普勒变色：关（信号灯不受影响）', '', 1800); },
    KeyH: () => (G.paused ? play() : pause()),
  };
  function key(code, shift) {
    if (code === 'KeyQ' || code === 'KeyE') { setCruise(G.cruise + (code === 'KeyE' ? 1 : -1) * (shift ? 0.05 : 0.01)); return; }
    const m = /^Digit(\d)$/.exec(code);
    if (m) { setCruise(m[1] === '0' ? 0.99 : +m[1] / 10); sound.click(); return; }
    if (toggles[code]) { toggles[code](); sound.click(); }
  }
  window.addEventListener('keydown', (e) => {
    if (e.code === 'Escape') { if (!G.paused) pause(); return; }
    if (e.code === 'Space' || e.code.startsWith('Arrow')) e.preventDefault();
    if (G.paused && e.code !== 'KeyH') { if (e.code === 'Enter') play(); return; }
    keys.add(e.code);
    if (!e.repeat || e.code === 'KeyQ' || e.code === 'KeyE') key(e.code, e.shiftKey);
  });
  window.addEventListener('keyup', (e) => keys.delete(e.code));
  window.addEventListener('blur', () => keys.clear());
  window.addEventListener('wheel', (e) => { if (!G.paused) setCruise(G.cruise + (e.deltaY < 0 ? 0.01 : -0.01)); }, { passive: true });
  hud.el.menu.addEventListener('click', (e) => {
    const b = e.target.closest('button');
    if (b && b.dataset.q) { location.hash = '#q-' + b.dataset.q; location.reload(); return; }
    if (b && b.dataset.step !== undefined) { goto(+b.dataset.step); play(); return; }
    if (b || e.target === hud.el.menu) play();
  });
  const pad = initTouch(ui, { state: touch, look: (dx, dy) => player.look(dx * 0.0042, dy * 0.0042), key: (code) => key(code, false) }, {
    hint: '左半屏：移动 · 右半屏：滑动转向',
    pills: [['Digit2', '0.2c'], ['Digit5', '0.5c'], ['Digit8', '0.8c'], ['Digit0', '0.99c'], ['KeyR', '重来'], ['KeyV', '参考系'], ['KeyZ', '慢动作'], ['KeyH', '菜单']],
    buttons: `<div class="btn" id="t-down" data-key="KeyQ" data-rep>速−</div><div class="btn" id="t-up" data-key="KeyE" data-rep>速+</div><div class="btn" id="t-jump" data-act="jump">跳</div>`,
  });
  const lst = document.createElement('style');
  lst.textContent = '#ui.touch #t-up { right: 28px; bottom: 150px; width: 84px; height: 84px; } #ui.touch #t-down { right: 28px; bottom: 46px; width: 84px; height: 84px; } #ui.touch #t-jump { right: 134px; bottom: 62px; }';
  document.head.appendChild(lst);
  window.addEventListener('pointerdown', (e) => {
    if (e.pointerType === 'touch' && !isTouch()) ui.classList.add('touch');
    else if (e.pointerType === 'mouse' && isTouch()) { ui.classList.remove('touch'); pad.release(); }
  }, { passive: true, capture: true });
  window.addEventListener('touchstart', () => { if (!isTouch()) ui.classList.add('touch'); }, { passive: true, capture: true });
  if (navigator.maxTouchPoints > 1 && !window.matchMedia('(pointer: fine)').matches) ui.classList.add('touch');
  canvas.addEventListener('mousedown', () => {
    if (G.paused || isTouch()) return;
    if (!locked) { try { const p = canvas.requestPointerLock && canvas.requestPointerLock(); if (p && p.catch) p.catch(() => {}); } catch (e) { /* ignore */ } lookDrag = true; }
  });
  window.addEventListener('mouseup', () => { lookDrag = false; });
  canvas.addEventListener('contextmenu', (e) => e.preventDefault());
  document.addEventListener('pointerlockchange', () => {
    const was = locked; locked = document.pointerLockElement === canvas;
    if (was && !locked && !G.paused) pause();
  });
  window.addEventListener('mousemove', (e) => { if (!G.paused && (locked || lookDrag)) player.look((e.movementX || 0) * 0.0021, (e.movementY || 0) * 0.0021); });
  window.addEventListener('resize', () => engine.resize());

  // ------------------------------------------------------------------ loop + test hooks
  function readInput(dtReal) {
    const lx = (keys.has('ArrowRight') ? 1 : 0) - (keys.has('ArrowLeft') ? 1 : 0), ly = (keys.has('ArrowDown') ? 1 : 0) - (keys.has('ArrowUp') ? 1 : 0);
    if (lx || ly) player.look(lx * dtReal * 1.9, ly * dtReal * 1.3);
    input.mx = (keys.has('KeyD') ? 1 : 0) - (keys.has('KeyA') ? 1 : 0) + touch.mx;
    input.mz = (keys.has('KeyW') ? 1 : 0) - (keys.has('KeyS') ? 1 : 0) + touch.mz;
    input.jump = keys.has('Space') || touch.jump;
    input.beta = G.cruise;
    if (api.input) Object.assign(input, api.input);
  }
  // slow motion by itself around the two instants worth watching
  function autoSlow() {
    const B = G.beam, id = stepId();
    const near = B.attached && Math.abs(B.bx) > 0.3 && ((id === '3A' && Math.abs(B.x - shedC) < 9) || (id === '3B' && Math.abs(B.x - calC) < 6));
    G.auto += ((near ? 0.3 : 1) - G.auto) * 0.2;
  }
  let last = performance.now();
  function frame(now) {
    const ms = now - last; last = now;
    const dtReal = Math.min(0.05, ms / 1000);
    G.fps += (1000 / Math.max(1, ms) - G.fps) * 0.05;
    if (!G.paused) {
      readInput(dtReal); autoSlow();
      simulate(dtReal * (G.slow ? 0.25 : 1) * G.auto);
      engine.adapt(ms);
      G.played = (G.played || 0) + dtReal;
      if (!G.warned && G.played > 8 && G.fps < 22 && api.qName !== 'low') { G.warned = true; hud.banner('帧率偏低：按 H 打开菜单，可以换一档更低的画质', '', 6000); }
    }
    present(dtReal);
    engine.render(dtReal);
    if (!api.manual) requestAnimationFrame(frame);
  }

  Object.assign(api, {
    player, hud, doors, locks, stations, keys, goto, play, STEPS,
    // teleport the runner: feet position, heading and velocity as fractions of c
    tp: (x, z, yaw = PX, pitch = 0, bx = 0, bz = 0) => {
      place(x, z, yaw); player.pitch = pitch;
      const g = 1 / Math.sqrt(1 - Math.min(0.999999, bx * bx + bz * bz));
      player.w.set(bx * g, 0, bz * g); player.vel.set(bx, 0, bz).multiplyScalar(REL.c); player._orient();
    },
    snap: () => { engine.post.first = true; },
    frame: (n = 1) => { for (let i = 0; i < n; i++) { present(1 / 60); engine.render(1 / 60); } },
    // advance `sec` of lab time in n steps with the current api.input, then draw
    sim: (sec, n = 1) => { for (let i = 0; i < n; i++) { readInput(sec / n); simulate(sec / n); } present(1 / 60); engine.render(1 / 60); },
  });
  api.manual = params.has('manual');
  goto(params.has('step') ? Math.max(0, IDX[params.get('step')] || 0) : 0);
  if (params.has('autostart')) { hud.menu(false); G.paused = false; }
  present(1 / 60); engine.render(1 / 60);
  if (!api.manual) requestAnimationFrame(frame);
}
