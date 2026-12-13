#!/usr/bin/env python3
"""
Assemble the film: intro card + 6 chapters (+ labels, end title) + outro, graded and muxed
with the soundtrack.

    python3 post/assemble.py                     # uses renders/<shot>/final/frames
    python3 post/assemble.py --source draft      # or draft / preview frame folders
    python3 post/assemble.py --out output/test.mp4 --max-frames 200

Frame lookup per shot, in order: renders/<shot>/<source>/frames/NNNN.png, then (for
gaps) the nearest available frame in that folder, then any still in renders/<shot>/preview/,
then a dark placeholder.  The script reports what it used.
"""
import argparse
import glob
import json
import os
import re
import subprocess
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import titles as T  # noqa: E402

ROOT = T.ROOT
TL = T.TL
W, H = T.W, T.H


BT709 = ['-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-color_range', 'tv']

def frame_index(folder):
    files = {}
    for p in glob.glob(os.path.join(folder, '*.png')):
        m = re.search(r'(\d+)\.png$', os.path.basename(p))
        if m and os.path.getsize(p) > 0:
            files[int(m.group(1))] = p
    return files


def stills_index(shot):
    files = {}
    for p in glob.glob(os.path.join(ROOT, 'renders', shot, 'preview', f'{shot}_f*.png')):
        m = re.search(r'_f(\d+)\.png$', p)
        if m:
            files[int(m.group(1))] = p
    return files


class ShotSource:
    def __init__(self, shot, source):
        self.shot = shot
        self.frames = frame_index(os.path.join(ROOT, 'renders', shot, source, 'frames'))
        self.stills = stills_index(shot)
        self.cache = {}
        self.missing = 0
        self.nearest = 0

    def get(self, f):  # f is 1-based shot frame
        if f in self.frames:
            p = self.frames[f]
        elif self.frames:
            k = min(self.frames, key=lambda x: abs(x - f))
            p = self.frames[k]
            self.nearest += 1
        elif self.stills:
            k = max([s for s in self.stills if s <= f] or [min(self.stills)])
            p = self.stills[k]
            self.nearest += 1
        else:
            self.missing += 1
            return placeholder(self.shot, f)
        if p not in self.cache:
            if len(self.cache) > 4:
                self.cache.clear()
            self.cache[p] = Image.open(p).convert('RGB').resize((W, H), Image.LANCZOS)
        return self.cache[p].copy()


def placeholder(shot, f):
    im = Image.new('RGB', (W, H), (12, 12, 14))
    d = ImageDraw.Draw(im)
    d.text((W // 2 - 120, H // 2), f'{shot}  frame {f}  (not rendered)', fill=(90, 90, 90))
    return im


def overlay(base, ov):
    if ov is None:
        return base
    if ov.size != base.size:
        full = Image.new('RGBA', base.size, (0, 0, 0, 0))
        full.paste(ov, (0, 0))
        ov = full
    base.paste(ov, (0, 0), ov)
    return base


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--source', default='final')
    ap.add_argument('--out', default=os.path.join(ROOT, 'output', 'from_bean_to_cup.mp4'))
    ap.add_argument('--audio', default=os.path.join(ROOT, 'audio', 'soundtrack.wav'))
    ap.add_argument('--crf', type=int, default=17)
    ap.add_argument('--preset', default='slow')
    ap.add_argument('--max-frames', type=int, default=0)
    ap.add_argument('--grain', type=float, default=3, help='temporal luma grain strength (0 = none)')
    ap.add_argument('--no-grain', action='store_true')
    ap.add_argument('--mezz', default=os.path.join(ROOT, 'output', 'mezzanine.mkv'),
                    help='near-lossless grain-free intermediate written first; deliverables are encoded from it')
    ap.add_argument('--email-out', default=os.path.join(ROOT, 'output', 'from_bean_to_cup_email.mp4'))
    ap.add_argument('--email-mb', type=float, default=17.0, help='target size of the email version (0 = skip)')
    a = ap.parse_args()
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)

    fps = TL['fps']
    # 1) mezzanine: vignette only, no grain, very high quality, audio kept as FLAC
    cmd = ['ffmpeg', '-y', '-hide_banner', '-loglevel', 'error',
           '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(fps), '-i', '-']
    if a.audio and os.path.exists(a.audio):
        cmd += ['-i', a.audio, '-map', '0:v', '-map', '1:a', '-c:a', 'flac', '-shortest']
    cmd += ['-vf', 'vignette=angle=0.32:mode=forward,scale=out_color_matrix=bt709:out_range=tv,format=yuv420p',
            *BT709, '-c:v', 'libx264', '-preset', 'medium',
            '-crf', '8', '-r', str(fps), a.mezz]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    end_pos = tuple(TL.get('end_title_pos', (W / 2, 200)))
    written = 0
    last = None

    def emit(img):
        nonlocal written
        proc.stdin.write(img.convert('RGB').tobytes())
        written += 1
        return a.max_frames and written >= a.max_frames

    stop = False
    for f in range(TL['intro_frames']):
        if emit(T.draw_intro(f)):
            stop = True
            break
    report = []
    for s in TL['shots']:
        if stop:
            break
        src = ShotSource(s['id'], a.source)
        for f in range(s['frames']):
            img = src.get(f + 1).convert('RGBA')
            img = overlay(img, T.draw_label(s, f))
            if s['id'] == TL['shots'][-1]['id']:
                img = overlay(img, T.draw_end_title(f - T.END_TITLE_START, end_pos))
            last = img
            if emit(img):
                stop = True
                break
        report.append(f"{s['id']}: {len(src.frames)} frames found, {src.nearest} substituted, {src.missing} placeholders")
    if not stop:
        for f in range(TL['outro_frames']):
            if emit(T.draw_outro(f, last)):
                break
    proc.stdin.close()
    proc.wait()
    print('\n'.join(report))
    print(f'wrote {a.mezz}: {written} frames ({written / fps:.2f} s)')
    if proc.returncode:
        raise SystemExit(f'mezzanine encode failed ({proc.returncode})')
    encode_master(a, fps)
    if a.email_mb > 0:
        encode_email(a, fps, written / fps)


def run(cmd):
    print('+', ' '.join(cmd))
    subprocess.run(cmd, check=True)


def encode_master(a, fps):
    vf = []
    if a.grain > 0 and not a.no_grain:
        vf.append(f'noise=c0s={a.grain:g}:c0f=t+u')
    vf.append('format=yuv420p')
    run(['ffmpeg', '-y', '-hide_banner', '-loglevel', 'error', '-i', a.mezz,
         '-vf', ','.join(vf), '-c:v', 'libx264', '-preset', a.preset, '-crf', str(a.crf), '-tune', 'film',
         '-profile:v', 'high', '-level:v', '4.1', *BT709, '-r', str(fps), '-c:a', 'aac', '-b:a', '320k',
         '-movflags', '+faststart', a.out])
    print(f'master: {a.out} ({os.path.getsize(a.out) / 1e6:.1f} MB)')


def encode_email(a, fps, dur):
    # two-pass to a hard size: video kbps = budget - audio - 3% container overhead
    audio_k = 128
    vk = int((a.email_mb * 8e3 / dur) * 0.97 - audio_k)
    log = os.path.join(os.path.dirname(os.path.abspath(a.email_out)), 'email2pass')
    base = ['ffmpeg', '-y', '-hide_banner', '-loglevel', 'error', '-i', a.mezz,
            # light static dither keeps dark gradients from collapsing into blocks at this bitrate
            '-vf', 'noise=c0s=2:c0f=u,format=yuv420p', '-x264-params', 'aq-mode=3', '-g', '96',
            '-c:v', 'libx264', '-preset', 'slow', '-tune', 'film', '-profile:v', 'high', '-level:v', '4.1',
            *BT709, '-b:v', f'{vk}k',
            '-maxrate', f'{int(vk * 2.2)}k', '-bufsize', f'{int(vk * 4)}k', '-r', str(fps), '-passlogfile', log]
    run(base + ['-pass', '1', '-an', '-f', 'null', os.devnull])
    # the default 'twoloop' AAC coder overshoots on the intro's pure sub tone at 128-192k; 'fast' is clean
    run(base + ['-pass', '2', '-c:a', 'aac', '-aac_coder', 'fast', '-b:a', f'{audio_k}k', '-movflags', '+faststart', a.email_out])
    for ext in ('-0.log', '-0.log.mbtree'):
        if os.path.exists(log + ext):
            os.remove(log + ext)
    print(f'email: {a.email_out} ({os.path.getsize(a.email_out) / 1e6:.1f} MB, video {vk} kbps)')


if __name__ == '__main__':
    main()
