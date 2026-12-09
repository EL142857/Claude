import * as THREE from 'three';
import { Engine } from './render/engine.js';
import { pickQuality } from './quality.js';
import { REL } from './physics/relativity.js';

const params = new URLSearchParams(location.search);
const { name: qName, quality } = pickQuality(params);

const canvas = document.getElementById('gl');
const bar = document.querySelector('#bar i'), stage = document.getElementById('stage');
const engine = new Engine(canvas, quality);
window.__lc = { engine, THREE, REL, qName, ready: false, errors: engine.shaderErrors };

(async () => {
  const t0 = performance.now();
  await engine.init((label, f) => { bar.style.width = (f * 100).toFixed(1) + '%'; stage.textContent = label; });
  window.__lc.loadMs = performance.now() - t0;
  document.getElementById('loading').style.display = 'none';
  const { startGame } = await import('./game/game.js');
  startGame(engine, params);
  window.__lc.ready = true;
})().catch((e) => { console.error(e); stage.textContent = '启动失败: ' + e.message; window.__lc.fatal = String(e && e.stack || e); });
