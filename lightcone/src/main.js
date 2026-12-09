import * as THREE from 'three';
import { Engine, QUALITY } from './render/engine.js';
import { REL } from './physics/relativity.js';

const params = new URLSearchParams(location.search);
const hashQ = (location.hash.match(/^#q-(\w+)/) || [])[1];
const qName = params.get('q') || hashQ || 'high';
const quality = { ...(QUALITY[qName] || QUALITY.high) };
for (const k of Object.keys(quality)) if (params.has(k)) quality[k] = +params.get(k);

const canvas = document.getElementById('gl');
const bar = document.querySelector('#bar i'), stage = document.getElementById('stage');
const engine = new Engine(canvas, quality);
window.__lc = { engine, THREE, REL, ready: false, errors: engine.shaderErrors };

(async () => {
  const t0 = performance.now();
  await engine.init((label, f) => { bar.style.width = (f * 100).toFixed(1) + '%'; stage.textContent = label; });
  window.__lc.loadMs = performance.now() - t0;
  document.getElementById('loading').style.display = 'none';
  const { startGame } = await import('./game/game.js');
  startGame(engine, params);
  window.__lc.ready = true;
})().catch((e) => { console.error(e); stage.textContent = '启动失败: ' + e.message; window.__lc.fatal = String(e && e.stack || e); });
