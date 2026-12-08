"""Synthesises a quiet ambient soundtrack for the demo video (original, royalty free).

    python tools/video/make_music.py --seconds 125 --out media/raw/music.wav
"""
import argparse
import wave

import numpy as np

SR = 44100


def note(n):
    return 440.0 * 2 ** ((n - 69) / 12)


def one_pole(x, a):
    y = np.empty_like(x)
    acc = 0.0
    for i, v in enumerate(x):
        acc += a * (v - acc)
        y[i] = acc
    return y


def pad(freqs, dur, rng):
    t = np.arange(int(dur * SR)) / SR
    out = np.zeros_like(t)
    for f in freqs:
        for det in (-0.12, 0.0, 0.13):
            ph = rng.random() * 2 * np.pi
            ff = f * (1 + det / 100)
            out += np.sin(2 * np.pi * ff * t + ph) * 0.6 + np.sin(4 * np.pi * ff * t + ph) * 0.12
    env = np.minimum(1, t / 2.5) * np.minimum(1, (dur - t) / 2.5)
    return out * env / (len(freqs) * 3)


def pluck(f, dur=1.6):
    t = np.arange(int(dur * SR)) / SR
    return np.sin(2 * np.pi * f * t) * np.exp(-t * 3.2) * (1 - np.exp(-t * 400))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=125)
    ap.add_argument("--out", default="media/raw/music.wav")
    a = ap.parse_args()
    rng = np.random.default_rng(3)
    total = int(a.seconds * SR)
    mix = np.zeros((total, 2))
    # A minor - F - C - G, 8 s per chord
    prog = [[57, 60, 64, 69], [53, 57, 60, 65], [48, 55, 60, 64], [55, 59, 62, 67]]
    bar = 8.0
    t0 = 0.0
    k = 0
    while t0 < a.seconds:
        chord = prog[k % 4]
        seg = pad([note(n) for n in chord], bar + 2.5, rng)
        i0 = int(t0 * SR)
        i1 = min(total, i0 + len(seg))
        mix[i0:i1, 0] += seg[: i1 - i0] * 0.9
        mix[i0:i1, 1] += seg[: i1 - i0] * 0.85
        # soft sub bass pulse on the root
        for b in range(8):
            s = pluck(note(chord[0] - 12), 0.9) * 0.55
            j0 = int((t0 + b) * SR)
            j1 = min(total, j0 + len(s))
            if j0 < total:
                mix[j0:j1] += s[: j1 - j0, None]
        # arpeggio after the intro, quarter notes at 120 bpm with ping-pong delay
        if t0 >= 8.0:
            for q in range(16):
                f = note(chord[(q * 3) % 4] + 12)
                s = pluck(f) * 0.16
                j0 = int((t0 + q * 0.5) * SR)
                for d, (gl, gr) in enumerate(((1.0, 0.6), (0.35, 0.55), (0.25, 0.12))):
                    jj = j0 + int(d * 0.375 * SR)
                    if jj >= total:
                        break
                    jl = min(total, jj + len(s))
                    mix[jj:jl, 0] += s[: jl - jj] * gl
                    mix[jj:jl, 1] += s[: jl - jj] * gr
        t0 += bar
        k += 1
    for c in range(2):
        mix[:, c] = one_pole(mix[:, c], 0.25)
    t = np.arange(total) / SR
    fade = np.minimum(1, t / 4.0) * np.minimum(1, (a.seconds - t) / 6.0)
    mix *= fade[:, None]
    mix /= np.max(np.abs(mix)) + 1e-9
    mix *= 0.5
    data = (mix * 32767).astype(np.int16)
    with wave.open(a.out, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())
    print(f"written {a.out} ({a.seconds:.0f} s)")


if __name__ == "__main__":
    main()
