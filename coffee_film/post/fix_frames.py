#!/usr/bin/env python3
"""
Final-frame paint fixes found in QC, applied in place to renders/<shot>/final/frames.
Originals are kept once in renders/<shot>/final/frames_orig/ so the script is idempotent
(it always works from the originals).

  s02_roast f215      one-frame bean tip poking through a vane's section face -> harmonic in-paint
  s06_serve f38-63    saturated pure-red caustic inside the espresso -> shifted to a dim amber
  s06_serve f64-192   twinkling red caustic speckles -> replaced by the local 9x9 median
  s06_serve f100-192  boiling refractions in the glass body/foot -> 3-frame temporal median
                      inside a soft mask (camera drift there is well under a pixel per frame)
"""
import os
import shutil

import numpy as np
from PIL import Image
from scipy import ndimage

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R = os.path.join(ROOT, 'renders')


def paths(shot):
    d = os.path.join(R, shot, 'final', 'frames')
    o = os.path.join(R, shot, 'final', 'frames_orig')
    os.makedirs(o, exist_ok=True)
    return d, o


def orig(shot, f):
    d, o = paths(shot)
    src, keep = os.path.join(d, f'{f:04d}.png'), os.path.join(o, f'{f:04d}.png')
    if not os.path.exists(keep):
        shutil.copy2(src, keep)
    return np.asarray(Image.open(keep).convert('RGB')).astype(np.float32)


def save(shot, f, a):
    d, _ = paths(shot)
    Image.fromarray(np.clip(a + 0.5, 0, 255).astype(np.uint8)).save(os.path.join(d, f'{f:04d}.png'))


def feather(mask, grow=2, soft=1.5):
    m = ndimage.binary_dilation(mask, iterations=grow) if grow else mask
    return np.clip(ndimage.gaussian_filter(m.astype(np.float32), soft) * 1.6, 0, 1)[..., None]


def red_mask(a, x0=600, x1=1250):
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    m = (r > 40) & (r > 2.0 * g) & (r > 2.0 * b)
    m[:, :x0] = False
    m[:, x1:] = False
    return m


def fix_s02():
    a = orig('s02_roast', 215)
    y0, y1, x0, x1 = 872, 910, 1060, 1115
    box = a[y0:y1, x0:x1].copy()
    lum = box.mean(axis=2)
    hole = ndimage.binary_dilation(lum < 0.85 * np.median(lum), iterations=3)
    hole[0, :] = hole[-1, :] = False
    hole[:, 0] = hole[:, -1] = False
    fill = box.copy()
    fill[hole] = box[~hole].mean(axis=0)
    for _ in range(600):  # Jacobi iterations of Laplace's equation inside the hole
        avg = (np.roll(fill, 1, 0) + np.roll(fill, -1, 0) + np.roll(fill, 1, 1) + np.roll(fill, -1, 1)) / 4
        fill[hole] = avg[hole]
    a[y0:y1, x0:x1] = fill
    save('s02_roast', 215, a)
    print('s02_roast f215: filled', int(hole.sum()), 'px')


def fix_s06():
    shot = 's06_serve'
    frames = {f: orig(shot, f) for f in range(37, 194) if os.path.exists(os.path.join(R, shot, 'final', 'frames', f'{f:04d}.png'))}
    out = {}
    for f in range(38, 193):
        a = frames[f].copy()
        m = red_mask(a)
        if m.any():
            w = feather(m, grow=2, soft=1.2)
            if f <= 63:
                r = a[..., 0:1]
                amber = np.concatenate([r * 0.78, np.maximum(a[..., 1:2], r * 0.42), np.maximum(a[..., 2:3], r * 0.22)], axis=2)
                a = a * (1 - w) + amber * w
            else:
                ys, xs = np.nonzero(ndimage.binary_dilation(m, iterations=12))
                y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1  # only filter around the speckles
                med = a.copy()
                med[y0:y1, x0:x1] = np.stack([ndimage.median_filter(a[y0:y1, x0:x1, c], size=15) for c in range(3)], axis=2)
                # whatever red survives the median is pulled back to the neutral-warm dark of the coffee body
                med[..., 0] = np.minimum(med[..., 0], 1.5 * np.maximum(med[..., 1], med[..., 2]) + 3)
                a = a * (1 - w) + med * w
        out[f] = a
    # temporal median over the glass, ramped in over f100-110
    gm = np.zeros(frames[100].shape[:2], np.float32)
    gm[420:1010, 660:1190] = 1
    gm = ndimage.gaussian_filter(gm, 18)[..., None]
    base = dict(out)  # neighbours come from the red-fixed frames, never from already-filtered ones
    for f in range(100, 193):
        nb = [base.get(f - 1, frames.get(f - 1)), base[f], base.get(f + 1, frames.get(f + 1))]
        if any(x is None for x in nb):
            continue
        tm = np.median(np.stack(nb), axis=0)
        k = gm * min(1.0, (f - 99) / 11)
        out[f] = out[f] * (1 - k) + tm * k
    for f, a in out.items():
        save(shot, f, a)
    print('s06_serve: fixed', len(out), 'frames')


if __name__ == '__main__':
    fix_s02()
    fix_s06()
