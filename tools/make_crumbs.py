#!/usr/bin/env python3
"""The 16 built-in crumbs: small textures made here from noise, sines and resonators, written to Content/Crumbs.
Nothing is sampled from anywhere. MIT, (c) 2026 GreasyCratez."""
import sys
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import spec  # noqa: E402

SR = 44100
N = int(SR * 1.5)
OUT = Path(__file__).resolve().parents[1] / "Content" / "Crumbs"


def reson(x, f, t60):
    r = 10 ** (-3 / (t60 * SR))
    a1, a2 = 2 * r * np.cos(2 * np.pi * f / SR), -r * r
    y = np.zeros(len(x))
    p = q = 0.0
    for i, v in enumerate(x):
        o = v + a1 * p + a2 * q
        y[i] = o
        q, p = p, o
    return y * np.sin(2 * np.pi * f / SR)


def band(x, lo, hi):
    s = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    g = 1 / (1 + (lo / np.maximum(f, 1)) ** 4) / (1 + (f / hi) ** 4)
    return np.fft.irfft(s * g, len(x))


def events(rng, count, lo, hi, t60=(.002, .02), noise=False):
    y = np.zeros(N)
    for _ in range(count):
        at = rng.integers(0, N - 4000)
        d = rng.uniform(*t60)
        n = min(int(d * SR * 1.2) + 8, N - at)
        t = np.arange(n) / SR
        env = np.exp(-6.9 * t / d)
        f = np.exp(rng.uniform(np.log(lo), np.log(hi)))
        g = rng.uniform(.2, 1.0) ** 2
        body = rng.standard_normal(n) if noise else np.sin(2 * np.pi * f * t + rng.uniform(0, 6))
        y[at:at + n] += g * env * body
    return y


def make(name, rng):
    t = np.arange(N) / SR
    nz = rng.standard_normal(N)
    if name == "paper":
        return band(events(rng, 700, 1000, 9000, (.001, .008), True) + .03 * nz, 900, 9000)
    if name == "rice":
        return events(rng, 450, 2500, 7000, (.003, .012)) + .2 * band(events(rng, 300, 1, 2, (.001, .004), True), 3000, 12000)
    if name == "keys":
        e = events(rng, 26, 1, 2, (.001, .002), True)
        return sum(reson(e, f, .25) for f in (2210, 3370, 4930, 6100)) * .3 + e * .3
    if name == "beads":
        return events(rng, 160, 1400, 6500, (.02, .09)) + .5 * events(rng, 160, 3000, 9000, (.005, .02))
    if name == "needle":
        hiss = band(nz, 500, 7000) * .06
        return hiss + band(events(rng, 90, 1, 2, (.0004, .003), True), 700, 9000) + .15 * np.sin(2 * np.pi * 55 * t)
    if name == "tape":
        wob = 1 + .5 * np.sin(2 * np.pi * 3.1 * t + np.sin(2 * np.pi * .7 * t))
        return band(nz, 200, 5000) * wob * .5 + .3 * np.sin(2 * np.pi * 220 * t + 2 * np.sin(2 * np.pi * 2.3 * t))
    if name == "drops":
        y = np.zeros(N)
        for _ in range(34):
            at = rng.integers(0, N - 6000)
            tt = np.arange(5000) / SR
            f = rng.uniform(600, 1900)
            y[at:at + 5000] += np.sin(2 * np.pi * (f * tt + f * 9 * tt * tt)) * np.exp(-tt * 60) * rng.uniform(.3, 1)
        return y
    if name == "static":
        gate = (band(nz, 1, 14) > 0).astype(float)
        return band(rng.standard_normal(N), 1500, 11000) * (.2 + .8 * band(gate, 1, 200)) + events(rng, 200, 1, 2, (.0002, .001), True)
    if name == "wood":
        e = events(rng, 60, 1, 2, (.0008, .003), True)
        return reson(e, 640, .05) + reson(e, 1180, .03) * .7 + reson(e, 2060, .02) * .5
    if name == "filings":
        e = band(events(rng, 900, 1, 2, (.0004, .002), True), 2000, 14000)
        return e + .06 * sum(reson(e, f, .08) for f in (5200, 7900))
    if name == "breath":
        env = .25 + .75 * np.sin(np.pi * np.minimum(t * 1.33, 2) % np.pi) ** 2
        return sum(reson(nz, f, .012) * g for f, g in ((700, 1.0), (1150, .7), (2600, .3))) * env
    if name == "bell":
        e = np.zeros(N)
        for k in range(5):
            e[int(k * .29 * SR)] = 1
        return sum(reson(e, f, d) * g for f, g, d in ((523, 1, 1.2), (1247, .6, .8), (2093, .5, .5), (3322, .3, .3)))
    if name == "sines":
        return sum(np.sin(2 * np.pi * f * t + i) * (.6 + .4 * np.sin(2 * np.pi * (.6 + .37 * i) * t))
                   for i, f in enumerate((262, 393, 524.7, 787, 1051)))
    if name == "gravel":
        return band(events(rng, 520, 1, 2, (.002, .016), True), 150, 3200) * 1.0
    if name == "moth":
        flap = np.maximum(0, np.sin(2 * np.pi * (23 * t + 2.2 * np.sin(2 * np.pi * 1.3 * t)))) ** 3
        return band(nz, 300, 3500) * flap
    if name == "spark":
        y = events(rng, 75, 1, 2, (.0003, .004), True)
        for _ in range(30):
            at = rng.integers(0, N - 3000)
            tt = np.arange(2500) / SR
            y[at:at + 2500] += .5 * np.sin(2 * np.pi * (7000 * tt - 90000 * tt * tt)) * np.exp(-tt * 110)
        return band(y, 800, 13000)
    raise SystemExit(name)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for i, name in enumerate(spec.CRUMBS):
        y = make(name, np.random.default_rng(100 + i))
        y -= y.mean()
        y *= .85 / np.max(np.abs(y))
        rms = np.sqrt(np.mean(y * y))                       # bring quiet, spiky ones up so the crumbs sit level
        if rms < .09:
            y = np.tanh(y * min(5.0, .09 / rms)) * .9
        y[:200] *= np.linspace(0, 1, 200)
        y[-200:] *= np.linspace(1, 0, 200)
        with wave.open(str(OUT / (name + ".wav")), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes((np.clip(y, -1, 1) * 32767).astype("<i2").tobytes())
        print(name, round(float(np.sqrt(np.mean(y * y))), 3))
    (OUT / "CREDITS.txt").write_text("All 16 crumbs are generated by tools/make_crumbs.py (GreasyCratez, MIT). No recordings are used.\n", encoding="utf-8")


if __name__ == "__main__":
    main()
