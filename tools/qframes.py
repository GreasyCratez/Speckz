#!/usr/bin/env python3
"""docs/skin-preview from build/preview: every page plain and with its Q-Link frames drawn and numbered; also checks
that no frame comes within 15 px of the plate edge. MIT, (c) 2026 GreasyCratez."""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import layout  # noqa: E402
import make_skin  # noqa: E402

out = ROOT / "docs" / "skin-preview"
out.mkdir(parents=True, exist_ok=True)
px, py, pw, ph = layout.PLATE
bad = 0
for i, name in enumerate(layout.PAGES):
    tab = make_skin.TABS[name]
    im = Image.open(ROOT / "build" / "preview" / ("TUI-%d-%s.png" % (i + 1, tab))).convert("RGB")
    im.save(out / ("Speckz - %s.png" % tab))
    d = ImageDraw.Draw(im)
    f = ImageFont.truetype(str(ROOT / "tools" / "fonts" / "TitilliumWeb-Bold.ttf"), 18)
    for c, (x, y, w, h) in enumerate(make_skin.rects(name)):
        d.rectangle([x, y, x + w, y + h], outline=(255, 70, 60), width=2)
        d.text((x + 4, y + h - 22), str(c + 1), font=f, fill=(255, 110, 100))
        gap = min(x - px, y - py, px + pw - (x + w), py + ph - (y + h))
        if gap < 15:
            bad += 1
            print("%s frame %d: %d px from the plate edge" % (tab, c + 1, gap))
    r = make_skin.rects(name)
    for a in range(len(r)):
        for b in range(a + 1, len(r)):
            A, B = r[a], r[b]
            if A[0] < B[0] + B[2] and B[0] < A[0] + A[2] and A[1] < B[1] + B[3] and B[1] < A[1] + A[3]:
                bad += 1
                print("%s frames %d and %d overlap" % (tab, a + 1, b + 1))
    im.save(out / ("Speckz - %s (Q-Links).png" % tab))
print("qframes: %d problem(s)" % bad)
