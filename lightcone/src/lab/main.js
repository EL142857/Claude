// LIGHTCONE LAB entry: loads the Blender-built facility, lights it, starts the puzzle game.
import * as THREE from 'three';
import { Engine } from '../render/engine.js';
import { pickQuality } from '../quality.js';
import { REL } from '../physics/relativity.js';
import { loadLab } from './level.js';

const params = new URLSearchParams(location.search);
const { name: qName, quality } = pickQuality(params);
const canvas = document.getElementById('gl');
const bar = document.querySelector('#bar i'), stage = document.getElementById('stage');
const engine = new Engine(canvas, quality);
window.__lc = { engine, THREE, REL, qName, ready: false, errors: engine.shaderErrors };

(async () => {
  const t0 = performance.now();
  stage.textContent = '载入 Blender 场景 · unpacking the facility';
  await new Promise((r) => setTimeout(r, 30));
  const lab = loadLab(__LAB_META__, __LAB_BIN__);
  window.__lc.lab = lab;
  await engine.init((label, f) => { bar.style.width = (f * 100).toFixed(1) + '%'; stage.textContent = label; }, {
    data: lab, label: '装配实验设施 · assembling the facility',
    sunDir: [0.35, 0.85, 0.30], shadowBox: lab.info.shadowBox, probes: lab.info.probes, materials: lab.materials,
    wet: 0, gloss: 1, grime: 0.12, vary: 0.3, emit: lab.emit, fog: 0.0005, groundAlbedo: [0.30, 0.30, 0.29],
    indoor: { cell: 2.5, heights: [1.2, 3.4, 5.8], aoDist: 1.2, ambient: [1.5, 1.5, 1.5], boxes: lab.info.probes },
  });
  window.__lc.loadMs = performance.now() - t0;
  document.getElementById('loading').style.display = 'none';
  const { startLab } = await import('./game.js');
  startLab(engine, lab, params);
  window.__lc.ready = true;
})().catch((e) => { console.error(e); stage.textContent = '启动失败: ' + e.message; window.__lc.fatal = String(e && e.stack || e); });
