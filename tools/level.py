#!/usr/bin/env python3
"""Measures every program playing by itself (PLAY on, 8 s at 120 BPM) and writes tools/gains.json: a trim per program
that puts their loud 100 ms windows at one level. Build, run this, run programs.py, build again. MIT, (c) 2026 GreasyCratez."""
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "tools"))
import host  # noqa: E402
import programs  # noqa: E402

TARGET = -18.0                  # RMS of the loudest quarter of 100 ms windows


def loud(x):
    n = 4410
    w = np.sqrt(np.mean(x[:, : x.shape[1] // n * n].reshape(2, -1, n) ** 2, axis=(0, 2)))
    top = np.sort(w)[-max(1, len(w) // 4):]
    return 20 * np.log10(max(np.sqrt(np.mean(top ** 2)), 1e-9))


def measure(i, seconds=8.0):
    p = host.Plug()
    p.program(i)
    p.set(play=1.0)
    x = np.array(p.run(seconds, True))
    p.close()
    return loud(x), 20 * np.log10(max(np.abs(x).max(), 1e-9))


def main():
    f = ROOT / "tools" / "gains.json"
    old = json.loads(f.read_text()) if f.exists() else {}
    res = {}
    for i, (name, *_rest) in enumerate(programs.PROGRAMS):
        l, pk = measure(i)
        res[name] = round(float(np.clip(old.get(name, 0.0) + (TARGET - l), -12, 17.5)), 2)
        print("%2d %-18s loud %6.1f  peak %6.1f  trim %+.1f" % (i, name, l, pk, res[name]))
    f.write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
