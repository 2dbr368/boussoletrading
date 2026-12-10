"""Synthesize a royalty-free background bed and SFX (numpy only).

Usage: python3 scripts/make_music.py <seconds>
Writes public/audio/music.wav (encode to music.mp3 with ffmpeg), whoosh.wav, pop.wav.
"""
import os, sys, wave
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'public', 'audio')
SR = 44100
rng = np.random.default_rng(7)


def save(name, x):
    x = np.clip(x, -1, 1)
    if x.ndim == 1:
        x = np.stack([x, x], 1)
    with wave.open(os.path.join(OUT, name), 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((x * 32767).astype('<i2').tobytes())


def lowpass(x, cutoff):
    """One-pole low-pass; cutoff may be an array (Hz)."""
    a = np.exp(-2 * np.pi * np.broadcast_to(cutoff, x.shape) / SR)
    y = np.empty_like(x); s = 0.0
    for i in range(len(x)):
        s = (1 - a[i]) * x[i] + a[i] * s
        y[i] = s
    return y


def hz(m):
    return 440 * 2 ** ((m - 69) / 12)


def saw(f, t):
    return 2 * ((f * t) % 1) - 1


dur = float(sys.argv[1])
BPM = 96
beat = 60 / BPM
bar = beat * 4
n = int(dur * SR)
t = np.arange(n) / SR
L = np.zeros(n); R = np.zeros(n)

# Am - F - C - G, two bars each
prog = [(57, 60, 64, 69), (53, 57, 60, 65), (48, 55, 60, 64), (55, 59, 62, 67)]
bass = [45, 41, 48, 43]
nbars = int(np.ceil(dur / bar)) + 1
for b in range(nbars):
    chord = prog[(b // 2) % 4]; root = bass[(b // 2) % 4]
    s0 = int(b * bar * SR); s1 = min(n, int((b + 1) * bar * SR))
    if s0 >= n:
        break
    tt = t[s0:s1] - t[s0]
    env = np.minimum(1, tt / 0.4) * np.minimum(1, (bar - tt) / 0.3)
    pad = sum(saw(hz(m) * 1.003, tt) + saw(hz(m) * 0.997, tt) for m in chord) / 8
    L[s0:s1] += 0.10 * pad * env; R[s0:s1] += 0.10 * pad * env
    sub = np.sin(2 * np.pi * hz(root - 12) * tt) * env
    L[s0:s1] += 0.22 * sub; R[s0:s1] += 0.22 * sub
    # plucked arpeggio, eighth notes
    for k in range(8):
        m = chord[[0, 1, 2, 3, 2, 1, 2, 3][k]] + 12
        a0 = s0 + int(k * beat / 2 * SR)
        if a0 >= n:
            break
        tl = np.arange(min(int(0.5 * SR), n - a0)) / SR
        note = (np.sin(2 * np.pi * hz(m) * tl) + 0.3 * np.sin(4 * np.pi * hz(m) * tl)) * np.exp(-tl * 7)
        pan = 0.5 + 0.3 * np.sin(k)
        L[a0:a0 + len(tl)] += 0.07 * note * (1 - pan)
        R[a0:a0 + len(tl)] += 0.07 * note * pan

# soft kick on 1 and 3, hats on off-beats (enter after the first 2 bars)
for k in range(int(dur / beat)):
    s0 = int(k * beat * SR)
    if k >= 8 and k % 2 == 0:
        tl = np.arange(min(int(0.3 * SR), n - s0)) / SR
        kick = np.sin(2 * np.pi * (45 + 90 * np.exp(-tl * 30)) * tl) * np.exp(-tl * 12)
        L[s0:s0 + len(tl)] += 0.35 * kick; R[s0:s0 + len(tl)] += 0.35 * kick
    h0 = s0 + int(beat / 2 * SR)
    if k >= 8 and h0 < n:
        tl = np.arange(min(int(0.05 * SR), n - h0)) / SR
        hat = rng.standard_normal(len(tl)) * np.exp(-tl * 90)
        hat = hat - lowpass(hat, 6000)
        L[h0:h0 + len(tl)] += 0.05 * hat; R[h0:h0 + len(tl)] += 0.05 * hat

mix = np.stack([L, R], 1)
mix[:, 0] = lowpass(mix[:, 0], 5000); mix[:, 1] = lowpass(mix[:, 1], 5000)
fade = np.minimum(1, np.minimum(t / 1.5, (dur - t) / 3))[:, None]
mix *= fade
mix /= np.abs(mix).max() / 0.8
save('music.wav', mix)

# whoosh: noise through a sweeping low-pass
d = 0.7; tw = np.arange(int(d * SR)) / SR
cut = 300 + 6000 * np.sin(np.pi * tw / d) ** 2
w = lowpass(rng.standard_normal(len(tw)), cut) * np.sin(np.pi * tw / d) ** 1.5
save('whoosh.wav', 0.8 * w / np.abs(w).max())

# pop: short pitched blip
tp = np.arange(int(0.18 * SR)) / SR
p = np.sin(2 * np.pi * (900 - 500 * tp / 0.18) * tp) * np.exp(-tp * 28)
save('pop.wav', 0.7 * p)
print('ok')
