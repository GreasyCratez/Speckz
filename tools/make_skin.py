#!/usr/bin/env python3
"""Speckz skin: the Plugin Skins folder (TUI.json, Q-Links.json, every PNG) from the baked pages in tools/chassis/.
The bake (tools/bake_all.py, needs Blender) holds the materials and light; this adds the flat ink lettering, the etched
lens, the knob pointers, the lit keys and slides and the specks.
Usage:  make_skin.py <build/params.json> <out skins dir>      MIT, (c) 2026 GreasyCratez."""
import json
import math
import os
import random
import shutil
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    knob_overlay_data, overlay_component)
import gc_mark  # noqa: E402
import layout   # noqa: E402
import spec     # noqa: E402

JURA = os.path.join(HERE, "fonts", "Jura-VF.ttf")
BOLD = os.path.join(HERE, "fonts", "TitilliumWeb-Bold.ttf")
INK = (232, 239, 247)          # the white-filled engraving
SOFT = (178, 204, 240)         # section headings
DARK = (16, 22, 30)
P = spec.INDEX
BGC = "ff26303e"
R = "%d %d %d %d"
S = 4                          # supersampling

COLUMNS = {
    "lens": [["shrink", "chance", "chaos", "freeze"], ["volume", "swing", "pattern", "play"],
             ["l1_level", "l2_level", "l3_level", "l4_level"], ["l5_level", "l6_level", "l7_level", "l8_level"]],
    "steps": [["st_vel", "st_chance", "st_retrig", "st_ramp"], ["st_pitch", "st_loop", "st_lpitch", "e_len"], ["pick", "lane", "show", "e_rate"]],
    "lane": [["e_src", "e_pitch", "e_size", "e_tone"], ["e_shape", "e_extra", "e_scatter", "e_rev"],
             ["e_level", "e_pan", "e_send", "e_snap"], ["eu_steps", "eu_hits", "eu_rot", "dice"]],
    "files": [["e_crumb", "e_file", "e_tone", "e_snap"], ["e_size", "e_shape", "e_extra", "e_rev"]],
    "fx": [["d_time", "d_fb", "d_mix", "lowcut"], ["r_mix", "r_size", "crush", "volume"], ["swing", "shrink", "chaos", "play"]],
}
TABS = {"lens": "LENS", "steps": "STEPS", "lane": "LANE", "files": "FILES", "fx": "FX"}


def H(p):
    return "Parameter %d" % P[p]


def choices(p):
    k = spec.P[P[p]]
    return k[4] if k[2] == spec.C else None


def font(size, weight="Bold"):
    f = ImageFont.truetype(JURA, int(size * S))
    f.set_variation_by_name(weight)
    return f


def lettering(im, x, y, text, size, col=INK, track=1.6, weight="Bold", anchor="m"):
    """flat ink, wide spaced capitals, centred on x, y (anchor "l": starting at x)"""
    f = font(size, weight)
    ws = [f.getlength(c) for c in text]
    tot = sum(ws) + track * S * (len(text) - 1)
    w, h = int(tot) + 8 * S, int(size * S * 1.6)
    g = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(g)
    cx = 4 * S
    for c, cw in zip(text, ws):
        d.text((cx, h / 2 + size * S * .36), c, font=f, fill=255, anchor="ls", stroke_width=1)
        cx += cw + track * S
    g = g.resize((w // S, h // S), Image.LANCZOS)
    ink = Image.new("RGBA", g.size, col + (255,))
    ink.putalpha(g)
    left = x - g.width / 2 if anchor == "m" else x - 4
    im.alpha_composite(ink, (int(round(left)), int(round(y - g.height / 2))))
    return (left, y - size * .4, left + g.width, y + size * .4)


def canvas(w, h):
    im = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
    return im, ImageDraw.Draw(im)


def down(im):
    return im.resize((im.width // S, im.height // S), Image.LANCZOS)


def lens_art(im, cx, cy, r, demo=False):
    """etched rings and ticks on the stage, the lane colours at their ends, and the glass: one crisp crescent"""
    n = int(r * 2)
    c, d = canvas(n, n)
    m = n * S / 2
    k = r / 188.0
    circ = lambda rr, **kw: d.ellipse([m - rr * S, m - rr * S, m + rr * S, m + rr * S], **kw)  # noqa: E731
    for l in range(8):
        rr = (layout.RING0 + layout.RING_STEP * l) * k
        circ(rr, outline=(150, 175, 205, 58), width=S)
        col = layout.LANE_COL[l]
        d.ellipse([m - 3 * S, m - (rr + 3) * S, m + 3 * S, m - (rr - 3) * S], fill=col + (200,))
    for s in range(16):
        a = math.tau * s / 16
        big = s % 4 == 0
        r0, r1 = (layout.RING0 - 14) * k, (layout.RING0 + 7 * layout.RING_STEP + 8) * k
        d.line([(m + r0 * math.sin(a) * S, m - r0 * math.cos(a) * S), (m + r1 * math.sin(a) * S, m - r1 * math.cos(a) * S)],
               fill=(150, 175, 205, 46 if big else 18), width=S)
    circ(9 * k, outline=(170, 195, 225, 120), width=S)
    rng = random.Random(11)                                 # the dust that lies on the stage
    for i in range(230):
        rr, a = (16 + 140 * math.sqrt(rng.random())) * k, rng.random() * math.tau
        x, y, q = m + rr * math.sin(a) * S, m - rr * math.cos(a) * S, rng.choice((.6, .8, 1.0, 1.0, 1.5, 2.2)) * k
        col = layout.LANE_COL[rng.randrange(8)] if i % 3 == 0 else (190, 215, 245)
        d.ellipse([x - q * S, y - q * S, x + q * S, y + q * S], fill=col + (rng.randrange(50, 130),))
    soft = Image.new("RGBA", c.size, (0, 0, 0, 0))          # the specimen: a few resting particles, soft and faint
    core = Image.new("RGBA", c.size, (0, 0, 0, 0))
    g, h = ImageDraw.Draw(soft), ImageDraw.Draw(core)
    for i, (ax, ay, spread, count) in enumerate(((-.36, .28, .14, 11), (.30, -.22, .11, 8), (.34, .38, .09, 6), (-.28, -.40, .08, 4))):
        for j in range(count):
            x, y = m + (ax + rng.gauss(0, spread)) * r * S * .9, m + (ay + rng.gauss(0, spread)) * r * S * .9
            if math.hypot(x - m, y - m) > (r - 34) * S:
                continue
            q, col = rng.uniform(1.6, 4.6) * k, layout.LANE_COL[(i * 3 + j % 3) % 8]
            g.ellipse([x - 2.4 * q * S, y - 2.4 * q * S, x + 2.4 * q * S, y + 2.4 * q * S], fill=col + (64,))
            h.ellipse([x - q * S, y - q * S, x + q * S, y + q * S], fill=col + (125,))
            h.ellipse([x - .45 * q * S, y - .55 * q * S, x + .15 * q * S, y + .05 * q * S], fill=(255, 255, 255, 150))
    c.alpha_composite(soft.filter(ImageFilter.GaussianBlur(3.5 * S)))
    c.alpha_composite(core)
    d = ImageDraw.Draw(c)
    if demo:
        for l, steps in enumerate(((0, 4, 8, 10), (4, 12), (0, 2, 5, 8, 10, 13), (3, 11), (6,), (9, 14), (1, 7), (15,))):
            rr = (layout.RING0 + layout.RING_STEP * l) * k
            for s in steps:
                a = math.tau * s / 16
                x, y = m + rr * math.sin(a) * S, m - rr * math.cos(a) * S
                d.ellipse([x - 6 * S, y - 6 * S, x + 6 * S, y + 6 * S], fill=layout.LANE_COL[l] + (235,))
    im.alpha_composite(down(c), (int(cx - n / 2), int(cy - n / 2)))
    glass = Image.new("RGBA", (n * S, n * S), (0, 0, 0, 0))
    for off, grow, alpha, blur in (((0, 0), -30, 120, 1.2), ((2, 3), -38, 46, 4.0)):
        a = Image.new("L", glass.size, 0)
        g = ImageDraw.Draw(a)
        rr = r + grow
        g.ellipse([m - rr * S, m - rr * S, m + rr * S, m + rr * S], fill=alpha)
        dx, dy = (11 + off[0]) * k * S, (13 + off[1]) * k * S
        g.ellipse([m - rr * S + dx, m - rr * S + dy, m + rr * S + dx, m + rr * S + dy], fill=0)
        a = a.filter(ImageFilter.GaussianBlur(blur * S))
        ink = Image.new("RGBA", glass.size, (215, 232, 255, 0))
        ink.putalpha(a)
        glass.alpha_composite(ink)
    a = Image.new("L", glass.size, 0)
    ImageDraw.Draw(a).ellipse([m + r * .30 * S, m + r * .46 * S, m + r * .56 * S, m + r * .60 * S], fill=30)
    ink = Image.new("RGBA", glass.size, (200, 225, 255, 0))
    ink.putalpha(a.rotate(-30, center=(m + r * .43 * S, m + r * .53 * S)).filter(ImageFilter.GaussianBlur(6 * S)))
    glass.alpha_composite(ink)
    im.alpha_composite(down(glass), (int(cx - n / 2), int(cy - n / 2)))


def speck(col, d=34):
    im, dr = canvas(d, d)
    m = d * S / 2
    dr.ellipse([m - 11 * S, m - 11 * S, m + 11 * S, m + 11 * S], fill=col + (150,))
    im = im.filter(ImageFilter.GaussianBlur(3.6 * S))
    dr = ImageDraw.Draw(im)
    dr.ellipse([m - 6 * S, m - 6 * S, m + 6 * S, m + 6 * S], fill=col + (255,))
    dr.ellipse([m - 2.6 * S, m - 3.4 * S, m + 1.2 * S, m + .4 * S], fill=(255, 255, 255, 255))
    return down(im)


def pointer_strip(d, frames=127):
    """one black engraved line, clean and straight, inside the cap"""
    out = Image.new("RGBA", (d, d * frames), (0, 0, 0, 0))
    big = d * S
    w = max(3.4, d * .075)
    for i in range(frames):
        a = math.radians(-140 + 280 * i / (frames - 1))
        im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        dr = ImageDraw.Draw(im)
        pts = [(big / 2 + rr * d * S * math.sin(a), big / 2 - rr * d * S * math.cos(a)) for rr in (.08, .33)]
        dr.line(pts, fill=(14, 18, 24, 255), width=int(w * S))
        for x, y in pts:
            dr.ellipse([x - w * S / 2, y - w * S / 2, x + w * S / 2, y + w * S / 2], fill=(14, 18, 24, 255))
        out.paste(down(im), (0, i * d))
    return out


def union(boxes):
    x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
    x1, y1 = max(b[0] + b[2] for b in boxes), max(b[1] + b[3] for b in boxes)
    return [int(x0), int(y0), int(math.ceil(x1 - x0)), int(math.ceil(y1 - y0))]


def title_box(t):
    w = font(22).getlength(t[0]) / S + 2.2 * (len(t[0]) - 1) + 4
    return (t[1] - w / 2, t[2] - 11, w, 22)


def key_box(k):
    """a key with its name: the touch area and what the Q-Link frame goes round"""
    boxes = [(k["cx"] - k["w"] / 2, k["cy"] - k["h"] / 2, k["w"], k["h"])]
    if k.get("title"):
        boxes.append(title_box(k["title"]))
    return union(boxes)


def cell_box(k, win):
    boxes = [(k["cx"] - k["d"] / 2 - 3, k["cy"] - k["d"] / 2 - 3, k["d"] + 6, k["d"] + 6)]
    if k.get("title"):
        boxes.append(title_box(k["title"]))
    if win:
        boxes.append((win["cx"] - win["w"] / 2, win["cy"] - win["h"] / 2, win["w"], win["h"]))
    return union(boxes)


def label_data(colour, height, just="horizontallyCentred"):
    return obj(("version", 1), ("textStyle", obj(("version", 1),
               ("font", obj(("version", 1), ("name", "Titillium Web"), ("style", "Bold" if height < 30 else "SemiBold"), ("height", float(height)))),
               ("colour", "ff%02x%02x%02x" % colour), ("justification", just + " verticallyCentred"), ("case", "Original"))),
               ("type", "Value"), ("handleName", "Data"))


class Skin:
    def __init__(self, out):
        self.out = out
        self.cells = {}
        self.assets = {}

    def save(self, name, im):
        if name not in self.assets:
            self.assets[name] = im
            im.save(os.path.join(self.out, name), optimize=True)
        return name

    def button(self, ident, p, on, off, box, idx=1, count=1, hold=False):
        data = obj(("version", 2), ("onImage", on), ("offImage", off), ("buttonId", idx), ("numButtonsInGroup", count),
                   ("handleName", "Data"), ("gestureBehaviour", "Hold" if hold else "Instant"))
        return entry(ident, "Button", data, R % tuple(box), "No", "Hide", "Always", remap=[("Data", H(p))])

    def strip(self, ident, p, name, frames, box, lane=None):
        data = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", name), ("numFrames", frames), ("handleName", "Data"))
        if lane is None:
            return entry(ident, "Image", data, R % tuple(box), "No", "Hide", "Always", remap=[("Data", H(p))])
        return entry(ident, "Image", data, R % tuple(box), "No", "Show", "Always", remap=[("Data", H(p))],     # only on lane's page
                     invalidating=["IndexedEnabling/%d/8/%s" % (lane, H("lane"))])

    def shown_at(self, ident, p, index, name, box):
        """a picture seen only while choice p is at `index`"""
        img = obj(("version", 2), ("imageType", "Regular"), ("colour", "0"), ("image", name))
        return entry(ident, "Image", img, R % tuple(box), "No", "Show", "Always",
                     invalidating=["IndexedEnabling/%d/%d/%s" % (index, len(choices(p)), H(p))])

    def label(self, ident, p, colour, height, box, just="horizontallyCentred"):
        return entry(ident, "Label", label_data(colour, height, just), R % tuple(box), "No", "Show", "Always", remap=[("Data", H(p))])

    def knob(self, page, k, win):
        box = cell_box(k, win)
        x, y, w, h = box
        d = k["d"]
        name = "%s %s" % (page, k["param"])
        strip = self.save("ptr_%d.png" % d, pointer_strip(d))
        kids = [entry("focus", "Focus", obj(("version", 1), ("backgroundColour", "18ffffff"), ("outlineColour", "ffffffff"),
                                             ("backgroundInset", 2.0), ("outlineThickness", 1.0)), "0 0 %d %d" % (w, h), "No", "Show", "WhenFocussed"),
                entry("knob", "Knob", knob_filmstrip_data(strip, 127), R % (k["cx"] - d // 2 - x, k["cy"] - d // 2 - y, d, d), "No", "Show", "Always")]
        if win and not win.get("show"):
            kids.append(entry("value", "Label", label_data((238, 243, 250), 26 if win["w"] > 150 else 30),
                              R % (win["cx"] - win["w"] // 2 - x, win["cy"] - win["h"] // 2 - y, win["w"], win["h"]), "No", "Show", "Always"))
        overlay = "knob overlay"                               # choice lists too: MenuOverlay is blank on the MPC
        acts = [action("Mouse Down", "Q-Link", "Data", ""), action("Double Click", "Show Overlay", "Data", overlay),
                action("Enter Pressed", "Show Overlay", "Data", overlay)]
        self.cells["cell " + name] = component_definition(acts, kids, "00000000")
        return entry(name, "cell " + name, obj(("version", 1), ("handleName", "Data")), R % tuple(box), "Yes", "Hide", "Always",
                     remap=[("Data", H(k["param"]))])


def key_art(a, b, k):
    """a key's two pictures cut from the two renders, with its word in flat ink"""
    x, y, w, h = int(k["cx"] - k["w"] / 2), int(k["cy"] - k["h"] / 2), k["w"], k["h"]
    box = (x, y, x + w, y + h)
    off, on = a.crop(box).convert("RGBA"), b.crop(box).convert("RGBA")
    if "off" in k:
        lettering(off, w / 2, h / 2, k["off"], 22 if not k.get("radio") else 28, INK)
        lettering(on, w / 2, h / 2, k["on"], 22 if not k.get("radio") else 28, DARK)
    return off, on, [x, y, w, h]


def lamp_spots(page):
    """the playing-step lamp above each step key, in step order"""
    return [(k["cx"], k["cy"] - k["h"] / 2 - 12) for k in sorted((k for k in page["keys"] if "step" in k), key=lambda k: k["step"])]


def page_art(name, page, a):
    """the baked page with everything that is ink"""
    bg = a.copy().convert("RGBA")
    px, py, pw, ph = layout.PLATE                          # a soft sheen across the anodising
    sheen = Image.new("L", (pw, ph), 0)
    ImageDraw.Draw(sheen).polygon([(pw * .30, 0), (pw * .52, 0), (pw * .30, ph), (pw * .08, ph)], fill=17)
    ImageDraw.Draw(sheen).polygon([(pw * .72, 0), (pw * .80, 0), (pw * .58, ph), (pw * .50, ph)], fill=11)
    sheen = sheen.filter(ImageFilter.GaussianBlur(46))
    bg.paste(Image.new("RGBA", (pw, ph), (190, 214, 255, 255)), (px, py), sheen)
    boxes = []
    for t in page["texts"]:
        boxes.append((t["t"], lettering(bg, t["x"], t["y"], t["t"].upper(), t["s"], INK, 2.2)))
    for p in page["panels"]:
        if p["kind"] == "head":
            box = lettering(bg, p["x"], p["y"], p["t"].upper(), 22, SOFT, 3.0, anchor="l")
            ImageDraw.Draw(bg).line([(box[2] + 8, p["y"] + 1), (p["x"] + p["w"], p["y"] + 1)], fill=(132, 156, 190, 255), width=1)
        if p["kind"] == "nameplate":
            cx, cy = p["x"] + p["w"] / 2, p["y"] + p["h"] / 2
            lettering(bg, p["x"] + 112, cy, "speckz", 40, DARK, 4.0)
            m = gc_mark.mask(112)
            gc_mark.stamp(bg, p["x"] + p["w"] - 140, cy - m.height / 2, 112, DARK)
    if not any(p["kind"] == "nameplate" for p in page["panels"]):
        mx, my = {"steps": (1176, 590), "lane": (1143, 478), "files": (1176, 590)}[name]
        m = gc_mark.mask(104)
        gc_mark.stamp(bg, mx - 52, my - m.height / 2, 104, INK)
    if "lens" in page:
        lens_art(bg, *page["lens"], demo=name == "fx")
    for cx, cy in lamp_spots(page):
        ImageDraw.Draw(bg).ellipse([cx - 4, cy - 4, cx + 4, cy + 4], fill=(18, 24, 33, 255), outline=(96, 110, 128, 255))
    for s in page["slides"]:                               # a soft spill of the lane's light on the metal
        col = layout.LANE_COL[s["lane"]]
        g = Image.new("L", bg.size, 0)
        ImageDraw.Draw(g).rounded_rectangle([s["x"] - 3, s["y"] - 3, s["x"] + s["w"] + 3, s["y"] + s["h"] + 3], radius=10, outline=150, width=6)
        g = g.filter(ImageFilter.GaussianBlur(5))
        ImageDraw.Draw(g).rounded_rectangle([s["x"], s["y"], s["x"] + s["w"], s["y"] + s["h"]], radius=7, fill=0)
        bg.paste(Image.new("RGBA", bg.size, col + (255,)), (0, 0), g)
    return bg


def build_page(sk, name):
    page = layout.page(name)
    a = Image.open(os.path.join(HERE, "chassis", name + "_a.png")).convert("RGB")
    b = Image.open(os.path.join(HERE, "chassis", name + "_b.png")).convert("RGB")
    bg = page_art(name, page, a)
    sk.save("bg_%s.png" % name, bg.convert("RGB"))
    wins = {w["knob"]: w for w in page["windows"] if "knob" in w}
    kids, hits = [], []
    sk.save("clear.png", Image.new("RGBA", (8, 8), (0, 0, 0, 0)))
    for k in page["keys"]:
        off, on, box = key_art(a, b, k)
        tag = "%s_%s_%d" % (name, k["param"], k.get("radio", (0,))[0])
        on_n, off_n = sk.save(tag + "_on.png", on), sk.save(tag + "_off.png", off)
        ident = "%s %s %s" % (name, k["param"], k.get("radio", (0,))[0])
        if k.get("radio"):
            kids.append(sk.button(ident, k["param"], on_n, off_n, box, *k["radio"]))
        elif k.get("tap"):                                 # the plugin puts it back up
            kids.append(sk.button(ident, k["param"], on_n, off_n, box))
        elif k.get("momentary"):
            kids.append(sk.button(ident, k["param"], on_n, off_n, box, hold=True))
        else:
            kids.append(sk.button(ident, k["param"], on_n, off_n, box))
        if k.get("title"):
            hits.append(sk.button(ident + " name", k["param"], "clear.png", "clear.png", key_box(k), hold=k.get("momentary", False)))
        if "step" in k:                                   # dimmer the less likely the step
            w, h = box[2], box[3]
            film = Image.new("RGBA", (w, h * 5), (0, 0, 0, 0))
            for f, alpha in ((1, 80), (2, 130), (3, 176)):
                ImageDraw.Draw(film).rounded_rectangle([6, f * h + 6, w - 7, f * h + h - 7], radius=7, fill=(24, 32, 44, alpha))
            i = k["step"] + 1
            sk.save("dim.png", film)
            kids.append(sk.strip("%s dim %d" % (name, i), "glow%d" % i, "dim.png", 5, box))
            hits.append(sk.button("%s hit %d" % (name, i), k["param"], "clear.png", "clear.png", box))
    spots = lamp_spots(page)                              # the playing step: one film per row of keys
    for row, cy in enumerate(sorted({y for _, y in spots})):
        xs = [x for x, y in spots if y == cy]
        x0, w, h = int(min(xs)) - 10, int(max(xs) - min(xs)) + 20, 16
        film = Image.new("RGBA", (w, h * 17), (0, 0, 0, 0))
        for f in range(1, 17):
            x, y = spots[f - 1]
            if y != cy:
                continue
            c, d = canvas(w, h)
            cx = (x - x0) * S
            d.ellipse([cx - 7 * S, 1 * S, cx + 7 * S, 15 * S], fill=(120, 200, 255, 110))
            d.ellipse([cx - 4.5 * S, 3.5 * S, cx + 4.5 * S, 12.5 * S], fill=(228, 244, 255, 255))
            film.paste(down(c), (0, f * h))
        sk.save("lamps_%s_%d.png" % (name, row), film)
        kids.append(sk.strip("%s lamps %d" % (name, row), "at", "lamps_%s_%d.png" % (name, row), 17, [x0, int(cy) - 8, w, h]))
    if name in ("steps", "lane"):                          # the step keys in the lane's colour
        steps = [k for k in page["keys"] if "step" in k]
        for row, cy in enumerate(sorted({k["cy"] for k in steps})):
            these = [k for k in steps if k["cy"] == cy]
            x0 = int(min(k["cx"] - k["w"] / 2 for k in these))
            x1 = int(max(k["cx"] + k["w"] / 2 for k in these))
            y0, hh = int(cy - these[0]["h"] / 2), these[0]["h"] + 10
            for l in range(8):
                col = layout.LANE_COL[l]
                c, d = canvas(x1 - x0, hh)
                for k in these:
                    bx = (k["cx"] - k["w"] / 2 - x0) * S
                    d.rounded_rectangle([bx + 6 * S, 6 * S, bx + (k["w"] - 6) * S, (k["h"] - 6) * S], radius=7 * S, fill=col + (118,))
                img = sk.save("tint_%s_%d_%d.png" % (name, row, l), down(c))
                kids.append(sk.shown_at("%s tint %d %d" % (name, row, l), "lane", l, img, [x0, y0, x1 - x0, hh]))
    if name == "steps":
        steps = [k for k in page["keys"] if "step" in k]
        bw, bh, n = 54, 142, 33
        for l in range(8):
            col = layout.LANE_COL[l]
            film = Image.new("RGBA", (bw, bh * n), (0, 0, 0, 0))
            for f in range(1, n):
                c, d = canvas(bw, bh)
                top = bh - 4 - (bh - 8) * f / (n - 1)
                d.rounded_rectangle([9 * S, top * S, (bw - 9) * S, (bh - 2) * S], radius=5 * S, fill=col + (228,))
                d.rounded_rectangle([9 * S, top * S, (bw - 9) * S, (top + 5) * S], radius=2 * S, fill=tuple(int(v * .3 + 178) for v in col) + (255,))
                film.paste(down(c), (0, f * bh))
            sk.save("bar%d.png" % l, film)
        ring = Image.new("RGBA", (78 * 1, 66 * 16), (0, 0, 0, 0))
        for k in steps:
            s = k["step"] + 1
            x, y = int(k["cx"]), int(k["cy"])
            for l in range(8):
                kids.append(sk.strip("bar %d %d" % (s, l), "bar%d" % s, "bar%d.png" % l, n, [x - bw // 2, y - 27 - 22 - bh, bw, bh], lane=l))
            c, d = canvas(k["w"] + 8, k["h"] + 8)
            d.rounded_rectangle([S, S, (k["w"] + 7) * S, (k["h"] + 7) * S], radius=12 * S, outline=(140, 205, 255, 255), width=3 * S)
            mark = sk.save("picked.png", down(c))
            kids.append(sk.shown_at("picked %d" % s, "pick", s - 1, mark, [int(k["cx"] - k["w"] / 2) - 4, int(k["cy"] - k["h"] / 2) - 4, k["w"] + 8, k["h"] + 8]))
    if name == "lens":
        cx, cy, r = page["lens"]
        fz, d = canvas(2 * r, 2 * r)
        for l in range(8):
            rr = (layout.RING0 + layout.RING_STEP * l) * S
            d.ellipse([r * S - rr, r * S - rr, r * S + rr, r * S + rr], outline=layout.LANE_COL[l] + (190,), width=int(3.2 * S))
        film = Image.new("RGBA", (2 * r, 4 * r), (0, 0, 0, 0))
        film.paste(down(fz), (0, 2 * r))
        sk.save("frozen.png", film)
        kids.append(sk.strip("frozen rings", "frozen", "frozen.png", 2, [cx - r, cy - r, 2 * r, 2 * r]))
        mark, d = canvas(20, 20)
        d.ellipse([2 * S, 2 * S, 18 * S, 18 * S], fill=(120, 190, 255, 120))
        d.ellipse([5 * S, 5 * S, 15 * S, 15 * S], fill=(236, 247, 255, 255))
        sk.save("rim.png", down(mark))
        for s in range(16):
            a_ = math.tau * s / 16
            rr = layout.RING0 + 7 * layout.RING_STEP + 15
            x, y = cx + rr * math.sin(a_), cy - rr * math.cos(a_)
            kids.append(sk.shown_at("rim %d" % (s + 1), "at", s + 1, "rim.png", [int(round(x)) - 10, int(round(y)) - 10, 20, 20]))
        for l in range(8):
            img = sk.save("speck%d.png" % (l + 1), speck(layout.LANE_COL[l]))
            for s in range(16):
                x, y = layout.speck_xy(l, s)
                kids.append(sk.shown_at("speck %d %d" % (l + 1, s + 1), "speck%d" % (l + 1), s + 1, img, [int(round(x)) - 17, int(round(y)) - 17, 34, 34]))
    for k in page["knobs"]:
        kids.append(sk.knob(name, k, wins.get(k["param"])))
    for s in page["slides"]:
        l = s["lane"]
        x, y, w, h = s["x"] - 1, s["y"] - 1, s["w"] + 2, s["h"] + 2
        film = Image.new("RGBA", (w, h * 17), (0, 0, 0, 0))
        dark = b.crop((x, y, x + w, y + h)).convert("RGBA")
        m = Image.new("L", (w * S, h * S), 0)
        ImageDraw.Draw(m).rounded_rectangle([S, S, w * S - S - 1, h * S - S - 1], radius=7 * S, fill=255)
        lit = a.crop((x, y, x + w, y + h)).convert("RGBA")
        dark = Image.blend(dark, lit, .55)
        dark.putalpha(m.resize((w, h), Image.LANCZOS))
        film.paste(dark, (0, 0))
        img = sk.save("slide_%s_%d.png" % (name, l + 1), film)
        kids.append(sk.strip("%s slide %d" % (name, l + 1), "speck%d" % (l + 1), img, 17, [x, y, w, h]))
        kids.append(sk.label("%s slide name %d" % (name, l + 1), "name%d" % (l + 1), DARK, 28 if w > 150 else 26, [s["x"] + 7, s["y"] + 14, w - 16, s["h"] - 28]))
        hits.append(sk.button("%s slide hit %d" % (name, l + 1), "lane", "clear.png", "clear.png", [s["x"], s["y"], s["w"], s["h"]], l, 8))
    for w in page["windows"]:
        if w.get("text"):                                  # a line of the file browser
            x, y = int(w["cx"] - w["w"] / 2), int(w["cy"] - w["h"] / 2)
            kids.append(sk.label("%s %s" % (name, w["text"]), w["text"], (238, 243, 250) if w.get("hit") else (150, 205, 255), 25, [x + 14, y, w["w"] - 20, w["h"]], "left"))
            if w.get("hit"):
                hits.append(sk.button("%s %s" % (name, w["hit"]), w["hit"], "clear.png", "clear.png", [x, y, w["w"], w["h"]]))
        if w.get("show"):
            kids.append(sk.label("%s %s" % (name, w["show"]), w["show"], (238, 243, 250), 30, [int(w["cx"] - w["w"] / 2), int(w["cy"] - w["h"] / 2), w["w"], w["h"]]))
    return kids + hits


def rects(page):
    """one frame per Q-Link column: round the names, knobs, windows (and, on LENS, the slides) with the same gap"""
    lay = layout.page(page)
    wins = {w["knob"]: w for w in lay["windows"] if "knob" in w}
    out = []
    for col in COLUMNS[page]:
        boxes = []
        for p in col:
            boxes += [cell_box(k, wins.get(p)) for k in lay["knobs"] if k["param"] == p]
            boxes += [key_box(k) for k in lay["keys"] if k["param"] == p and not k.get("radio")]
            for s in lay["slides"]:
                if p == "l%d_level" % (s["lane"] + 1):
                    boxes.append([s["x"] - 1, s["y"] - 1, s["w"] + 2, s["h"] + 2])
        x, y, w, h = union(boxes)
        out.append([x - 5, y - 5, w + 10, h + 10])
    return out


def qlinks():
    def qmap(cols):
        m = {}
        for c, params in enumerate(cols):
            for r, p in enumerate(params):
                m[13 + c - 4 * r] = P[p]
        return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))
    entries = [obj(("Tab", i + 1), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap(COLUMNS[p]))) for i, p in enumerate(layout.PAGES)]
    return obj(("version", 4), ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", obj(("version", 4), ("map", entries))), ("Program Mode Q-Links", qmap(COLUMNS["lens"])))


def main():
    out = sys.argv[2]
    if os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(out)
    sk = Skin(out)
    pages = {n: build_page(sk, n) for n in layout.PAGES}
    defs = list(sk.cells.items())
    defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), BGC)))
    tabs = [obj(("version", 1), ("tabName", TABS[n]), ("fnKeyIndex", i), ("fnKeySubIndex", 0),
                ("componentDefinition", component_definition([], pages[n], BGC, bg_image="bg_%s.png" % n)),
                ("qlinkBoundsData", [R % tuple(r) for r in rects(n)])) for i, n in enumerate(layout.PAGES)]
    repl = [obj(("key", H(p[0])), ("value", list(p[4]))) for p in spec.P if p[2] == spec.C]
    repl += [obj(("key", H(p[0])), ("value", ["Off", "On"])) for p in spec.P if p[2] in (spec.B, spec.A)]
    tui = obj(("pageData", obj(("version", 1),
              ("componentDefinitions", obj(("version", 2), ("importFiles", []), ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in defs]))),
              ("replacementStrings", repl), ("info", obj(("version", 1), ("type", "CompleteDescription"))), ("tabs", tabs))))
    for n, data in (("TUI.json", tui), ("Q-Links.json", qlinks())):
        with open(os.path.join(out, n), "w", encoding="utf-8", newline="\n") as f:
            f.write(dump_json(data) + "\n")
    for n in layout.PAGES:
        print(n, "Q-Link frames", rects(n))
    total = sum(os.path.getsize(os.path.join(out, n)) for n in os.listdir(out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(out)), total / 1024))


if __name__ == "__main__":
    main()
