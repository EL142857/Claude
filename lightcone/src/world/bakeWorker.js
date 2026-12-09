// Web-worker entry for the GI bake (bundled separately and started from a blob URL).
import { bakeFaces, faceCount } from './bake.js';

let ctx = null;
self.onmessage = (ev) => {
  const m = ev.data;
  if (m.type === 'init') { ctx = m; self.postMessage({ type: 'ready' }); return; }
  const { faces } = ctx;
  const vBase = faces[m.f0 * 3];
  const last = (m.f1 - 1) * 3;
  const vEnd = faces[last] + faceCount(faces[last + 1], faces[last + 2]);
  const gi = new Float32Array((vEnd - vBase) * 4);
  bakeFaces(ctx.position, ctx.normal, faces, ctx.solids, ctx.env, m.f0, m.f1, gi, vBase, ctx.rays);
  self.postMessage({ type: 'done', gi, vBase }, [gi.buffer]);
};
