#!/usr/bin/env python3
"""Writes src/sz_programs.h: the factory programs, each a kit of eight specks and its pattern. tools/gains.json holds
each program's trim as tools/level.py measured it. All ours. MIT, (c) 2026 GreasyCratez."""
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import spec  # noqa: E402

SRC = {n.lower(): i for i, n in enumerate(spec.SOURCES)}
CRUMB = {n: i for i, n in enumerate(spec.CRUMBS)}


def semis(hz, base):
    return round(12 * math.log2(hz / base))


def lg(x, lo, hi):
    return math.log(x / lo) / math.log(hi / lo)


def S(src, st=0, **kw):
    """one sound: source, semitones from the source's own base, and any of size/tone/shape/extra/scatter/level/pan/send/rev"""
    d = dict(src=SRC[src], pitch=(st + 36) / 72)
    d.update(kw)
    return d


def thud(st=0, ms=180, drop=.55, fall=.5, **kw):
    return S("thud", st, size=lg(ms, 8, 500), tone=drop, shape=fall, **kw)


def tick(st=0, ms=1.0, q=.45, noise=.5, **kw):
    return S("tick", st, size=lg(ms, .1, 10), tone=q, shape=noise, **kw)


def pip(st=0, ms=14, fold=0.0, soft=.6, **kw):
    return S("pip", st, size=lg(ms, 2, 90), tone=fold, shape=soft, **kw)


def dust(st=0, ms=80, dens=.6, grain=.4, **kw):
    return S("dust", st, size=lg(ms, 5, 400), tone=dens, shape=grain, **kw)


def pulsar(st=0, ms=180, form=.55, glide=.5, mask=0.0, **kw):
    return S("pulsar", st, size=lg(ms, 20, 900), tone=form, shape=glide, extra=mask, **kw)


def glass(st=0, ms=90, strike=.4, spread=.5, **kw):
    return S("glass", st, size=lg(ms, 5, 600), tone=strike, shape=spread, **kw)


def crumb(name, st=0, ms=30, pos=.3, jit=.3, grains=2, **kw):
    return S("crumb", st, size=lg(ms, 1, 100), tone=pos, shape=jit, extra=(grains - 1) / 7, crumb=CRUMB[name], **kw)


MARK = {"x": {}, "X": dict(vel=127), "o": dict(vel=62), ".": None, "?": dict(chance=50), "%": dict(chance=75),
        "-": dict(chance=30, vel=80), "r": dict(retrig=1), "T": dict(retrig=2), "R": dict(retrig=3),
        "a": dict(retrig=4, ramp=180), "z": dict(retrig=4, ramp=25), "K": dict(loop=4), "L": dict(loop=3),
        "M": dict(loop=2), "N": dict(loop=1), "W": dict(loop=3, lpitch=14), "V": dict(loop=3, lpitch=10),
        "u": dict(pitch=36), "d": dict(pitch=12), "f": dict(pitch=31), "t": dict(pitch=27, vel=85),
        "U": dict(pitch=36, chance=50)}
BASE = dict(on=0, vel=100, chance=100, retrig=0, ramp=100, pitch=24, loop=0, lpitch=12)


def L(sound, pattern, rate="1/16", level=None, **kw):
    d = dict(sound)
    d.update(kw)
    if level is not None:
        d["level"] = level
    return d, pattern.replace(" ", ""), rate


def prog(name, lanes, swing=0.0, **g):
    assert len(lanes) == 8, name
    return name, lanes, dict(swing=swing, **g)


def echo(ms):
    return lg(ms, 2, 2000)


E = echo
PROGRAMS = [
    prog("Specimen One", [
        L(thud(0, 200), "x... .... x.x. ....", level=.82), L(dust(0, 90, .65), ".... x... .... x...", level=.7, send=.15),
        L(tick(14, .6), "x.x. x.x? x.x. xr.x", level=.6, pan=.62), L(pip(7, 12), "...x .... .-.. ..%.", level=.55, pan=.3, send=.45),
        L(pulsar(3, 120, .5), ".... .... ...x ....", level=.55, send=.2), L(glass(4, 120), "..-. .... .... .x..", level=.5, pan=.75, send=.4),
        L(crumb("paper", 0, 25), ".x.. ..?. .x.. ..?.", level=.6, pan=.2), L(crumb("beads", 0, 40), ".... .... .... ..R.", level=.5, pan=.8, send=.3)],
        d_time=E(375), d_mix=.55, r_mix=.25),
    prog("Lab Clicks", [
        L(thud(-5, 90, .3), "x... x... x... x...", level=.8), L(tick(24, .3, .7, .1), "..x. ..x. ..x. ..x.", level=.7),
        L(tick(8, .2, .8, 0), "x?.x ?.x? x?.x ?.xr", level=.55, pan=.25), L(pip(31, 4, 0, .2), ".... x... .... x..x", level=.45, pan=.7),
        L(tick(-12, 2.0, .6, .9), ".... x... .... x...", level=.65), L(pip(43, 3), "-.-. -.-. -.-. -.-.", level=.3, pan=.85),
        L(tick(30, .15, .9), ".... .... .... ..a.", level=.5), L(pip(-12, 60, 0, .9), "x... .... ..x. ....", level=.6)],
        r_mix=.06, d_mix=.3, d_time=E(125)),
    prog("Dust Waltz", [
        L(thud(0, 260, .45), "x..... x.....", level=.8), L(dust(-7, 140, .7, .6), "..x.x. ..x.x.", level=.65, send=.3),
        L(tick(10, 1.4, .3, .9), "x.?x.? x.?x.?", level=.45, pan=.65), L(glass(0, 260), "x..... ...x..", level=.45, send=.5, pan=.35),
        L(glass(7, 200), "..x... ......", level=.4, send=.55, pan=.65), L(pip(12, 30, 0, 1), "....x. .-....", level=.4, send=.6),
        L(crumb("needle", 0, 80, .4, .8, 4), "x..... ......", level=.45), L(crumb("bell", 0, 60, .2, .1, 3), "...... ....?.", level=.4, send=.4)],
        r_mix=.55, r_size=.6, d_time=E(500), d_mix=.4, d_fb=.45),
    prog("Pulsar Walk", [
        L(thud(0, 150), "x... ..x. x... ....", level=.78), L(dust(3, 60, .8), ".... x... .... x..?", level=.6),
        L(tick(18, .5), "..x. ..x. ..x. ..xr", level=.55, pan=.7), L(pip(19, 8), ".... .... .... .x%.", level=.4, send=.4),
        L(pulsar(0, 140, .45, .5), "x.x. ...x ..x. .u..", level=.72), L(pulsar(12, 80, .65, .5, .2), ".... ..x. .... f...", level=.45, pan=.3, send=.3),
        L(pulsar(-19, 300, .6, .5), "x... .... .... ....", level=.55), L(crumb("sines", 12, 12, .5, .2, 2), "...- .... ...- ....", level=.4, pan=.8, send=.3)],
        swing=.3, d_time=E(375), d_mix=.45),
    prog("Glass Garden", [
        L(glass(-24, 300, .9, .2), "x... .... ..x. ....", level=.7), L(tick(30, .4, .85, .2), ".... x... .... x...", level=.55),
        L(glass(0, 90), "x..x ..x. x..x ..x.", level=.55, pan=.3, send=.35), L(glass(3, 120), ".x.. .x.. .x.. .x..", level=.45, pan=.7, send=.35),
        L(glass(7, 160), "..?. ...? ..?. ...?", level=.45, pan=.5, send=.45), L(glass(12, 220), ".... -... .... -.-.", level=.4, pan=.8, send=.5),
        L(crumb("bell", 7, 50, .1, .2, 3), "x... .... .... ....", level=.4, send=.4), L(crumb("beads", 5, 30), "...x .... ...x ..R.", level=.4, pan=.2)],
        r_mix=.45, r_size=.55, d_time=E(333), d_mix=.45),
    prog("Crumb Kit", [
        L(crumb("wood", -24, 60, .1, 0, 1), "x... ..x. x.x. ....", level=.88), L(crumb("gravel", 0, 70, .5, .4, 3), ".... x... .... x...", level=.72),
        L(crumb("rice", 7, 12, .3, .6, 1), "x.x. x.xr x.x. x.R.", level=.55, pan=.65), L(crumb("keys", 0, 45, .4, .3, 2), ".... .... .?.. ...x", level=.5, pan=.3, send=.3),
        L(crumb("drops", 0, 60, .2, .5, 2), "..-. .... ..-. ....", level=.5, send=.5), L(crumb("filings", 0, 20, .6, .5, 2), ".... .x.. .... .x..", level=.45, pan=.8),
        L(crumb("tape", -12, 90, .3, .2, 3), "x... .... .... ....", level=.45), L(crumb("spark", 0, 25, .5, .8, 2), ".... .... ..?. ...?", level=.5, send=.3)],
        swing=.2, r_mix=.2),
    prog("Night Moth", [
        L(thud(-7, 320, .35, .7), "x... .... .... x...", level=.8), L(crumb("moth", 0, 90, .3, .7, 5), ".... x... .... x.x.", level=.55),
        L(tick(2, .8, .6), "..x. ..-. ..x. ..-.", level=.45, pan=.25), L(pip(-2, 40, 0, 1), "x... ..t. .... ....", level=.45, send=.55),
        L(pip(10, 40, 0, 1), ".... .... x... ..t.", level=.35, send=.55, pan=.7), L(crumb("breath", 0, 90, .2, .4, 4), "x... .... .... ....", level=.4),
        L(dust(10, 200, .4, .8), ".... .... ..x. ....", level=.4, send=.4), L(crumb("static", 0, 15, .5, 1, 2), ".-.- .-.- .-.- .-.-", level=.35, pan=.75)],
        r_mix=.5, r_size=.7, d_time=E(750), d_mix=.5, d_fb=.5),
    prog("Micro Skip", [
        L(thud(2, 140), "x..L ..x. ..M. ....", level=.8), L(tick(-7, 3, .4, .9), ".... x... .... x.N.", level=.7),
        L(tick(20, .4), "xxxx xxxx xxxx xxMx", level=.42, pan=.6, scatter=.15), L(pip(9, 20, .3), "..x. .... K... ....", level=.5, send=.25),
        L(crumb("sines", 0, 40, .2, .1, 2), ".... .L.. .... ....", level=.5, pan=.3), L(glass(10, 40), ".... .... .... .W..", level=.45, pan=.75),
        L(crumb("spark", 0, 30), "...x .... ...V ....", level=.45), L(pulsar(24, 60, .7), ".... .... ..-. ....", level=.4, send=.4)],
        swing=.25, d_time=E(188), d_mix=.4),
    prog("Rain Table", [
        L(thud(5, 80, .7, .2), "x.... x..", level=.6), L(crumb("drops", 5, 50, .3, .9, 2), "x.?x..x?.x.?", level=.55, pan=.3, send=.4),
        L(crumb("drops", -7, 70, .6, .9, 2), "?..x.?..x..", level=.55, pan=.7, send=.4), L(pip(26, 6), "-..-.-...-..-.", level=.4, scatter=.4, send=.4),
        L(dust(17, 300, .8, .1), "x...............", level=.35), L(glass(19, 50), "..-....-...-.", level=.35, scatter=.3, send=.5),
        L(tick(24, .3, .7), "x-x-x-x-x-x-x-x-", "1/32", level=.3, scatter=.6), L(pip(-5, 25, 0, .8), "x.....?...", level=.45, send=.35)],
        r_mix=.5, r_size=.5, d_time=E(280), d_mix=.45),
    prog("Metronome Ghost", [
        L(tick(-5, 1.5, .7, .3), "x... .... x... ....", level=.7), L(tick(7, 1.0, .7, .3), ".... x... .... x...", level=.55),
        L(pip(24, 5), "..o. ..o. ..o. ..o.", level=.4), L(thud(-12, 300, .2), "x... .... .... ....", level=.75),
        L(dust(-12, 40, .5), ".... .... .... ..-.", level=.4), L(glass(24, 25), ".... .... .-.. ....", level=.35, pan=.8),
        L(crumb("wood", 7, 15, .2, 0, 1), "...- ...- ...- ...-", level=.45, pan=.2), L(pip(36, 2.5), ".-.- .-.- .-.- .-.-", level=.25)],
        r_mix=.15, d_time=E(250), d_mix=.25),
    prog("Broken Tape", [
        L(thud(-3, 220), "x... ..x. .... x...", level=.8, extra=.3), L(crumb("tape", 0, 80, .6, .5, 3), ".... x... .... x..L", level=.65),
        L(crumb("needle", 7, 20, .5, .9, 2), "x.x% x.x. x.x% x.K.", level=.55, pan=.65), L(crumb("tape", 12, 40, .1, .2, 2), "..?. .... ..?. ....", level=.45, send=.3),
        L(crumb("static", -12, 50, .3, .9, 3), ".... .... ...- ....", level=.45), L(pulsar(-12, 250, .35, .42), "x... .... ..x. ....", level=.5),
        L(crumb("keys", -12, 80, .7, .4, 3), ".... .... .... .V..", level=.45, send=.3), L(tick(12, .7), "...x .... ...x ....", level=.45)],
        swing=.35, crush=.25, d_time=E(400), d_mix=.35),
    prog("Eight Bit Dust", [
        L(thud(7, 100, .8, .3), "x... x..x ..x. x...", level=.75), L(dust(7, 50, .9, .1), ".... x... .... x...", level=.65),
        L(tick(12, .8, .2, 1), "x.x. x.x. x.x. xrxr", level=.45), L(pulsar(12, 70, .7, .5), "x..x ..x. .x.. x...", level=.55),
        L(pulsar(19, 70, .75, .5), "..x. .x.. ...x ..u.", level=.4, pan=.3), L(pip(24, 8, .9, 0), ".... .-.. .... -.-.", level=.4, pan=.7, send=.4),
        L(pulsar(0, 90, .5, .9), ".... .... .... ...a", level=.45), L(pip(12, 10, 1, .1), "x... .... x... ....", level=.4)],
        crush=.55, d_time=E(188), d_mix=.35),
    prog("Slow Orbit", [
        L(thud(-5, 400, .3, .8), "x....... ...x....", "1/8", level=.75), L(glass(-12, 500, .5, .45), "..x.. ..x..", "1/8", level=.45, send=.5, pan=.3),
        L(glass(-5, 400), "x...... ", "1/8", level=.4, send=.5, pan=.7), L(pip(0, 70, 0, 1), "x..x. ..", "1/8T", level=.4, send=.55),
        L(pip(7, 60, 0, 1), "..x.... x..", "1/8", level=.35, send=.6, pan=.75), L(dust(5, 380, .3, .9), "x............", "1/8", level=.35),
        L(crumb("bell", -5, 90, .4, .2, 4), "....... x....", "1/8", level=.35, send=.5), L(tick(16, .5, .8), "x-.x-.-", "1/16", level=.35, scatter=.3)],
        r_mix=.6, r_size=.8, d_time=E(1000), d_mix=.55, d_fb=.55),
    prog("Hail Machine", [
        L(thud(3, 110, .6), "x.x. ..x. x.x. ..x.", level=.78), L(tick(-10, 4, .2, 1), ".... X... .... X...", level=.75, send=.1),
        L(tick(18, .4, .6), "xxxxxxxxxxxxxxxx", "1/32", level=.42, scatter=.25), L(tick(26, .3, .7), "x.x.?.x.", "1/64", level=.3, pan=.8, scatter=.3),
        L(crumb("rice", 0, 8, .5, .9, 1), "x?x?x?x?x?x?x?x?", level=.4, pan=.2), L(dust(14, 30, .9, .1), ".... ..r. .... ..R.", level=.5),
        L(pip(-7, 30, .4), "...x .... .x.. ....", level=.45), L(glass(16, 30), ".... .... .... ..a.", level=.4, send=.3)],
        swing=.15, r_mix=.12),
    prog("Heartbeat", [
        L(thud(-7, 160, .4), "xo.. .... xo.. ....", level=.88), L(thud(5, 60, .5), ".... .... .... ..o.", level=.55),
        L(dust(-19, 120, .5, .8), ".... x... .... x...", level=.55, send=.2), L(tick(6, .9, .5), "..x. ..x. ..x. ..x.", level=.4, pan=.65),
        L(pip(-17, 90, 0, 1), "x... .... .... ....", level=.5, send=.3), L(glass(-7, 400), ".... .... x... ....", level=.35, send=.5),
        L(crumb("breath", -5, 100, .5, .3, 5), ".... .... ..x. ....", level=.4), L(crumb("paper", -7, 40, .7, .5, 2), ".?.. .?.. .?.. .?..", level=.35, pan=.25)],
        r_mix=.35, r_size=.5, d_time=E(600), d_mix=.3),
    prog("Spark Gap", [
        L(thud(0, 130, .9, .1), "x... .... x..x ....", level=.8), L(crumb("spark", -5, 80, .2, .2, 3), ".... x... .... x...", level=.7),
        L(crumb("spark", 12, 15, .5, .8, 1), "x.xx .x.x x.xx .xr.", level=.55, pan=.7), L(pulsar(31, 40, .8, .25, .3), "..x. .... ..x. ....", level=.45, pan=.2),
        L(pulsar(7, 150, .6, .15), ".... .... .... x...", level=.45, send=.3), L(tick(34, .2, .9), "-.-- -.-- -.-- -.--", level=.35, scatter=.4),
        L(crumb("filings", 7, 30, .4, .7, 3), ".... ..x. .... ..a.", level=.45), L(pip(33, 5), "...- .... ...- ....", level=.3, send=.4)],
        d_time=E(166), d_mix=.45, d_fb=.45),
    prog("Poly Seven", [
        L(thud(0, 170), "x..x...", level=.8), L(tick(-4, 2.5, .5, .8), "....x", "1/8", level=.65),
        L(tick(17, .5), "x.x", level=.45, pan=.7), L(pip(7, 16), "x....", level=.5, pan=.25, send=.3),
        L(pip(14, 16), "x......", level=.45, pan=.75, send=.3), L(pulsar(5, 90, .55), "x.........", level=.45),
        L(glass(9, 80), "x..........", level=.4, send=.4), L(crumb("wood", 0, 30, .4, .3, 1), "x............", level=.5, pan=.4)],
        d_time=E(375), d_mix=.35),
    prog("Triplet Sand", [
        L(thud(-2, 190), "x..... ..x... ", "1/16T", level=.8), L(dust(-2, 70, .7), "...x.....x..", "1/8T", level=.65),
        L(crumb("gravel", 12, 12, .2, .7, 1), "x.xx.xx.xx.x", "1/16T", level=.55, pan=.65), L(crumb("rice", -5, 20, .5, .5, 2), "..x..?", "1/16T", level=.45, pan=.3),
        L(pip(16, 10), ".....-..-", "1/8T", level=.4, send=.4), L(tick(22, .4), "x-----", "1/16T", level=.4),
        L(glass(-3, 60), "...x.......x", "1/16T", level=.4, send=.3), L(crumb("moth", 7, 40, .5, .5, 2), "x...........", "1/8T", level=.4)],
        swing=0, r_mix=.25, d_time=E(333), d_mix=.3),
    prog("Deep Bench", [
        L(thud(-12, 450, .4, .7), "x... .... ..x. ....", level=.82), L(thud(0, 80, .7), ".... x... .... x...", level=.6, extra=.4),
        L(dust(-24, 160, .4, 1), ".... x... .... x...", level=.55), L(tick(3, .6), "..x. ..x. ..x. ..x%", level=.4, pan=.6),
        L(pulsar(-7, 400, .3, .5), "x... .... .... .x..", level=.6), L(pip(-24, 90, .2, .8), ".... ..x. .... ....", level=.55),
        L(crumb("static", -24, 100, .2, .3, 3), ".... .... .... x...", level=.35), L(glass(-19, 200, .8), ".... .... .... ..%.", level=.4, send=.35)],
        r_mix=.3, d_time=E(450), d_mix=.3),
    prog("Morse Code", [
        L(pip(19, 25, 0, 0), "x.x. xx.x .x.. ....", level=.6), L(pip(19, 60, 0, 0), ".... .... .... x...", level=.55),
        L(tick(12, .3, .9, 0), "x... x... x... x...", level=.5), L(thud(0, 120, .35), "x... .... x... ....", level=.78),
        L(pip(31, 4), "..-- ..-- ..-- ..--", level=.3, pan=.8, send=.4), L(crumb("static", 5, 30, .6, .8, 2), ".... x... .... x...", level=.5),
        L(pulsar(19, 40, .6, .5, .4), ".... ..xx .... ...x", level=.4, pan=.25, send=.35), L(dust(20, 250, .25, .1), "x... .... .... ....", level=.3)],
        d_time=E(375), d_mix=.45, r_mix=.2),
    prog("Paper Birds", [
        L(thud(2, 160, .5), "x... ..x. ..x. ....", level=.72), L(crumb("paper", 0, 60, .2, .6, 3), ".... x... .... x...", level=.7),
        L(crumb("paper", 12, 14, .7, .9, 1), "x.x. x.x. x.x. x.xr", level=.5, pan=.3), L(pip(21, 20, 0, 1), "..x. ...- ..f. ....", level=.4, send=.45, pan=.7),
        L(pip(26, 14, 0, 1), ".... .x.. .... .t.-", level=.35, send=.45), L(glass(14, 100), "x... .... .... ....", level=.35, send=.4),
        L(crumb("breath", 7, 60, .3, .5, 3), ".... .... x... ....", level=.35), L(tick(20, .4, .5), ".?.? .?.? .?.? .?.?", level=.3, pan=.8)],
        swing=.3, r_mix=.35, d_time=E(300), d_mix=.35),
    prog("Geiger", [
        L(tick(16, .25, .6, .1), "x-?.-x-.?-x.-?x-", "1/32", level=.55, scatter=.3), L(tick(5, .5, .7, .2), "-.?..-..x...-...", level=.55, pan=.3, scatter=.4),
        L(tick(28, .2, .8), "?.-?..-.?..-", "1/64", level=.4, pan=.8, scatter=.5), L(thud(-5, 250, .3), "x... .... .... ....", level=.78),
        L(dust(0, 200, .15, .1), ".... x... .... ....", level=.55, send=.3), L(pip(38, 2.5), ".... .... ?... ....", level=.35, send=.5),
        L(crumb("filings", -7, 80, .2, .4, 4), ".... .... .... x...", level=.4), L(glass(29, 300, .2), ".... .... .... ..-.", level=.3, send=.5)],
        r_mix=.3, d_time=E(90), d_mix=.3, d_fb=.6),
    prog("Comb Field", [
        L(thud(0, 140), "x... x... x... x..x", level=.72), L(tick(0, 1.0, .2, 1), ".... x... .... x...", level=.7, send=.9),
        L(tick(24, .3), "..x. ..x. ..x. ..x.", level=.5, send=.7), L(pip(-12, 8), "x..x ..x. ...x ..x.", level=.5, send=.8),
        L(dust(12, 25, .9, .1), ".x.. .... .x.. ....", level=.45, send=1), L(tick(-19, 6, .2, 1), ".... .... ..x. ....", level=.45, send=1),
        L(glass(2, 20), ".... .x.. .... .x..", level=.4, send=.8), L(crumb("keys", 12, 10, .1, .9, 1), "-.-. -.-. -.-. -.-.", level=.4, send=.9)],
        d_time=E(9.1), d_fb=.85, d_mix=.45, r_mix=.1),
    prog("Lullaby Dots", [
        L(pip(0, 70, 0, 1), "x... ..x. .... x...", level=.6, send=.4), L(pip(4, 60, 0, 1), "..x. .... x... ....", level=.5, send=.45, pan=.35),
        L(pip(7, 60, 0, 1), ".... x... ..x. ..-.", level=.5, send=.45, pan=.65), L(pip(12, 45, 0, 1), ".... .... .... .x.x", level=.4, send=.55),
        L(thud(-12, 300, .15), "x... .... x... ....", level=.6), L(crumb("needle", -5, 90, .3, .5, 3), "x... .... .... ....", level=.3),
        L(glass(24, 150, .1), "...- .... ...- ....", level=.25, send=.6, pan=.8), L(crumb("rice", 12, 30, .4, .5, 2), "..-. ..-. ..-. ..-.", level=.3, pan=.2)],
        swing=.2, r_mix=.5, r_size=.6, d_time=E(500), d_mix=.45),
    prog("Stutter Press", [
        L(thud(0, 190), "x... ..R. x... ....", level=.8), L(crumb("gravel", -5, 40, .7, .2, 2), ".... x... .... x.a.", level=.7),
        L(tick(15, .5), "x.r. x.T. x.r. R.a.", level=.5, pan=.65), L(crumb("sines", 7, 25, .1, 0, 1), "...z .... .... ....", level=.5, send=.3),
        L(pulsar(10, 100, .55), ".... .... ..R. ....", level=.45, pan=.3), L(pip(14, 20, .3), ".... .a.. .... ....", level=.45, send=.3),
        L(glass(0, 70), ".... .... .... .z..", level=.4), L(crumb("keys", -7, 60, .2, .3, 2), "x... .... .... ....", level=.4)],
        swing=.1, d_time=E(250), d_mix=.3),
    prog("Cold Store", [
        L(thud(-4, 240, .25), "x... .... x... ..x.", level=.78), L(glass(-2, 40, .9, .9), ".... x... .... x...", level=.65, send=.25),
        L(glass(26, 15), "x.x. x.x. x.x. x.x.", level=.45, pan=.7), L(glass(31, 60), "...x .... .-.. ....", level=.35, pan=.25, send=.5),
        L(pip(33, 40, 0, 1), ".... .... x... ....", level=.3, send=.6), L(crumb("beads", -12, 80, .3, .4, 4), ".... .... .... x...", level=.45, send=.4),
        L(dust(24, 300, .2, .1), "x... .... .... ....", level=.3, send=.4), L(tick(31, .2, .9, 0), "-xx- -xx- -xx- -xx-", level=.3, scatter=.2)],
        r_mix=.4, r_size=.75, d_time=E(430), d_mix=.4),
    prog("Ant March", [
        L(tick(-12, 1.2, .5, .4), "x.x. x.x. x.x. x.x.", level=.75), L(tick(-5, 1.0, .5, .4), ".x.x .x.x .x.x .x.x", level=.6),
        L(crumb("wood", 12, 8, .3, .8, 1), "xx?x xx?x xx?x xx?x", "1/32", level=.45, pan=.3), L(crumb("wood", -12, 30, .5, .1, 1), "x... .... x... ....", level=.7),
        L(thud(7, 60, .6), "x... x... x... x...", level=.65), L(pip(2, 6), "..-. ..-. ..-. ..-.", level=.35, pan=.75),
        L(crumb("gravel", 7, 15, .1, .9, 2), ".... x... .... x..r", level=.5), L(crumb("filings", 0, 100, .5, .2, 6), ".... .... .... ..x.", level=.4)],
        swing=.15, r_mix=.1, d_mix=.2, d_time=E(125)),
    prog("Ghost Signal", [
        L(thud(-7, 350, .5, .9), "x... .... .... ..x.", level=.75), L(pulsar(-2, 600, .4, .7, .2), "x... .... .... ....", level=.5, send=.35),
        L(pulsar(14, 300, .6, .3, .4), ".... .... x... ....", level=.4, send=.45, pan=.7), L(crumb("static", -7, 30, .4, .9, 3), "..?. ..?. ..?. ..?.", level=.4, pan=.25),
        L(dust(-7, 90, .5), ".... x... .... x...", level=.55, send=.3), L(pip(17, 80, .6, 1), ".... .... .... -...", level=.35, send=.6),
        L(crumb("sines", -12, 90, .6, .6, 4), ".... .... ..x. ....", level=.4), L(tick(9, .8), "x.-. x.-. x.-. x.-.", level=.35)],
        r_mix=.55, r_size=.7, d_time=E(666), d_mix=.55, d_fb=.55),
    prog("Small Parade", [
        L(thud(2, 130, .5), "x... x... x... x...", level=.8), L(dust(10, 45, .85, .15), "..r. x.ox ..r. x.R.", level=.65),
        L(tick(19, .5, .5), "..x. ..x. ..x. ..x.", level=.55, pan=.65), L(crumb("keys", 7, 18, .6, .2, 1), "x.x. .x.x x.x. .x..", level=.45, pan=.3),
        L(pip(12, 30, .5, .3), ".... .... .... x.f.", level=.45, send=.25), L(pip(19, 30, .5, .3), ".... ..x. .... .u..", level=.4, pan=.75, send=.25),
        L(glass(12, 50), "x... .... .... ....", level=.35), L(crumb("beads", 0, 25, .5, .5, 2), ".... ...x .... ...x", level=.4)],
        swing=.4, r_mix=.15, d_time=E(250), d_mix=.2),
    prog("Empty Room", [
        L(thud(-2, 200, .3), "x....... ........", level=.75, send=.3), L(tick(-2, 2.5, .6, .7), "........ x.......", level=.7, send=.8),
        L(pip(9, 18), "...x....... ", level=.5, send=.9, pan=.25), L(crumb("wood", 2, 25, .6, .2, 1), ".....x....-", level=.55, send=.9, pan=.75),
        L(glass(5, 180), ".........x....... ", level=.4, send=.8), L(crumb("drops", 0, 40, .5, .5, 1), "..-......", level=.45, send=.9),
        L(tick(22, .3), "x.......-.....", level=.4, send=.7), L(dust(2, 120, .4), ".......-.....", level=.35, send=.6)],
        r_mix=.8, r_size=.85, d_time=E(470), d_mix=.55, d_fb=.5),
    prog("Wire Loom", [
        L(pulsar(-12, 90, .35), "x.x. ..x. x... x.x.", level=.7), L(pulsar(-12, 90, .5), ".... x... ...x ....", level=.55),
        L(pulsar(0, 60, .6, .5, .1), "..x. .x.. ..x. .x..", level=.45, pan=.3, send=.2), L(pulsar(7, 60, .7, .5), "...x .... .x.. ..x.", level=.4, pan=.7, send=.3),
        L(thud(0, 100, .6), "x... x... x... x...", level=.72), L(tick(11, .6), "..x. ..x. ..x. ..x.", level=.5),
        L(pulsar(19, 200, .8, .65), ".... .... .... x...", level=.35, send=.5), L(crumb("tape", 7, 12, .5, .5, 1), "x?x? x?x? x?x? x?x?", level=.35, pan=.6)],
        swing=.2, d_time=E(375), d_mix=.35),
    prog("Snow Count", [
        L(thud(0, 150, .2), "x... .... x... ....", level=.7), L(dust(19, 60, .5, .05), ".... x... .... x...", level=.55, send=.3),
        L(crumb("paper", 19, 4, .5, 1, 1), "x?-x?-x?-x?-x?-x", "1/32", level=.45, scatter=.4), L(glass(21, 60, .2), "x... ..x. .... ....", level=.3, pan=.3, send=.55),
        L(glass(28, 60, .2), ".... .... ..x. ...?", level=.3, pan=.7, send=.55), L(pip(2, 90, 0, 1), "x... .... .... ....", level=.45, send=.3),
        L(tick(33, .15, .9, 0), "..-- ..-- ..-- ..--", level=.3), L(crumb("breath", 14, 50, .1, .6, 3), ".... .... .... ?...", level=.35)],
        r_mix=.5, r_size=.65, d_time=E(375), d_mix=.35),
    prog("Init Specks", [
        L(thud(0, 180), "x... x... x... x...", level=.8), L(dust(0, 80, .6), ".... x... .... x...", level=.65),
        L(tick(14, .6), "..x. ..x. ..x. ..x.", level=.55), L(pip(7, 14), "................", level=.55),
        L(pulsar(0, 150, .5), "................", level=.55), L(glass(0, 90), "................", level=.5),
        L(crumb("paper"), "................", level=.6), L(crumb("beads"), "................", level=.6)],
        d_mix=.5),
]
assert [p[0] for p in PROGRAMS] == spec.PATTERNS
assert len(PROGRAMS) >= 30 and len({p[0] for p in PROGRAMS}) == len(PROGRAMS)


def gains():
    f = ROOT / "tools" / "gains.json"
    return json.loads(f.read_text()) if f.exists() else {}


def build():
    g = gains()
    base = [float(p[3]) for p in spec.P]          # plain values: a choice is its index
    base[spec.INDEX["volume"]] = 0.0              # dB
    out, pats = [], []

    def put(v, ident, plain):
        i = spec.INDEX[ident]
        v[i] = float(plain)

    for name, lanes, glob in PROGRAMS:
        v = list(base)
        for k, x in glob.items():
            put(v, k, x)
        pat = []
        for l, (sound, pattern, rate) in enumerate(lanes):
            put(v, "l%d_crumb" % (l + 1), l)
            for k, x in sound.items():
                put(v, "l%d_%s" % (l + 1, k), x)
            steps = []
            for i in range(16):
                m = MARK[pattern[i]] if i < len(pattern) else None
                s = dict(BASE)
                if m is not None:
                    s.update(m)
                    s["on"] = 1
                steps.append([s[k] for k in ("on", "vel", "chance", "retrig", "ramp", "pitch", "loop", "lpitch")])
            pat.append(steps)
            put(v, "l%d_len" % (l + 1), max(1, min(16, len(pattern))) - 1)
            put(v, "l%d_rate" % (l + 1), spec.RATES.index(rate))
        put(v, "trim", .5 + g.get(name, 0.0) / 36.0)
        for k in spec.P[spec.INDEX["e_src"]:spec.INDEX["e_src"] + 13]:          # the editor shows lane 1
            v[spec.INDEX[k[0]]] = v[spec.INDEX["l1_" + k[0][2:]]]
        v[spec.INDEX["e_len"]] = v[spec.INDEX["l1_len"]]
        v[spec.INDEX["e_rate"]] = v[spec.INDEX["l1_rate"]]
        put(v, "pattern", len(out))
        for s in range(16):
            st = pat[0][s]
            v[spec.INDEX["s%d" % (s + 1)]] = float(st[0])
            v[spec.INDEX["bar%d" % (s + 1)]] = .03 + .97 * (st[1] - 1) / 126 if st[0] else 0.0
            glow = 4 if not st[0] else 0 if st[2] >= 88 else 1 if st[2] >= 63 else 2 if st[2] >= 38 else 3
            v[spec.INDEX["glow%d" % (s + 1)]] = float(glow)
        st = pat[0][0]
        for k, x in (("st_vel", (st[1] - 1) / 126), ("st_chance", st[2] / 100), ("st_retrig", st[3]), ("st_ramp", st[4] / 200),
                     ("st_pitch", st[5] / 48), ("st_loop", st[6]), ("st_lpitch", st[7] / 24)):
            v[spec.INDEX[k]] = float(x)
        ln = len(lanes[0][1])
        put(v, "eu_steps", max(1, min(16, ln)) - 1)
        put(v, "eu_hits", min(sum(s[0] for s in pat[0]), ln))
        out.append(v)
        pats.append(pat)
    return out, pats


def main():
    values, pats = build()
    o = ["// sz_programs.h - written by tools/programs.py; do not edit.", "#pragma once", "", '#include "sz_params.h"',
         "#include <cstdint>", "", "namespace sz {", "", "static constexpr int kNumPrograms = %d;" % len(PROGRAMS),
         "static const char* const kProgramNames[kNumPrograms] = {%s};" % ", ".join('"%s"' % p[0] for p in PROGRAMS),
         "static const float kPrograms[kNumPrograms][kNumParams] = {"]
    o += ["    {%s}," % ",".join("%.5ff" % x for x in v) for v in values]
    o += ["};", "// per step: on, velocity, chance, retrig, ramp, pitch, loop, loop pitch",
          "static const uint8_t kPatterns[kNumPrograms][8][16][8] = {"]
    for pat in pats:
        o.append("    {%s}," % ",".join("{%s}" % ",".join("{%s}" % ",".join(map(str, s)) for s in lane) for lane in pat))
    o += ["};", "", "} // namespace sz", ""]
    (ROOT / "src" / "sz_programs.h").write_text("\n".join(o), encoding="utf-8", newline="\n")
    print(len(PROGRAMS), "programs")


if __name__ == "__main__":
    main()
