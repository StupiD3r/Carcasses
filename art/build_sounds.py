"""Synthesises Island Rogue's gun sounds from noise and tones (no samples used).

Run:  python build_sounds.py <output folder>
"""
import os, sys, wave
import numpy as np

SR = 44100
OUT = sys.argv[1]
rng = np.random.default_rng(7)


def t(sec): return np.arange(int(sec * SR)) / SR
def noise(sec): return rng.uniform(-1, 1, int(sec * SR))
def env(sec, decay, attack=.0005):
    x = t(sec)
    return np.minimum(x / attack, 1) * np.exp(-x / decay)


def band(x, lo, hi):
    """Smooth-edged band filter in the frequency domain."""
    f = np.fft.rfftfreq(len(x), 1 / SR)
    g = 1 / (1 + (lo / np.maximum(f, 1)) ** 4) / (1 + (f / hi) ** 4)
    return np.fft.irfft(np.fft.rfft(x) * g, len(x))


def sweep(sec, f0, f1, decay):
    x = t(sec)
    f = f1 + (f0 - f1) * np.exp(-x / .03)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * env(sec, decay)


def place(total, *parts):
    out = np.zeros(int(total * SR))
    for at, x in parts:
        i = int(at * SR)
        x = x[:len(out) - i]
        out[i:i + len(x)] += x
    return out


def save(name, x, peak=.9, drive=1.0):
    x = np.tanh(x / np.abs(x).max() * drive)
    x = x / np.abs(x).max() * peak
    fade = int(.01 * SR)
    x[-fade:] *= np.linspace(1, 0, fade)
    with wave.open(os.path.join(OUT, name + ".wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((x * 32767).astype("<i2").tobytes())
    print("%-12s %.2fs rms=%.3f" % (name, len(x) / SR, np.sqrt((x ** 2).mean())))


def shot(sec, thump, body, crack, tail):
    """thump (Hz, level), body (cutoff, decay), crack level, tail (decay, level)."""
    return (sweep(sec, thump[0] * 3, thump[0], .06) * thump[1]
            + band(noise(sec), 120, body[0]) * env(sec, body[1]) * 1.6
            + band(noise(sec), 2500, 14000) * env(sec, .010) * crack
            + band(noise(sec), 150, 1400) * env(sec, tail[0], .012) * tail[1])


def click(f, decay, level=1.0):
    n = .09
    ring = sum(np.sin(2 * np.pi * f * k * t(n) + k) * a for k, a in ((1, 1), (2.76, .6), (5.4, .35)))
    return (ring * env(n, decay) * .5 + band(noise(n), f, 9000) * env(n, decay * .6)) * level


os.makedirs(OUT, exist_ok=True)
save("shot_ak", shot(.55, (62, 1.3), (3200, .045), .9, (.13, .55)), .9, 2.4)
save("shot_carbine", shot(.45, (85, .9), (4800, .032), 1.3, (.10, .45)), .85, 2.2)
save("shot_pistol", shot(.38, (110, .9), (4200, .024), 1.1, (.075, .35)), .8, 2.0)
save("dry", click(2100, .008), .35)
save("mag_out", place(.3, (0, click(900, .014)), (.03, band(noise(.14), 700, 3500) * env(.14, .05, .03) * .35)), .5)
save("mag_in", place(.3, (0, band(noise(.1), 600, 3000) * env(.1, .04, .03) * .3), (.09, click(620, .020, 1.3)), (.105, click(1500, .01, .6))), .6)
save("bolt", place(.34, (0, click(1300, .014)), (.02, band(noise(.09), 900, 5000) * env(.09, .04, .02) * .4), (.13, click(780, .018, 1.4))), .6)
save("hit", click(1900, .012), .4)
save("headshot", place(.25, (0, click(2600, .02)), (.02, click(3500, .03, .7))), .5)
save("pin", place(.3, (0, click(3100, .02)), (.09, click(2300, .012, .6))), .45)
save("explosion", sweep(1.5, 130, 34, .28) * 1.8 + band(noise(1.5), 40, 900) * env(1.5, .28) * 1.6
     + band(noise(1.5), 800, 7000) * env(1.5, .05) * .9 + band(noise(1.5), 60, 400) * env(1.5, .5, .05) * .8, .95, 2.6)
