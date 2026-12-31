#!/usr/bin/env python3
"""Sounds mode tile and Track Edit icon: the lens with its coloured specks on graphite, the name big in the middle.
MIT, (c) 2026 GreasyCratez."""
import math
import os
import random
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import layout  # noqa: E402

S = 4
OUT = os.path.join(os.path.dirname(HERE), "browser_images")
JURA = os.path.join(HERE, "fonts", "Jura-VF.ttf")


def ground(w, h):
    im = Image.new("RGBA", (w * S, h * S))
    d = ImageDraw.Draw(im)
    for y in range(h * S):
        t = y / (h * S - 1)
        d.line([(0, y), (w * S, y)], fill=(int(58 - 26 * t), int(72 - 32 * t), int(92 - 40 * t), 255))
    return im


def circle(d, x, y, r, **kw):
    d.ellipse([(x - r) * S, (y - r) * S, (x + r) * S, (y + r) * S], **kw)


def specks(im, cx, cy, radii, count, size, seed):
    rng = random.Random(seed)
    glow = Image.new("RGBA", im.size, (0, 0, 0, 0))
    g = ImageDraw.Draw(glow)
    pts = []
    for l, r in enumerate(radii):
        for k in rng.sample(range(16), count):
            a = math.tau * k / 16
            pts.append((cx + r * math.sin(a), cy - r * math.cos(a), layout.LANE_COL[(l * 3 + k) % 8], size * rng.uniform(.8, 1.3)))
    for x, y, c, s in pts:
        circle(g, x, y, s * 2, fill=c + (150,))
    im.alpha_composite(glow.filter(ImageFilter.GaussianBlur(2.4 * S)))
    d = ImageDraw.Draw(im)
    for x, y, c, s in pts:
        circle(d, x, y, s, fill=c + (255,))


def lens(im, x, y, r):
    d = ImageDraw.Draw(im)
    circle(d, x, y, r + 7, fill=(198, 204, 210, 255))
    circle(d, x, y, r + 3.5, fill=(110, 118, 128, 255))
    circle(d, x, y, r + 1.5, fill=(120, 185, 255, 255))
    circle(d, x, y, r, fill=(4, 7, 12, 255))
    for k in (.45, .72):
        circle(d, x, y, r * k, outline=(130, 160, 195, 90), width=S)


def main():
    os.makedirs(OUT, exist_ok=True)
    im = ground(270, 110)
    lens(im, 135, 55, 45)
    specks(im, 135, 55, (27, 38), 7, 2.6, 5)
    specks(im, 135, 55, (64, 88, 112), 3, 2.4, 11)
    f = ImageFont.truetype(JURA, 46 * S)
    f.set_variation_by_name("Bold")
    halo = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(halo).text((135 * S, 55 * S), "speckz", font=f, fill=(0, 0, 0, 255), anchor="mm", stroke_width=6 * S, stroke_fill=(0, 0, 0, 255))
    im.alpha_composite(Image.blend(Image.new("RGBA", im.size, (0, 0, 0, 0)), halo.filter(ImageFilter.GaussianBlur(2 * S)), .85))
    ImageDraw.Draw(im).text((135 * S, 55 * S), "speckz", font=f, fill=(248, 251, 255, 255), anchor="mm", stroke_width=S, stroke_fill=(248, 251, 255, 255))
    m = Image.new("L", im.size, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, 270 * S - 1, 110 * S - 1], radius=4 * S, fill=255)
    im.putalpha(m)
    im.resize((270, 110), Image.LANCZOS).save(os.path.join(OUT, "soundsmode.png"))

    ic = ground(64, 64)
    lens(ic, 32, 32, 23.5)
    specks(ic, 32, 32, (18,), 7, 2.0, 2)
    ImageDraw.Draw(ic).polygon([(22 * S, 16 * S), (50 * S, 32 * S), (22 * S, 48 * S)], fill=(255, 255, 255, 255))
    a = Image.new("L", ic.size, 0)
    ImageDraw.Draw(a).ellipse([S // 2, S // 2, 64 * S - S // 2, 64 * S - S // 2], fill=255)
    ic.putalpha(a)
    ic.resize((64, 64), Image.LANCZOS).save(os.path.join(OUT, "trackedit.png"))
    big = Image.new("RGB", (270 * 3 + 64 * 3 + 30, 110 * 3 + 20), (40, 40, 44))
    for name, x in (("soundsmode.png", 10), ("trackedit.png", 830)):
        p = Image.open(os.path.join(OUT, name))
        p = p.resize((p.width * 3, p.height * 3), Image.LANCZOS)
        big.paste(p, (x, 10), p)
    os.makedirs(os.path.join(os.path.dirname(HERE), "build"), exist_ok=True)
    big.save(os.path.join(os.path.dirname(HERE), "build", "tile.png"))


if __name__ == "__main__":
    main()
