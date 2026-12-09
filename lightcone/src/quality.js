// Picks a quality preset: from the URL (?q= or #q-name), else a guess from the device.
import { QUALITY } from './render/engine.js';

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
export function pickQuality(params) {
  const hashQ = (location.hash.match(/^#q-(\w+)/) || [])[1];
  const name = (QUALITY[params.get('q')] && params.get('q')) || (QUALITY[hashQ] && hashQ) || guessQuality();
  const quality = { ...(QUALITY[name] || QUALITY.high) };
  for (const k of Object.keys(quality)) if (params.has(k)) quality[k] = +params.get(k);
  return { name, quality };
}
