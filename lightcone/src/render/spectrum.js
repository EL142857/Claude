// Doppler colour: a pixel's RGB radiance is expanded into a smooth spectrum (three visible
// bands plus solar-shaped ultraviolet and infrared tails), shifted by the Doppler factor D,
// and re-integrated against the CIE 1931 observer. The whole transform is linear in the band
// weights, so it is tabulated here as 5 colour columns over log2(D).
import * as THREE from 'three';

export function cmf(l) { // Wyman, Sloan & Shirley (2013) multi-lobe fit
  const g = (x, m, s1, s2) => { const t = (x - m) * (x < m ? s1 : s2); return Math.exp(-0.5 * t * t); };
  return [
    0.362 * g(l, 442.0, 0.0624, 0.0374) + 1.056 * g(l, 599.8, 0.0264, 0.0323) - 0.065 * g(l, 501.1, 0.0490, 0.0382),
    0.821 * g(l, 568.8, 0.0213, 0.0247) + 0.286 * g(l, 530.9, 0.0613, 0.0322),
    1.217 * g(l, 437.0, 0.0845, 0.0278) + 0.681 * g(l, 459.0, 0.0385, 0.0725),
  ];
}
export const XYZ2RGB = [[3.2406, -1.5372, -0.4986], [-0.9689, 1.8758, 0.0415], [0.0557, -0.2040, 1.0570]];
const ss = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };
const planck = (nm) => { const um = nm / 1000; return 1 / (um ** 5 * (Math.exp(2.4902 / um) - 1)); }; // 5778 K
const P390 = planck(390), P720 = planck(720);
const BASES = [
  (l) => ss(380, 400, l) * (1 - ss(470, 510, l)),                       // blue
  (l) => ss(470, 510, l) * (1 - ss(570, 600, l)),                       // green
  (l) => ss(570, 600, l) * (1 - ss(700, 740, l)),                       // red
  (l) => (1 - ss(380, 400, l)) * (planck(l) / P390) * ss(285, 320, l),  // ultraviolet (ozone cut-off)
  (l) => ss(700, 740, l) * (planck(l) / P720),                          // infrared
];

function column(i, D) {
  const out = [0, 0, 0];
  for (let l = 382; l <= 778; l += 4) {
    const v = BASES[i](l * D) * D ** 5 * 4;
    if (v === 0) continue;
    const c = cmf(l);
    out[0] += v * c[0]; out[1] += v * c[1]; out[2] += v * c[2];
  }
  return XYZ2RGB.map((r) => r[0] * out[0] + r[1] * out[1] + r[2] * out[2]);
}

function inv3(m) {
  const [a, b, c, d, e, f, g, h, i] = m;
  const A = e * i - f * h, B = -(d * i - f * g), C = d * h - e * g, det = a * A + b * B + c * C;
  return [A / det, -(b * i - c * h) / det, (b * f - c * e) / det, B / det, (a * i - c * g) / det, -(a * f - c * d) / det, C / det, -(a * h - b * g) / det, (a * e - b * d) / det];
}

export const DOPPLER_LOG_RANGE = 5; // table spans D = 2^-5 .. 2^5

export function makeDopplerLUT() {
  const W = 512, H = 5;
  const data = new Uint16Array(W * H * 4);
  for (let j = 0; j < H; j++) for (let i = 0; i < W; i++) {
    const D = 2 ** (((i + 0.5) / W) * 2 * DOPPLER_LOG_RANGE - DOPPLER_LOG_RANGE);
    const c = column(j, D);
    for (let k = 0; k < 3; k++) data[(j * W + i) * 4 + k] = THREE.DataUtils.toHalfFloat(Math.max(-60000, Math.min(60000, c[k])));
    data[(j * W + i) * 4 + 3] = THREE.DataUtils.toHalfFloat(1);
  }
  const tex = new THREE.DataTexture(data, W, H, THREE.RGBAFormat, THREE.HalfFloatType);
  tex.minFilter = tex.magFilter = THREE.LinearFilter; tex.wrapS = tex.wrapT = THREE.ClampToEdgeWrapping; tex.needsUpdate = true;
  // rgb -> band weights at rest: invert the 3x3 formed by the visible bands at D = 1
  const cb = column(0, 1), cg = column(1, 1), cr = column(2, 1);
  const A = [cb[0], cg[0], cr[0], cb[1], cg[1], cr[1], cb[2], cg[2], cr[2]]; // row-major, columns = bands
  const Ai = inv3(A);
  const ainv = new THREE.Matrix3().set(Ai[0], Ai[1], Ai[2], Ai[3], Ai[4], Ai[5], Ai[6], Ai[7], Ai[8]);
  return { tex, ainv, column };
}
