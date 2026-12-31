"""Where everything sits on the five pages (1280 x 628, seen straight down). bake.py renders it, make_skin.py places
the live parts on it. MIT, (c) 2026 GreasyCratez."""
import math

PAGES = ("lens", "steps", "lane", "files", "fx")
PLATE = (12, 8, 1256, 612)                      # the anodised slab on the desk
LANE_COL = [(214, 236, 255), (120, 235, 190), (200, 235, 90), (255, 160, 70), (255, 110, 90), (255, 130, 195), (176, 140, 255), (90, 175, 255)]

# the lens
LENS = (219, 290, 188)
RING0, RING_STEP = 42, 15.5                     # radius of lane 1's ring and the gap between rings

# step keys along the bottom of LENS, STEPS and LANE
KEY_X = [36 + 76 * i for i in range(16)]
KEY_Y, KEY_W, KEY_H = 524, 66, 54
LAMP_Y = 512
NUM_Y = 598


def speck_xy(lane, step):
    cx, cy, _ = LENS
    r = RING0 + RING_STEP * lane
    a = math.tau * step / 16.0
    return cx + r * math.sin(a), cy - r * math.cos(a)


def page(name):
    k, w, keys, slides, texts, panels, extra = [], [], [], [], [], [], {}

    def knob(param, cx, cy, d, title=None, tx=None, ty=None, wx=None, wy=None, ww=76, wh=36, show=None):
        k.append(dict(param=param, cx=cx, cy=cy, d=d, title=(title.upper(), tx if tx is not None else cx, ty) if title else None))
        if title:
            texts.append(dict(t=title, x=tx if tx is not None else cx, y=ty, s=22))
        if wy is not None:
            win = dict(param=param, cx=wx if wx is not None else cx, cy=wy, w=ww, h=wh, knob=param)
            if show:
                win["show"] = show                     # the window reads another (display-only) parameter
            w.append(win)

    def side(param, x0, cy, title, ww=118, show=None):   # the house cell: knob left, name over its window on the right
        knob(param, x0 + 32, cy, 52, title, tx=x0 + 72 + ww // 2, ty=cy - 20, wx=x0 + 72 + ww // 2, wy=cy + 15, ww=ww, show=show)

    def key(param, cx, cy, off, on, title=None, tx=None, ty=None, kw=88, kh=50, momentary=False):
        tx = cx if tx is None else tx
        keys.append(dict(param=param, cx=cx, cy=cy, w=kw, h=kh, off=off, on=on, momentary=momentary,
                         title=(title.upper(), tx, ty) if title else None))
        if title:
            texts.append(dict(t=title, x=tx, y=ty, s=22))

    def sidekey(param, x0, cy, off, on, title, ww=118, **kw):
        key(param, x0 + 72 + ww // 2, cy + 18, off, on, title, ty=cy - 20, kw=ww, **kw)

    def head(t, x, y, wd):                              # a printed section heading with its fine line
        panels.append(dict(kind="head", t=t, x=x, y=y, w=wd))

    def stepkeys():
        for i, x in enumerate(KEY_X):
            keys.append(dict(param="s%d" % (i + 1), cx=x + KEY_W / 2, cy=KEY_Y + KEY_H / 2, w=KEY_W, h=KEY_H, step=i))
            if i % 4 == 0:
                texts.append(dict(t=str(i + 1), x=x + KEY_W / 2, y=NUM_Y, s=22))

    if name == "lens":
        panels.append(dict(kind="nameplate", x=34, y=24, w=372, h=58))
        extra["lens"] = LENS
        for l in range(8):
            x0 = 846 if l < 4 else 1050
            cy = 90 + 112 * (l % 4)
            slides.append(dict(lane=l, x=x0, y=cy - 28, w=112, h=100))
            knob("l%d_level" % (l + 1), x0 + 152, cy, 50, wy=cy + 54, ww=76)
        for x0 in (846, 1050):
            texts.append(dict(t="level", x=x0 + 152, y=40, s=22, col=0 if x0 == 846 else 1))
        for r, p in enumerate(("shrink", "chance", "chaos", "freeze")):
            cy = 88 + 116 * r
            knob(p, 472, cy, 88, p, tx=580, ty=cy - 22, wx=580, wy=cy + 16, ww=96)
        for p, cy in (("volume", 90), ("swing", 192)):
            knob(p, 680, cy, 48, p, tx=774, ty=cy - 20, wx=774, wy=cy + 14, ww=108)
        knob("pattern", 680, 292, 48, "pattern", tx=774, ty=292, wx=740, wy=344, ww=176)
        key("play", 774, 426, "OFF", "ON", "play", tx=680, ty=426, kw=100)
        stepkeys()
    elif name == "steps":
        for r in range(2):
            y = 190 + r * 264
            for i in range(8):
                s, x = r * 8 + i, 36 + 76 * i
                keys.append(dict(param="s%d" % (s + 1), cx=x + KEY_W / 2, cy=y + KEY_H / 2, w=KEY_W, h=KEY_H, step=s))
                panels.append(dict(kind="groove", x=x + 4, y=y - 164, w=58, h=142))
                texts.append(dict(t=str(s + 1), x=x + KEY_W / 2, y=y + 72, s=22))
        head("step", 660, 34, 380)
        head("lane", 1060, 34, 188)
        for c, col in enumerate(((("st_vel", "velocity"), ("st_chance", "chance"), ("st_retrig", "retrig"), ("st_ramp", "ramp")),
                                 (("st_pitch", "pitch"), ("st_loop", "loop"), ("st_lpitch", "bend"), ("e_len", "length")),
                                 (("pick", "step"), ("lane", "lane"), ("show", "bars"), ("e_rate", "rate")))):
            for r, (p, t) in enumerate(col):
                side(p, 652 + c * 202, (88, 228, 368, 508)[r], t)
        panels.append(dict(kind="rule", x=644, y=30, w=2, h=556))
        texts.append(dict(t="tap a key: on or off, the knobs follow it", x=338, y=578, s=22))
    elif name == "lane":
        cols = (32, 276, 520, 764, 1008)
        rows = (100, 204, 308, 412)
        head("sound", 40, 36, 440)
        head("mix", 528, 36, 196)
        head("euclid", 772, 36, 196)
        head("lane", 1016, 36, 220)
        for c, col in enumerate((("src", "pitch", "size", "tone"), ("shape", "extra", "scatter", "rev"), ("level", "pan", "send"))):
            for r, p in enumerate(col):
                side("e_" + p, cols[c], rows[r], {"src": "source", "rev": "reverse"}.get(p, p), ww=140)
        sidekey("e_snap", cols[2], rows[3], "OFF", "ON", "slice", ww=140)
        side("eu_steps", cols[3], rows[0], "steps", ww=140)
        side("eu_hits", cols[3], rows[1], "hits", ww=140)
        side("eu_rot", cols[3], rows[2], "rotate", ww=140)
        sidekey("dice", cols[3], rows[3], "ROLL", "ROLL", "dice", ww=140, momentary=True)
        side("lane", cols[4], rows[0], "lane", ww=140)
        side("e_len", cols[4], rows[1], "length", ww=140)
        sidekey("mutate", cols[4], rows[2], "NUDGE", "NUDGE", "mutate", ww=140, momentary=True)
        sidekey("undo", cols[4], rows[3], "BACK", "BACK", "undo", ww=140, momentary=True)
        stepkeys()
    elif name == "files":
        head("load into", 40, 36, 194)
        for l in range(8):
            y0 = 58 + l * 67
            keys.append(dict(param="lane", cx=63, cy=y0 + 29, w=54, h=58, off=str(l + 1), on=str(l + 1), radio=(l, 8), lane=l))
            slides.append(dict(lane=l, x=100, y=y0, w=134, h=58))
        head("tap a folder, then a wav file", 266, 36, 562)
        w.append(dict(text="br_where", cx=546, cy=80, w=568, h=44))
        for r in range(8):                                  # down the left side, then the right
            w.append(dict(text="br_n%d" % (r + 1), hit="br_%d" % (r + 1), cx=402 + 288 * (r // 4), cy=153 + 93 * (r % 4), w=280, h=80))
        for i, (p, t) in enumerate((("br_up", "UP"), ("rescan", "DRIVES"), ("br_prev", "< PAGE"), ("br_next", "PAGE >"))):
            keys.append(dict(param=p, cx=331 + 143.5 * i, cy=548, w=136, h=68, off=t, on=t, momentary=False, tap=True))
        rows = (98, 218, 338, 458)
        head("crumb", 860, 36, 184)
        head("grain", 1062, 36, 184)
        side("e_crumb", 852, rows[0], "crumb")
        side("e_file", 852, rows[1], "file")
        side("e_tone", 852, rows[2], "position", show="fpos")
        sidekey("e_snap", 852, rows[3], "OFF", "ON", "slice")
        side("e_size", 1054, rows[0], "size")
        side("e_shape", 1054, rows[1], "jitter", show="fjit")
        side("e_extra", 1054, rows[2], "grains", show="fgr")
        side("e_rev", 1054, rows[3], "reverse", show="frev")
        panels.append(dict(kind="rule", x=246, y=30, w=2, h=560))
        panels.append(dict(kind="rule", x=842, y=30, w=2, h=560))
    else:
        rows = (100, 214, 328, 442)
        head("echo", 52, 36, 200)
        head("room", 308, 36, 200)
        head("groove", 564, 36, 200)
        for c, col in enumerate(((("d_time", "time"), ("d_fb", "feedback"), ("d_mix", "echo"), ("lowcut", "low cut")),
                                 (("r_mix", "room"), ("r_size", "size"), ("crush", "crush"), ("volume", "volume")),
                                 (("swing", "swing"), ("shrink", "shrink"), ("chaos", "chaos")))):
            for r, (p, t) in enumerate(col):
                side(p, 44 + c * 256, rows[r], t, ww=140)
        sidekey("play", 556, rows[3], "OFF", "ON", "play", ww=140)
        key("lens", 1045, 452, "OFF", "ON", "lens lights", ty=410, kw=100)
        extra["lens"] = (1045, 210, 172)
        panels.append(dict(kind="nameplate", x=859, y=522, w=372, h=58))
    return dict(knobs=k, windows=w, keys=keys, slides=slides, texts=texts, panels=panels, **extra)
