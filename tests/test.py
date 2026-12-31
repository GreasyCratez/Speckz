"""Speckz's own checks against the built native library.   python tests/test.py [group ...]
groups: browser old_state quiet timing chance retrig loop euclid pitch clicks pads state stop edit lights programs cpu"""
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import host as H  # noqa: E402

SR = H.SR
FAILS = []
SIXTEENTH = SR * 0.125          # at 120 BPM


def check(ok, text):
    print(("ok   " if ok else "FAIL ") + text, flush=True)
    if not ok:
        FAILS.append(text)


def peak(x):
    return float(np.abs(x).max()) if np.size(x) else 0.0


def blank(p=None):
    """Init Specks with every step off, dry"""
    p = p or H.Plug()
    p.program(32)
    p.run(.02)
    for l in range(8):
        p.set(lane=l)
        p.run(.01)
        for s in range(16):
            p.set(**{"s%d" % (s + 1): 0.0})
        p.run(.01)
    p.set(lane=0, d_mix=0.0, r_mix=0.0, trim=.5)
    p.run(.05)
    return p


def steps(p, lane, on, **each):
    """turn steps (0-based) of a lane on and set the picked-step knobs of each"""
    p.set(lane=lane)
    p.run(.01)
    for s in on:
        p.set(**{"s%d" % (s + 1): 1.0})
        p.run(.01)
        if each:
            p.set(pick=s)
            p.run(.01)
            p.set(**each)
            p.run(.01)


def tick(p, lane=0, ms=.15):
    k = "l%d_" % (lane + 1)
    p.set(**{k + "src": "Tick", k + "size": .1, k + "tone": .2, k + "shape": 0.0, k + "level": .8, k + "scatter": 0.0, k + "pan": .5})


def go(p, seconds):
    """start the transport from the top and record"""
    p.playing = False
    p.run(.1)
    p.pos = 0
    p.playing = True
    return p.run(seconds)


def onsets(x, gap=.012, thr=.02):
    idx = np.flatnonzero(np.abs(x) > thr)
    out, last = [], -10 ** 9
    for i in idx:
        if i - last > gap * SR:
            out.append(int(i))
        last = i
    return out


def quiet():
    p = H.Plug()
    check(peak(p.run(2.0)) == 0.0, "silent on load, transport stopped")
    p.program(5)
    check(peak(p.run(1.0)) == 0.0, "silent after a program pick")
    p.playing = True
    check(peak(p.run(2.0)) > .05, "the pattern plays with the transport")
    p.playing = False
    p.run(.3)
    check(peak(p.run(1.0)) == 0.0, "and ends with it")


def timing():
    for bpm, swing in ((120.0, 0.0), (97.0, 0.0), (171.0, 0.0), (120.0, 1.0)):
        p = blank()
        p.ti.tempo = bpm
        tick(p)
        on = [0, 3, 4, 7, 10, 13, 15]
        steps(p, 0, on)
        p.set(swing=25 if swing else 0)
        x = go(p, 16 * 60 / bpm / 4 * 3)
        st = SR * 60 / bpm / 4
        want = [int(round((b * 16 + s) * st + (swing * .5 * st if s & 1 else 0))) for b in range(3) for s in on]
        got = onsets(x)
        err = [min((abs(g - w) for g in got), default=10 ** 9) for w in want]
        check(max(err) <= 24 and abs(len(got) - len(want)) <= 1, "%.0f BPM swing %.0f %%: %d of %d hits, worst %.2f ms off"
              % (bpm, 50 + 25 * swing, len(got), len(want), max(err) / SR * 1000))
    p = blank()
    tick(p)
    steps(p, 0, [0, 8])
    p.set(play=1.0)
    got = onsets(p.run(4.0))
    d = np.diff(got)
    check(len(got) >= 4 and np.all(np.abs(d - 8 * SIXTEENTH) < 30), "PLAY runs it with the transport stopped (%d hits)" % len(got))
    # block sizes
    for b in (32, 512):
        p = blank(H.Plug(block=b))
        tick(p)
        steps(p, 0, [0, 4, 8, 12])
        got = onsets(go(p, 4.0))
        err = max(min(abs(g - i * 4 * SIXTEENTH) for g in got) for i in range(8))
        check(err <= 24, "block %d: worst %.2f ms" % (b, err / SR * 1000))


def chance():
    for c in (.3, .75):
        p = blank()
        tick(p)
        steps(p, 0, range(16), st_chance=c)
        n = len(onsets(go(p, 200.0)))
        check(abs(n / 1600 - c) < .04, "step chance %.0f %%: fired %.1f %% of 1600 steps" % (c * 100, n / 16.0))
    p = blank()
    tick(p)
    steps(p, 0, range(16))
    p.set(chance=.5)
    n = len(onsets(go(p, 100.0)))
    check(abs(n / 800 - .5) < .05, "global CHANCE 50 %%: fired %.1f %%" % (n / 8.0))


def retrig():
    for idx, n in ((1, 2), (3, 4), (6, 12)):
        p = blank()
        tick(p)
        p.set(l1_size=0.0)
        steps(p, 0, [0], st_retrig=idx)
        p.set(e_rate="1/4")
        x = go(p, 1.9)
        got = onsets(x[:int(.5 * SR)], gap=.01, thr=.015)
        d = np.diff(got) / SR * 1000
        check(len(got) == n and (np.abs(d - 500 / n) < 1.0).all(), "retrig x%d: %d hits, gaps %.2f ms (want %.2f)" % (n, len(got), d.mean() if len(d) else 0, 500 / n))
    for ramp, sign in ((1.0, -1), (0.0, 1)):
        p = blank()
        tick(p)
        steps(p, 0, [0], st_retrig=3, st_ramp=ramp)
        p.set(e_rate="1/4")
        d = np.diff(onsets(go(p, .5), gap=.01, thr=.008))
        check(len(d) == 3 and np.all(np.diff(d) * sign > 0), "ramp %+d %%: gaps %s ms" % (ramp * 200 - 100, np.round(d / SR * 1000, 1)))


def loop():
    for idx, ms in ((1, 4), (3, 16), (5, 64)):
        p = blank()
        p.set(l1_src="Pip", l1_size=.9, l1_level=.8, l1_shape=0.0)
        steps(p, 0, [0], st_loop=idx)
        p.set(e_rate="1/4")
        x = go(p, .5)
        n = int(round(ms * .001 * SR))
        a, b = x[n:-n * 2][: int(.3 * SR)], x[2 * n:][: int(.3 * SR)]
        b = b[: len(a)]
        r = float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-12))
        check(r > .995 and peak(x[int(.4 * SR):int(.47 * SR)]) > .02, "micro-loop %d ms: repeats every %d samples (r %.4f) to the step's end" % (ms, n, r))
    p = blank()
    p.set(l1_src="Pip", l1_size=.8, l1_level=.8, l1_shape=0.0)
    steps(p, 0, [0], st_loop=4, st_lpitch=17 / 24)          # +5 semitones a repeat
    p.set(e_rate="1/4")
    x = go(p, .5)
    n = int(.032 * SR)

    def pitch_of(seg):
        return np.argmax(np.abs(np.fft.rfft(seg * np.hanning(len(seg)), 1 << 16))) * SR / (1 << 16)
    f0, f1 = pitch_of(x[64:n - 64]), pitch_of(x[n + 40:n + int(n / 1.335) - 40])
    check(abs(f1 / f0 - 2 ** (5 / 12)) < .08, "loop pitch +5 st: first repeat %.0f Hz over %.0f Hz = %.3f (want 1.335)" % (f1, f0, f1 / f0))


def euclid():
    p = blank()
    table = {(8, 3): "x..x..x.", (8, 5): "x.x.xx.x", (16, 4): "x...x...x...x...", (12, 5): "x..x.x..x.x.", (16, 7): "x..x.x.x..x.x.x."}
    for (n, k), want in table.items():
        p.set(eu_steps=n - 1)
        p.run(.05)
        p.set(eu_hits=k)
        p.run(.3)
        got = "".join("x" if p.norm("s%d" % (i + 1)) > .5 else "." for i in range(n))
        gaps = np.diff([i for i in range(2 * n) if got[i % n] == "x"])
        check(got == want and gaps.max() - gaps.min() <= 1 and p.text("l1_len") == str(n), "Euclid %d in %d: %s" % (k, n, got))
    p.set(eu_rot=1)
    p.run(.3)
    got = "".join("x" if p.norm("s%d" % (i + 1)) > .5 else "." for i in range(16))
    check(got == table[(16, 7)][1:] + table[(16, 7)][0], "rotate 1: " + got)
    before = got
    p.set(dice=1)
    p.run(.3)
    p.set(dice=0)
    p.run(.1)
    rolled = "".join("x" if p.norm("s%d" % (i + 1)) > .5 else "." for i in range(16))
    p.set(undo=1)
    p.run(.3)
    p.set(undo=0)
    p.run(.1)
    back = "".join("x" if p.norm("s%d" % (i + 1)) > .5 else "." for i in range(16))
    check(rolled != before and back == before, "Dice %s, Undo back to %s" % (rolled, back))


def pitch():
    for note in (60, 67, 72, 84):
        p = blank()
        p.set(l1_src="Pulsar", l1_size=.8, l1_tone=.5, l1_extra=0.0, l1_shape=.5, l1_level=.8, l1_pitch=.5)
        p.run(.1)
        p.on(note)
        x = p.run(2.0)[SR // 2:]
        f0 = 440 * 2 ** ((note - 12 - 69) / 12)
        N = 1 << 19
        X = np.abs(np.fft.rfft(x * np.hanning(len(x)), N))
        lo, hi = int(f0 * .96 * N / SR), int(f0 * 1.04 * N / SR)
        k = lo + int(np.argmax(X[lo:hi]))
        a, b, c = np.log(X[k - 1:k + 2] + 1e-12)
        f = (k + .5 * (a - c) / (a - 2 * b + c)) * SR / N
        cents = 1200 * np.log2(f / f0)
        check(abs(cents) < 3, "pulsar note %d: %.2f Hz, %+.2f cents" % (note, f, cents))
        p.off(note)
        p.run(.2)
        check(peak(p.run(.5)) < 1e-6, "pulsar note %d stops with the key" % note)


def jump(x):
    """the biggest sample-to-sample corner (second difference)"""
    return peak(np.diff(x, 2))


def clicks():
    # every source alone: starts and ends without a step
    for src in ("Pip", "Thud", "Pulsar", "Crumb"):
        p = blank()
        p.set(l1_src=src, l1_level=.8, l1_size=.5, l1_pitch=.45, l1_crumb="Sines", l1_shape=.6, l1_tone=.2)
        p.run(.1)
        p.on(36, 110)
        x = p.run(1.2)
        lead = x[:8]
        check(peak(np.diff(x)) < .16 and abs(x[0]) < .02 and peak(x[-2000:]) < 1e-3,
              "%s: largest step %.3f, begins %.4f, ends quiet" % (src, peak(np.diff(x)), peak(lead)))
    # a smooth held tone; move every master control and compare the sharpest corner with standing still
    def tone(**kw):
        p = blank()
        p.set(l1_src="Pulsar", l1_size=1.0, l1_tone=0.0, l1_extra=0.0, l1_shape=.5, l1_level=.6, l1_send=.7, d_mix=.3, r_mix=.3, d_time=.7, **kw)
        p.run(.1)
        p.on(62)
        p.run(1.5)
        return p
    p = tone()
    base = jump(p.run(1.0))
    moves = [("volume", -6.0, 0.0), ("crush", .2, 0.0), ("lowcut", .5, 0.0), ("d_mix", 1.0, 0.0), ("r_mix", 1.0, 0.0), ("d_time", .2, .9),
             ("d_fb", .9, .1), ("r_size", 1.0, 0.0), ("freeze", 1.0, 0.0), ("trim", .4, .6), ("shrink", .2, .9), ("chaos", 1.0, 0.0),
             ("lane", 3, 0), ("swing", 25, 0), ("lens", 0.0, 1.0)]
    for name, a, b in moves:
        p = tone()
        if name == "freeze":
            p.set(l1_tone=0.0)
        out = [p.run(.2)]
        for v in (a, b, a, b):
            p.set(**{name: v})
            out.append(p.run(.15))
        x = np.concatenate(out)
        limit = max(base * 2.2, .03) if name != "crush" else .35
        check(jump(x) < limit, "%s moved while a note rings: corner %.4f (still %.4f)" % (name, jump(x), base))
    p = tone()
    a = p.run(.2)
    p.midi((0xB0, 123, 0))
    b = p.run(.2)
    check(jump(np.concatenate([a, b])) < max(base * 2.2, .03) and peak(b[-2000:]) == 0.0, "All Notes Off: no corner, then silence")
    # voice stealing: forty long notes at once
    p = blank()
    p.set(l1_src="Pip", l1_size=1.0, l1_level=.35, l1_shape=0.0, l1_tone=0.0, l1_pitch=.3)
    p.run(.1)
    out = []
    for i in range(60):
        p.on(60 + i % 5)
        out.append(p.run(.004))
        p.off(60 + i % 5)
    x = np.concatenate(out + [p.run(.3)])
    check(peak(np.diff(x)) < .25, "60 notes over 24 voices: largest step %.3f" % peak(np.diff(x)))


def pads():
    p = H.Plug()
    for n in range(36, 44):
        p.on(n)
        x = p.run(1.0)
        p.off(n)
        p.run(1.5)
        check(peak(x) > .02 and abs(p.norm("lane") - (n - 36) / 7) < 1e-4, "pad %d plays lane %d and picks it (%.1f dB)" % (n, n - 35, H.db(peak(x))))
    p = H.Plug()
    p.program(0)
    p.playing = True
    p.run(4.0)
    p.on(51)
    p.run(.1)
    check(peak(p.run(.5)) == 0.0, "pad 51 held: mute all")
    p.off(51)
    check(peak(p.run(1.0)) > .05, "released: it plays on")
    p.on(44)
    p.run(.3)
    x = p.run(1.0)
    n = int(SR * .125)
    check(float(np.corrcoef(x[:-n], x[n:])[0, 1]) > .97, "pad 44 held: freeze loops the last 1/16")
    p.off(44)
    for note, word in ((45, "shrink"), (46, "double"), (47, "half"), (48, "reverse"), (49, "stutter"), (50, "fill")):
        p.on(note)
        y = p.run(1.0)
        p.off(note)
        check(np.isfinite(y).all() and peak(y) > .02, "pad %d held: %s" % (note, word))


def state():
    p = blank()
    tick(p)
    steps(p, 0, [0, 3, 9], st_chance=1.0, st_retrig=2, st_pitch=.75)
    steps(p, 4, [2, 5], st_loop=2, st_vel=.4)
    p.set(e_rate="1/32", lane=0)
    p.run(.1)
    keys = lambda q: [[round(q.norm(k), 3) for k in ["s%d" % (i + 1) for i in range(16)] + ["st_vel", "st_retrig", "st_pitch", "st_loop", "e_rate", "pick"]]]  # noqa: E731
    a_keys, blob, a = keys(p), p.state(), go(p, 3.0)
    q = H.Plug()
    q.restore(blob)
    q.run(.2)
    check(keys(q) == a_keys, "pattern, picked step and lane rate come back")
    q.set(lane=4)
    q.run(.2)
    check([i for i in range(16) if q.norm("s%d" % (i + 1)) > .5] == [2, 5], "lane 5's steps come back")
    q.set(lane=0)
    q.run(.2)
    b = go(q, 3.0)
    d = H.rms(a[SR:] - b[SR:]) - H.rms(a[SR:])
    check(d < -30, "the restored pattern sounds the same (difference %.0f dB)" % d)
    q = H.Plug()
    q.set(volume=-6.0)
    q.run(.1)
    q.program(13)
    q.run(.3)
    check(q.text("pattern") == "Hail Machine" and abs(q.norm("volume") - 42 / 54) < 1e-4, "a program brings its pattern and leaves Volume")
    first = [q.norm("s%d" % (i + 1)) for i in range(16)]
    q.set(pattern=0)
    q.run(.3)
    check([q.norm("s%d" % (i + 1)) for i in range(16)] != first and q.norm("l1_size") > 0, "Pattern knob changes the steps under the same kit")


def stop():
    def loud():
        p = H.Plug()
        p.program(3)
        p.run(.1)
        p.set(freeze=1.0, d_fb=1.0, d_mix=1.0, r_mix=1.0, r_size=1.0)
        return p
    for how in ("transport", "play off", "all notes off", "all sound off"):
        p = loud()
        if how == "play off":
            p.set(play=1.0)
        else:
            p.playing = True
        if how.startswith("all"):
            p.set(play=1.0)
            p.playing = False
        x = p.run(5.0)
        if how == "transport":
            p.playing = False
        elif how == "play off":
            p.set(play=0.0)
        else:
            p.midi((0xB0, 123 if "notes" in how else 120, 0))
        p.run(.1)
        y = p.run(3.0)
        check(peak(x) > .05 and peak(y) < 1e-6, "%s ends freeze, echo and room (%.1f dB before, peak %.2g after)" % (how, H.db(peak(x)), peak(y)))
    p = H.Plug()
    p.set(freeze=1.0)
    p.on(40)
    p.run(1.0)
    p.off(40)
    p.run(3.0)
    check(peak(p.run(1.0)) < 1e-4, "Freeze knob up, stopped: nothing rings on")


def edit():
    p = blank()
    p.set(lane=2)
    p.run(.1)
    p.set(e_size=.83)
    p.run(.1)
    check(abs(p.norm("l3_size") - .83) < 1e-4, "the editor writes the chosen lane")
    p.set(l3_tone=.21)
    p.run(.1)
    check(abs(p.norm("e_tone") - .21) < 1e-4, "and follows it")
    p.set(lane=0)
    p.run(.2)
    check(abs(p.norm("e_size") - p.norm("l1_size")) < 1e-4 and abs(p.norm("l3_size") - .83) < 1e-4, "changing lane reads, never writes")


def lights():
    p = H.Plug()
    p.program(0)
    p.playing = True
    seen, sp = set(), 0
    for _ in range(200):
        p.run(.02)
        seen.add(int(round(p.norm("at") * 16)))
        sp += p.norm("speck1") > 0
    check(len(seen - {0}) == 16 and 5 < sp < 190, "playing step visits all 16, lane 1 light blinks (%d of 200)" % sp)
    p.playing = False
    p.run(1.0)
    check(p.norm("at") == 0 and all(p.norm("speck%d" % i) == 0 for i in range(1, 9)) and p.norm("frozen") == 0, "lights go out when it stops")


def truepeak(x):
    best = peak(x)
    n = 1 << 14
    for a in range(0, len(x) - 256, n - 512):
        s = x[a:a + n]
        if peak(s) < .5:
            continue
        f = np.fft.rfft(s)
        y = np.fft.irfft(np.concatenate([f, np.zeros(3 * len(s) // 2)]), 4 * len(s)) * 4
        best = max(best, peak(y[512:-512]))
    return best


def programs():
    sys.path.insert(0, str(H.ROOT / "tools"))
    import level
    import spec
    louds, tops, bad = [], [], []
    for i, name in enumerate(spec.PATTERNS):
        p = H.Plug()
        p.program(i)
        p.set(play=1.0)
        L, R = p.run(60.0, True)
        x = np.array([L, R])
        l = level.loud(x[:, : 8 * SR])
        tp = max(truepeak(L), truepeak(R))
        louds.append(l)
        print("     %2d %-16s loud %6.1f  true peak %6.2f" % (i, name, l, H.db(tp)), flush=True)
        tops.append(tp)
        if not np.isfinite(x).all() or peak(x[:, -SR * 4:]) < .02:
            bad.append(name)
    check(not bad, "60 s of each of %d programs: finite and still playing %s" % (len(louds), bad or ""))
    check(max(louds) - min(louds) < 3.0, "levels %.1f to %.1f dB (span %.1f)" % (min(louds), max(louds), max(louds) - min(louds)))
    check(H.db(max(tops)) < -1.0, "true peak %.2f dBTP" % H.db(max(tops)))
    # the loudest the knobs allow
    p = H.Plug()
    p.program(13)
    p.set(play=1.0, volume=6.0, trim=1.0, chaos=1.0, d_fb=1.0, d_mix=1.0, r_mix=1.0, crush=.7, shrink=1.0,
          **{"l%d_level" % i: 1.0 for i in range(1, 9)}, **{"l%d_send" % i: 1.0 for i in range(1, 9)})
    L, R = p.run(30.0, True)
    check(H.db(max(truepeak(L), truepeak(R))) < -1.0, "everything up: true peak %.2f dBTP" % H.db(max(truepeak(L), truepeak(R))))


def cpu():
    worst = 0.0
    for src in ("Tick", "Dust", "Pulsar", "Glass", "Crumb"):
        best = 9e9
        for _ in range(3):
            p = H.Plug()
            p.program(3)
            kw = {}
            for i in range(1, 9):
                kw.update({"l%d_src" % i: src, "l%d_size" % i: .9, "l%d_extra" % i: 1.0, "l%d_rate" % i: "1/64", "l%d_send" % i: 1.0})
            p.set(play=1.0, chaos=1.0, crush=.5, d_mix=1.0, r_mix=1.0, **kw)
            p.run(.5)
            t = time.perf_counter()
            p.run(8.0)
            best = min(best, (time.perf_counter() - t) / 8.0)
        worst = max(worst, best)
        print("     %s, 8 lanes at 1/64: %.2f %% of one PC core" % (src, best * 100))
    check(worst < .04, "worst case %.2f %% of one PC core (budget 4 %%)" % (worst * 100))


def files():
    f = H.ROOT / "Content" / "User" / "zz_test_tone.wav"
    t = np.arange(SR) / SR
    H.write_wav(f, .7 * np.sin(2 * np.pi * 1000 * t))
    try:
        p = blank()
        p.run(.5)
        p.set(e_file=1.0)
        p.run(.8)
        name = p.text("e_file")
        p.set(e_size=1.0)
        p.run(.2)
        p.on(36)
        x = p.run(.3)
        check("zz_test" in name and peak(x) > .05, "your WAV is listed and plays (%s, %.1f dB)" % (name, H.db(peak(x))))
        blob = p.state()
    finally:
        f.unlink()
    q = H.Plug()
    q.restore(blob)
    q.run(1.0)
    q.on(36)
    x = q.run(.5)
    check(np.isfinite(x).all() and peak(x) > .01, "the file is gone: the lane falls back to a built-in crumb (%.1f dB)" % H.db(peak(x)))


def resave():
    def steps16(p):
        return "".join("x" if p.norm("s%d" % (i + 1)) > .5 else "." for i in range(16))
    a = blank()
    tick(a)
    steps(a, 0, [1, 2, 7, 12], st_chance=1.0)
    want, blob = steps16(a), a.state()
    b = H.Plug()
    b.restore(blob)
    again = b.state()                     # saved before the audio thread has run at all
    c = H.Plug()
    c.restore(again)
    c.run(.3)
    check(steps16(c) == want, "load, save before any audio, load: steps kept (%s)" % steps16(c))
    d = H.Plug()
    d.run(.1)
    d.program(13)
    early = d.state()
    d.run(.3)
    late = steps16(d)
    e = H.Plug()
    e.restore(early)
    e.run(.3)
    check(steps16(e) == late and e.text("pattern") == "Hail Machine", "pick a preset, save before any audio: its steps are saved")
    f = H.Plug()
    f.restore(blob)
    f.program(13)
    f.run(.3)
    check(steps16(f) == late, "a pick replaces a load still waiting")
    g = H.Plug()
    g.program(13)
    g.restore(blob)
    g.run(.3)
    check(steps16(g) == want, "a load replaces a pick still waiting")


def windows():
    p = H.Plug()
    p.program(0)
    p.run(.3)
    check([p.text(k) for k in ("fpos", "fjit", "fgr", "frev")] == ["-"] * 4, "FILES windows show a dash on a lane that is no crumb")
    p.set(lane=6)
    p.run(.3)
    got = [p.text(k) for k in ("fpos", "fjit", "fgr", "frev")]
    check(got[0].endswith("%") and got[1].endswith("%") and got[2].isdigit() and got[3].endswith("%"), "crumb lane: " + ", ".join(got))


def browser():
    """the FILES page: drives, folders, a tapped WAV in the chosen lane; MPC_USER_FOLDER stands in for Documents"""
    import os
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        top = Path(d)
        (top / "Kits").mkdir()
        t = np.arange(SR) / SR
        for n, hz in (("Low", 200), ("High", 1000)):
            H.write_wav(top / "Kits" / (n + ".wav"), .7 * np.sin(2 * np.pi * hz * t))
        for i in range(10):
            H.write_wav(top / ("Take %02d.wav" % i), .5 * np.sin(2 * np.pi * 500 * t))
        (top / "broken.wav").write_bytes(b"RIFF1234WAVEjunk")
        (top / "notes.txt").write_text("x")
        os.environ["MPC_USER_FOLDER"] = str(top)
        try:
            p = blank()
            p.set(lane=2)
            p.run(2.2)                                       # keys are not a finger's for 2 s after an open

            def rows():
                return [p.text("br_n%d" % (i + 1)) for i in range(8)]

            def tap(k):
                p.set(**{k: 1.0})
                p.run(.05)
                time.sleep(.25)
                p.run(.3)

            def tap_row(word):
                tap("br_%d" % (next(i for i, r in enumerate(rows()) if word in r) + 1))
            check(rows()[0] == "> Documents" and p.text("br_where").startswith("DRIVES"), "opens on the drives: " + ", ".join(r for r in rows() if r))
            seen = p.norm("br_n1")
            tap_row("Documents")
            check(rows()[0] == "> Kits" and "notes" not in " ".join(rows()) and p.text("br_where").endswith("1/2"), "a folder opens, only folders and WAVs: " + ", ".join(rows()))
            check(p.norm("br_1") == 0 and p.norm("br_n1") != seen, "the key is back up and the screen is told")
            first = rows()
            tap("br_next")
            check(rows() != first and p.text("br_where").endswith("2/2"), "next page: " + ", ".join(r for r in rows() if r))
            tap("br_prev")
            check(rows() == first, "page back")
            tap_row("Kits")
            p.set(br_1=1.0)                                  # High.wav; not running, so it sounds at once
            p.run(.05)
            time.sleep(.25)
            x = p.run(.4)
            check(p.text("l3_src") == "Crumb" and p.text("l3_crumb") == "Your File" and p.text("e_file") == "High" and "High" in p.text("name3"),
                  "a tapped WAV is lane 3's: %s, %s, %s" % (p.text("br_where"), p.text("e_file"), p.text("name3")))
            check(peak(x) > .02, "and plays once (%.1f dB)" % H.db(peak(x)))
            check(p.text("l2_crumb") != "Your File", "other lanes stay")
            p.set(e_file=1.0)
            p.run(.05)
            time.sleep(.25)
            p.run(.3)
            check(p.text("e_file") == "Low", "the File knob goes through the open folder: " + p.text("e_file"))
            tap("br_up")
            check(rows() == first and p.text("e_file") == "Low", "UP goes back, the lane keeps its file")
            tap("br_next")
            tap_row("broken")
            check(p.text("br_where").startswith("Cannot read") and p.text("e_file") == "Low", "a broken WAV: " + p.text("br_where"))
            tap("rescan")
            check(p.text("br_where").startswith("DRIVES"), "DRIVES goes to the top")
            q = H.Plug()
            q.restore(p.state())
            q.run(.3)
            time.sleep(.3)
            q.run(.3)
            check("Low" in q.text("name3"), "a saved project finds the file: " + q.text("name3"))
        finally:
            del os.environ["MPC_USER_FOLDER"]


def old_state():
    """a project saved by 0.1.0 (Crumb Kit, lane 3, Volume -7, Size .33, step 3 on)"""
    q = H.Plug()
    q.restore((H.ROOT / "tests" / "state-0.1.0.bin").read_bytes())
    q.run(.5)
    check(q.text("lane") == "3" and abs(q.norm("e_size") - .33) < 1e-4 and q.norm("s3") == 1 and q.text("volume").startswith("-7"), "a 0.1.0 project opens as saved")


GROUPS = [browser, old_state, resave, windows, files, quiet, timing, chance, retrig, loop, euclid, pitch, clicks, pads, state, stop, edit, lights, programs, cpu]

if __name__ == "__main__":
    want = sys.argv[1:]
    for g in GROUPS:
        if not want or g.__name__ in want:
            print("== " + g.__name__, flush=True)
            g()
    print("\n%d failed" % len(FAILS))
    sys.exit(1 if FAILS else 0)
