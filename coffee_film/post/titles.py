#!/usr/bin/env python3
"""
Typography layer for FROM BEAN TO CUP (PIL, supersampled for smooth sub-pixel motion).

draw_intro(f)            -> RGB frame (opening title card, f in 0..intro_frames-1)
draw_label(shot, f)      -> RGBA overlay for a chapter (f = frame index within the chapter, 0-based)
draw_end_title(f, pos)   -> RGBA overlay for the end title on S06 (f relative to its start)
draw_outro(f, last)      -> RGB frame for the outro (fades the last S06 frame to black + credits)

Preview:  python3 post/titles.py  -> writes a few sample PNGs to renders/_titles/
"""
import json
import math
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TL = json.load(open(os.path.join(ROOT, 'post', 'timeline.json')))
W, H = TL['width'], TL['height']
SS = 2  # supersampling factor for overlays

FONTS = {
    'display_thin': '/usr/share/fonts/opentype/inter/InterDisplay-Thin.otf',
    'display_light': '/usr/share/fonts/opentype/inter/InterDisplay-ExtraLight.otf',
    'sans_medium': '/usr/share/fonts/opentype/inter/Inter-Medium.otf',
    'sans_regular': '/usr/share/fonts/opentype/inter/Inter-Regular.otf',
    'mono': '/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Regular.ttf',
    'mono_light': '/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Light.ttf',
    'zh_light': os.path.join(ROOT, 'post', 'fonts', 'NotoSansSC-Light.otf'),
    'zh_regular': os.path.join(ROOT, 'post', 'fonts', 'NotoSansSC-Regular.otf'),
}
_fc = {}


def font(key, size):
    k = (key, size)
    if k not in _fc:
        path = FONTS[key]
        if not os.path.exists(path):
            path = {'zh_light': '/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc',
                    'zh_regular': '/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc',
                    'mono_light': FONTS['mono']}.get(key, FONTS['sans_regular'])
        _fc[k] = ImageFont.truetype(path, size)
    return _fc[k]


# ---- easing -------------------------------------------------------------------
def clamp01(t):
    return max(0.0, min(1.0, t))


def ramp(f, a, b):
    return clamp01((f - a) / float(b - a)) if b != a else float(f >= b)


def ease_out(t):
    t = clamp01(t)
    return 1 - (1 - t) ** 3


def ease_in_out(t):
    t = clamp01(t)
    return 0.5 - 0.5 * math.cos(math.pi * t)


# ---- drawing helpers (coordinates in final-frame pixels; scaled by SS) ---------
def tracked_text(draw, xy, text, fnt, fill, tracking=0.0, anchor='ls'):
    """Draw text with letter-spacing (tracking in em). Returns the drawn width."""
    x, y = xy
    size = fnt.size
    widths = [fnt.getlength(ch) for ch in text]
    total = sum(widths) + tracking * size * max(0, len(text) - 1)
    if anchor[0] == 'm':
        x -= total / 2
    elif anchor[0] == 'r':
        x -= total
    for ch, w in zip(text, widths):
        draw.text((x, y), ch, font=fnt, fill=fill, anchor='l' + anchor[1])
        x += w + tracking * size
    return total


def with_alpha(rgb, a):
    return (*rgb, int(round(255 * clamp01(a))))


class Canvas:
    """Supersampled RGBA canvas for a region of the frame."""

    def __init__(self, x0, y0, w, h):
        self.x0, self.y0, self.w, self.h = x0, y0, w, h
        self.img = Image.new('RGBA', (w * SS, h * SS), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.img)

    def p(self, x, y):
        return ((x - self.x0) * SS, (y - self.y0) * SS)

    def line(self, x1, y1, x2, y2, rgba, width=1.0):
        self.d.line([self.p(x1, y1), self.p(x2, y2)], fill=rgba, width=max(1, int(round(width * SS))))

    def rect(self, x1, y1, x2, y2, rgba):
        self.d.rectangle([self.p(x1, y1), self.p(x2, y2)], fill=rgba)

    def text(self, x, y, s, fkey, size, rgba, tracking=0.0, anchor='ls'):
        return tracked_text(self.d, self.p(x, y), s, font(fkey, size * SS), rgba, tracking, anchor) / SS

    def down(self):
        return self.img.resize((self.w, self.h), Image.LANCZOS)


def place(overlay_region, x0, y0):
    full = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    full.paste(overlay_region, (x0, y0))
    return full


WHITE = (236, 238, 240)
GREY = (150, 154, 160)
AMBER = (214, 140, 62)
SPEC = (185, 188, 194)  # spec line: lighter than GREY so it holds over bright metal


# ---- chapter label ---------------------------------------------------------------
LABEL_START, LABEL_HOLD_END, LABEL_LEN = 10, 92, 104


def draw_label(shot, f):
    """RGBA full-frame overlay for chapter `shot` (dict from timeline) at chapter frame f."""
    lf = f - LABEL_START
    if lf < 0 or lf >= LABEL_LEN:
        return None
    out = ease_in_out(ramp(lf, LABEL_HOLD_END, LABEL_LEN))
    vis = 1.0 - out
    x0, y0, w, h = 0, 740, 1060, 340  # big enough that the scrim fades out inside it (no hard edges)
    c = Canvas(x0, y0, w, h)
    X = 96
    base = 988  # baseline of the name line
    scrim = label_scrim(w, h, X - x0 + 170, base - y0 - 50, 0.62 * ease_out(ramp(lf, 0, 16)) * vis)
    # registration tick + hairline
    hl = ease_out(ramp(lf, 0, 16))
    c.line(X, base - 66, X + 330 * hl, base - 66, with_alpha(GREY, 0.75 * vis), 1.0)
    c.line(X, base - 72, X, base - 60, with_alpha(WHITE, 0.9 * vis * hl), 1.0)
    # amber accent tick at the end of the hairline
    if hl > 0.02:
        ax = X + 330 * hl
        c.line(ax, base - 69, ax, base - 63, with_alpha(AMBER, vis * hl), 1.5)
    # index number
    a = ease_out(ramp(lf, 4, 20)) * vis
    dy = 10 * (1 - ease_out(ramp(lf, 4, 22)))
    c.text(X, base - 84 + dy, shot['num'], 'display_thin', 58, with_alpha(WHITE, a), tracking=0.04)
    # name EN + ZH
    a = ease_out(ramp(lf, 8, 24)) * vis
    trk = 0.42 - 0.10 * ease_out(ramp(lf, 8, 34))
    wen = c.text(X, base - 18, shot['en'], 'sans_medium', 25, with_alpha(WHITE, a), tracking=trk)
    c.line(X + wen + 18, base - 37, X + wen + 18, base - 17, with_alpha(GREY, 0.6 * a), 1.0)
    c.text(X + wen + 36, base - 17, shot['zh'], 'zh_light', 25, with_alpha(WHITE, a), tracking=0.18)
    # spec line types on
    n = len(shot['spec'])
    k = int(round(n * ramp(lf, 14, 14 + n * 0.9)))
    if k > 0:
        s = shot['spec'][:k]
        cursor = '_' if k < n and (lf // 3) % 2 == 0 else ''
        c.text(X, base + 26, s + cursor, 'mono', 19, with_alpha(SPEC, vis), tracking=0.08)
    return place(Image.alpha_composite(scrim, c.down()), x0, y0)


def label_scrim(w, h, cx, cy, strength):
    """Soft elliptical dark scrim behind the chapter label, so it holds over bright metal."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d = ((xx - cx) / 380.0) ** 2 + ((yy - cy) / 190.0) ** 2
    a = np.clip(1.0 - d, 0, 1) ** 1.6 * strength
    rgba = np.zeros((h, w, 4), np.uint8)
    rgba[..., 3] = np.clip(a * 255 + 0.5, 0, 255).astype(np.uint8)
    return Image.fromarray(rgba, 'RGBA')


# ---- intro -------------------------------------------------------------------------
def draw_intro(f):
    n = TL['intro_frames']
    img = Image.new('RGB', (W, H), (0, 0, 0))
    c = Canvas(0, 0, W, H)
    fade_out = 1 - ease_in_out(ramp(f, n - 9, n - 1))
    cx, cy = W / 2, H / 2
    hl = ease_out(ramp(f, 0, 22))
    c.line(cx - 300 * hl, cy, cx + 300 * hl, cy, with_alpha(GREY, 0.8 * fade_out), 1.0)
    # end ticks
    if hl > 0.05:
        for sx in (-1, 1):
            c.line(cx + sx * 300 * hl, cy - 5, cx + sx * 300 * hl, cy + 5, with_alpha(AMBER, fade_out * hl), 1.5)
    a = ease_out(ramp(f, 10, 34)) * fade_out
    dy = 8 * (1 - ease_out(ramp(f, 10, 38)))
    c.text(cx, cy - 34 + dy, TL['title_en'], 'display_light', 58, with_alpha(WHITE, a), tracking=0.42, anchor='ms')
    a = ease_out(ramp(f, 18, 40)) * fade_out
    c.text(cx, cy + 58 - dy * 0.5, TL['title_zh'], 'zh_light', 30, with_alpha(WHITE, 0.92 * a), tracking=0.32,
           anchor='ms')
    a = ease_out(ramp(f, 18, 36)) * fade_out
    c.text(cx, H - 96, 'A STUDY IN PRECISION  ·  Nº 01', 'mono', 18, with_alpha(GREY, 0.95 * a), tracking=0.16,
           anchor='ms')
    # registration corners
    a = ease_out(ramp(f, 4, 24)) * fade_out * 0.55
    for (x, y, sx, sy) in ((80, 80, 1, 1), (W - 80, 80, -1, 1), (80, H - 80, 1, -1), (W - 80, H - 80, -1, -1)):
        c.line(x, y, x + 26 * sx, y, with_alpha(GREY, a), 1.0)
        c.line(x, y, x, y + 26 * sy, with_alpha(GREY, a), 1.0)
    img.paste(c.down(), (0, 0), c.down())
    return img


# ---- end title over S06 --------------------------------------------------------------
END_TITLE_START = 112  # S06 frame (0-based) at which the end title begins


def draw_end_title(f, pos=None):
    """f = frames since END_TITLE_START.  pos = (cx, cy) centre of the title block."""
    if f < 0:
        return None
    cx, cy = pos or (W / 2, 200)
    c = Canvas(0, 0, W, H)
    hl = ease_out(ramp(f, 0, 20))
    c.line(cx - 260 * hl, cy + 14, cx + 260 * hl, cy + 14, with_alpha(GREY, 0.7), 1.0)
    for sx in (-1, 1):
        if hl > 0.05:
            c.line(cx + sx * 260 * hl, cy + 9, cx + sx * 260 * hl, cy + 19, with_alpha(AMBER, hl), 1.5)
    a = ease_out(ramp(f, 6, 30))
    dy = 8 * (1 - ease_out(ramp(f, 6, 34)))
    c.text(cx, cy - 8 + dy, TL['title_en'], 'display_light', 50, with_alpha(WHITE, a), tracking=0.42, anchor='ms')
    a = ease_out(ramp(f, 14, 38))
    c.text(cx, cy + 62 - dy * 0.5, TL['title_zh'], 'zh_light', 27, with_alpha(WHITE, 0.92 * a), tracking=0.32,
           anchor='ms')
    return c.down()


def draw_outro(f, last_frame=None):
    n = TL['outro_frames']
    img = Image.new('RGB', (W, H), (0, 0, 0))
    if last_frame is not None:
        k = 1 - ease_in_out(ramp(f, 0, 16))
        if k > 0:
            img = Image.blend(img, last_frame.convert('RGB'), k)
    c = Canvas(0, 0, W, H)
    a = ease_out(ramp(f, 17, 28)) * (1 - ease_in_out(ramp(f, n - 10, n - 1)))
    cx, cy = W / 2, H / 2
    c.text(cx, cy - 4, 'MODELLED & RENDERED IN BLENDER', 'mono', 22,
           with_alpha(WHITE, 0.92 * a), tracking=0.12, anchor='ms')
    c.text(cx, cy + 36, 'MUSIC & SOUND SYNTHESISED IN CODE', 'mono', 22,
           with_alpha(GREY, a), tracking=0.12, anchor='ms')
    c.line(cx - 40, cy - 46, cx + 40, cy - 46, with_alpha(AMBER, a), 1.5)
    ov = c.down()
    img.paste(ov, (0, 0), ov)
    return img


if __name__ == '__main__':
    out = os.path.join(ROOT, 'renders', '_titles')
    os.makedirs(out, exist_ok=True)
    bg = Image.new('RGB', (W, H), (18, 19, 21))
    draw_intro(40).save(os.path.join(out, 'intro_40.png'))
    for f in (20, 40, 60):
        im = bg.copy()
        ov = draw_label(TL['shots'][4], f)
        im.paste(ov, (0, 0), ov)
        im.save(os.path.join(out, f'label_s05_{f}.png'))
    im = bg.copy()
    ov = draw_end_title(40)
    im.paste(ov, (0, 0), ov)
    im.save(os.path.join(out, 'end_40.png'))
    draw_outro(36).save(os.path.join(out, 'outro_36.png'))
    print('wrote', out)
