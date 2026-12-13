#!/usr/bin/env python3
"""Tile PNG frames into one labelled contact sheet for review.

usage: python3 post/contact_sheet.py OUT.png IMG1.png IMG2.png ... [--cols 3] [--width 1800]
       python3 post/contact_sheet.py OUT.png --dir renders/s02_roast/preview/frames --every 12
"""
import argparse
import glob
import os

from PIL import Image, ImageDraw, ImageFont

ap = argparse.ArgumentParser()
ap.add_argument('out')
ap.add_argument('images', nargs='*')
ap.add_argument('--dir')
ap.add_argument('--every', type=int, default=1)
ap.add_argument('--cols', type=int, default=3)
ap.add_argument('--width', type=int, default=1800)
a = ap.parse_args()
imgs = list(a.images)
if a.dir:
    imgs += sorted(glob.glob(os.path.join(a.dir, '*.png')))[::a.every]
if not imgs:
    raise SystemExit('no images')
cols = min(a.cols, len(imgs))
rows = (len(imgs) + cols - 1) // cols
first = Image.open(imgs[0])
tw = a.width // cols
th = int(tw * first.height / first.width)
sheet = Image.new('RGB', (tw * cols, (th + 22) * rows), (30, 30, 30))
d = ImageDraw.Draw(sheet)
try:
    font = ImageFont.truetype('/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Regular.ttf', 14)
except Exception:
    font = ImageFont.load_default()
for i, p in enumerate(imgs):
    im = Image.open(p).convert('RGB').resize((tw, th), Image.LANCZOS)
    x, y = (i % cols) * tw, (i // cols) * (th + 22)
    sheet.paste(im, (x, y + 22))
    d.text((x + 6, y + 3), os.path.basename(p), fill=(220, 220, 220), font=font)
sheet.save(a.out)
print(a.out, sheet.size)
