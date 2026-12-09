import * as THREE from 'three';
import { Engine, QUALITY } from './render/engine.js';
import { REL } from './physics/relativity.js';

const params = new URLSearchParams(location.search);
const hashQ = (location.hash.match(/^#q-(\w+)/) || [])[1];
// default preset: high on discrete-class GPUs, medium where the renderer string says integrated / software
function guessQuality() {
  try {
    // phones and tablets: lighter preset (memory limits are tight and there is no way to see the frame time first)
    if (navigator.maxTouchPoints > 1 && !window.matchMedia('(pointer: fine)').matches) return 'low';
    const gl = document.createElement('canvas').getContext('webgl2');
    const ext = gl && gl.getExtension('WEBGL_debug_renderer_info');
    const name = ext ? String(gl.getParameter(ext.UNMASKED_RENDERER_WEBGL)) : '';
    const lose = gl && gl.getExtension('WEBGL_lose_context'); if (lose) lose.loseContext();
    return /Intel|SwiftShader|llvmpipe|Mali|Adreno|PowerVR|Microsoft Basic/i.test(name) ? 'medium' : 'high';
  } catch (e) { return 'medium'; }
}
const qName = (QUALITY[params.get('q')] && params.get('q')) || (QUALITY[hashQ] && hashQ) || guessQuality();
const quality = { ...(QUALITY[qName] || QUALITY.high) };
for (const k of Object.keys(quality)) if (params.has(k)) quality[k] = +params.get(k);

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
