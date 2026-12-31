#!/usr/bin/env python3
"""Renders a few programs to build/demos/ with a spectrogram of each. MIT, (c) 2026 GreasyCratez."""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "tools"))
import host as H  # noqa: E402
import spec  # noqa: E402

out = ROOT / "build" / "demos"
out.mkdir(parents=True, exist_ok=True)
for i in (0, 3, 5, 13, 24):
    p = H.Plug()
    p.program(i)
    p.set(play=1.0)
    L, R = p.run(8.0, True)
    stem = "%02d_%s" % (i, spec.PATTERNS[i].replace(" ", "_"))
    H.write_wav(out / (stem + ".wav"), np.stack([L, R], 1))
    m = (L + R) / 2
    S = np.array([np.abs(np.fft.rfft(m[a:a + 1024] * np.hanning(1024))) for a in range(0, len(m) - 1024, 353)]).T
    d = np.clip((20 * np.log10(S / 256 + 1e-9) + 90) / 90, 0, 1)
    Image.fromarray((d[::-1] * 255).astype(np.uint8)).resize((1000, 320)).save(out / (stem + ".png"))
    print(stem, "rms %.1f dB, peak %.1f dB" % (H.rms(m), H.db(np.abs(m).max())))
