"""Synthesises Carcasses' sounds from noise and tones (no samples used).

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


# --- Survival: voices, steps, blows and the island itself ---------------------
# Each has a few takes, name_1, name_2..., so the same one isn't heard over and over.

def curve(points, n):
    """Straight lines through evenly spaced points."""
    return np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(points)), points)


def wobble(n, rate):
    """Smooth random wandering, about -1..1."""
    return np.interp(np.arange(n) / SR * rate, np.arange(int(n / SR * rate) + 3), rng.uniform(-1, 1, int(n / SR * rate) + 3))


def throat(x, formants):
    """What a mouth of this shape does to a sound: [(Hz, width, level)]."""
    edge = 4096  # room for it to ring, or the start would be heard at the end
    x = np.pad(x, edge)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    g = sum(a / np.sqrt(1 + ((f - c) / w) ** 2) ** 1.6 for c, w, a in formants) + .015
    return np.fft.irfft(np.fft.rfft(x) * g / (1 + (f / 5200) ** 4), len(x))[edge:-edge]


MOUTH = {  # a slack jaw and a long throat
    "uh": [(480, 75, 1), (900, 100, .55), (2150, 180, .16), (3100, 250, .07)],
    "ah": [(640, 90, 1), (1020, 110, .7), (2250, 190, .22), (3200, 260, .1)],
    "oo": [(320, 60, 1), (680, 90, .4), (2050, 180, .07), (3000, 250, .03)],
    "eh": [(450, 75, 1), (1480, 130, .5), (2300, 190, .25), (3300, 260, .12)],
    "kh": [(700, 160, .8), (1350, 200, .8), (2600, 320, .5), (3700, 500, .3)],
}


def voice(sec, pitch, shapes, loud, rough=.5, breath=.3, drive=2.0):
    n = int(sec * SR)
    f = curve(pitch, n) * (1 + .035 * wobble(n, 5) + .02 * rough * wobble(n, 45))
    phase = np.cumsum(f) / SR
    beat, p = np.floor(phase).astype(int), phase % 1
    each = np.clip(rng.normal(1, .38 * rough, beat[-1] + 2), .1, 2) * np.where(np.arange(beat[-1] + 2) % 2, 1, 1 - .45 * rough)
    cords = ((1 - p) ** 3 - .25) * each[beat]
    air = band(rng.uniform(-1, 1, n), 300, 6000) * (.35 + .65 * (1 - p)) * breath * 2.2
    raw = (cords + air) * (1 + rough * .55 * wobble(n, 38))
    out = np.zeros(n)
    along = np.linspace(0, len(shapes) - 1, n)
    for i, s in enumerate(shapes):   # the mouth moves from one shape to the next
        out += throat(raw, MOUTH[s]) * np.clip(1 - np.abs(along - i), 0, 1)
    out = np.tanh(out / np.abs(out).max() * drive) * curve([0] + list(loud) + [0], n)
    return out


def outdoors(x, sec=.35, level=.16):
    """A faint smear of echo off the trees."""
    n = len(x) + int(sec * SR)
    e = band(rng.uniform(-1, 1, int(sec * SR)), 200, 2600) * np.exp(-t(sec) / (sec * .3))
    wet = np.fft.irfft(np.fft.rfft(x, n * 2) * np.fft.rfft(e, n * 2), n * 2)[:n]
    return np.pad(x, (0, n - len(x))) + wet / np.abs(wet).max() * np.abs(x).max() * level


def hiss(sec, lo, hi, decay, attack=.004): return band(noise(sec), lo, hi) * env(sec, decay, attack)


def takes(name, makers, peak, drive=1.0):
    for i, make in enumerate(makers):
        save("%s_%d" % (name, i + 1), make(), peak, drive)


# The infected.
takes("groan", [
    lambda: outdoors(voice(1.9, [74, 82, 78, 66], ["uh", "ah", "uh"], [.5, 1, .9, .5], .6, .30)),
    lambda: outdoors(voice(2.3, [66, 70, 88, 80, 62], ["oo", "uh", "ah", "oo"], [.3, .6, 1, .7, .3], .5, .35)),
    lambda: outdoors(voice(1.4, [92, 84, 70], ["ah", "uh"], [.9, 1, .4], .8, .30)),
    lambda: outdoors(voice(2.6, [58, 62, 60, 55], ["uh", "uh", "oo"], [.6, .8, 1, .8, .3], 1.0, .45)),
    lambda: outdoors(voice(1.7, [70, 96, 84, 72], ["oo", "eh", "uh"], [.4, 1, .8, .4], .7, .40)),
], .75)
takes("alert", [
    lambda: outdoors(voice(1.5, [120, 215, 235, 180, 120], ["uh", "ah", "ah", "eh"], [.5, 1, 1, .8, .4], .9, .45, 3.2), .5, .25),
    lambda: outdoors(voice(1.3, [150, 260, 245, 150], ["ah", "eh", "ah"], [.7, 1, .9, .4], 1.0, .50, 3.5), .5, .25),
    lambda: outdoors(voice(1.7, [95, 140, 205, 190, 110], ["oo", "ah", "ah", "uh"], [.4, .8, 1, .9, .3], .9, .40, 3.0), .5, .25),
], .9)
takes("snarl", [
    lambda: outdoors(voice(.55, [130, 165, 105], ["kh", "ah"], [1, .9, .3], 1.0, .7, 3.4), .25, .12),
    lambda: outdoors(voice(.65, [110, 150, 120, 90], ["uh", "kh"], [.7, 1, .5], 1.0, .8, 3.4), .25, .12),
    lambda: outdoors(voice(.48, [160, 185, 120], ["eh", "kh"], [1, .9, .3], 1.0, .7, 3.4), .25, .12),
], .85)
takes("pain", [
    lambda: outdoors(voice(.42, [170, 130, 95], ["ah", "uh"], [1, .7, .2], .9, .45, 2.6), .25, .12),
    lambda: outdoors(voice(.36, [140, 120, 85], ["eh", "uh"], [1, .6, .2], .9, .50, 2.6), .25, .12),
], .75)
takes("death", [
    lambda: outdoors(voice(1.3, [150, 125, 84, 58, 48], ["ah", "uh", "oo"], [1, .9, .6, .35, .15], 1.0, .55, 2.4)),
    lambda: outdoors(voice(1.6, [118, 96, 72, 56, 46], ["eh", "uh", "kh"], [1, .8, .6, .45, .2], 1.0, .75, 2.4)),
], .8)

# You, and the other survivors.
takes("hurt", [
    lambda: voice(.30, [165, 190, 130], ["ah", "uh"], [1, .7, .2], .25, .25, 1.8),
    lambda: voice(.26, [150, 168, 120], ["uh", "uh"], [1, .6, .2], .25, .30, 1.8),
    lambda: voice(.36, [175, 200, 140], ["eh", "uh"], [.9, .8, .2], .30, .25, 1.8),
], .7)


# Underfoot: a soft thud, then whatever it's made of giving way.
def step(thud, lo, hi, grains, spread, rustle):
    sec = .26
    x = sweep(sec, thud * 1.8, thud, .022) * .55 + hiss(sec, lo, hi, .035, .006) * rustle
    for _ in range(grains):
        g = hiss(.03, lo * 1.5, hi * 1.6, rng.uniform(.002, .007), .0008) * rng.uniform(.2, .8)
        x += place(sec, (rng.uniform(.005, spread), g))
    return x


takes("step_grass", [lambda: step(78, 900, 4200, 9, .13, .8)] * 4, .5)
takes("step_sand", [lambda: step(64, 500, 2600, 22, .15, 1.0)] * 3, .5)
takes("step_wood", [lambda: step(125, 250, 1500, 2, .05, .5) + place(.26, (0, throat(hiss(.2, 90, 1200, .03), [(210, 30, 1), (430, 45, .6), (790, 80, .3)]) * 1.6))] * 3, .6)
takes("step_water", [lambda: hiss(.42, 400, 3200, .09, .03) + place(.42, *[(rng.uniform(.04, .24), np.sin(2 * np.pi * np.cumsum(np.linspace(a, a * 1.7, int(.05 * SR))) / SR) * env(.05, .014, .003) * .35) for a in rng.uniform(350, 950, 6)])] * 3, .5)


# Blows.
def whoosh(sec, f0, f1):
    n = int(sec * SR)
    k = np.sin(np.linspace(0, np.pi, n)) ** 2
    low, high = band(noise(sec), f0 * .6, f0 * 1.5), band(noise(sec), f1 * .6, f1 * 1.5)
    return (low * (1 - k) + high * k) * k


def knock(sec, tones, decay, clack):
    """Something solid struck: [(Hz, level)]."""
    return sum(np.sin(2 * np.pi * f * t(sec) + f) * env(sec, decay * (200 / f) ** .4) * a for f, a in tones) + hiss(sec, 900, 6000, .008, .0006) * clack


takes("swing", [lambda: whoosh(.26, 260, 900), lambda: whoosh(.30, 220, 760), lambda: whoosh(.23, 300, 1050)], .45)
takes("flesh", [lambda: sweep(.3, 190, 62, .05) * 1.2 + hiss(.3, 200, 1500, .03) + place(.3, (.012, hiss(.12, 900, 3600, .018) * .5))] * 3, .7, 1.6)
takes("chop", [lambda: knock(.34, [(172, 1), (318, .7), (590, .4)], .045, 1.2) + place(.34, *[(rng.uniform(.01, .09), hiss(.02, 1500, 6000, .003) * .5) for _ in range(5)])] * 3, .75, 1.5)
takes("mine", [lambda: knock(.4, [(880 * k, .5), (2130 * k, .7), (3470 * k, .45), (5200 * k, .2)], .09, 1.3) + sweep(.4, 200, 90, .03) * .5 for k in (1.0, 1.07, .94)], .65, 1.3)
takes("bash", [lambda: sweep(.6, 150, 48, .09) * 1.3 + knock(.6, [(118, 1), (205, .7), (372, .4)], .09, .5) + place(.6, *[(rng.uniform(.03, .3), hiss(.03, 700, 3500, .005) * .35) for _ in range(6)])] * 3, .85, 1.8)
save("timber", place(1.9, *[(a, hiss(.09, 500, 4200, .018) * b) for a, b in zip(np.sort(rng.uniform(0, .75, 16)), np.linspace(.25, .9, 16))],
                     (.35, whoosh(.8, 300, 1300) * .9), (1.05, sweep(.8, 120, 38, .16) * 2.2 + hiss(.8, 150, 2600, .14) * 1.6)), .8, 1.5)
save("bow", knock(.32, [(96, 1), (193, .7), (291, .5), (388, .25)], .05, .7) + place(.32, (.01, whoosh(.16, 700, 1900) * .5)), .5)


# --- Loops. Made in the frequency domain, so the end runs into the beginning ---

def ring_noise(sec, lo, hi): return band(rng.uniform(-1, 1, int(sec * SR)), lo, hi)


def swell(sec, turns, low=.3):
    """Rises and falls that come round again in time for the loop."""
    x = t(sec) / sec * 2 * np.pi
    s = sum(a * np.sin(x * k + rng.uniform(0, 6.28)) for k, a in turns)
    return low + (1 - low) * (s - s.min()) / (s.max() - s.min())


def loop(name, x, peak):
    x = x / np.abs(x).max() * peak
    with wave.open(os.path.join(OUT, name + ".wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR // 2)
        half = np.fft.irfft(np.fft.rfft(x)[:len(x) // 4 + 1], len(x) // 2) / 2
        w.writeframes((np.clip(half, -1, 1) * 32767).astype("<i2").tobytes())
    print("%-12s %.2fs loop rms=%.3f" % (name, len(x) / SR, np.sqrt((half ** 2).mean())))


L = 12.0
loop("wind", ring_noise(L, 90, 420) / .12 * swell(L, [(1, 1), (2, .7), (5, .3)], .35)
     + ring_noise(L, 500, 1100) / .15 * swell(L, [(1, .8), (3, .8), (7, .3)], .05) * .5
     + ring_noise(L, 2200, 6000) / .3 * swell(L, [(2, 1), (5, .6), (9, .4)], .05) * .22, .7)
surf = swell(L, [(2, 1), (3, .5)], .12) ** 1.6
loop("sea", ring_noise(L, 60, 500) / .13 * (.35 + .65 * surf) + ring_noise(L, 700, 5000) / .3 * np.roll(surf, int(.25 * SR)) * .8, .7)

night = ring_noise(L, 150, 600) / .15 * .06
for f, rate, level in ((4150, 2.0, .5), (4480, 1.5, .32), (3820, 2.25, .22)):   # crickets, each at its own beat
    x = t(L)
    chirp = np.clip(np.sin(2 * np.pi * round(rate * L) / L * x + f), 0, 1) ** 2 * (.5 + .5 * np.sin(2 * np.pi * 34 * x)) ** 2
    night = night + np.sin(2 * np.pi * f * x) * chirp * level * swell(L, [(1, 1), (2, .6)], .25)
loop("night", night, .4)

fire = ring_noise(L, 50, 320) / .12 * swell(L, [(3, 1), (7, .8), (13, .6)], .5) * .35 + ring_noise(L, 600, 3000) / .25 * swell(L, [(5, 1), (11, .8)], .4) * .10
for _ in range(150):   # crackles, a few of them loud
    pop = hiss(.05, rng.uniform(700, 2500), 8000, rng.uniform(.0015, .008), .0004)
    at = rng.integers(0, len(fire))
    fire[np.arange(at, at + len(pop)) % len(fire)] += pop / np.abs(pop).max() * rng.uniform(.1, 1) ** 2.5 * 1.7
loop("fire", fire, .75)
