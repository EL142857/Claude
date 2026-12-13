#!/usr/bin/env python3
"""Decode render chunks (output/chunks/<shot>_<start>-<end>.mkv, from remote_render.sh) back
into renders/<shot>/final/frames/NNNN.png so post/assemble.py can use them.
Existing non-empty frames are kept unless --force."""
import argparse
import glob
import os
import re
import subprocess
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ap = argparse.ArgumentParser()
ap.add_argument('--force', action='store_true')
a = ap.parse_args()
for ch in sorted(glob.glob(os.path.join(ROOT, 'output', 'chunks', '*.mkv'))):
    m = re.match(r'(.+)_(\d{4})-(\d{4})\.mkv$', os.path.basename(ch))
    if not m:
        continue
    shot, s, e = m.group(1), int(m.group(2)), int(m.group(3))
    out = os.path.join(ROOT, 'renders', shot, 'final', 'frames')
    os.makedirs(out, exist_ok=True)
    need = [f for f in range(s, e + 1)
            if a.force or not (os.path.exists(os.path.join(out, f'{f:04d}.png'))
                               and os.path.getsize(os.path.join(out, f'{f:04d}.png')) > 0)]
    if not need:
        print(f'{os.path.basename(ch)}: all {e - s + 1} frames present')
        continue
    with tempfile.TemporaryDirectory() as td:
        subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-i', ch, '-pix_fmt', 'rgb24',
                        '-start_number', str(s), os.path.join(td, '%04d.png')], check=True)
        n = 0
        for f in need:
            src = os.path.join(td, f'{f:04d}.png')
            if os.path.exists(src):
                os.replace(src, os.path.join(out, f'{f:04d}.png'))
                n += 1
    print(f'{os.path.basename(ch)}: unpacked {n} frames -> {out}')
