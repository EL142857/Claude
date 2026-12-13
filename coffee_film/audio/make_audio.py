#!/usr/bin/env python3
"""
Procedural soundtrack for FROM BEAN TO CUP: a restrained electronic score + foley
synthesised from each shot's events.json (frame-accurate).

    python3 audio/make_audio.py            -> audio/soundtrack.wav (48 kHz, stereo, 24-bit)
    python3 audio/make_audio.py --stems    -> also audio/stem_music.wav, audio/stem_sfx.wav

Everything is synthesised from maths (no samples), seeded, deterministic.

Score: 120 BPM (one beat = 12 frames, so every cut lands on a beat), D minor
resolving to D major in the final chapter.  Layers: pad, bass pulse, FM bell
arpeggios, soft kick / metallic clap / clock ticks, risers and sub impacts.
"""
import argparse
import json
import os

import numpy as np
from scipy import signal

SR = 48000
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RNG = np.random.default_rng(20261213)


# ----------------------------------------------------------------------------
# timeline
# ----------------------------------------------------------------------------
TL = json.load(open(os.path.join(ROOT, 'post', 'timeline.json')))
FPS = TL['fps']
BEAT = 60.0 / TL['bpm']
starts = {}
f = TL['intro_frames']
for s in TL['shots']:
    starts[s['id']] = f
    f += s['frames']
TOTAL_FRAMES = f + TL['outro_frames']
DUR = TOTAL_FRAMES / FPS
N = int(DUR * SR) + SR  # 1 s tail room, trimmed at the end
SEC = {s['id']: starts[s['id']] / FPS for s in TL['shots']}
SEC['outro'] = (TOTAL_FRAMES - TL['outro_frames']) / FPS
SHOT_END = {s['id']: (starts[s['id']] + s['frames']) / FPS for s in TL['shots']}

DEFAULT_EVENTS = {  # used only if a shot has not written renders/<shot>/events.json yet
    's01_origin': [{'t': 105, 'kind': 'servo', 'end': 125}, {'t': 125, 'kind': 'click'}, {'t': 118, 'kind': 'whoosh'}],
    's02_roast': [{'t': 6, 'kind': 'impact'}, {'t': 1, 'kind': 'rumble', 'end': 216}, {'t': 150, 'kind': 'crackle', 'end': 216}],
    's03_grind': [{'t': 30, 'kind': 'tick'}, {'t': 61, 'kind': 'motor', 'end': 216}, {'t': 80, 'kind': 'grind', 'end': 140},
                  {'t': 141, 'kind': 'pour_dry', 'end': 216}],
    's04_tamp': [{'t': 100, 'kind': 'thud'}, {'t': 122, 'kind': 'click'}, {'t': 130, 'kind': 'whoosh'}],
    's05_extract': [{'t': 55, 'kind': 'clack'}, {'t': 70, 'kind': 'pump', 'end': 264}, {'t': 125, 'kind': 'drip'},
                    {'t': 140, 'kind': 'pour_liquid', 'end': 264}],
    's06_serve': [{'t': 110, 'kind': 'chime'}],
}


# continuous textures whose fade-out should straddle the cut instead of stopping dead on it
TAIL_OVER_CUT = {'grind': 0.5, 'pour_dry': 0.55, 'motor': 0.3}
# per-shot level automation: (shot frame, dB, ramp s, kinds) -- e.g. pull the grinder back once the
# picture leaves the burrs for the chute so the section is not one stationary broadband block
LEVEL_AUTOMATION = {'s03_grind': [(141, -6.0, 0.1, ('grind', 'motor')), (141, -2.0, 0.1, ('pour_dry',))]}


def automation_gain(e, n):
    g = np.ones(n)
    for f, db, ramp, kinds in LEVEL_AUTOMATION.get(e.get('shot'), []):
        if e['kind'] not in kinds:
            continue
        tc = (starts[e['shot']] + f - 1) / FPS - e['t0']  # seconds into the event
        k = np.clip((t_axis(n) - tc) / ramp, 0, 1)
        g *= 1.0 + (10 ** (db / 20) - 1.0) * k
    return g


def load_events():
    out = []
    for s in TL['shots']:
        p = os.path.join(ROOT, 'renders', s['id'], 'events.json')
        evs = DEFAULT_EVENTS.get(s['id'], [])
        if os.path.exists(p):
            try:
                evs = json.load(open(p))['events']
            except Exception:
                pass
        for e in evs:
            t0 = (starts[s['id']] + e['t'] - 1) / FPS
            t1 = (starts[s['id']] + e['end'] - 1) / FPS if e.get('end') else None
            if t1 and e['kind'] in TAIL_OVER_CUT and e['end'] >= s['frames']:
                t1 = SHOT_END[s['id']] + TAIL_OVER_CUT[e['kind']]  # runs to the cut: let the fade straddle it
            t1 = min(t1, SHOT_END[s['id']] + TAIL_OVER_CUT.get(e['kind'], 0.25)) if t1 else None
            out.append(dict(e, shot=s['id'], t0=t0, t1=t1))
    return out


# ----------------------------------------------------------------------------
# DSP helpers
# ----------------------------------------------------------------------------
def mtof(m):
    return 440.0 * 2 ** ((m - 69) / 12.0)


def t_axis(n):
    return np.arange(n) / SR


def env_adsr(n, a, d, s, r, sustain_len=None):
    """Sample-length ADSR. sustain_len in samples (default: fill)."""
    a, d, r = int(a * SR), int(d * SR), int(r * SR)
    a, d = max(a, 1), max(d, 1)
    sl = n - a - d - r if sustain_len is None else sustain_len
    sl = max(sl, 0)
    e = np.concatenate([np.linspace(0, 1, a, endpoint=False), np.linspace(1, s, d, endpoint=False),
                        np.full(sl, s), np.linspace(s, 0, max(r, 1))])
    if len(e) < n:
        e = np.pad(e, (0, n - len(e)))
    return e[:n]


def exp_env(n, tau):
    return np.exp(-t_axis(n) / tau)


def polyblep(t, dt):
    out = np.zeros_like(t)
    m = t < dt
    x = t[m] / dt[m] if np.ndim(dt) else t[m] / dt
    out[m] = x + x - x * x - 1.0
    m2 = t > 1.0 - dt
    x = (t[m2] - 1.0) / (dt[m2] if np.ndim(dt) else dt)
    out[m2] = x * x + x + x + 1.0
    return out


def saw(freq, n, phase0=0.0):
    """Band-limited saw (PolyBLEP). freq scalar or array."""
    f = np.broadcast_to(np.asarray(freq, dtype=float), (n,))
    dt = f / SR
    ph = (phase0 + np.cumsum(dt)) % 1.0
    return 2.0 * ph - 1.0 - polyblep(ph, dt)


def sine(freq, n, phase0=0.0):
    f = np.broadcast_to(np.asarray(freq, dtype=float), (n,))
    return np.sin(2 * np.pi * (phase0 + np.cumsum(f) / SR))


def lp(x, fc, order=2):
    sos = signal.butter(order, min(fc, SR * 0.45), 'low', fs=SR, output='sos')
    return signal.sosfilt(sos, x)


def hp(x, fc, order=2):
    sos = signal.butter(order, fc, 'high', fs=SR, output='sos')
    return signal.sosfilt(sos, x)


def bp(x, lo, hi, order=2):
    sos = signal.butter(order, [lo, min(hi, SR * 0.45)], 'band', fs=SR, output='sos')
    return signal.sosfilt(sos, x)


def lp_sweep(x, fc_curve, block=256, order=2):
    """Time-varying low-pass: fc_curve has one value per sample."""
    y = np.zeros_like(x)
    zi = None
    for i in range(0, len(x), block):
        fc = float(np.clip(fc_curve[min(i, len(fc_curve) - 1)], 30, SR * 0.45))
        sos = signal.butter(order, fc, 'low', fs=SR, output='sos')
        if zi is None:
            zi = np.zeros((sos.shape[0], 2))
        y[i:i + block], zi = signal.sosfilt(sos, x[i:i + block], zi=zi)
    return y


def bp_sweep(x, fc_curve, q=4.0, block=256):
    y = np.zeros_like(x)
    zi = None
    for i in range(0, len(x), block):
        fc = float(np.clip(fc_curve[min(i, len(fc_curve) - 1)], 60, SR * 0.4))
        bw = fc / q
        sos = signal.butter(1, [max(20, fc - bw / 2), fc + bw / 2], 'band', fs=SR, output='sos')
        if zi is None:
            zi = np.zeros((sos.shape[0], 2))
        y[i:i + block], zi = signal.sosfilt(sos, x[i:i + block], zi=zi)
    return y


def noise(n):
    return RNG.standard_normal(n)


def pan_st(x, p):
    """Equal-power pan, p in [-1, 1] -> (2, n)."""
    a = (p + 1) * np.pi / 4
    return np.vstack([x * np.cos(a), x * np.sin(a)])


class Bus:
    def __init__(self, n=N):
        self.buf = np.zeros((2, n))

    def add(self, t0, x, gain=1.0, pan=0.0):
        i0 = int(round(t0 * SR))
        if x.ndim == 1:
            x = pan_st(x, pan)
        if i0 < 0:
            x = x[:, -i0:]
            i0 = 0
        i1 = min(i0 + x.shape[1], self.buf.shape[1])
        if i1 > i0:
            self.buf[:, i0:i1] += gain * x[:, :i1 - i0]


def reverb_ir(rt60=2.4, pre=0.012, lo=180, hi=7000, seed=1):
    rng = np.random.default_rng(seed)
    n = int(rt60 * 1.2 * SR)
    t = t_axis(n)
    decay = np.exp(-6.91 * t / rt60)
    ir = np.zeros((2, n + int(pre * SR)))
    for c in range(2):
        x = rng.standard_normal(n) * decay
        x = bp(x, lo, hi)
        # darker tail: progressively low-passed copy cross-faded in
        dark = lp(x, 2500)
        w = np.clip(t / (rt60 * 0.5), 0, 1)
        x = x * (1 - w) + dark * w
        ir[c, int(pre * SR):] = x
    ir /= np.sqrt((ir ** 2).sum() / 2)
    return ir


def convolve_st(x, ir):
    return np.vstack([signal.fftconvolve(x[c], ir[c])[:x.shape[1]] for c in range(2)])


# ----------------------------------------------------------------------------
# Instruments
# ----------------------------------------------------------------------------
def pad_chord(notes, dur, bright=1800.0, attack=1.2, release=1.8, detune=0.09, voices=3):
    n = int((dur + release) * SR)
    out = np.zeros((2, n))
    for m in notes:
        for v in range(voices):
            for c in range(2):
                dc = (v - (voices - 1) / 2) * detune + (0.03 if c else -0.03)
                f0 = mtof(m + dc * 0.5)
                lfo = 1 + 0.0015 * np.sin(2 * np.pi * (0.13 + 0.05 * v) * t_axis(n) + v + c)
                out[c] += saw(f0 * lfo, n, phase0=RNG.random())
    e = env_adsr(n, attack, 0.5, 0.85, release, sustain_len=int(max(0, dur - attack - 0.5) * SR))
    out = np.vstack([lp(out[c], bright, 2) for c in range(2)]) * e
    return out / (len(notes) * voices) * 0.9


def bell(m, dur=2.5, idx=2.2, ratio=3.5, tau=0.9):
    """FM bell / metallic pluck."""
    n = int(dur * SR)
    t = t_axis(n)
    f = mtof(m)
    ie = idx * np.exp(-t / (tau * 0.35))
    mod = np.sin(2 * np.pi * f * ratio * t) * ie
    x = np.sin(2 * np.pi * f * t + mod) * np.exp(-t / tau)
    x += 0.25 * np.sin(2 * np.pi * f * 2.0 * t) * np.exp(-t / (tau * 0.4))
    att = np.clip(t / 0.003, 0, 1)
    return x * att


def pluck(m, dur=0.6, cutoff=3000.0, tau=0.18):
    n = int(dur * SR)
    t = t_axis(n)
    x = saw(mtof(m), n) * 0.6 + saw(mtof(m) * 1.005, n) * 0.4
    fc = 200 + cutoff * np.exp(-t / (tau * 0.6))
    return lp_sweep(x, fc) * np.exp(-t / tau) * np.clip(t / 0.002, 0, 1)


def kick(dur=0.45, f_hi=140, f_lo=46, click=0.25):
    n = int(dur * SR)
    t = t_axis(n)
    f = f_lo + (f_hi - f_lo) * np.exp(-t / 0.035)
    x = sine(f, n) * np.exp(-t / 0.16)
    x += click * hp(noise(n), 3000) * np.exp(-t / 0.004)
    return np.tanh(x * 1.6)


def sub_boom(dur=3.0, f0=55, f1=32):
    n = int(dur * SR)
    t = t_axis(n)
    f = f1 + (f0 - f1) * np.exp(-t / 0.4)
    x = sine(f, n) * np.exp(-t / 1.1) * np.clip(t / 0.01, 0, 1)
    x += 0.3 * lp(noise(n), 200) * np.exp(-t / 0.25)
    return x


def metal_clap(dur=0.35):
    n = int(dur * SR)
    t = t_axis(n)
    x = bp(noise(n), 900, 5000) * np.exp(-t / 0.05)
    ring = sum(np.sin(2 * np.pi * fr * t) * a for fr, a in ((1730, 0.5), (2611, 0.35), (3870, 0.25), (5130, 0.15)))
    x += 0.35 * ring * np.exp(-t / 0.09)
    return x


def tick_sound(dur=0.05, bright=6000, ring=3900):
    n = int(dur * SR)
    t = t_axis(n)
    x = hp(noise(n), bright) * np.exp(-t / 0.0035)
    x += 0.4 * np.sin(2 * np.pi * ring * t) * np.exp(-t / 0.008)
    return x


def riser(dur, f0=300, f1=6000):
    n = int(dur * SR)
    t = t_axis(n)
    fc = f0 * (f1 / f0) ** (t / dur)
    x = bp_sweep(noise(n), fc, q=3.0)
    x *= (t / dur) ** 2.2
    return x / (np.abs(x).max() + 1e-9)


# ----------------------------------------------------------------------------
# Score
# ----------------------------------------------------------------------------
D2, F2, G2, A2, Bb1, C2 = 38, 41, 43, 45, 34, 36

# chord plan: (start_s, end_s, bass_midi, pad_notes)
def chord_plan():
    s = SEC
    p = []
    p.append((0.0, s['s02_roast'], D2, [50, 53, 57, 64]))                 # Dm9 drone (intro + origin)
    a, b = s['s02_roast'], s['s03_grind']
    m = a + (b - a) / 2
    p.append((a, m, D2, [50, 53, 57, 64]))                               # Dm9
    p.append((m, b, Bb1, [46, 50, 53, 57]))                              # Bbmaj7
    a, b = s['s03_grind'], s['s04_tamp']
    m = a + (b - a) / 2
    p.append((a, m, D2, [50, 53, 57, 62]))                               # Dm
    p.append((m, b, F2, [48, 53, 57, 60, 67]))                           # F(add9)
    a, b = s['s04_tamp'], s['s05_extract']
    m = a + (b - a) / 2
    p.append((a, m, Bb1, [46, 50, 53, 57]))                              # Bbmaj7 (tension)
    p.append((m, b, A2 - 12, [45, 50, 52, 57]))                          # Asus4 (dominant pull)
    a, b = s['s05_extract'], s['s06_serve']
    q = (b - a) / 4
    p.append((a, a + q, D2, [50, 53, 57, 62]))                           # Dm
    p.append((a + q, a + 2 * q, Bb1, [46, 50, 53, 58]))                  # Bb
    p.append((a + 2 * q, a + 3 * q, F2, [48, 53, 57, 60]))               # F
    p.append((a + 3 * q, b, C2, [48, 52, 55, 60]))                       # C
    p.append((s['s06_serve'], DUR + 0.5, D2, [50, 54, 57, 64, 69]))      # D(add9)  -- resolution
    return p


def build_score():
    mus = Bus()
    s = SEC
    plan = chord_plan()

    # --- pads -------------------------------------------------------------
    for (a, b, bass, notes) in plan:
        bright = 900
        if a >= s['s02_roast']:
            bright = 1300
        if a >= s['s03_grind']:
            bright = 1700
        if a >= s['s05_extract']:
            bright = 2200
        if a >= s['s06_serve']:
            bright = 1500
        rel = 2.5 if a >= s['s06_serve'] else 0.9
        att = 1.5 if a < s['s02_roast'] or a >= s['s06_serve'] else 0.35
        x = pad_chord(notes, b - a + 0.15, bright=bright, attack=att, release=rel)
        g = 0.20 if a < s['s02_roast'] else 0.17
        if a >= s['s06_serve']:
            g = 0.24
        mus.add(a, x, g)

    # --- sub drone under intro/origin ---------------------------------------
    n = int(s['s02_roast'] * SR + SR)
    tt = t_axis(n)
    drone = sine(mtof(D2 - 12), n) * 0.5 + 0.2 * sine(mtof(D2), n)
    drone *= np.clip(tt / 2.0, 0, 1) * np.clip((s['s02_roast'] + 0.6 - tt) / 1.2, 0, 1)
    mus.add(0.0, drone, 0.22)

    # --- bass pulse (from roast) -------------------------------------------
    for (a, b, bass, _) in plan:
        if a < s['s02_roast'] or a >= s['s06_serve']:
            continue
        sixteenth = a >= s['s05_extract']
        step = BEAT / 2
        k = 0
        tt0 = a
        while tt0 < b - 0.01:
            if a >= s['s04_tamp'] and a < s['s05_extract']:
                # breakdown: long held notes
                nd = min(b - tt0, BEAT * 4)
                x = lp(saw(mtof(bass), int(nd * SR)), 260) * env_adsr(int(nd * SR), 0.05, 0.3, 0.7, 0.3)
                mus.add(tt0, x, 0.20)
                tt0 += nd
                continue
            nd = step * 0.9
            m = bass + (12 if (sixteenth and k % 4 == 2) else 0)
            nn = int(nd * SR)
            xb = saw(mtof(m), nn) * 0.7 + sine(mtof(m - 12), nn) * 0.6
            prog = (tt0 - s['s02_roast']) / (s['s05_extract'] - s['s02_roast'])
            cut = 220 + 900 * np.clip(prog, 0, 1) + (500 if sixteenth else 0)
            fc = cut * (0.6 + 1.6 * np.exp(-t_axis(nn) / 0.06))
            xb = lp_sweep(xb, fc) * env_adsr(nn, 0.004, 0.12, 0.55, 0.05)
            acc = 1.0 if k % 2 == 0 else 0.75
            mus.add(tt0, xb, 0.24 * acc)
            tt0 += step
            k += 1

    # --- FM bell motif ------------------------------------------------------
    motif = [74, 69, 77, 76]  # D5 A4 F5 E5
    t = s['s01_origin']
    i = 0
    while t < s['s02_roast'] - 0.2:
        mus.add(t, bell(motif[i % 4], 3.0, idx=1.6, tau=1.1), 0.10, pan=-0.35 + 0.7 * (i % 2))
        t += BEAT * 2
        i += 1
    # roast: sparse bell every bar
    t = s['s02_roast']
    while t < s['s03_grind'] - 0.2:
        mus.add(t, bell(motif[i % 4] - 12, 2.5, idx=2.0, tau=0.8), 0.08, pan=0.3)
        t += BEAT * 4
        i += 1
    # grind + extract: arpeggios over chord tones
    for (a, b, bass, notes) in plan:
        if not (s['s03_grind'] <= a < s['s04_tamp'] or s['s05_extract'] <= a < s['s06_serve']):
            continue
        tones = sorted(set([nn + 12 for nn in notes] + [notes[0] + 24]))
        step = BEAT / 4 if a < s['s04_tamp'] else BEAT / 2
        t = a
        k = 0
        while t < b - 0.01:
            m = tones[(k * 3 + (k // 4)) % len(tones)]
            mus.add(t, pluck(m, 0.5, cutoff=2600 if step < 0.2 else 3400, tau=0.13), 0.075 * (1.0 if k % 4 == 0 else 0.7),
                    pan=0.45 * np.sin(k * 0.9))
            t += step
            k += 1
    # serve: slow motif return
    t = s['s06_serve'] + BEAT * 2
    for j, m in enumerate([74, 69, 78, 76, 74]):
        mus.add(t, bell(m, 4.0, idx=1.3, tau=1.6), 0.10, pan=-0.3 + 0.15 * j)
        t += BEAT * 3

    # --- rhythm ---------------------------------------------------------------
    def beats(a, b, every=1.0, offset=0.0):
        out = []
        t = a + offset * BEAT
        while t < b - 1e-3:
            out.append(t)
            t += every * BEAT
        return out

    # clock ticks: the mechanical heartbeat
    for t in beats(0.5, s['s06_serve']):
        mus.add(t, tick_sound(), 0.10, pan=0.25)
    for t in beats(s['s03_grind'], s['s04_tamp'], 0.5, 0.5) + beats(s['s05_extract'], s['s06_serve'], 0.5, 0.5):
        mus.add(t, tick_sound(0.04, 8000, 5200), 0.06, pan=-0.3)
    for t in beats(s['s05_extract'], s['s06_serve'], 0.25, 0.25):
        mus.add(t, tick_sound(0.03, 9000, 6100), 0.025, pan=0.4)
    # kick
    for t in beats(s['s02_roast'], s['s03_grind'], 2.0):
        mus.add(t, kick(), 0.34)
    for t in beats(s['s03_grind'], s['s04_tamp'], 1.0):
        mus.add(t, kick(), 0.36)
    for t in beats(s['s05_extract'], s['s06_serve'], 1.0):
        mus.add(t, kick(), 0.40)
    # metallic clap on 2 & 4
    for t in beats(s['s03_grind'], s['s04_tamp'], 2.0, 1.0) + beats(s['s05_extract'], s['s06_serve'], 2.0, 1.0):
        mus.add(t, metal_clap(), 0.14, pan=0.1)

    # --- transitions ----------------------------------------------------------
    mus.add(0.0, sub_boom(4.0), 0.55)
    mus.add(s['s05_extract'] - 3.5, riser(3.5), 0.12)
    mus.add(s['s05_extract'], sub_boom(3.0, 60, 34), 0.45)
    mus.add(s['s06_serve'], sub_boom(5.0, 50, 30), 0.35)
    mus.add(s['s03_grind'] - 1.5, riser(1.5, 600, 5000), 0.06)
    return mus


# ----------------------------------------------------------------------------
# Foley (event-driven)
# ----------------------------------------------------------------------------
def sfx_click(intensity=1.0):
    n = int(0.12 * SR)
    t = t_axis(n)
    x = hp(noise(n), 2500) * np.exp(-t / 0.004)
    ring = sum(np.sin(2 * np.pi * fr * t + RNG.random()) * a for fr, a in ((3150, 0.6), (4720, 0.4), (6900, 0.3)))
    x += 0.5 * ring * np.exp(-t / 0.02)
    x += 0.4 * np.sin(2 * np.pi * 1100 * t) * np.exp(-t / 0.012)
    return x * intensity


def sfx_clack(intensity=1.0):
    n = int(0.9 * SR)
    t = t_axis(n)
    x = lp(noise(n), 1800) * np.exp(-t / 0.02)
    ring = sum(np.sin(2 * np.pi * fr * t + RNG.random()) * a for fr, a in
               ((412, 0.6), (987, 0.5), (1544, 0.4), (2310, 0.3), (3260, 0.2)))
    x += 0.6 * ring * np.exp(-t / 0.18)
    f = 45 + 80 * np.exp(-t / 0.03)
    x += 0.9 * sine(f, n) * np.exp(-t / 0.12)
    # micro-bounce (second smaller hit)
    j = int(0.07 * SR)
    x[j:] += 0.3 * x[:n - j] * np.exp(-t[:n - j] / 0.05)
    return x * intensity


def sfx_thud(intensity=1.0):
    n = int(0.6 * SR)
    t = t_axis(n)
    f = 40 + 70 * np.exp(-t / 0.04)
    x = sine(f, n) * np.exp(-t / 0.12)
    x += 0.35 * bp(noise(n), 200, 2200) * np.exp(-t / 0.03)  # crunch of grounds
    return x * intensity


def sfx_tick(intensity=1.0):
    return tick_sound(0.06, 5000, 3300) * intensity


def sfx_whoosh(dur=0.7, intensity=1.0):
    n = int(dur * SR)
    t = t_axis(n)
    fc = 400 + 3000 * np.sin(np.pi * t / dur) ** 2
    x = bp_sweep(noise(n), fc, q=2.0)
    x *= np.sin(np.pi * t / dur) ** 2
    return x / (np.abs(x).max() + 1e-9) * intensity


def sfx_motor(dur, intensity=1.0, f_run=220.0, spin=0.6, gear=True):
    n = int(dur * SR)
    t = t_axis(n)
    ramp = np.clip(t / spin, 0, 1) ** 0.7 * np.clip((dur - t) / 0.35, 0, 1) ** 0.5
    f = 40 + (f_run - 40) * ramp
    x = sum(sine(f * h, n) / h for h in (1, 2, 3, 4, 6))
    if gear:
        teeth = sine(f * 9.0, n)
        x += 0.25 * np.sign(teeth) * np.abs(teeth) ** 4
    x = lp(x, 2500) * (0.2 + 0.8 * ramp)
    x += 0.15 * bp(noise(n), 800, 4000) * ramp
    return x * intensity


def sfx_servo(dur, intensity=1.0):
    n = int(dur * SR)
    t = t_axis(n)
    prof = np.sin(np.pi * np.clip(t / dur, 0, 1))
    f = 300 + 520 * prof
    x = sum(sine(f * h, n) / h ** 1.3 for h in (1, 2, 3, 5))
    x = bp(x, 150, 5000) * prof ** 0.6
    x += 0.15 * hp(noise(n), 4000) * prof
    return x * intensity * 0.6


def sfx_rumble(dur, intensity=1.0, rev_hz=0.5):
    n = int(dur * SR)
    t = t_axis(n)
    fade = np.clip(t / 0.8, 0, 1) * np.clip((dur - t) / 0.4, 0, 1)
    low = lp(noise(n), 140, 4) * 1.5
    rot = 0.7 + 0.3 * np.sin(2 * np.pi * rev_hz * t)
    x = low * rot
    # beans rattling: random small clicks, density modulated by drum rotation (cascade)
    dens = 0.006 + 0.012 * (0.5 + 0.5 * np.sin(2 * np.pi * rev_hz * 2 * t))
    clicks = (RNG.random(n) < dens / 4).astype(float) * RNG.uniform(0.2, 1.0, n)
    rattle = signal.lfilter([1], [1, -0.6], clicks)
    rattle = bp(rattle, 1500, 9000)
    x += 0.9 * rattle
    x += 0.25 * lp(noise(n), 900) * (0.5 + 0.5 * rot)  # burner roar
    return x * fade * intensity


def sfx_crackle(dur, intensity=1.0):
    n = int(dur * SR)
    t = t_axis(n)
    x = np.zeros(n)
    rate = 6 + 20 * np.clip(t / dur, 0, 1)  # pops per second, accelerating
    tt = 0.0
    while True:
        tt += RNG.exponential(1.0 / (6 + 20 * min(tt / dur, 1)))
        if tt >= dur - 0.05:
            break
        i = int(tt * SR)
        m = int(0.03 * SR)
        pop = hp(noise(m), 1200) * np.exp(-t_axis(m) / RNG.uniform(0.002, 0.006))
        pop += 0.5 * np.sin(2 * np.pi * RNG.uniform(900, 2400) * t_axis(m)) * np.exp(-t_axis(m) / 0.004)
        x[i:i + m] += pop[:len(x[i:i + m])] * RNG.uniform(0.3, 1.0)
    fade = np.clip(t / 0.3, 0, 1)
    del rate
    return x * fade * intensity


def sfx_grind(dur, intensity=1.0):
    n = int(dur * SR)
    t = t_axis(n)
    fade = np.clip(t / 0.15, 0, 1) * np.clip((dur - t) / 0.7, 0, 1) ** 1.5
    env = lp(np.abs(noise(n)), 30)  # crunch bursts
    env = env / (env.max() + 1e-9)
    # fracture crackle: a dense stream of short, randomly weighted impulses through two resonant bands
    # (reads as beans cracking between steel rather than a stationary hiss wall)
    imp = (RNG.random(n) < 900 / SR).astype(float) * RNG.uniform(0.2, 1.0, n) ** 2
    crack = bp(signal.lfilter([1], [1, -0.55], imp), 1200, 3800) * 3.2 + bp(imp, 3800, 6500) * 0.6
    bed = lp(bp(noise(n), 350, 2600), 1800) * 0.22  # soft continuous body, no presence-band hiss
    x = (crack + bed) * (0.45 + 1.1 * env)
    x += 0.45 * lp(noise(n), 260) * env  # low burr rumble
    x = lp(x, 4500)
    return x * fade * intensity


def sfx_pour_dry(dur, intensity=1.0):
    n = int(dur * SR)
    t = t_axis(n)
    fade = np.clip(t / 0.25, 0, 1) * np.clip((dur - t) / 0.8, 0, 1) ** 1.5
    x = bp(noise(n), 2500, 6000) * 0.32  # sandy stream, top octave rolled off
    sparse = (RNG.random(n) < 0.02).astype(float) * RNG.uniform(0, 1, n)
    x += bp(signal.lfilter([1], [1, -0.4], sparse), 2500, 9000) * 1.5
    x *= 0.8 + 0.2 * lp(noise(n), 6) * 10
    return x * fade * intensity


def sfx_pour_liquid(dur, intensity=1.0):
    n = int(dur * SR)
    t = t_axis(n)
    fade = np.clip(t / 0.4, 0, 1) * np.clip((dur - t) / 0.5, 0, 1)
    fc = 900 + 500 * lp(noise(n), 4) * 8 + 200 * np.sin(2 * np.pi * 3.1 * t)
    x = bp_sweep(noise(n), fc, q=5.0)
    # tiny bubble plinks
    for k in range(int(dur * 7)):
        tt = RNG.uniform(0, dur - 0.1)
        m = int(0.05 * SR)
        f0 = RNG.uniform(700, 1600)
        b = np.sin(2 * np.pi * f0 * (1 + 2.5 * t_axis(m)) * t_axis(m)) * np.exp(-t_axis(m) / 0.012)
        i = int(tt * SR)
        x[i:i + m] += 0.25 * b[:len(x[i:i + m])]
    return x * fade * intensity


def sfx_drip(intensity=1.0):
    m = int(0.12 * SR)
    t = t_axis(m)
    f0 = RNG.uniform(900, 1300)
    x = np.sin(2 * np.pi * f0 * (1 + 3.0 * t) * t) * np.exp(-t / 0.02)
    return x * intensity


def sfx_pump(dur, intensity=1.0):
    n = int(dur * SR)
    t = t_axis(n)
    fade = np.clip(t / 0.25, 0, 1) * np.clip((dur - t) / 0.3, 0, 1)
    base = signal.square(2 * np.pi * 50 * t, duty=0.35)
    x = lp(base, 900, 4) * 0.6
    x += 0.25 * lp(sine(100, n) * (1 + 0.3 * sine(7, n)), 400)
    x += 0.08 * bp(noise(n), 1500, 6000) * (0.6 + 0.4 * np.abs(sine(50, n)))
    return x * fade * intensity


def sfx_hiss(dur, intensity=1.0):
    n = int(dur * SR)
    t = t_axis(n)
    fade = np.clip(t / 0.3, 0, 1) * np.clip((dur - t) / 0.5, 0, 1)
    return hp(noise(n), 4500) * fade * intensity * 0.5


def sfx_impact(intensity=1.0):
    x = sub_boom(2.0, 70, 35)
    n = len(x)
    x[:int(0.4 * SR)] += 0.4 * lp(noise(int(0.4 * SR)), 1200) * exp_env(int(0.4 * SR), 0.08)
    return x * intensity


def sfx_chime(intensity=1.0):
    x = bell(86, 4.0, idx=1.2, ratio=2.76, tau=1.4) + 0.6 * bell(81, 4.0, idx=1.0, ratio=2.76, tau=1.2)
    return x * intensity


def build_sfx(events):
    fx = Bus()
    gains = dict(click=0.55, clack=0.5, thud=0.8, tick=0.45, whoosh=0.35, servo=0.4, motor=0.145, rumble=0.42,
                 crackle=0.45, grind=0.28, pour_dry=0.32, pour_liquid=0.35, drip=0.35, pump=0.30, hiss=0.12,
                 impact=0.55, chime=0.16, slide=0.2)
    for e in events:
        k = e['kind']
        it = float(e.get('intensity', 1.0))
        dur = (e['t1'] - e['t0']) if e.get('t1') else None
        pan = float(np.clip(RNG.normal(0, 0.2), -0.5, 0.5))
        if k == 'click':
            x = sfx_click(it)
        elif k == 'clack':
            x = sfx_clack(it)
        elif k == 'thud':
            x = sfx_thud(it)
        elif k == 'tick':
            x = sfx_tick(it)
        elif k in ('whoosh', 'slide'):
            x = sfx_whoosh(dur or 0.7, it)
        elif k == 'servo':
            x = sfx_servo(dur or 0.6, it)
        elif k == 'motor':
            x = sfx_motor(dur or 2.0, it)
        elif k == 'rumble':
            x = sfx_rumble(dur or 3.0, it)
        elif k == 'crackle':
            x = sfx_crackle(dur or 2.0, it)
        elif k == 'grind':
            x = sfx_grind(dur or 2.0, it)
        elif k == 'pour_dry':
            x = sfx_pour_dry(dur or 2.0, it)
        elif k == 'pour_liquid':
            x = sfx_pour_liquid(dur or 3.0, it)
        elif k == 'drip':
            x = sfx_drip(it)
        elif k == 'pump':
            x = sfx_pump(dur or 3.0, it)
        elif k == 'hiss':
            x = sfx_hiss(dur or 1.5, it)
        elif k == 'impact':
            x = sfx_impact(it)
        elif k == 'chime':
            x = sfx_chime(it)
        else:
            continue
        x = x * automation_gain(e, x.shape[-1])
        fx.add(e['t0'], x, gains.get(k, 0.3), pan)
    return fx


# ----------------------------------------------------------------------------
def master(music, sfx):
    ir_m = reverb_ir(2.8, seed=3)
    ir_s = reverb_ir(1.2, pre=0.008, seed=5)
    mus = music.buf + 0.32 * convolve_st(music.buf, ir_m)
    fx = sfx.buf + 0.18 * convolve_st(sfx.buf, ir_s)
    # duck music slightly under heavy foley (sidechain-ish)
    env = lp(np.abs(fx).max(axis=0), 8)
    duck = 1.0 - 0.35 * np.clip(env / (env.max() + 1e-9) * 2.0, 0, 1)
    mix = mus * duck + fx
    mix = hp(mix, 22)
    n = int(DUR * SR)
    mix = mix[:, :n]
    # fades
    t = t_axis(n)
    mix *= np.clip(t / 0.05, 0, 1) * np.clip((DUR - t) / 2.5, 0, 1)
    # gentle master glue: normalise to -14 LUFS-ish RMS then soft-limit to -1 dBFS
    rms = np.sqrt((mix ** 2).mean())
    mix *= 0.12 / (rms + 1e-9)
    ceiling = 10 ** (-1.0 / 20)
    mix = ceiling * np.tanh(mix / ceiling)
    return mix, mus[:, :n], fx[:, :n]


def write_wav(path, x):
    from scipy.io import wavfile
    y = np.clip(x.T, -1, 1)
    wavfile.write(path, SR, (y * (2 ** 31 - 1)).astype(np.int32))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=os.path.join(ROOT, 'audio', 'soundtrack.wav'))
    ap.add_argument('--stems', action='store_true')
    a = ap.parse_args()
    ev = load_events()
    print(f'{len(ev)} events, duration {DUR:.2f} s')
    mus = build_score()
    fx = build_sfx(ev)
    mix, m, f = master(mus, fx)
    write_wav(a.out, mix)
    if a.stems:
        write_wav(os.path.join(ROOT, 'audio', 'stem_music.wav'), m / (np.abs(m).max() + 1e-9) * 0.9)
        write_wav(os.path.join(ROOT, 'audio', 'stem_sfx.wav'), f / (np.abs(f).max() + 1e-9) * 0.9)
    pk = np.abs(mix).max()
    print(f'wrote {a.out}  peak {20 * np.log10(pk):.1f} dBFS  rms {20 * np.log10(np.sqrt((mix ** 2).mean())):.1f} dBFS')
    # per-section loudness report
    for sid in [s['id'] for s in TL['shots']]:
        i0, i1 = int(SEC[sid] * SR), int(SHOT_END[sid] * SR)
        r = np.sqrt((mix[:, i0:i1] ** 2).mean())
        print(f'  {sid:12s} {SEC[sid]:6.2f}-{SHOT_END[sid]:6.2f}s  rms {20 * np.log10(r + 1e-12):6.1f} dBFS')


if __name__ == '__main__':
    main()
